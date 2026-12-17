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
var
  DownloadPage: TDownloadWizardPage;
  UnpackPage: TOutputMarqueeProgressWizardPage;
  Prepared: Boolean;

const
  HelpText = #13#10#13#10'Check the internet connection and run the setup again. On a computer without internet, ' +
             'use VCFScope-{#AppVersion}-portable.zip from github.com/alrafaykhan/VCFScope/releases/tag/packages ' +
             '(unzip it and double-click VCFScope.exe).';

function BaseUrl: String;
begin
  Result := ExpandConstant('{param:BASEURL|{#DefaultBaseUrl}}');
  if Copy(Result, Length(Result), 1) <> '/' then
    Result := Result + '/';
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage('Downloading VCFScope',
    'VCFScope is downloaded from GitHub (about 150 MB). This can take a few minutes.', @OnDownloadProgress);
  UnpackPage := CreateOutputMarqueeProgressPage('Unpacking VCFScope',
    'Please wait while VCFScope is unpacked. This takes up to a minute.');
end;

{ The expected SHA-256 of the portable zip, from the release's SHA256SUMS ("<hash>  <file name>" lines). }
function ZipHash: String;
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

{ Downloads SHA256SUMS, then the portable zip, which must match its checksum. '' on success, else the reason. }
function DownloadPackage(Interactive: Boolean): String;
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
        Hash := ZipHash;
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
      DownloadTemporaryFile(BaseUrl + 'SHA256SUMS', 'SHA256SUMS', '', nil);
      Hash := ZipHash;
      if Hash = '' then
        Result := 'The release has no checksum for {#ZipName}.'
      else
        DownloadTemporaryFile(BaseUrl + '{#ZipName}', 'vcfscope.zip', Hash, nil);
    end;
  except
    Result := 'VCFScope could not be downloaded: ' + GetExceptionMessage;
  end;
end;

{ Unpacks the zip into the program folder. '' on success, else the reason. }
function UnpackPackage(Interactive: Boolean): String;
var
  App, Zip, Done, Failed, Old, Command: String;
  Code, Waited: Integer;
begin
  Result := '';
  App := ExpandConstant('{app}');
  Zip := ExpandConstant('{tmp}\vcfscope.zip');  { saved under a plain name, as SangerScope does }
  Done := ExpandConstant('{tmp}\unpacked.ok');
  Failed := ExpandConstant('{tmp}\unpacked.failed');
  ForceDirectories(App);
  { Replace the Python runtime of an earlier version completely. A running VCFScope keeps its files open, so the
    folder cannot be moved aside: stop before changing anything. }
  if DirExists(App + '\python') then
  begin
    Old := App + '\python.old';
    DelTree(Old, True, True, True);
    if not RenameFile(App + '\python', Old) then
    begin
      Result := 'VCFScope is running. Close VCFScope (its browser tab, or "Close VCFScope") and run the setup again.';
      exit;
    end;
    DelTree(Old, True, True, True);
  end;
  { tar.exe (Windows 10 and later) unpacks quickly; PowerShell is the fallback on older Windows. }
  if FileExists(ExpandConstant('{sys}\tar.exe')) then
    Command := '"' + ExpandConstant('{sys}\tar.exe') + '" -xf "' + Zip + '" -C "' + App + '"'
  else
    Command := 'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath ''' + Zip +
               ''' -DestinationPath ''' + App + ''' -Force"';
  Command := '/C "' + Command + ' && (echo ok> "' + Done + '") || (echo failed> "' + Failed + '")"';
  if Interactive then
  begin
    UnpackPage.Show;
    try
      if not Exec(ExpandConstant('{cmd}'), Command, '', SW_HIDE, ewNoWait, Code) then
        Result := 'The unpacking could not be started.'
      else
      begin
        { keep the bar moving while unpacking, so the setup never looks frozen }
        Waited := 0;
        while not FileExists(Done) and not FileExists(Failed) and (Waited < 15 * 60 * 1000) do
        begin
          UnpackPage.Animate;
          Sleep(50);
          Waited := Waited + 50;
        end;
      end;
    finally
      UnpackPage.Hide;
    end;
  end
  else if not Exec(ExpandConstant('{cmd}'), Command, '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Result := 'The unpacking could not be started.';
  if (Result = '') and not FileExists(Done) then
    Result := 'VCFScope could not be unpacked. Close VCFScope if it is running, check the free disk space, and run ' +
              'the setup again.';
  if (Result = '') and not FileExists(App + '\VCFScope.exe') then
    Result := 'The downloaded package is incomplete.';
end;

function Install(Interactive: Boolean): String;
begin
  Result := DownloadPackage(Interactive);
  if Result = '' then
    Result := UnpackPackage(Interactive);
  Prepared := Result = '';
end;

{ Interactive: download and unpack with progress pages after "Install" is pressed on the Ready page. }
function NextButtonClick(CurPageID: Integer): Boolean;
var
  Problem: String;
begin
  Result := True;
  if (CurPageID = wpReady) and not WizardSilent and not Prepared then
  begin
    Problem := Install(True);
    if Problem <> '' then
    begin
      SuppressibleMsgBox(Problem + HelpText, mbError, MB_OK, IDOK);
      Result := False;
    end;
  end;
end;

{ Silent installs (/SILENT, /VERYSILENT) show no pages: download and unpack here. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not Prepared then
  begin
    Result := Install(False);
    if Result <> '' then
      Result := Result + HelpText;
  end;
end;
