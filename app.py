import os, sys, json, uuid, threading, time, queue, subprocess, tempfile, urllib.request, urllib.error
from pathlib import Path
from datetime import datetime, date, timedelta
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_NAME = "Shift Errinerung"
VERSION = "2.0.0"
GITHUB_REPO = ""  # z.B. "jggaming25/Shift-Errinerung"
APP_DIR = Path(os.getenv("LOCALAPPDATA", str(Path.home()))) / "ShiftErrinerung"
DATA_FILE = APP_DIR / "shifts.json"
APP_DIR.mkdir(parents=True, exist_ok=True)

def resource_path(name):
    root = getattr(sys, "_MEIPASS", Path(__file__).parent)
    return Path(root) / name

def load_data():
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []

def save_data(items):
    DATA_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")

def parse_dt(item, key):
    start = datetime.strptime(item["date"] + " " + item["start"], "%Y-%m-%d %H:%M")
    value = datetime.strptime(item["date"] + " " + item[key], "%Y-%m-%d %H:%M")
    if key == "end" and value <= start:
        value += timedelta(days=1)
    return value

def valid_item(x):
    if x.get("type") not in ("FDL", "TF"): raise ValueError("Typ muss FDL oder TF sein.")
    date.fromisoformat(x["date"])
    s, e = parse_dt(x, "start"), parse_dt(x, "end")
    if e <= s: raise ValueError("Endzeit muss nach der Startzeit liegen.")
    if not x.get("title","").strip(): raise ValueError("Bitte einen Titel eingeben.")
    return x

class ShiftApp:
    def __init__(self, root):
        self.root=root
        self.root.title(APP_NAME)
        self.root.geometry("1120x730")
        self.root.minsize(900,620)
        self.root.configure(bg="#091321")
        self.items=load_data()
        if not DATA_FILE.exists():
            self.items=self.sample_plan()
            save_data(self.items)
        self.events=queue.Queue()
        self.notified=set()
        self.running=True
        self._style()
        self._build()
        self.refresh()
        self.root.after(300, self.process_events)
        threading.Thread(target=self.notification_loop, daemon=True).start()
        self.root.after(1200, self.check_update)

    def sample_plan(self):
        # Keine Beispieldienste mit erfundenen Kalenderdaten vorausfüllen.
        return []

    def _style(self):
        st=ttk.Style()
        st.theme_use("clam")
        st.configure("Treeview", background="#111d31", foreground="#eaf2ff",
                     fieldbackground="#111d31", rowheight=38, borderwidth=0,
                     font=("Segoe UI", 10))
        st.configure("Treeview.Heading", background="#1a2b45", foreground="#9fc8e8",
                     font=("Segoe UI", 9, "bold"), relief="flat", padding=(10, 10))
        st.map("Treeview", background=[("selected","#145b82")],
               foreground=[("selected","#ffffff")])
        st.configure("TCombobox", fieldbackground="#172943", background="#172943",
                     foreground="#ffffff")
        st.configure("TNotebook", background="#091321", borderwidth=0)
        st.configure("TNotebook.Tab", background="#14243a", foreground="#a9bfd8",
                     padding=(20,12), font=("Segoe UI", 9, "bold"))
        st.map("TNotebook.Tab", background=[("selected","#087eaa")],
               foreground=[("selected","white")])

    def label(self,parent,text,**kw):
        return tk.Label(parent,text=text,bg=kw.pop("bg","#111c2e"),fg=kw.pop("fg","#dce7f5"),font=kw.pop("font",("Segoe UI",10)),**kw)

    def button(self,parent,text,cmd,primary=False):
        return tk.Button(parent,text=text,command=cmd,bg="#087eaa" if primary else "#1c3b58",fg="white",
                         activebackground="#20a9c7",activeforeground="white",relief="flat",bd=0,
                         padx=15,pady=9,font=("Segoe UI",9,"bold"),cursor="hand2")

    def _build(self):
        top=tk.Frame(self.root,bg="#0e2035",height=100)
        top.pack(fill="x")
        top.pack_propagate(False)

        # Animierter Akzentstreifen im Kopfbereich.
        self.header_canvas=tk.Canvas(top,height=4,bg="#0e2035",highlightthickness=0)
        self.header_canvas.pack(side="bottom",fill="x")
        self.header_bar=self.header_canvas.create_rectangle(0,0,180,4,fill="#20c5d8",outline="")
        try:
            from PIL import Image, ImageTk
            im=Image.open(resource_path("logo.png")).convert("RGBA")
            im.thumbnail((72,72))
            self.logo_img=ImageTk.PhotoImage(im)
            tk.Label(top,image=self.logo_img,bg="#0e2035").pack(side="left",padx=(20,14),pady=10)
        except Exception:
            pass
        title=tk.Frame(top,bg="#0e2035")
        title.pack(side="left",pady=18)
        self.label(title,"SHIFT ERRINERUNG",font=("Segoe UI",19,"bold"),
                   bg="#0e2035",fg="#f4f8ff").pack(anchor="w")
        self.label(title,"Deine Dienste im Blick. Keine Erinnerung verpassen.",
                   font=("Segoe UI",9),bg="#0e2035",fg="#8da9c7").pack(anchor="w")
        right=tk.Frame(top,bg="#0e2035")
        right.pack(side="right",padx=22)
        self.label(right,"DESKTOP EDITION",bg="#0e2035",fg="#55c8d7",
                   font=("Segoe UI",8,"bold")).pack(anchor="e")
        self.version_label=self.label(right,"VERSION "+VERSION,bg="#0e2035",
                                      fg="#8da9c7",font=("Segoe UI",9))
        self.version_label.pack(anchor="e",pady=(4,0))

        self.nb=ttk.Notebook(self.root)
        self.nb.pack(fill="both",expand=True,padx=20,pady=18)
        self.dashboard=tk.Frame(self.nb,bg="#091321")
        self.manage=tk.Frame(self.nb,bg="#091321")
        self.help=tk.Frame(self.nb,bg="#091321")
        self.nb.add(self.dashboard,text="  ÜBERSICHT  ")
        self.nb.add(self.manage,text="  DIENSTE  ")
        self.nb.add(self.help,text="  HILFE & .SER  ")
        self._dashboard()
        self._manage()
        self._help()
        self.animate_header()

    def animate_header(self):
        if not self.root.winfo_exists():
            return
        width=max(self.root.winfo_width(),900)
        self._bar_x=(getattr(self,"_bar_x",0)+18)%(width+220)
        self.header_canvas.coords(self.header_bar,self._bar_x-180,0,self._bar_x,4)
        self.root.after(35,self.animate_header)

    def _dashboard(self):
        hero=tk.Frame(self.dashboard,bg="#10243a",highlightthickness=1,
                      highlightbackground="#1d3d59")
        hero.pack(fill="x",pady=(2,16))
        left=tk.Frame(hero,bg="#10243a")
        left.pack(side="left",fill="both",expand=True,padx=22,pady=18)
        self.label(left,"DEIN DIENSTPLAN",font=("Segoe UI",9,"bold"),
                   bg="#10243a",fg="#4ec9d8").pack(anchor="w")
        self.label(left,"Alles bereit?",font=("Segoe UI",21,"bold"),
                   bg="#10243a",fg="#f4f8ff").pack(anchor="w",pady=(4,2))
        self.next_label=self.label(left,"Lade deine Dienste oder importiere eine .ser-Datei.",
                   font=("Segoe UI",10),bg="#10243a",fg="#9bb2cc")
        self.next_label.pack(anchor="w")
        status=tk.Frame(hero,bg="#10243a")
        status.pack(side="right",padx=26,pady=18)
        self.status_dot=tk.Canvas(status,width=18,height=18,bg="#10243a",highlightthickness=0)
        self.status_dot.pack(side="left",padx=(0,8))
        self.status_circle=self.status_dot.create_oval(3,3,15,15,fill="#25c6a2",outline="")
        self.label(status,"ERINNERUNGEN AKTIV",font=("Segoe UI",8,"bold"),
                   bg="#10243a",fg="#b5d3e6").pack(side="left")
        self.pulse_on=True
        self.animate_status()

        cards=tk.Frame(self.dashboard,bg="#091321")
        cards.pack(fill="x",pady=(0,18))
        self.card_total=self._card(cards,"ALLE DIENSTE","0","#19a8c7")
        self.card_fdl=self._card(cards,"STELLWERKE · FDL","0","#e6a84b")
        self.card_tf=self._card(cards,"FAHRTEN · TF","0","#8b82ee")
        self.label(self.dashboard,"KOMMENDE DIENSTE",font=("Segoe UI",10,"bold"),
                   bg="#091321",fg="#8da9c7").pack(anchor="w",pady=(0,8))
        cols=("date","time","kind","title","place")
        self.tree=ttk.Treeview(self.dashboard,columns=cols,show="headings",height=11)
        for c,t,w in [("date","DATUM",110),("time","ZEIT",140),("kind","ART",90),
                      ("title","DIENST",350),("place","ORT / STRECKE",260)]:
            self.tree.heading(c,text=t)
            self.tree.column(c,width=w,anchor="w")
        self.tree.pack(fill="both",expand=True)
        self.label(self.dashboard,
            "Erster Dienst des Tages: 30 Min. vorher · weitere Starts und alle Enden: 20 Min. vorher.",
            bg="#091321",fg="#718ba8",font=("Segoe UI",9)).pack(anchor="w",pady=12)

    def animate_status(self):
        if not self.root.winfo_exists():
            return
        self.pulse_on=not self.pulse_on
        color="#25c6a2" if self.pulse_on else "#167e78"
        self.status_dot.itemconfig(self.status_circle,fill=color)
        self.root.after(850,self.animate_status)

    def _card(self,parent,name,value,accent):
        f=tk.Frame(parent,bg="#14263d",padx=18,pady=13,
                   highlightthickness=1,highlightbackground="#1c3854")
        f.pack(side="left",fill="x",expand=True,padx=(0,10))
        tk.Frame(f,bg=accent,height=3).pack(fill="x",pady=(0,10))
        self.label(f,name,bg="#14263d",fg="#91abc6",
                   font=("Segoe UI",8,"bold")).pack(anchor="w")
        v=self.label(f,value,bg="#14263d",fg="#f4f8ff",
                     font=("Segoe UI",24,"bold"))
        v.pack(anchor="w",pady=(3,0))
        return v

    def _manage(self):
        bar=tk.Frame(self.manage,bg="#091321"); bar.pack(fill="x",pady=(2,12))
        self.label(bar,"Dienste eintragen",font=("Segoe UI",18,"bold"),bg="#091321",fg="white").pack(side="left")
        self.button(bar,"＋ Neuer Dienst",self.add_dialog,True).pack(side="right",padx=4)
        self.button(bar,".ser importieren",self.import_ser).pack(side="right",padx=4)
        self.button(bar,".ser exportieren",self.export_ser).pack(side="right",padx=4)
        cols=("date","kind","title","start","end","details")
        self.manage_tree=ttk.Treeview(self.manage,columns=cols,show="headings",height=15)
        for c,t,w in [("date","Datum",105),("kind","Art",70),("title","Titel",270),("start","Beginn",85),("end","Ende",85),("details","Ort / Strecke",260)]:
            self.manage_tree.heading(c,text=t); self.manage_tree.column(c,width=w,anchor="w")
        self.manage_tree.pack(fill="both",expand=True)
        actions=tk.Frame(self.manage,bg="#091321"); actions.pack(fill="x",pady=12)
        self.button(actions,"Bearbeiten",self.edit_selected).pack(side="left",padx=(0,8))
        self.button(actions,"Löschen",self.delete_selected).pack(side="left")

    def _help(self):
        wrap=tk.Frame(self.help,bg="#091321"); wrap.pack(fill="both",expand=True,padx=4,pady=4)
        self.label(wrap,"Hilfe & Dateiformat",font=("Segoe UI",19,"bold"),bg="#091321",fg="white").pack(anchor="w",pady=(0,12))
        txt=tk.Text(wrap,bg="#14263d",fg="#dce7f5",insertbackground="white",relief="flat",wrap="word",font=("Segoe UI",10),padx=16,pady=14)
        txt.pack(fill="both",expand=True)
        helptext="""ERINNERUNGEN
• Die früheste Aufgabe eines Tages löst eine Erinnerung 30 Minuten vor Beginn aus.
• Jeder weitere Dienstbeginn löst eine Erinnerung 20 Minuten vorher aus.
• Für jedes Dienstende gibt es eine Erinnerung 20 Minuten vorher.
• Bei gleichzeitig beginnenden Aufgaben werden die Hinweise zusammengefasst.
• Die App muss laufen, damit Erinnerungen angezeigt werden. Du kannst sie minimieren; zum automatischen Start Windows-Aufgabenplanung oder Autostart verwenden.

FDL ODER TF?
• FDL = Stellwerksdienst. Trage Stellwerk/Bahnhof als Ort ein.
• TF = Fahrt. Trage Duty und Strecke ein.
• Titel ist frei wählbar, z. B. „Stellwerk BHBF“ oder „Duty 35 – OZ → AK“.

EIGENES .SER-FORMAT – VERSION 1
Eine .ser-Datei ist UTF-8-JSON. Die obersten Felder heißen:
  format: "shift-errinerung"
  version: 1
  shifts: Liste von Diensten

Jeder Dienst benötigt:
  date: "YYYY-MM-DD"
  type: "FDL" oder "TF"
  title: "Anzeigetitel"
  start: "HH:MM"
  end: "HH:MM"

Optionale Felder:
  id, location, route, notes

BEISPIEL
{
  "format": "shift-errinerung",
  "version": 1,
  "shifts": [
    {
      "date": "2026-12-11",
      "type": "FDL",
      "title": "Stellwerk BHBF",
      "location": "BHBF",
      "start": "18:00",
      "end": "21:00"
    },
    {
      "date": "2026-12-12",
      "type": "TF",
      "title": "Duty 35 – OZ → AK",
      "route": "OZ → AK",
      "start": "08:21",
      "end": "12:40"
    }
  ]
}

WICHTIG
• Liegt die Endzeit vor oder gleich der Startzeit, wird sie als Ende am Folgetag behandelt (z. B. 18:00–00:00).
• Importierte Dateien werden vor dem Speichern geprüft.
• Deine Einträge bleiben lokal auf diesem PC.
• Für Updates wird eine Internetverbindung benötigt. Ohne GitHub-Repository in app.py bleibt die App vollständig lokal nutzbar.
"""
        txt.insert("1.0",helptext); txt.configure(state="disabled")

    def refresh(self):
        for tree in (self.tree,self.manage_tree):
            for i in tree.get_children(): tree.delete(i)
        now=datetime.now()
        sorted_items=sorted(self.items,key=lambda x:(x["date"],x["start"]))
        for x in sorted_items:
            detail=x.get("location") or x.get("route") or ""
            self.tree.insert("", "end", values=(x["date"],x["start"]+" – "+x["end"],x["type"],x["title"],detail))
            self.manage_tree.insert("", "end", iid=x["id"], values=(x["date"],x["type"],x["title"],x["start"],x["end"],detail))
        self.card_total.config(text=str(len(self.items)))
        self.card_fdl.config(text=str(sum(x["type"]=="FDL" for x in self.items)))
        self.card_tf.config(text=str(sum(x["type"]=="TF" for x in self.items)))
        now=datetime.now()
        upcoming=[]
        for x in self.items:
            try:
                dt=parse_dt(x,"start")
                if dt >= now:
                    upcoming.append((dt,x))
            except Exception:
                pass
        if upcoming:
            dt,x=min(upcoming,key=lambda pair:pair[0])
            delta=dt-now
            if delta.total_seconds()<3600:
                remaining=f"in {max(1,int(delta.total_seconds()//60))} Min."
            elif delta.days:
                remaining=f"in {delta.days} Tag(en)"
            else:
                remaining=f"heute in {int(delta.total_seconds()//3600)} Std."
            self.next_label.config(text=f"Nächster Dienst: {x['title']} · {dt.strftime('%d.%m.%Y %H:%M')} ({remaining})")
        else:
            self.next_label.config(text="Noch keine kommenden Dienste. Lege einen Dienst an oder importiere eine .ser-Datei.")

    def add_dialog(self,item=None):
        win=tk.Toplevel(self.root); win.title("Dienst bearbeiten" if item else "Neuer Dienst"); win.configure(bg="#10243a"); win.resizable(False,False)
        win.transient(self.root); win.grab_set()
        fields={}
        values={"type":(item or {}).get("type","FDL"),"date":(item or {}).get("date",date.today().isoformat()),"title":(item or {}).get("title",""),
                "start":(item or {}).get("start","18:00"),"end":(item or {}).get("end","20:00"),"location":(item or {}).get("location",""),"route":(item or {}).get("route",""),"notes":(item or {}).get("notes","")}
        rows=[("Art","type"),("Datum (JJJJ-MM-TT)","date"),("Titel","title"),("Start (HH:MM)","start"),("Ende (HH:MM)","end"),("Stellwerk / Ort","location"),("Strecke / Duty","route"),("Notiz","notes")]
        for n,(label,key) in enumerate(rows):
            self.label(win,label,bg="#10243a").grid(row=n,column=0,sticky="w",padx=16,pady=7)
            if key=="type":
                v=ttk.Combobox(win,values=["FDL","TF"],state="readonly",width=32); v.set(values[key])
            else:
                v=tk.Entry(win,width=35,bg="#1b304a",fg="white",insertbackground="white",relief="flat")
                v.insert(0,values[key])
            v.grid(row=n,column=1,padx=16,pady=7); fields[key]=v
        def get(k): return fields[k].get().strip()
        def save():
            x={k:get(k) for k in values if k in fields}
            x["id"]=(item or {}).get("id",str(uuid.uuid4()))
            try: valid_item(x)
            except Exception as e: messagebox.showerror("Eingabe prüfen",str(e),parent=win); return
            if item: self.items=[x if a["id"]==item["id"] else a for a in self.items]
            else: self.items.append(x)
            save_data(self.items); self.refresh(); win.destroy()
        self.button(win,"Speichern",save,True).grid(row=len(rows),column=1,sticky="e",padx=16,pady=14)

    def selected(self):
        sel=self.manage_tree.selection()
        if not sel: messagebox.showinfo("Auswahl","Bitte zuerst einen Dienst auswählen."); return None
        return next((x for x in self.items if x["id"]==sel[0]),None)

    def edit_selected(self):
        x=self.selected()
        if x: self.add_dialog(x.copy())

    def delete_selected(self):
        x=self.selected()
        if x and messagebox.askyesno("Löschen",f"„{x['title']}“ wirklich löschen?"):
            self.items=[a for a in self.items if a["id"]!=x["id"]]; save_data(self.items); self.refresh()

    def import_ser(self):
        path=filedialog.askopenfilename(filetypes=[("Shift Errinerung","*.ser"),("JSON","*.json")])
        if not path:return
        try:
            data=json.loads(Path(path).read_text(encoding="utf-8"))
            if data.get("format")!="shift-errinerung" or data.get("version")!=1: raise ValueError("Unbekanntes Format oder nicht unterstützte Version.")
            incoming=[]
            for raw in data.get("shifts",[]):
                x={k:raw.get(k,"") for k in ("date","type","title","start","end","location","route","notes")}
                x["id"]=str(uuid.uuid4()); valid_item(x); incoming.append(x)
            if not incoming: raise ValueError("Die Datei enthält keine Dienste.")
            self.items.extend(incoming); save_data(self.items); self.refresh()
            messagebox.showinfo("Import erfolgreich",f"{len(incoming)} Dienst(e) importiert.")
        except Exception as e: messagebox.showerror("Import fehlgeschlagen",str(e))

    def export_ser(self):
        if not self.items: messagebox.showinfo("Export","Es gibt noch keine Dienste."); return
        path=filedialog.asksaveasfilename(defaultextension=".ser",filetypes=[("Shift Errinerung","*.ser")],initialfile="Schichtplan.ser")
        if not path:return
        data={"format":"shift-errinerung","version":1,"shifts":self.items}
        Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
        messagebox.showinfo("Export",f"Datei gespeichert:\n{path}")

    def notification_loop(self):
        while self.running:
            try:
                now=datetime.now()
                grouped={}
                for x in self.items:
                    start=parse_dt(x,"start"); end=parse_dt(x,"end")
                    first=min((parse_dt(y,"start") for y in self.items if y["date"]==x["date"]),default=start)==start
                    candidates=[(start-timedelta(minutes=30 if first else 20),"begin",x)]
                    candidates.append((end-timedelta(minutes=20),"end",x))
                    for when,kind,item in candidates:
                        key=f'{item["id"]}:{kind}:{when.isoformat()}'
                        if key not in self.notified and 0 <= (when-now).total_seconds() <= 20:
                            grouped.setdefault(when,[]).append((kind,item,key))
                for when,events in grouped.items():
                    # Coalesce simultaneous alerts into one toast.
                    lines=[]
                    for kind,x,key in events:
                        lines.append(("Beginnt in Kürze: " if kind=="begin" else "Endet in 20 Minuten: ")+x["title"])
                        self.notified.add(key)
                    self.events.put(("notify","Shift Errinerung","\\n".join(lines)))
                time.sleep(8)
            except Exception:
                time.sleep(8)

    def process_events(self):
        try:
            while True:
                typ,title,msg=self.events.get_nowait()
                if typ=="update":
                    if messagebox.askyesno("Update verfügbar",f"Version {title} ist verfügbar. Jetzt herunterladen und installieren?"):
                        threading.Thread(target=self.download_update,args=(msg,),daemon=True).start()
                elif typ=="notify":
                    try:
                        from winotify import Notification, audio
                        toast=Notification(app_id=APP_NAME,title=title,msg=msg,duration="long")
                        toast.set_audio(audio.Default,loop=False); toast.show()
                    except Exception:
                        self.root.bell()
                        messagebox.showinfo(title,msg)
        except queue.Empty: pass
        self.root.after(300,self.process_events)

    def check_update(self):
        if not GITHUB_REPO or "/" not in GITHUB_REPO or getattr(sys,"frozen",False) is False: return
        def worker():
            try:
                req=urllib.request.Request(f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",headers={"User-Agent":APP_NAME})
                with urllib.request.urlopen(req,timeout=5) as r: release=json.loads(r.read().decode())
                latest=release.get("tag_name","").lstrip("v")
                if latest and latest!=VERSION:
                    asset=next((a for a in release.get("assets",[]) if a.get("name")=="Shift-Errinerung-Setup.exe"),None)
                    if asset:self.events.put(("update",latest,asset["browser_download_url"]))
            except Exception: pass
        threading.Thread(target=worker,daemon=True).start()
    def download_update(self,url):
        try:
            target=APP_DIR/"Shift-Errinerung-Setup.exe"
            urllib.request.urlretrieve(url,target)
            subprocess.Popen([str(target),"/VERYSILENT","/SUPPRESSMSGBOXES","/NORESTART","/CLOSEAPPLICATIONS"])
            self.root.after(0,self.root.destroy)
        except Exception as e:
            self.events.put(("notify","Update fehlgeschlagen",str(e)))

    def close(self):
        self.running=False; self.root.destroy()

def main():
    root=tk.Tk()
    app=ShiftApp(root)
    root.protocol("WM_DELETE_WINDOW",app.close)
    root.mainloop()

if __name__=="__main__": main()
