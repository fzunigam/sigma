; Inno Setup script for Sigma (Windows 64-bit).
; Compiled from CI or locally with:
;   ISCC.exe /DMyAppVersion=2.1.1 scripts\sigma.iss

#ifndef MyAppVersion
  #define MyAppVersion "0.0.0"
#endif

[Setup]
AppId={{9B7E4F3A-2C1D-4E8B-A6F5-3D9C1E0B7A42}
AppName=Sigma
AppVersion={#MyAppVersion}
AppVerName=Sigma {#MyAppVersion}
AppPublisher=Sigma
AppPublisherURL=https://github.com/fzunigam/sigma
AppSupportURL=https://github.com/fzunigam/sigma/issues
AppUpdatesURL=https://github.com/fzunigam/sigma/releases
DefaultDirName={localappdata}\Programs\Sigma
DefaultGroupName=Sigma
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=Sigma-Setup
SetupIconFile=..\build\logo.ico
UninstallDisplayIcon={app}\Sigma.exe
UninstallDisplayName=Sigma
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
CloseApplicationsFilter=*.exe

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Sigma\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Sigma"; Filename: "{app}\Sigma.exe"
Name: "{autodesktop}\Sigma"; Filename: "{app}\Sigma.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Sigma.exe"; Description: "{cm:LaunchProgram,Sigma}"; Flags: nowait postinstall skipifsilent
