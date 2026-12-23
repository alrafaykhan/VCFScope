; Inno Setup script for the small VCFScope setup (about 2 MB).
; Windows checks this small file in seconds. After "Run anyway" the setup downloads the portable package
; (VCFScope-<version>-portable.zip) from the release with a progress bar, checks it against the release's
; SHA256SUMS, unpacks it and creates the shortcuts. Offline computers use the portable zip instead.
; Built by build.ps1, which passes AppVersion and RepoRoot.
; For tests: /BASEURL=http://localhost:8000/ downloads from another place (the checksum is still checked).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
; the portable zip and SHA256SUMS are in the separate "packages" release, so that the main release shows only the setup
#define DefaultBaseUrl "https://github.com/alrafaykhan/VCFScope/releases/download/packages/"
#define ZipName "VCFScope-" + AppVersion + "-portable.zip"

[Setup]
; the same AppId as the full setup: both install the same program in the same place
AppId={{00CDA4EE-6979-4759-91A6-BF49CFC33067}
AppName=VCFScope
AppVersion={#AppVersion}
AppPublisher=Rafay Khan
AppCopyright=Copyright 2026. Rafay Khan. All rights reserved.
AppPublisherURL=https://github.com/alrafaykhan/VCFScope
AppSupportURL=https://github.com/alrafaykhan/VCFScope/issues
AppContact=alrafaykhan@gmail.com
VersionInfoCompany=Rafay Khan
VersionInfoDescription=VCFScope Setup
VersionInfoProductName=VCFScope
VersionInfoVersion={#AppVersion}.0
VersionInfoProductVersion={#AppVersion}.0
DefaultDirName={localappdata}\Programs\VCFScope
DefaultGroupName=VCFScope
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile={#RepoRoot}\LICENSE
OutputDir={#RepoRoot}\build\windows
OutputBaseFilename=VCFScope-{#AppVersion}-Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile={#RepoRoot}\packaging\windows\VCFScope.ico
UninstallDisplayIcon={app}\VCFScope.exe
UninstallDisplayName=VCFScope

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Icons]
; VCFScope.exe starts VCFScope without a console window; it opens in the browser and stops when its tab is closed
Name: "{group}\VCFScope"; Filename: "{app}\VCFScope.exe"; WorkingDir: "{app}"; Comment: "Clinical review of human VCF files"
Name: "{group}\VCFScope (troubleshooting)"; Filename: "{app}\troubleshooting\Start VCFScope with messages.bat"; WorkingDir: "{app}"; IconFilename: "{app}\VCFScope.exe"; Comment: "Starts VCFScope with a window that shows its messages"
Name: "{group}\Uninstall VCFScope"; Filename: "{uninstallexe}"
Name: "{userdesktop}\VCFScope"; Filename: "{app}\VCFScope.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\VCFScope.exe"; WorkingDir: "{app}"; Description: "Start VCFScope now"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; the unpacked package is not tracked file by file: remove the whole program folder (settings and history are
; kept elsewhere, in the .vcfscope folder of the user)
Type: filesandordirs; Name: "{app}"

[Code]
{ The same flow as SangerScope's setup: after "Install", a download page with a progress bar; then the program is
  unpacked on the normal "Installing" page. In addition, the download is checked against the release's SHA256SUMS,
  and a running VCFScope stops the setup before anything changes. }
var
  DownloadPage: TDownloadWizardPage;
  Downloaded: Boolean;

const
  HelpText = #13#10#13#10'Check the internet connection and try again. On a computer without internet, use ' +
             'VCFScope-{#AppVersion}-portable.zip from github.com/alrafaykhan/VCFScope/releases/tag/packages ' +
             '(unzip it and double-click VCFScope.exe).';

function BaseUrl: String;
begin
  Result := ExpandConstant('{param:BASEURL|{#DefaultBaseUrl}}');
  if Copy(Result, Length(Result), 1) <> '/' then
    Result := Result + '/';
end;

function PayloadPath: String;
begin
  Result := ExpandConstant('{tmp}\vcfscope.zip');
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Downloading VCFScope',
    'VCFScope is being downloaded (about 150 MB). This takes a minute or two, depending on your connection.',
    @OnDownloadProgress);
end;

{ The expected SHA-256 of the program package, from SHA256SUMS ("<hash>  <file name>" lines). }
function PayloadHash: String;
var
  Lines: TArrayOfString;
  I: Integer;
  Line: String;
begin
  Result := '';
  if LoadStringsFromFile(ExpandConstant('{tmp}\SHA256SUMS'), Lines) then
    for I := 0 to GetArrayLength(Lines) - 1 do
    begin
      Line := Trim(Lines[I]);
      if (Length(Line) > 66) and (Pos('  {#ZipName}', Line) = 65) then
        Result := LowerCase(Copy(Line, 1, 64));
    end;
end;

{ Downloads SHA256SUMS, then the program package, which must match its checksum. '' on success, else the reason. }
function Download(Interactive: Boolean): String;
var
  Hash: String;
begin
  Result := '';
  try
    if Interactive then
    begin
      DownloadPage.Clear;
      DownloadPage.Add(BaseUrl + 'SHA256SUMS', 'SHA256SUMS', '');
      DownloadPage.Show;
      try
        DownloadPage.Download;
        Hash := PayloadHash;
        if Hash = '' then
          Result := 'The release has no checksum for {#ZipName}.'
        else
        begin
          DownloadPage.Clear;
          DownloadPage.Add(BaseUrl + '{#ZipName}', 'vcfscope.zip', Hash);
          DownloadPage.Download;
        end;
      finally
        DownloadPage.Hide;
      end;
    end
    else
    begin
      DownloadTemporaryFile(BaseUrl + 'SHA256SUMS', 'SHA256SUMS', '', @OnDownloadProgress);
      Hash := PayloadHash;
      if Hash = '' then
        Result := 'The release has no checksum for {#ZipName}.'
      else
        DownloadTemporaryFile(BaseUrl + '{#ZipName}', 'vcfscope.zip', Hash, @OnDownloadProgress);
    end;
  except
    if Interactive and DownloadPage.AbortedByUser then
      Result := 'aborted'
    else
      Result := 'VCFScope could not be downloaded: ' + GetExceptionMessage;
  end;
  Downloaded := Result = '';
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Problem: String;
begin
  Result := True;
  if (CurPageID = wpReady) and not WizardSilent then
  begin
    Problem := Download(True);
    if Problem <> '' then
    begin
      if Problem <> 'aborted' then
        SuppressibleMsgBox(Problem + HelpText, mbCriticalError, MB_OK, IDOK);
      Result := False;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  App, Old: String;
begin
  Result := '';
  { a silent installation has no pages: download here, without showing progress }
  if WizardSilent and not Downloaded then
  begin
    Result := Download(False);
    if Result <> '' then
      Result := Result + HelpText;
  end;
  if (Result = '') and not FileExists(PayloadPath) then
    Result := 'The VCFScope package was not found: ' + PayloadPath;
  { A running VCFScope keeps its files open: stop before changing anything. Otherwise remove the program files of an
    earlier version (settings and history are kept in the user folder). }
  App := ExpandConstant('{app}');
  if (Result = '') and DirExists(App + '\python') then
  begin
    Old := App + '\python.old';
    DelTree(Old, True, True, True);
    if not RenameFile(App + '\python', Old) then
      Result := 'VCFScope is running. Close VCFScope (its browser tab, or "Close VCFScope") and run the setup again.'
    else
      DelTree(Old, True, True, True);
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  App: String;
  Code: Integer;
  Unpacked: Boolean;
begin
  if CurStep = ssPostInstall then
  begin
    App := ExpandConstant('{app}');
    WizardForm.StatusLabel.Caption := 'Unpacking VCFScope...';
    WizardForm.ProgressGauge.Style := npbstMarquee;
    { tar.exe (Windows 10 and later) unpacks quickly; PowerShell is the fallback on older Windows }
    if FileExists(ExpandConstant('{sys}\tar.exe')) then
      Unpacked := Exec(ExpandConstant('{sys}\tar.exe'), '-xf "' + PayloadPath + '" -C "' + App + '"', '', SW_HIDE,
                       ewWaitUntilTerminated, Code) and (Code = 0)
    else
      Unpacked := Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath ''' +
                       PayloadPath + ''' -DestinationPath ''' + App + ''' -Force"', '', SW_HIDE, ewWaitUntilTerminated,
                       Code) and (Code = 0);
    WizardForm.ProgressGauge.Style := npbstNormal;
    if not Unpacked or not FileExists(App + '\VCFScope.exe') or not FileExists(App + '\python\pythonw.exe') then
    begin
      SuppressibleMsgBox('VCFScope could not be unpacked (code ' + IntToStr(Code) + '). Check the free disk space ' +
        'and run the setup again.', mbCriticalError, MB_OK, IDOK);
    end;
  end;
end;
