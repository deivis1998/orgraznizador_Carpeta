#define AppName "Organizador Windows"
#define AppVersion "1.0.0"

[Setup]
AppId={{A18C2F6F-567D-490F-9899-9D03F6CAED48}}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\Organizador Windows
DefaultGroupName={#AppName}
OutputDir=installer
OutputBaseFilename=Instalador-OrganizadorWindows
SetupIconFile=assets\organizador.ico
UninstallDisplayIcon={app}\OrganizadorWindows.exe
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=lowest

[Files]
Source: "dist\OrganizadorWindows.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Organizador Windows"; Filename: "{app}\OrganizadorWindows.exe"
Name: "{autodesktop}\Organizador Windows"; Filename: "{app}\OrganizadorWindows.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos:"

[Run]
Filename: "{app}\OrganizadorWindows.exe"; Description: "Iniciar Organizador Windows"; Flags: nowait postinstall skipifsilent
