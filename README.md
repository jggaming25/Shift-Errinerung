# Shift Errinerung 2.0

Modernisierte Windows-Desktop-App plus Android-App-Projekt. Beide verwenden dasselbe `.ser`-Format (JSON, Version 1).

## Funktionen
- Modernes dunkles Design mit animiertem Akzent und Statusanzeige
- FDL- und TF-Dienste getrennt erkennbar
- Übersicht mit Anzahl und nächstem Dienst
- Lokale Datenspeicherung
- Erinnerungen: erster Dienst pro Tag 30 Minuten vor Beginn; weitere Starts und jedes Ende 20 Minuten vorher
- `.ser` importieren/exportieren – zwischen Windows und Android austauschbar
- Kein Konto und kein eigener Server erforderlich
- GitHub Actions baut Windows-Installer und Android-APK bei einem Release-Tag

**Wichtig:** Es werden keine Beispieltermine mit geratenen Kalenderdaten vorausgefüllt.

## Windows starten
Python 3.11+:
```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python app.py
```
Für die Windows-EXE:
```powershell
pip install -r requirements.txt
pyinstaller --noconfirm --clean ShiftErrinerung.spec
```
Installer mit Inno Setup 6 über `installer.iss` erstellen.

## Android APK bauen
1. Android Studio installieren.
2. Den Ordner `android` als Projekt öffnen.
3. Gradle-Synchronisierung abwarten.
4. Menü **Build → Build Bundle(s) / APK(s) → Build APK(s)**.
5. Die APK liegt danach unter `android/app/build/outputs/apk/debug/app-debug.apk`.

Die APK kann auch automatisch durch GitHub Actions gebaut werden: Repository hochladen, einen Tag wie `v2.0.0` erstellen und pushen. Der Workflow baut den Windows-Installer und die Android-APK. Beide Dateien werden an das GitHub-Release angehängt.

## Android-Erinnerungen
Die App plant lokale Android-Benachrichtigungen. Beim ersten Start muss die Benachrichtigungsberechtigung erlaubt werden. Android 12+ kann zusätzlich die Einstellung für exakte Alarme verlangen; wenn sie nicht erlaubt ist, wird ein weniger exakter Alarm verwendet. Hersteller-Energiesparfunktionen können Benachrichtigungen verzögern. Nach einem Neustart plant die App gespeicherte Erinnerungen erneut.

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
Pflichtfelder: `date`, `type` (`FDL` oder `TF`), `title`, `start`, `end`. Optionale Felder: `id`, `location`, `route`, `notes`. Endzeit kleiner oder gleich Startzeit bedeutet Ende am Folgetag.

## Projektstruktur
- `app.py`: Windows-App
- `android/`: native Android-App in Kotlin/Jetpack Compose
- `.github/workflows/release.yml`: baut Windows-Installer und Android-APK
