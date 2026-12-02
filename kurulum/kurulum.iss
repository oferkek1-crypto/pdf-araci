; PDF Aracı kurulum betiği (Inno Setup 6)
; Derleme: iscc /DSurum=1.0.0 kurulum\kurulum.iss  (önce PyInstaller çıktısı dist\PDFAraci olmalı)

#ifndef Surum
  #define Surum "1.0.0"
#endif
#define Ad "PDF Aracı"
#define Exe "PDFAraci.exe"

[Setup]
AppId={{6E2B4C1A-8F3D-4E57-9B2A-5D0C7F1E9A31}
AppName={#Ad}
AppVersion={#Surum}
AppVerName={#Ad} {#Surum}
AppPublisher=PDF Aracı
DefaultDirName={autopf}\PDF Araci
DefaultGroupName={#Ad}
DisableProgramGroupPage=yes
OutputDir=..\cikti
OutputBaseFilename=PDFAraci_Kurulum_{#Surum}
SetupIconFile=pdfaraci.ico
UninstallDisplayIcon={app}\{#Exe}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
MinVersion=10.0
; Yönetici izni yoksa yalnız bu kullanıcıya kurulabilir (okul bilgisayarları için)
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ChangesAssociations=yes
CloseApplications=yes

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "masaustu"; Description: "Masaüstüne kısayol oluştur"; GroupDescription: "Ek simgeler:"
Name: "iliskilendir"; Description: "PDF dosyaları için ""Birlikte aç"" listesine ekle"; GroupDescription: "Dosya ilişkilendirme:"

[Files]
Source: "..\dist\PDFAraci\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Ad}"; Filename: "{app}\{#Exe}"
Name: "{autodesktop}\{#Ad}"; Filename: "{app}\{#Exe}"; Tasks: masaustu

[Registry]
Root: HKA; Subkey: "Software\Classes\PDFAraci.pdf"; ValueType: string; ValueName: ""; ValueData: "PDF Belgesi"; Flags: uninsdeletekey; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\PDFAraci.pdf\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#Exe},0"; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\PDFAraci.pdf\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#Exe}"" ""%1"""; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "PDFAraci.pdf"; ValueData: ""; Flags: uninsdeletevalue; Tasks: iliskilendir
Root: HKA; Subkey: "Software\Classes\Applications\{#Exe}\SupportedTypes"; ValueType: string; ValueName: ".pdf"; ValueData: ""; Flags: uninsdeletekey; Tasks: iliskilendir

[Run]
Filename: "{app}\{#Exe}"; Description: "{#Ad} uygulamasını başlat"; Flags: nowait postinstall skipifsilent
