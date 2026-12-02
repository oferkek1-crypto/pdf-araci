# PDF Aracı

Windows 10 (tüm sürümler, 64-bit) için Türkçe PDF programı: okuma, düzenleme, birleştirme, bölme, ayıklama.

## Kurulum
1. **Releases** bölümünden `PDFAraci_Kurulum_X.Y.Z.exe` dosyasını indir ve çalıştır.
2. Windows SmartScreen "bilinmeyen yayıncı" uyarısı verirse **Ek bilgi → Yine de çalıştır** seç. Exe imzasız olduğu için bu uyarı normal.
3. Yönetici izni yoksa kurulum ekranında "yalnız benim için" seçeneğini kullan.

Kurmadan kullanmak için `PDFAraci_Tasinabilir_X.Y.Z.zip` dosyasını aç ve `PDFAraci.exe`'yi çalıştır.

## Özellikler
| Alan | Neler var |
|---|---|
| Okuma | Sürekli kaydırma, küçük resimler, yakınlaştırma (Ctrl+tekerlek), genişliğe/sayfaya sığdırma, arama (F3), tam ekran, yazdırma, şifreli PDF açma, son açılanlar |
| Düzenleme | Türkçe karakterli metin ekleme, vurgulama, kalem, kutu, yapışkan not, resim/imza koyma, **beyazlatma** (alttaki metni gerçekten siler; üstüne yeni metin yazılırsa "metin değiştirme" olur), açıklama silme (sağ tık), 20 adım geri al/yinele |
| Sayfa | Sürükleyerek sıralama, döndürme, silme, boş sayfa, başka PDF'den ya da resimden sayfa ekleme |
| Birleştirme | Çok sayıda PDF ve resmi sırayla tek PDF yapma (pencereye birden çok dosya sürükle) |
| Ayıklama/bölme | Seçili sayfaları ya da aralıkları (`1-3, 7, 10-`) yeni PDF yapma; her sayfa / her N sayfa / aralıklara göre bölme |
| Dönüştürme | PDF'yi PNG/JPG yapma, resimlerden PDF yapma (A4 ya da resim boyutu), metni .txt olarak dışa aktarma |
| Diğer | Şifreli kaydetme (AES-256), boyut küçültme, belge bilgileri |

## Geliştirme
```bash
pip install -r requirements-gelistirme.txt
python main.py                          # çalıştır
QT_QPA_PLATFORM=offscreen pytest -q     # testler
```
Windows paketi GitHub Actions'ta (`.github/workflows/derle.yml`) Python 3.10, PySide2 (Qt 5.15), PyInstaller ve Inno Setup ile üretilir. Qt5 kullanılmasının sebebi şu: Qt6 yalnız Windows 10 1809 ve sonrasını destekliyor, Qt5 ise 1507'den itibaren tüm sürümlerde çalışıyor. Sürüm çıkarmak için `git tag v1.0.0 && git push --tags` yeterli. Etiket gönderilince exe Releases bölümüne eklenir.

## Lisans notu
PDF motoru PyMuPDF (AGPL-3.0). Kişisel ve kurum içi kullanım serbest. Programı başkalarına dağıtırsan kaynak kodu da AGPL ile açık olmalı.
