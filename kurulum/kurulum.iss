; Pedefe kurulum betiği (Inno Setup 6)
; Derleme: iscc /DSurum=1.3.0 kurulum\kurulum.iss  (önce PyInstaller çıktısı dist\Pedefe olmalı)

#ifndef Surum
  #define Surum "1.3.0"
#endif
#define Ad "Pedefe"
#define Exe "Pedefe.exe"

[Setup]
; AppId eski "PDF Aracı" ile aynı: üstüne kurulunca eski sürümü günceller
AppId={{6E2B4C1A-8F3D-4E57-9B2A-5D0C7F1E9A31}
AppName={#Ad}
AppVersion={#Surum}
AppVerName={#Ad} {#Surum}
AppPublisher=Pedefe
DefaultDirName={autopf}\Pedefe
UsePreviousAppDir=no
DefaultGroupName={#Ad}
DisableProgramGroupPage=yes
OutputDir=..\cikti
OutputBaseFilename=Pedefe_Kurulum_{#Surum}
SetupIconFile=pdfaraci.ico
UninstallDisplayIcon={app}\{#Exe}
UninstallDisplayName={#Ad}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes
CloseApplications=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Ek simgeler:"
Name: "iliskilendir"; Description: "PDF dosyaları için ""Birlikte aç"" listesine ekle"; GroupDescription: "Dosya ilişkilendirme:"

[InstallDelete]
; eski "PDF Aracı" kısayolları
Type: files; Name: "{autoprograms}\PDF Aracı.lnk"
Type: files; Name: "{autodesktop}\PDF Aracı.lnk"

[Files]
Source: "..\dist\Pedefe\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Ad}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Ad}"; Filename: "{app}\{#Exe}"; Tasks: masaustu

[Registry]
Root: HKA; Subkey: "Software\Classes\Pedefe.pdf"; ValueType: string; ValueName: ""; ValueData: "PDF Belgesi"; Flags: uninsdeletekey; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\Pedefe.pdf\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#Exe},0"; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\Pedefe.pdf\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#Exe}"" ""%1"""; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "Pedefe.pdf"; ValueData: ""; Flags: uninsdeletevalue; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\Applications\{#Exe}\SupportedTypes"; ValueType: string; ValueName: ".pdf"; ValueData: ""; Flags: uninsdeletekey; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueName: "PDFAraci.pdf"; ValueType: none; Flags: deletevalue

[Run]
Filename: "{app}\{#Exe}"; Description: "{#Ad} uygulamasını başlat"; Flags: nowait postinstall skipifsilent
