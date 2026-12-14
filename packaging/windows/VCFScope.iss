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
AppCopyright=Copyright 2026. Rafay Khan. All rights reserved.
AppPublisherURL=https://github.com/alrafaykhan/VCFScope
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
LZMANumBlockThreads=4
WizardStyle=modern
SetupIconFile={#RepoRoot}\packaging\windows\VCFScope.ico
UninstallDisplayIcon={app}\VCFScope.ico
UninstallDisplayName=VCFScope

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"

[Files]
Source: "{#StageDir}\python\*"; DestDir: "{app}\python"; Flags: recursesubdirs ignoreversion
Source: "{#StageDir}\VCFScope.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\packaging\windows\VCFScope.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\Terms_of_use.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#RepoRoot}\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; pythonw.exe: no console window; VCFScope opens in the browser and stops when its tab is closed
Name: "{group}\VCFScope"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m vcfscope app"; WorkingDir: "{app}"; IconFilename: "{app}\VCFScope.ico"; Comment: "Clinical review of VCF files"
Name: "{group}\VCFScope (troubleshooting)"; Filename: "{app}\VCFScope.bat"; WorkingDir: "{app}"; IconFilename: "{app}\VCFScope.ico"; Comment: "Starts VCFScope with a window that shows its messages"
Name: "{group}\Uninstall VCFScope"; Filename: "{uninstallexe}"
Name: "{userdesktop}\VCFScope"; Filename: "{app}\python\pythonw.exe"; Parameters: "-m vcfscope app"; WorkingDir: "{app}"; IconFilename: "{app}\VCFScope.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-m vcfscope app"; WorkingDir: "{app}"; Description: "Start VCFScope now"; Flags: postinstall nowait skipifsilent

[InstallDelete]
; replace the program of an earlier version completely
Type: filesandordirs; Name: "{app}\python\Lib\site-packages\vcfscope"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
