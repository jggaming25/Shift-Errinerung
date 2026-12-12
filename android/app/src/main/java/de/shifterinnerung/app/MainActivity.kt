package de.shifterinnerung.app

import android.Manifest
import android.app.*
import android.content.*
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.*
import androidx.compose.animation.core.*
import androidx.compose.foundation.*
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.*
import androidx.compose.ui.draw.*
import androidx.compose.ui.graphics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.*
import org.json.JSONArray
import org.json.JSONObject
import java.time.*
import java.time.format.DateTimeFormatter
import java.util.UUID

private const val PREFS = "shift_data"
private const val KEY = "shifts"
private const val CHANNEL = "shift_reminders"
private val bg = Color(0xFF081321)
private val panel = Color(0xFF12263D)
private val cyan = Color(0xFF26C6DA)
private val ink = Color(0xFFF2F7FF)
private val muted = Color(0xFF9AB0C9)

data class Shift(val id:String=UUID.randomUUID().toString(), val date:String, val type:String,
                 val title:String, val start:String, val end:String,
                 val location:String="", val route:String="", val notes:String="") {
    fun json() = JSONObject().apply {
        put("id",id); put("date",date); put("type",type); put("title",title)
        put("start",start); put("end",end); put("location",location); put("route",route); put("notes",notes)
    }
}
fun parseShifts(raw:String):List<Shift> = try {
    val root=JSONObject(raw)
    require(root.optString("format")=="shift-errinerung" && root.optInt("version")==1) { "Unbekanntes .ser-Format." }
    val arr=root.getJSONArray("shifts")
    (0 until arr.length()).map { i ->
        val o=arr.getJSONObject(i)
        val s=Shift(o.optString("id",UUID.randomUUID().toString()),o.getString("date"),o.getString("type"),
            o.getString("title"),o.getString("start"),o.getString("end"),o.optString("location"),
            o.optString("route"),o.optString("notes"))
        validate(s); s
    }
} catch(e:Exception) { throw IllegalArgumentException(e.message ?: "Datei konnte nicht gelesen werden.") }
fun validate(s:Shift) {
    require(s.type=="FDL" || s.type=="TF") { "Art muss FDL oder TF sein." }
    require(s.title.isNotBlank()) { "Bitte einen Titel eingeben." }
    val d=LocalDate.parse(s.date)
    val st=LocalTime.parse(s.start)
    var en=LocalTime.parse(s.end)
    require(d != null && st != null && en != null)
}
fun serialize(shifts:List<Shift>)=JSONObject().apply {
    put("format","shift-errinerung"); put("version",1)
    put("shifts",JSONArray().apply { shifts.forEach { put(it.json()) } })
}.toString(2)

class MainActivity : ComponentActivity() {
    private var onImported: ((String)->Unit)? = null
    private val importFile = registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri:Uri? ->
        uri?.let { contentResolver.openInputStream(it)?.bufferedReader()?.use { r -> onImported?.invoke(r.readText()) } }
    }
    private val exportFile = registerForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri:Uri? ->
        uri?.let { contentResolver.openOutputStream(it)?.bufferedWriter()?.use { w -> w.write(exportPayload) } }
    }
    private var exportPayload=""
    override fun onCreate(savedInstanceState:Bundle?) {
        super.onCreate(savedInstanceState)
        createChannel()
        if (Build.VERSION.SDK_INT>=33) requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS),44)
        setContent {
            var shifts by remember { mutableStateOf(load()) }
            var showAdd by remember { mutableStateOf(false) }
            var page by remember { mutableStateOf(0) }
            var info by remember { mutableStateOf("") }
            fun persist(list:List<Shift>) { ReminderScheduler.cancel(this,shifts); shifts=list; getSharedPreferences(PREFS,0).edit().putString(KEY,serialize(list)).apply(); ReminderScheduler.schedule(this,list) }
            MaterialTheme(colorScheme=darkColorScheme(primary=cyan,background=bg,surface=panel,onBackground=ink,onSurface=ink)) {
                Scaffold(containerColor=bg, topBar={
                    Column(Modifier.fillMaxWidth().background(Brush.horizontalGradient(listOf(Color(0xFF10243A),Color(0xFF123C56)))).padding(20.dp)) {
                        Row(verticalAlignment=Alignment.CenterVertically) {
                            Surface(shape=RoundedCornerShape(15.dp),color=cyan.copy(alpha=.15f),modifier=Modifier.size(46.dp)) {
                                Icon(Icons.Default.NotificationsActive,null,tint=cyan,modifier=Modifier.padding(10.dp))
                            }
                            Spacer(Modifier.width(13.dp))
                            Column { Text("SHIFT ERRINERUNG",fontWeight=FontWeight.Black,fontSize=19.sp,color=ink); Text("Deine Dienste. Rechtzeitig erinnert.",fontSize=12.sp,color=muted) }
                        }
                    }
                }, bottomBar={
                    NavigationBar(containerColor=panel) {
                        NavigationBarItem(selected=page==0,onClick={page=0},icon={Icon(Icons.Default.Dashboard,null)},label={Text("Übersicht")})
                        NavigationBarItem(selected=page==1,onClick={page=1},icon={Icon(Icons.Default.CalendarMonth,null)},label={Text("Dienste")})
                        NavigationBarItem(selected=page==2,onClick={page=2},icon={Icon(Icons.Default.HelpOutline,null)},label={Text("Hilfe")})
                    }
                }, floatingActionButton={
                    if(page!=2) FloatingActionButton(onClick={showAdd=true},containerColor=cyan,contentColor=bg) { Icon(Icons.Default.Add,null) }
                }) { pad ->
                    AnimatedContent(targetState=page,transitionSpec={ fadeIn(tween(220))+slideInHorizontally { it/12 } togetherWith fadeOut(tween(150)) },label="page",modifier=Modifier.padding(pad)) { p ->
                        when(p) {
                            0 -> Dashboard(shifts)
                            1 -> Column(Modifier.fillMaxSize().padding(16.dp)) {
                                Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) {
                                    OutlinedButton(onClick={onImported={ raw -> try { val incoming=parseShifts(raw); persist(shifts+incoming); info="${incoming.size} Dienst(e) importiert." } catch(e:Exception){info=e.message ?: "Importfehler"} }; importFile.launch(arrayOf("application/json","*/*")) }) { Icon(Icons.Default.FileOpen,null); Text(" .ser import") }
                                    OutlinedButton(onClick={exportPayload=serialize(shifts); exportFile.launch("Schichtplan.ser")}) { Icon(Icons.Default.FileDownload,null); Text(" .ser export") }
                                }
                                Spacer(Modifier.height(12.dp))
                                ShiftList(shifts,onDelete={s->persist(shifts.filterNot{it.id==s.id})})
                            }
                            else -> HelpScreen()
                        }
                    }
                }
            }
            if(showAdd) AddShiftDialog(onDismiss={showAdd=false},onSave={s->try{validate(s);persist(shifts+s);showAdd=false;info="Dienst gespeichert."}catch(e:Exception){info=e.message ?: "Eingabe prüfen"}})
            if(info.isNotBlank()) AlertDialog(onDismissRequest={info=""},confirmButton={TextButton(onClick={info=""}){Text("OK")}},title={Text("Shift Errinerung")},text={Text(info)})
        }
    }
    private fun load():List<Shift> = try {
        val raw=getSharedPreferences(PREFS,0).getString(KEY,"") ?: ""
        (if(raw.isBlank()) emptyList() else parseShifts(raw)).also { ReminderScheduler.schedule(this,it) }
    } catch(_:Exception){emptyList()}
    private fun createChannel() {
        if(Build.VERSION.SDK_INT>=26) getSystemService(NotificationManager::class.java).createNotificationChannel(
            NotificationChannel(CHANNEL,"Dienst-Erinnerungen",NotificationManager.IMPORTANCE_HIGH).apply { description="Erinnerungen vor Dienstbeginn und -ende" })
    }
}

@Composable fun Dashboard(shifts:List<Shift>) {
    val fdl=shifts.count{it.type=="FDL"}; val tf=shifts.count{it.type=="TF"}
    val next=shifts.mapNotNull { s -> try { LocalDateTime.of(LocalDate.parse(s.date),LocalTime.parse(s.start)).takeIf{it.isAfter(LocalDateTime.now())}?.let{it to s} } catch(_:Exception){null} }.minByOrNull{it.first}
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(16.dp)) {
        Card(colors=CardDefaults.cardColors(containerColor=panel),shape=RoundedCornerShape(24.dp)) {
            Column(Modifier.fillMaxWidth().padding(20.dp)) {
                Text("DEIN DIENSTPLAN",color=cyan,fontWeight=FontWeight.Bold,fontSize=11.sp)
                Text("Alles im Blick.",color=ink,fontWeight=FontWeight.Bold,fontSize=25.sp)
                Text(next?.let{"Nächster Dienst: ${it.second.title} · ${it.first.format(DateTimeFormatter.ofPattern("dd.MM. HH:mm"))}"} ?: "Noch keine kommenden Dienste.",color=muted,fontSize=13.sp)
                Spacer(Modifier.height(14.dp))
                val infinite= rememberInfiniteTransition(label="pulse")
                val alpha by infinite.animateFloat(initialValue=.45f,targetValue=1f,animationSpec=infiniteRepeatable(tween(900),RepeatMode.Reverse),label="pulseAlpha")
                Row(verticalAlignment=Alignment.CenterVertically) {
                    Box(Modifier.size(9.dp).clip(RoundedCornerShape(50)).background(cyan.copy(alpha=alpha)))
                    Spacer(Modifier.width(8.dp)); Text("ERINNERUNGEN AUF DIESEM HANDY",color=cyan,fontSize=10.sp,fontWeight=FontWeight.Bold)
                }
            }
        }
        Spacer(Modifier.height(14.dp))
        Row(horizontalArrangement=Arrangement.spacedBy(10.dp)) {
            StatCard("ALLE",shifts.size.toString(),Modifier.weight(1f),cyan)
            StatCard("FDL",fdl.toString(),Modifier.weight(1f),Color(0xFFE6A84B))
            StatCard("TF",tf.toString(),Modifier.weight(1f),Color(0xFF9B8AFB))
        }
        Spacer(Modifier.height(18.dp))
        Text("KOMMENDE DIENSTE",color=muted,fontWeight=FontWeight.Bold,fontSize=11.sp)
        Spacer(Modifier.height(8.dp))
        ShiftList(shifts.filter { try { LocalDate.parse(it.date).isAfter(LocalDate.now().minusDays(1)) } catch(_:Exception){false} },null)
    }
}
@Composable fun StatCard(label:String,value:String,modifier:Modifier,accent:Color) {
    Card(modifier=modifier,colors=CardDefaults.cardColors(containerColor=panel),shape=RoundedCornerShape(18.dp)) {
        Column(Modifier.padding(14.dp)) { Box(Modifier.width(25.dp).height(3.dp).background(accent,RoundedCornerShape(2.dp))); Spacer(Modifier.height(9.dp)); Text(label,color=muted,fontSize=10.sp,fontWeight=FontWeight.Bold); Text(value,color=ink,fontSize=25.sp,fontWeight=FontWeight.Black) }
    }
}
@Composable fun ShiftList(shifts:List<Shift>,onDelete:((Shift)->Unit)?) {
    LazyColumn(verticalArrangement=Arrangement.spacedBy(9.dp),modifier=Modifier.fillMaxWidth().heightIn(max=460.dp)) {
        items(shifts.sortedWith(compareBy<Shift>{it.date}.thenBy{it.start}),key={it.id}) { s ->
            Card(colors=CardDefaults.cardColors(containerColor=panel),shape=RoundedCornerShape(16.dp)) {
                Row(Modifier.fillMaxWidth().padding(14.dp),verticalAlignment=Alignment.CenterVertically) {
                    Box(Modifier.width(4.dp).height(48.dp).clip(RoundedCornerShape(5.dp)).background(if(s.type=="FDL") Color(0xFFE6A84B) else Color(0xFF9B8AFB)))
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(s.title,color=ink,fontWeight=FontWeight.Bold)
                        Text("${s.date} · ${s.start}–${s.end} · ${s.type}",color=muted,fontSize=12.sp)
                        val detail=if(s.type=="FDL") s.location else s.route
                        if(detail.isNotBlank()) Text(detail,color=cyan,fontSize=11.sp)
                    }
                    if(onDelete!=null) IconButton(onClick={onDelete(s)}) { Icon(Icons.Default.Delete,null,tint=Color(0xFFE58B8B)) }
                }
            }
        }
    }
}
@Composable fun AddShiftDialog(onDismiss:()->Unit,onSave:(Shift)->Unit) {
    var type by remember{mutableStateOf("FDL")}; var date by remember{mutableStateOf(LocalDate.now().toString())}
    var title by remember{mutableStateOf("")}; var start by remember{mutableStateOf("18:00")}; var end by remember{mutableStateOf("20:00")}
    var location by remember{mutableStateOf("")}; var route by remember{mutableStateOf("")}
    AlertDialog(onDismissRequest=onDismiss, title={Text("Neuer Dienst")}, text={
        Column(verticalArrangement=Arrangement.spacedBy(8.dp),modifier=Modifier.verticalScroll(rememberScrollState())) {
            Row(horizontalArrangement=Arrangement.spacedBy(8.dp)) { FilterChip(selected=type=="FDL",onClick={type="FDL"},label={Text("FDL")}); FilterChip(selected=type=="TF",onClick={type="TF"},label={Text("TF")}) }
            OutlinedTextField(date,{date=it},label={Text("Datum (JJJJ-MM-TT)")},singleLine=true)
            OutlinedTextField(title,{title=it},label={Text("Titel")},singleLine=true)
            Row(horizontalArrangement=Arrangement.spacedBy(6.dp)) { OutlinedTextField(start,{start=it},label={Text("Beginn")},modifier=Modifier.weight(1f),singleLine=true); OutlinedTextField(end,{end=it},label={Text("Ende")},modifier=Modifier.weight(1f),singleLine=true) }
            if(type=="FDL") OutlinedTextField(location,{location=it},label={Text("Stellwerk / Ort")},singleLine=true)
            else OutlinedTextField(route,{route=it},label={Text("Strecke / Duty")},singleLine=true)
        }
    },confirmButton={TextButton(onClick={onSave(Shift(date=date,type=type,title=title,start=start,end=end,location=location,route=route))}){Text("Speichern")}},dismissButton={TextButton(onClick=onDismiss){Text("Abbrechen")}})
}
@Composable fun HelpScreen() {
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp)) {
        Text("HILFE & DATEIFORMAT",color=cyan,fontWeight=FontWeight.Bold,fontSize=12.sp)
        Text("Eine Datei für PC und Handy",color=ink,fontWeight=FontWeight.Bold,fontSize=23.sp)
        Text("Die .ser-Datei ist UTF-8-JSON. Version 1 ist auf Windows und Android identisch.",color=muted)
        Spacer(Modifier.height(14.dp))
        HelpCard("FDL","Stellwerksdienst. Stellwerk oder Bahnhof als Ort eintragen.")
        HelpCard("TF","Fahrt. Duty und Strecke eintragen.")
        HelpCard("Erinnerungen","Erster Dienst eines Tages: 30 Minuten vorher. Weitere Dienststarts und jedes Dienstende: 20 Minuten vorher.")
        HelpCard(".ser importieren","Unter Dienste auf .ser import tippen. Eine exportierte Datei kann anschließend auch am Windows-PC eingelesen werden.")
        HelpCard("Offline","Dienste werden lokal auf dem Gerät gespeichert. Für bereits eingerichtete Erinnerungen ist keine Internetverbindung nötig. Android kann exakte Alarme je nach Geräteeinstellung beschränken.")
    }
}
@Composable fun HelpCard(title:String,body:String) {
    Card(Modifier.fillMaxWidth().padding(bottom=9.dp),colors=CardDefaults.cardColors(containerColor=panel),shape=RoundedCornerShape(16.dp)) {
        Column(Modifier.padding(15.dp)) { Text(title,color=cyan,fontWeight=FontWeight.Bold); Text(body,color=muted,fontSize=13.sp) }
    }
}

object ReminderScheduler {
    fun cancel(context:Context,shifts:List<Shift>) {
        val am=context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        shifts.forEach { s -> listOf("begin","end").forEach { kind ->
            val intent=Intent(context,ReminderReceiver::class.java)
            val pi=PendingIntent.getBroadcast(context,(s.id+kind).hashCode(),intent,PendingIntent.FLAG_NO_CREATE or PendingIntent.FLAG_IMMUTABLE)
            if(pi!=null) { am.cancel(pi); pi.cancel() }
        } }
    }
    fun schedule(context:Context,shifts:List<Shift>) {
        val am=context.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        shifts.forEach { s ->
            try {
                val start=LocalDateTime.of(LocalDate.parse(s.date),LocalTime.parse(s.start))
                var end=LocalDateTime.of(LocalDate.parse(s.date),LocalTime.parse(s.end))
                if(!end.isAfter(start)) end=end.plusDays(1)
                val first=shifts.filter{it.date==s.date}.minOfOrNull{it.start}==s.start
                val reminders=listOf((start.minusMinutes(if(first)30 else 20)) to "begin", (end.minusMinutes(20)) to "end")
                reminders.forEach { (whenAt,kind) ->
                    val millis=whenAt.atZone(ZoneId.systemDefault()).toInstant().toEpochMilli()
                    if(millis>System.currentTimeMillis()) {
                        val intent=Intent(context,ReminderReceiver::class.java).putExtra("title",s.title).putExtra("kind",kind).putExtra("id",s.id+kind)
                        val pi=PendingIntent.getBroadcast(context,(s.id+kind).hashCode(),intent,PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
                        try { if(Build.VERSION.SDK_INT>=31 && !am.canScheduleExactAlarms()) am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,millis,pi) else am.setExactAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,millis,pi) }
                        catch(_:SecurityException){am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP,millis,pi)}
                    }
                }
            } catch(_:Exception) {}
        }
    }
}
class ReminderReceiver:BroadcastReceiver() {
    override fun onReceive(context:Context,intent:Intent) {
        val title=intent.getStringExtra("title") ?: "Dienst"
        val kind=intent.getStringExtra("kind") ?: "begin"
        val msg=if(kind=="begin") "Dein Dienst beginnt in Kürze: $title" else "Dein Dienst endet in 20 Minuten: $title"
        val notification=Notification.Builder(context,CHANNEL).setSmallIcon(android.R.drawable.ic_lock_idle_alarm).setContentTitle("Shift Errinerung").setContentText(msg).setStyle(Notification.BigTextStyle().bigText(msg)).setAutoCancel(true).build()
        (context.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager).notify((intent.getStringExtra("id") ?: title).hashCode(),notification)
    }
}
class BootReceiver:BroadcastReceiver() {
    override fun onReceive(context:Context,intent:Intent) {
        val raw=context.getSharedPreferences(PREFS,0).getString(KEY,"") ?: return
        try { ReminderScheduler.schedule(context,parseShifts(raw)) } catch(_:Exception) {}
    }
}
