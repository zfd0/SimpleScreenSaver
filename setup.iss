#define MyAppName "SimpleScreenSaver"
#define MyAppVersion "20260503"
#define MyAppPublisher "zfd0"
#define MyAppURL "https://github.com/zfd0/SimpleScreenSaver"
#define MyAppExeName "SimpleScreenSaver.exe"

[Setup]
AppId={{9E7D8C6B-5A4F-3B2D-1C0E-8F9A7B6C5D4E}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=.\Installer
OutputBaseFilename=SimpleScreenSaver_Setup
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
; 开始菜单快捷方式
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
; 开机自启：放入当前用户的启动文件夹
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"

[Run]
; 安装完成后自动运行程序（可选，如不需要可删除此段）
Filename: "{app}\{#MyAppExeName}"; Description: "立即启动 SimpleScreenSaver"; Flags: nowait postinstall skipifsilent