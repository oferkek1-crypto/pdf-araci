# PDF Aracı

Windows 10 (tüm sürümler, 64-bit) için Türkçe PDF programı: okuma, düzenleme, birleştirme, bölme, ayıklama.

## Kurulum (taşınabilir, önerilen)
1. `PDFAraci_Tasinabilir_X.Y.Z.zip` dosyasını indir.
2. **SmartScreen uyarısı çıkmasın diye:** zip'e sağ tık → **Özellikler** → altta **Engellemeyi kaldır** kutusunu işaretle → Tamam.
3. Zip'e sağ tık → **Tümünü ayıkla** → klasördeki `PDFAraci.exe`'yi çalıştır. Kurulum gerekmez, USB bellekten de çalışır.

Kurulumlu sürüm için `PDFAraci_Kurulum_X.Y.Z.exe` (aynı "Engellemeyi kaldır" adımı onda da geçerli). Yönetici izni yoksa "yalnız benim için" seç.

## Özellikler
| Alan | Neler var |
|---|---|
| Okuma | Sürekli kaydırma, küçük resimler, yakınlaştırma (Ctrl+tekerlek), arama (F3), tam ekran, yazdırma, şifreli PDF, son açılanlar, sütun kılavuzu |
| Metin kutusu | Taşınabilir ve yeniden düzenlenebilir (çift tık). Türkçe destekli 13 gömülü yazı tipi + Windows yazı tipleri (Arial, Calibri, Times, Comic Sans…) + **Yazı tipi ekle**. Boyut, kalın, italik, altı/üstü çizili, yazı rengi, yazı zemini, sola/ortaya/sağa/iki yana hizalama, satır aralığı, dolgu rengi ve örtücülüğü, kenarlık, yuvarlak köşe, 1–4 sütun, yazdırma alanı (genişlik/yükseklik, taşarsa uzat/küçült/kes), canlı önizleme |
| Mevcut metin | "Metni düzenle": PDF'deki yazıyı seçilen alanda taşınabilir, düzenlenebilir kutuya çevirir |
| Görsel | Resim aracı (alan çiz ya da tıkla), Ekle → Resim (Ctrl+Shift+I), **Ctrl+V** ile panodan resim/yazı yapıştırma, resim dosyasını sayfaya sürükle-bırak, imza çizme; hepsi taşınır ve boyutlandırılır |
| Şekiller | Düz/kesikli çizgi, ok, çift ok (10 uç tipi), dikdörtgen, daire/elips, ✓, ✗, ★; çizgi tipleri: düz, kesikli, uzun kesikli, noktalı, kesik-nokta; Shift ile düz çizgi/kare/daire |
| Fosforlu kalem | Metni vurgula, altını çiz, üstünü çiz, dalgalı alt çizgi, serbest fosforlu, alanı boya; 6 hızlı renk |
| Renk ve fırça | 6 palet × 20 renk (Standart, Pastel, Canlı, Koyu, Fosforlu, Okul) + özel renk; fırça 0,5–72 pt; örtücülük |
| Nesneler | Seç, sürükle-taşı, tutamaklarla boyutlandır, oklarla kaydır, çoğalt (Ctrl+D), öne getir, sil (Del), silgi aracı, 30 adım geri al |
| PDF oluştur | A4/A5/A3/B5/Letter/Legal, dikey/yatay, 1–4 sütun, sütun ayırıcı, boş/çizgili/kareli/noktalı/çift çizgili şablon, "Ad Soyad / Sınıf / Tarih" satırı, sütunlara ve sayfalara akan metin |
| Sayfa | Sürükleyerek sıralama, döndürme, silme, boş sayfa, başka PDF'den ya da resimden sayfa |
| Birleştir / böl / ayıkla | Çoklu PDF ve resim birleştirme; aralıkla (`1-3, 7, 10-`) ayıklama ve bölme |
| Word'e aktar | `.docx` (Word 2007+), `.doc` (Word 97-2003 uyumlu, RTF tabanlı), `.rtf`; düzenlenebilir metin ya da birebir sayfa görüntüsü |
| Diğer | PDF→PNG/JPG, resimlerden PDF, .txt dışa aktarma, şifreli kaydetme, boyut küçültme, düzleştirilmiş kopya |

Arayüz tamamen Türkçe; Qt'nin kendi düğmeleri (Tamam, İptal, Kes, Kopyala…) da Türkçe çeviriyle gelir.

## Geliştirme
```bash
pip install -r requirements-gelistirme.txt
python main.py                          # çalıştır
QT_QPA_PLATFORM=offscreen pytest -q     # testler
```
Windows paketi GitHub Actions'ta (`.github/workflows/derle.yml`) Python 3.10, PySide2 (Qt 5.15), PyInstaller ve Inno Setup ile üretilir. Qt5 kullanılmasının sebebi şu: Qt6 yalnız Windows 10 1809 ve sonrasını destekliyor, Qt5 ise 1507'den itibaren tüm sürümlerde çalışıyor. Sürüm çıkarmak için `git tag v1.0.0 && git push --tags` yeterli. Etiket gönderilince exe Releases bölümüne eklenir.

## Lisans notu
PDF motoru PyMuPDF (AGPL-3.0). Kişisel ve kurum içi kullanım serbest. Programı başkalarına dağıtırsan kaynak kodu da AGPL ile açık olmalı.
