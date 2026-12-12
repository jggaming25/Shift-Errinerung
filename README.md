# Shift Errinerung 2.1

Schlanke Windows-Desktop-App für FDL- und TF-Dienste – mit eigenem Ladebildschirm,
automatischen Updates und Erinnerungen, die auch bei aktivem Windows-Modus
„Nicht stören“ erscheinen.

## Funktionen
- Modernes dunkles Design mit animiertem Akzent und Statusanzeige
- Eigener Ladebildschirm beim Start (Logo, Fortschritt, Statusmeldungen)
- FDL- und TF-Dienste getrennt erkennbar
- Übersicht mit Anzahl und nächstem Dienst
- Lokale Datenspeicherung – kein Konto, kein eigener Server
- Erinnerungen: erster Dienst pro Tag 30 Minuten vor Beginn; weitere Starts und jedes Ende 20 Minuten vorher
- Benachrichtigungen als eigenes Topmost-Fenster – **auch bei „Nicht stören“ / Fokusassistent**
- Automatische Updates über GitHub Releases: prüfen, herunterladen, installieren, neu starten
- Optionaler Autostart mit Windows
- `.ser` importieren/exportieren
- Keine erfundenen Beispieltermine mit geratenen Kalenderdaten

## Installation

Die aktuelle Version als Setup herunterladen und installieren. Updates erledigt die
App selbst: Beim Start und danach regelmäßig wird das neueste GitHub-Release geprüft,
der Installer im Hintergrund geladen und installiert.

Die Option **„Updates automatisch prüfen, herunterladen und installieren“** lässt sich
unter **Einstellungen & Hilfe** deaktivieren. Dort gibt es außerdem
**„Benachrichtigung testen“**, um die Erinnerung – auch bei aktivem „Nicht stören“ –
direkt auszuprobieren.

## Aus dem Quellcode starten
Python 3.11+:
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

## Windows-EXE und Installer bauen
```powershell
pip install -r requirements.txt
pyinstaller --noconfirm --clean ShiftErrinerung.spec
```
Danach `installer.iss` mit Inno Setup 6 kompilieren. Alternativ `build_windows.bat`
ausführen.

## Release & Auto-Update
1. Version in `app.py` und `installer.iss` anpassen (oder direkt den Tag verwenden).
2. Tag erstellen und pushen:
   ```powershell
   git tag v2.1.0
   git push origin v2.1.0
   ```
3. GitHub Actions baut den Windows-Installer und hängt ihn an das Release.
   Die App vergleicht ihre Version mit dem neuesten Release-Tag und aktualisiert sich
   automatisch.

## Benachrichtigungen bei „Nicht stören“
Windows-Toasts werden vom Fokusassistenten bzw. „Nicht stören“ blockiert. Deshalb
verwendet Shift Errinerung keine System-Toasts, sondern ein eigenes, immer sichtbares
Fenster oben rechts. Dieses Fenster ist von den Windows-Benachrichtigungseinstellungen
unabhängig und bleibt auch bei aktivem „Nicht stören“ sichtbar. Ein Klick öffnet die App.

## `.ser`-Format Version 1
UTF-8-JSON:
```json
{
  "format": "shift-errinerung",
  "version": 1,
  "shifts": [
    {
      "id": "optional-id",
      "date": "2026-12-20",
      "type": "FDL",
      "title": "Stellwerk BHBF",
      "location": "BHBF",
      "start": "18:00",
      "end": "21:00",
      "notes": ""
    }
  ]
}
```
Pflichtfelder: `date`, `type` (`FDL` oder `TF`), `title`, `start`, `end`.
Optionale Felder: `id`, `location`, `route`, `notes`. Endzeit kleiner oder gleich
Startzeit bedeutet Ende am Folgetag.

## Projektstruktur
- `app.py`: Windows-App (Tkinter)
- `installer.iss`: Inno-Setup-Skript
- `ShiftErrinerung.spec`: PyInstaller-Build
- `.github/workflows/release.yml`: baut den Windows-Installer und veröffentlicht das Release
- `examples/beispiel.ser`: Beispieldatei für den Import
