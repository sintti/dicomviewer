; ─────────────────────────────────────────────────────────────────────────────
; dicomviewer.iss  —  Inno Setup script for the DICOM Viewer Windows installer
;
; Wraps the PyInstaller folder build (dist\windows\DICOM Viewer\) in a single
; setup .exe. Run after the PyInstaller build, from any directory:
;
;   iscc /DAppVersion=1.0.0 packaging\windows\dicomviewer.iss
;
; Defines (all optional except AppVersion):
;   AppVersion      release version, as in dicomviewer/version.py   (required)
;   SourceDir       PyInstaller output folder     default: dist\windows\DICOM Viewer
;   OutputDir       where the setup .exe is written          default: dist\installer
;   OutputBaseName  setup file name, without .exe
;                   default: DICOMViewer-<AppVersion>-windows-x64-setup
;
; Relative defaults resolve against the repository root, not the current
; directory, so the script behaves the same from CI and from a checkout.
; ─────────────────────────────────────────────────────────────────────────────

#if VER < EncodeVer(6, 3, 0)
  #error Inno Setup 6.3 or later is required
#endif

#ifndef AppVersion
  #error AppVersion is required: iscc /DAppVersion=1.0.0 dicomviewer.iss
#endif

#define RepoRoot AddBackslash(SourcePath) + "..\.."
#ifndef SourceDir
  #define SourceDir RepoRoot + "\dist\windows\DICOM Viewer"
#endif
#ifndef OutputDir
  #define OutputDir RepoRoot + "\dist\installer"
#endif
#ifndef OutputBaseName
  #define OutputBaseName "DICOMViewer-" + AppVersion + "-windows-x64-setup"
#endif

#define AppName "DICOM Viewer"
#define AppExeName "DICOM Viewer.exe"
#define ProgId "DicomViewer.dcm"

[Setup]
; AppId identifies the product to Windows across upgrades. Never change it:
; a new value makes the next release install beside this one, not over it.
AppId={{6CEE1804-82C1-49CC-815A-E66372E0079D}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Per-user by default so no administrator is needed; the dialog lets an
; administrator install for all users instead. {autopf}, HKA and friends
; follow whichever was chosen.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ChangesAssociations=yes
CloseApplications=yes
SetupIconFile={#RepoRoot}\icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName}
WizardStyle=modern
Compression=lzma2/max
SolidCompression=yes
OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "associate"; Description: "Open .dcm and .dicom files with {#AppName}"; GroupDescription: "File associations:"

[InstallDelete]
; An upgrade replaces the whole bundle: a module a newer PyInstaller no longer
; emits must not linger and shadow the one that replaced it.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Registry]
; The ProgID is always registered so "Open with" can offer the viewer; the
; extensions are only pointed at it when the user keeps the association task.
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; ValueData: "DICOM File"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"",0"
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\.dcm\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.dicom\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.dcm"; ValueType: string; ValueName: ""; ValueData: "{#ProgId}"; Flags: uninsdeletevalue; Tasks: associate
Root: HKA; Subkey: "Software\Classes\.dicom"; ValueType: string; ValueName: ""; ValueData: "{#ProgId}"; Flags: uninsdeletevalue; Tasks: associate

[Run]
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
