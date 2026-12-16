; Inno Setup 6 installer for Inbox Brief.
;
; Built by build_windows.ps1:
;   ISCC.exe /DAppVersion=1.0.0 build\windows\InboxBrief.iss
;
; The PyInstaller one-folder output must exist at dist\Inbox Brief\ first.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

#define AppName "Inbox Brief"
#define AppPublisher "Tejaswini Bhosale"
#define AppExeName "Inbox Brief.exe"
#define ProjectDir AddBackslash(SourcePath) + "..\..\"

[Setup]
AppId={{9E363708-4D64-4E1E-9473-6EC9288D2B22}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir={#ProjectDir}dist
OutputBaseFilename=Inbox-Brief-{#AppVersion}-windows-x64-Setup
SetupIconFile={#ProjectDir}build\AppIcon.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinimumVersion=10.0

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "{#ProjectDir}dist\Inbox Brief\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
