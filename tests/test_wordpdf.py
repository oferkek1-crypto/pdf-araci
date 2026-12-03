"""Word -> PDF dönüştürme (pdfaraci.wordpdf) testleri."""
import io
import os

import pymupdf
import pytest

from pdfaraci import disaaktar as D
from pdfaraci import wordpdf as W

TR = "ğüşıöç İ ĞÜŞÖÇ"


def _png(gen=120, yuk=60):
    d = pymupdf.open()
    p = d.new_page(width=gen, height=yuk)
    p.draw_rect(p.rect, color=(1, 0, 0), fill=(0.2, 0.4, 0.9))
    return p.get_pixmap().tobytes("png")


def ornek_docx(yol):
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
    from docx.shared import Cm, Pt, RGBColor
    b = docx.Document()
    b.add_heading("Başlık Çalışması ĞÜŞİÖÇ", level=1)
    p = b.add_paragraph("Normal metin %s. " % TR)
    r = p.add_run("Kalın kısım")
    r.bold = True
    p.add_run(" ve ")
    r = p.add_run("italik kısım")
    r.italic = True
    p.add_run(" ve ")
    r = p.add_run("kırmızı yazı")
    r.font.color.rgb = RGBColor(0xC0, 0, 0)
    r.font.size = Pt(16)
    r = p.add_run(" vurgulu")
    r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    r = p.add_run(" altı çizili")
    r.underline = True
    r = p.add_run(" üstü çizili")
    r.font.strike = True
    b.add_paragraph("Ortalanmış satır").alignment = WD_ALIGN_PARAGRAPH.CENTER
    b.add_paragraph("Sağa yaslı").alignment = WD_ALIGN_PARAGRAPH.RIGHT
    b.add_paragraph("Birinci madde", style="List Bullet")
    b.add_paragraph("İkinci madde", style="List Bullet")
    b.add_paragraph("Bir numara", style="List Number")
    b.add_paragraph("İki numara", style="List Number")
    t = b.add_table(rows=2, cols=3)
    t.style = "Table Grid"
    for i, satir in enumerate(t.rows):
        for j, hucre in enumerate(satir.cells):
            hucre.text = "Hücre %d%d şık" % (i, j)
    b.add_heading("Alt başlık", level=2)
    b.add_paragraph().add_run().add_picture(io.BytesIO(_png()), width=Cm(4))
    p = b.add_paragraph("Sayfa sonundan önce")
    p.add_run().add_break(WD_BREAK.PAGE)
    b.add_paragraph("İkinci sayfa çiçek ılık")
    b.add_paragraph("Times yazısı").runs[0].font.name = "Times New Roman"
    b.save(yol)
    return yol


@pytest.fixture
def docx_yolu(tmp_path):
    return ornek_docx(str(tmp_path / "ornek.docx"))


def _spanlar(page):
    for blok in page.get_text("dict")["blocks"]:
        for ln in blok.get("lines", []):
            for sp in ln["spans"]:
                yield dict(sp, text=sp["text"].replace("\xa0", " "))  # Windows yazı tiplerinde U+00A0


def test_docx_dahili(docx_yolu, tmp_path):
    cikti = str(tmp_path / "c.pdf")
    assert W.donustur(docx_yolu, cikti, "dahili") == "dahili"
    d = pymupdf.open(cikti)
    assert d.page_count == 2
    s1, s2 = d[0].get_text(), d[1].get_text()
    for parca in ("Başlık Çalışması ĞÜŞİÖÇ", TR, "Kalın kısım", "italik kısım", "kırmızı yazı",
                  "Ortalanmış satır", "Sağa yaslı", "• Birinci madde", "• İkinci madde",
                  "1. Bir numara", "2. İki numara", "Hücre 00 şık", "Hücre 12 şık",
                  "Alt başlık", "Sayfa sonundan önce"):
        assert parca in s1, parca
    assert "İkinci sayfa çiçek ılık" in s2 and "Times yazısı" in s2
    assert "İkinci sayfa" not in s1
    # Biçimler
    spanlar = list(_spanlar(d[0]))
    kalin = next(s for s in spanlar if "Kalın kısım" in s["text"])
    assert kalin["flags"] & 16 or "bold" in kalin["font"].lower()
    italik = next(s for s in spanlar if "italik kısım" in s["text"])
    assert italik["flags"] & 2 or "italic" in italik["font"].lower()
    kirmizi = next(s for s in spanlar if "kırmızı yazı" in s["text"])
    assert kirmizi["color"] == 0xC00000 and abs(kirmizi["size"] - 16) < 0.5
    baslik = next(s for s in spanlar if "Başlık Çalışması" in s["text"])
    assert baslik["size"] > 15
    # Resim, tablo kenarlıkları, hizalama
    assert len(d[0].get_images()) == 1
    assert len(d[0].get_drawings()) >= 4
    orta = d[0].search_for("Ortalanmış satır")[0]
    sag = d[0].search_for("Sağa yaslı")[0]
    assert abs((orta.x0 + orta.x1) / 2 - d[0].rect.width / 2) < 5
    assert sag.x1 > d[0].rect.width - 100
    # Yazı tipleri gömülü (Türkçe harfler için)
    assert all(f[1] != "n/a" for f in d[0].get_fonts())
    assert d[0].get_fonts()


def test_docx_bolum_sonu_ve_sayfa_boyutu(tmp_path):
    import docx
    from docx.enum.section import WD_SECTION
    from docx.shared import Cm
    b = docx.Document()
    b.sections[0].page_width, b.sections[0].page_height = Cm(14.8), Cm(21)
    b.sections[0].left_margin = b.sections[0].right_margin = Cm(1.5)
    b.add_paragraph("Birinci bölüm")
    b.add_section(WD_SECTION.NEW_PAGE)
    b.add_paragraph("İkinci bölüm")
    t = b.add_table(rows=1, cols=2)
    a, c = t.rows[0].cells
    a.merge(c).text = "Birleşik hücre"
    yol = str(tmp_path / "b.docx")
    b.save(yol)
    cikti = str(tmp_path / "b.pdf")
    W.donustur(yol, cikti, "dahili")
    d = pymupdf.open(cikti)
    assert d.page_count == 2
    assert abs(d[0].rect.width - Cm(14.8).pt) < 1 and abs(d[0].rect.height - Cm(21).pt) < 1
    assert "Birleşik hücre" in d[1].get_text()


def test_docx_uzun_belge_cok_sayfa(tmp_path):
    import docx
    b = docx.Document()
    for i in range(200):
        b.add_paragraph("Satır %d: Öğrenciler ışığın yansımasını inceliyor." % i)
    yol = str(tmp_path / "uzun.docx")
    b.save(yol)
    cikti = str(tmp_path / "uzun.pdf")
    W.donustur(yol, cikti, "dahili")
    d = pymupdf.open(cikti)
    assert d.page_count >= 3
    metin = "".join(p.get_text() for p in d)
    assert "Satır 0:" in metin and "Satır 199:" in metin


def test_txt_dahili(tmp_path):
    yol = tmp_path / "a.txt"
    yol.write_text("Birinci satır %s\n\nİkinci paragraf\füçüncü sayfa\n" % TR, encoding="utf-8")
    cikti = str(tmp_path / "a.pdf")
    assert W.donustur(str(yol), cikti, "dahili") == "dahili"
    d = pymupdf.open(cikti)
    assert d.page_count == 2
    assert TR in d[0].get_text() and "İkinci paragraf" in d[0].get_text()
    assert "üçüncü sayfa" in d[1].get_text()


def test_txt_cp1254(tmp_path):
    yol = tmp_path / "eski.txt"
    yol.write_bytes("Eski kodlama şğı".encode("cp1254"))
    cikti = str(tmp_path / "eski.pdf")
    W.donustur(str(yol), cikti, "dahili")
    assert "Eski kodlama şğı" in pymupdf.open(cikti)[0].get_text()


def test_rtf_metni():
    veri = (b"{\\rtf1\\ansi\\ansicpg1254{\\fonttbl{\\f0 Arial;}}{\\*\\generator x;}"
            b"{\\info{\\title Gizli}}\\f0 Ba\\u351?l\\'fdk \\b kal\\'fdn\\b0\\par "
            b"\\u286?\\'fc\\page Yeni sayfa\\par}")
    assert W.rtf_metni(veri) == ["Başlık kalın", "Ğü", None, "Yeni sayfa"]


def test_rtf_dahili(tmp_path):
    kaynak = pymupdf.open()
    for i in range(2):
        p = kaynak.new_page()
        p.insert_htmlbox(pymupdf.Rect(50, 50, 550, 300),
                         "<p>Sayfa %d: Öğrenciler <b>ışık</b> ve gölge çalışıyor.</p>" % (i + 1))
    yol = str(tmp_path / "a.rtf")
    D.aktar(kaynak, yol, "rtf", "metin")
    cikti = str(tmp_path / "a.pdf")
    assert W.donustur(yol, cikti, "dahili") == "dahili"
    d = pymupdf.open(cikti)
    metin = "".join(p.get_text() for p in d)
    assert "Sayfa 1: Öğrenciler ışık ve gölge çalışıyor." in metin
    assert "Sayfa 2" in metin


def test_dahili_desteklemeyen_tur(tmp_path):
    for uz in ("odt", "doc"):
        yol = tmp_path / ("x." + uz)
        yol.write_bytes(b"PK\x03\x04 bozuk")
        with pytest.raises(W.WordPdfHatasi, match="Microsoft Word ya da LibreOffice"):
            W.donustur(str(yol), str(tmp_path / "x.pdf"), "dahili")


def test_hatalar(tmp_path):
    with pytest.raises(W.WordPdfHatasi, match="bulunamadı"):
        W.donustur(str(tmp_path / "yok.docx"), str(tmp_path / "x.pdf"))
    yol = tmp_path / "a.xyz"
    yol.write_text("x")
    with pytest.raises(W.WordPdfHatasi, match="Desteklenmeyen"):
        W.donustur(str(yol), str(tmp_path / "x.pdf"))
    if not W.word_var_mi():
        with pytest.raises(W.WordPdfHatasi, match="Word bulunamadı"):
            txt = tmp_path / "a.txt"
            txt.write_text("x")
            W.donustur(str(txt), str(tmp_path / "x.pdf"), "word")


def test_word_yardimcilari():
    assert W._ps_tirnak("C:\\Kişi's\\a.docx") == "'C:\\Kişi''s\\a.docx'"
    if os.name != "nt":
        assert W.word_var_mi() is False


def test_yazi_tipi_esle():
    from pdfaraci import yazitipleri
    k = yazitipleri.kayit()
    assert W.yazi_tipi_esle("Lato") == "Lato"
    assert W.yazi_tipi_esle("lato") == "Lato"
    assert W.yazi_tipi_esle(None) == k.varsayilan()
    assert W.yazi_tipi_esle("Bilinmeyen Yazı") == k.varsayilan()
    serif = W.yazi_tipi_esle("Cambria")
    assert serif in ("Times New Roman", "Crimson Text", "Liberation Serif")


def test_otomatik(docx_yolu, tmp_path):
    cikti = str(tmp_path / "oto.pdf")
    yontem = W.donustur(docx_yolu, cikti)
    assert yontem in ("word", "libreoffice", "dahili")
    d = pymupdf.open(cikti)
    assert d.page_count == 2 and "Kalın kısım" in d[0].get_text()


@pytest.mark.skipif(not W.libreoffice_yolu(), reason="LibreOffice kurulu değil")
def test_libreoffice(docx_yolu, tmp_path):
    cikti = str(tmp_path / "alt klasör" / "lo çıktı.pdf")
    assert W.donustur(docx_yolu, cikti, "libreoffice") == "libreoffice"
    d = pymupdf.open(cikti)
    assert d.page_count == 2
    s1 = d[0].get_text()
    assert "Başlık Çalışması ĞÜŞİÖÇ" in s1 and "Kalın kısım" in s1
    assert "İkinci sayfa çiçek ılık" in d[1].get_text()


@pytest.mark.skipif(not W.libreoffice_yolu(), reason="LibreOffice kurulu değil")
def test_libreoffice_odt(docx_yolu, tmp_path):
    # ODT girdi: önce PDF -> ODT (disaaktar), sonra ODT -> PDF (LibreOffice)
    kaynak = pymupdf.open()
    kaynak.new_page().insert_htmlbox(pymupdf.Rect(50, 50, 550, 300), "<p>Çiçekli ılık şehir</p>")
    odt = str(tmp_path / "a.odt")
    D.aktar(kaynak, odt, "odt", "metin")
    cikti = str(tmp_path / "a.pdf")
    assert W.donustur(odt, cikti) in ("word", "libreoffice")
    assert "Çiçekli ılık şehir" in pymupdf.open(cikti)[0].get_text()


def test_libreoffice_yok_hatasi(docx_yolu, tmp_path, monkeypatch):
    monkeypatch.setattr(W, "libreoffice_yolu", lambda: None)
    with pytest.raises(W.WordPdfHatasi, match="LibreOffice bulunamadı"):
        W.donustur(docx_yolu, str(tmp_path / "x.pdf"), "libreoffice")
    # Otomatikte Word ve LibreOffice yoksa dahili yönteme düşer
    monkeypatch.setattr(W, "word_var_mi", lambda: False)
    assert W.donustur(docx_yolu, str(tmp_path / "y.pdf")) == "dahili"
