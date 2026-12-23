; Inno Setup script for the VCFScope Windows installer.
; Built by build.ps1, which passes AppVersion, RepoRoot and StageDir.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{00CDA4EE-6979-4759-91A6-BF49CFC33067}
AppName=VCFScope
AppVersion={#AppVersion}
AppPublisher=Rafay Khan
VersionInfoCompany=Rafay Khan
VersionInfoDescription=VCFScope Setup
VersionInfoProductName=VCFScope
VersionInfoVersion={#AppVersion}.0
VersionInfoProductVersion={#AppVersion}.0
AppCopyright=Copyright 2026. Rafay Khan. All rights reserved.
AppPublisherURL=https://github.com/alrafaykhan/VCFScope
AppSupportURL=https://github.com/alrafaykhan/VCFScope/issues
AppContact=alrafaykhan@gmail.com
DefaultDirName={localappdata}\Programs\VCFScope
DefaultGroupName=VCFScope
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile={#RepoRoot}\LICENSE
OutputDir={#RepoRoot}\build\windows
; the full offline setup; the published VCFScope-<version>-Setup.exe is the small one (VCFScope-Web.iss)
OutputBaseFilename=VCFScope-{#AppVersion}-FullSetup
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
SetupIconFile={#RepoRoot}\packaging\windows\VCFScope.ico
UninstallDisplayIcon={app}\VCFScope.exe
UninstallDisplayName=VCFScope

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "{#StageDir}\python\*"; DestDir: "{app}\python"; Flags: recursesubdirs ignoreversion
Source: "{#StageDir}\VCFScope.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\troubleshooting\*"; DestDir: "{app}\troubleshooting"; Flags: ignoreversion
Source: "{#RepoRoot}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\Terms_of_use.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\REVIEW.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageDir}\RELEASE_NOTES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; VCFScope.exe starts VCFScope without a console window; it opens in the browser and stops when its tab is closed
Name: "{group}\VCFScope"; Filename: "{app}\VCFScope.exe"; WorkingDir: "{app}"; Comment: "Clinical review of human VCF files"
Name: "{group}\VCFScope (troubleshooting)"; Filename: "{app}\troubleshooting\Start VCFScope with messages.bat"; WorkingDir: "{app}"; IconFilename: "{app}\VCFScope.exe"; Comment: "Starts VCFScope with a window that shows its messages"
Name: "{group}\Uninstall VCFScope"; Filename: "{uninstallexe}"
Name: "{userdesktop}\VCFScope"; Filename: "{app}\VCFScope.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\VCFScope.exe"; WorkingDir: "{app}"; Description: "Start VCFScope now"; Flags: postinstall nowait skipifsilent

[InstallDelete]
; replace the program of an earlier version completely
Type: filesandordirs; Name: "{app}\python\Lib\site-packages\vcfscope"
; files of earlier versions, replaced by VCFScope.exe
Type: files; Name: "{app}\VCFScope.bat"
Type: files; Name: "{app}\VCFScope.ico"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
