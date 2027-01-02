#define AppName "Pen 11"
#define AppExeName "Pen 11.exe"
#define AppVersion GetVersionNumbersString("..\dist\Pen 11.exe")

[Setup]
AppId={{C49A525F-38F7-41A1-B760-0ABEE090A737}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Narayan Dev
AppPublisherURL=https://github.com/Narayan6204/Pen-11
AppSupportURL=https://github.com/Narayan6204/Pen-11/issues
DefaultDirName={localappdata}\Programs\Pen 11
DefaultGroupName=Pen 11
DisableProgramGroupPage=yes
UninstallDisplayName=Pen 11
UninstallDisplayIcon={app}\{#AppExeName}
LicenseFile=..\LICENSE
SetupIconFile=..\app_icon.ico
OutputDir=..\dist\installer
OutputBaseFilename=Pen-11-Setup-{#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoDescription=Pen 11 Installer
VersionInfoProductName=Pen 11
VersionInfoProductVersion={#AppVersion}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
CloseApplications=yes
RestartApplications=no
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\dist\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Pen 11"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall Pen 11"; Filename: "{uninstallexe}"; IconFilename: "{app}\{#AppExeName}"
Name: "{autodesktop}\Pen 11"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch Pen 11 now"; Flags: nowait postinstall skipifsilent unchecked
