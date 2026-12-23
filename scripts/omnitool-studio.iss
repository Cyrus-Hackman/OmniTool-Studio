#ifndef AppVersion
  #define AppVersion "1.4.0"
#endif

[Setup]
AppId={{8F5E3F2C-9A71-4B8D-8D5A-3F6C2B9E4E11}
AppName=OmniTool Studio
AppVersion={#AppVersion}
AppPublisher=Cyrus Hackman
AppPublisherURL=https://github.com/Cyrus-Hackman/OmniTool-Studio
AppSupportURL=https://github.com/Cyrus-Hackman/OmniTool-Studio/issues
AppUpdatesURL=https://github.com/Cyrus-Hackman/OmniTool-Studio/releases
DefaultDirName={autopf}\OmniTool Studio
DefaultGroupName=OmniTool Studio
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=OmniToolStudio-{#AppVersion}-Setup
LicenseFile=..\LICENSE
SetupIconFile=..\resources\icon.ico
UninstallDisplayIcon={app}\OmniToolStudio.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\OmniToolStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\OmniTool Studio"; Filename: "{app}\OmniToolStudio.exe"; IconFilename: "{app}\OmniToolStudio.exe"
Name: "{group}\Uninstall OmniTool Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\OmniTool Studio"; Filename: "{app}\OmniToolStudio.exe"; IconFilename: "{app}\OmniToolStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OmniToolStudio.exe"; Description: "{cm:LaunchProgram,OmniTool Studio}"; Flags: nowait postinstall skipifsilent
