; SmartShop POS - Inno Setup installer script (Step 12, OPTIONAL)
; Use only AFTER packaging\build_windows.bat succeeds on a Windows PC.
; Install Inno Setup 6 (jrsoftware.org), then compile this file.
; It packages the onedir output; it does not build the exe itself.
;
; IMPORTANT: install dir must be WRITABLE because the SQLite database,
; logs\ and config\ live beside the exe. That is why the default below
; is C:\SmartShopPOS and NOT {autopf} (Program Files is read-only).

#define MyAppName "SmartShop POS"
#define MyAppVersion "5.0.0"
#define MyAppExeName "SmartShop-POS-5.0.0.exe"
#define BuildDir "..\dist\SmartShop-POS-5.0.0"

[Setup]
AppId={{8F3A2C41-5B6D-4E7A-9C1F-2D4B6A8E0F13}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=ABO Enterprise
DefaultDirName=C:\SmartShopPOS
DisableDirPage=no
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist\installer
OutputBaseFilename=SmartShop-POS-{#MyAppVersion}-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; Never overwrite an existing shop database on upgrade/reinstall.
; (database\smartshop.db is created by the app on first run and is
; not part of the build output, so the installer cannot touch it.)

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
