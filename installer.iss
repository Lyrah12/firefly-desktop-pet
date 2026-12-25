#ifndef Version
#error Pass /DVersion=x.y.z to ISCC
#endif
[Setup]
AppId=Lyrah12.FireflyDesktopPet
AppName=Firefly Desktop Pet
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\FireflyDesktopPet
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
OutputDir=dist
OutputBaseFilename=Firefly-{#Version}-Setup
SetupIconFile=assets\Firefly.ico
UninstallDisplayIcon={app}\Firefly.exe
WizardStyle=modern
Compression=lzma2/fast
CloseApplications=yes
RestartApplications=no

[Files]
Source: "dist\Firefly-{#Version}.exe"; DestDir: "{app}"; DestName: "Firefly.exe"; Flags: ignoreversion

[Icons]
Name: "{userprograms}\Firefly Desktop Pet"; Filename: "{app}\Firefly.exe"

[Run]
Filename: "{app}\Firefly.exe"; Description: "Launch Firefly Desktop Pet"; Flags: nowait postinstall skipifsilent
