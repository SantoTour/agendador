[Setup]
AppId={{9B2D6C50-9A6E-4E38-9B20-ENERGIA2026}}
AppName=Agendador de Energia
AppVersion=1.0.0
DefaultDirName={autopf}\Agendador de Energia
DefaultGroupName=Agendador de Energia
OutputDir=installer
OutputBaseFilename=Instalador-Agendador-de-Energia
Compression=lzma
SolidCompression=yes
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64

[Files]
Source: "dist\Agendador de Energia.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\Agendador de Energia"; Filename: "{app}\Agendador de Energia.exe"
Name: "{autodesktop}\Agendador de Energia"; Filename: "{app}\Agendador de Energia.exe"

[Run]
Filename: "{app}\Agendador de Energia.exe"; Description: "Abrir Agendador de Energia"; Flags: postinstall nowait
