#define MyAppName "Shift Errinerung"
#define MyAppVersion "2.0.0"
[Setup]
AppId={{A8A70C7C-6D37-4D0A-AF6B-9B9B0E202612}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\Programs\Shift Errinerung
DefaultGroupName=Shift Errinerung
OutputDir=installer
OutputBaseFilename=Shift-Errinerung-Setup
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
Uninstallable=yes
CloseApplications=yes
RestartApplications=no
SetupIconFile=app.ico
[Files]
Source: "dist\Shift Errinerung.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "logo.png"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{autoprograms}\Shift Errinerung"; Filename: "{app}\Shift Errinerung.exe"
Name: "{autodesktop}\Shift Errinerung"; Filename: "{app}\Shift Errinerung.exe"
[Run]
Filename: "{app}\Shift Errinerung.exe"; Description: "Shift Errinerung starten"; Flags: postinstall nowait
