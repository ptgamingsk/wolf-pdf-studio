#define AppName "WOLF PDF Studio"
#define AppVersion "1.1.5"
#define AppExe "WOLF-PDF-Studio-1.1.5.exe"
[Setup]
AppId={{BA94C020-3622-4E2C-AE50-995CCC1090CF}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=PTGamingSK - WOLF EDITION
AppPublisherURL=https://ptgamingsk.github.io/
DefaultDirName={localappdata}\Programs\WOLF PDF Studio
DefaultGroupName=WOLF PDF Studio
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.22000
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=WOLF-PDF-Studio-Setup-x64
SetupIconFile=..\assets\wolf.ico
UninstallDisplayIcon={app}\{#AppExe}
WizardStyle=modern
Compression=lzma2
SolidCompression=yes
CloseApplications=yes
Uninstallable=yes
AllowNoIcons=no

[Languages]
Name: "slovak"; MessagesFile: "compiler:Languages\Slovak.isl"
Name: "czech"; MessagesFile: "compiler:Languages\Czech.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\dist\WOLF-PDF-Studio\WOLF-PDF-Studio.exe"; DestDir: "{app}"; DestName: "{#AppExe}"; Flags: ignoreversion
Source: "..\dist\WOLF-PDF-Studio\*"; DestDir: "{app}"; Excludes: "WOLF-PDF-Studio.exe"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\WOLF PDF Studio"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"
Name: "{userdesktop}\WOLF PDF Studio"; Filename: "{app}\{#AppExe}"; WorkingDir: "{app}"

[Run]
Filename: "{app}\{#AppExe}"; Description: "WOLF PDF Studio"; Flags: nowait postinstall skipifsilent
