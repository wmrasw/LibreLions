; LibreLions Inno Setup 6 installer script.
; Build with: python packaging/build_installer.py
;
; SourceDir/AppVersion/OutputDir are normally passed as /D defines by the
; build script.  The defaults below allow manual compilation from packaging/.

#ifndef AppName
#define AppName "LibreLions"
#endif
#ifndef AppVersion
#define AppVersion "1.0.1"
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
PrivilegesRequiredOverridesAllowed=commandline dialog
OutputDir={#OutputDir}
OutputBaseFilename=LibreLions-Setup-{#AppVersion}
UninstallDisplayIcon={app}\LibreLions.exe
WizardSmallImageFile=..\assets\app-icon.png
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
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"

[CustomMessages]
english.UninstallRunning=LibreLions is still running.%n%nClose it and choose Retry for a clean uninstall, choose Ignore to continue anyway, or Abort to cancel.
chinesesimplified.UninstallRunning=LibreLions 正在运行。%n%n请关闭程序后选择“重试”以正常卸载，选择“忽略”继续卸载，或选择“中止”取消。
english.UninstallDeleteData=Delete LibreLions local profiles, logs, and settings?%n%nChoose No to keep them for a future reinstall.
chinesesimplified.UninstallDeleteData=是否删除 LibreLions 的本地配置、日志和设置？%n%n选择“否”将保留，以便以后重新安装。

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

; Remove empty directories left after the uninstaller deletes known files.
[UninstallDelete]
Type: filesandordirs; Name: "{app}\docs"
Type: dirifempty; Name: "{app}"

[Code]
// The installer itself already uses CloseApplications; AppMutex is not used
// there (it would duplicate the prompt).  The uninstaller performs its own
// running-app check here.
function InitializeUninstall(): Boolean;
var
  Choice: Integer;
begin
  Result := True;
  if not CheckForMutexes('LibreLions-App-c2fda772-a8bf-5645-82ef-6b6d15b74d1e') then
    Exit;
  if UninstallSilent() then
  begin
    Result := False;
    Exit;
  end;
  while True do
  begin
    Choice := MsgBox(
      ExpandConstant('{cm:UninstallRunning}'),
      mbError, MB_ABORTRETRYIGNORE or MB_DEFBUTTON1);
    case Choice of
      IDABORT:
        begin
          Result := False;
          Exit;
        end;
      IDRETRY:
        begin
          if not CheckForMutexes('LibreLions-App-c2fda772-a8bf-5645-82ef-6b6d15b74d1e') then
            Exit;
        end;
      IDIGNORE:
        begin
          Result := True;
          Exit;
        end;
    end;
  end;
end;

// Keep Cancel away from Next: Cancel sits on the far left, Back/Next stay
// right-aligned, so the primary action and the exit action are not adjacent.
procedure PositionWizardButtons();
var
  Margin: Integer;
begin
  Margin := ScaleX(24);
  WizardForm.CancelButton.Left := Margin;
  WizardForm.NextButton.Left := WizardForm.ClientWidth - Margin - WizardForm.NextButton.Width;
  WizardForm.BackButton.Left := WizardForm.NextButton.Left - ScaleX(8) - WizardForm.BackButton.Width;
end;

procedure InitializeWizard();
begin
  PositionWizardButtons();
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  PositionWizardButtons();
end;

// At the end of a normal uninstall, offer to remove the per-user profiles,
// logs and settings; default is No.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: string;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if UninstallSilent() then
      exit;
    DataDir := ExpandConstant('{localappdata}\LibreLions');
    if DirExists(DataDir) then
    begin
      if MsgBox(ExpandConstant('{cm:UninstallDeleteData}'),
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(DataDir, True, True, True);
    end;
  end;
end;
