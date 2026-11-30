; LibreLions Inno Setup 6 installer script.
; Build with: python packaging/build_installer.py
;
; SourceDir/AppVersion/OutputDir are normally passed as /D defines by the
; build script.  The defaults below allow manual compilation from packaging/.

#ifndef AppName
#define AppName "LibreLions"
#endif
#ifndef AppVersion
#define AppVersion "1.116.4"
#endif
#ifndef AppPublisher
#define AppPublisher "LibreLions contributors"
#endif
#ifndef SourceDir
#define SourceDir "..\build\nuitka\LibreLions.dist"
#endif
#ifndef OutputDir
#define OutputDir "..\build\installer"
#endif

#define AppURL "https://github.com/wmrasw/LibreLions"
#define SetupIcon "..\assets\app.ico"


[Setup]
AppId={{b600f1f1-b3f2-41d0-b297-a504113474db}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}/issues
AppUpdatesURL={#AppURL}/releases
AppCopyright=Copyright (c) LibreLions contributors. Apache-2.0.
DefaultDirName={autopf}\LibreLions
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=LibreLions-Setup-{#AppVersion}
SetupIconFile={#SetupIcon}
UninstallDisplayIcon={app}\LibreLions.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
CloseApplicationsFilter=LibreLions.exe
SetupLogging=yes
LicenseFile=..\LICENSE
InfoBeforeFile=..\THIRD_PARTY_NOTICES.md
VersionInfoVersion={#AppVersion}.0
VersionInfoTextVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription={#AppName} installer
VersionInfoProductName={#AppName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
; The packaged Nuitka folder is installed as-is.  The portable zip is
; produced from the same folder, so installer and portable stay in sync.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\LibreLions.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\LibreLions.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\LibreLions.exe"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

; User data in %LOCALAPPDATA%\LibreLions is intentionally not removed on
; uninstall: profiles, logs, and settings may be useful after reinstalling.
