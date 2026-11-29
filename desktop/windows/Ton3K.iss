[Setup]
AppId=net.tinker.ton3k
AppName=Ton3K Standalone
AppVersion=0.51.3
AppPublisher=Ton3K contributors
DefaultDirName={localappdata}\Programs\Ton3K
DefaultGroupName=Ton3K
UninstallDisplayIcon={app}\Ton3K.exe
SetupIconFile=Ton3K.ico
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableProgramGroupPage=yes
WizardStyle=modern
Compression=lzma2/fast
OutputBaseFilename=Ton3K-Standalone-Windows-x64-Setup

[Files]
Source: "{#AppSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#WebViewRuntime}"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Icons]
Name: "{autoprograms}\Ton3K Standalone"; Filename: "{app}\Ton3K.exe"; WorkingDir: "{app}"

[Run]
Filename: "{tmp}\MicrosoftEdgeWebView2RuntimeInstallerX64.exe"; Parameters: "/silent /install"; StatusMsg: "Preparing Microsoft Edge WebView2…"; Flags: runhidden waituntilterminated
Filename: "{app}\Ton3K.exe"; Description: "Launch Ton3K"; Flags: nowait postinstall skipifsilent
