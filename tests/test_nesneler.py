import os

import pymupdf
import pytest

from pdfaraci import disaaktar as D
from pdfaraci import nesneler as N
from pdfaraci import olustur as O
from pdfaraci import yazitipleri as Y

TR = "ğĞşŞıİçÇöÖüÜ"


def test_gomulu_yazi_tipleri_turkce():
    """Programla gelen her yazı tipi Türkçe harfleri hem çizer hem doğru kopyalanır."""
    k = Y.kayit()
    gomulu = [a for a in k.aileler.values() if a.kaynak == "Program"]
    assert len(gomulu) >= 12
    for aile in gomulu:
        for kal, ita in ((0, 0), (1, 0), (0, 1), (1, 1)):
            html = N.duz_metinden_html(TR, aile.ad, 12, kalin=kal, italik=ita)
            css, arc = N._css_ve_arsiv(html)
            d = pymupdf.open()
            p = d.new_page()
            p.insert_htmlbox(p.rect, html, css=css, archive=arc)
            d.subset_fonts()
            d = pymupdf.open("pdf", d.tobytes())
            assert d[0].get_text().strip() == TR, (aile.ad, kal, ita)


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_metin_kutusu_donuk_sayfa(rot):
    d = pymupdf.open()
    d.new_page()
    d[0].set_rotation(rot)
    html = N.duz_metinden_html("Ağaç ışık\nikinci satır", "Lato", 20, (0.8, 0, 0), italik=True, alti=True)
    x = N.metin_kutusu_ekle(d, 0, pymupdf.Rect(100, 100, 300, 120), html, oto_yukseklik=True)
    G = N.gorsel_sinir(d, 0, x)
    assert abs(G.x0 - 100) < 0.5 and abs(G.y0 - 100) < 0.5 and G.height > 40  # otomatik uzadı
    x = N.tasi(d, 0, x, 50, 300)
    G2 = N.gorsel_sinir(d, 0, x)
    assert abs(G2.x0 - 150) < 0.5 and abs(G2.y0 - 400) < 0.5
    # kaydet-aç: ayarlar ve konum kalıcı
    e = pymupdf.open("pdf", d.tobytes(garbage=3, deflate=True))
    a = list(e[0].annots())[0]
    assert N.spec_oku(e, a.xref)["tur"] == "metin"
    baked = pymupdf.open("pdf", e.tobytes())
    baked.bake()
    assert "Ağaç ışık" in baked[0].get_text().replace("\xa0", " ")


def test_sekiller_tasima_boyut_stil():
    d = pymupdf.open()
    d.new_page()
    st = dict(renk=[0.1, 0.2, 0.8], kalinlik=3)
    ok = N.cizgi_ekle(d, 0, (50, 50), (250, 50), uc1="acik", uc2="kapali", kesik="kesikli", **st)
    pg = d[0]
    assert N.annot_bul(pg, ok).border["dashes"]  # kesikli gerçekten kesikli
    del pg
    rect = N.sekil_ekle(d, 0, "dikdortgen", pymupdf.Rect(50, 120, 200, 200), dolgu=[1, .9, .9], **st)
    elips = N.sekil_ekle(d, 0, "elips", pymupdf.Rect(220, 120, 370, 200), **st)
    kalem = N.kalem_ekle(d, 0, [[(50, 250), (100, 280), (150, 240)]], renk=[1, 1, 0], kalinlik=14,
                         saydam=0.5, fosforlu=True)
    for alt in ("tik", "carpi", "yildiz"):
        N.isaret_ekle(d, 0, alt, pymupdf.Rect(250, 230, 300, 280), renk=[0, .6, 0])
    elips = N.tasi(d, 0, elips, 0, 150)
    assert abs(N.gorsel_sinir(d, 0, elips).y0 - 268) < 3
    ok = N.boyutlandir(d, 0, ok, gorsel_uclar=[(50, 420), (300, 470)])
    p1, p2 = N.cizgi_uclari(d, 0, ok)
    assert abs(p2.x - 300) < 0.1 and abs(p2.y - 470) < 0.1
    rect = N.guncelle(d, 0, rect, renk=[0, 0, 0], kesik="noktali")
    assert N.spec_oku(d, rect)["kesik"] == "noktali"
    kalem = N.boyutlandir(d, 0, kalem, gorsel_rect=pymupdf.Rect(0, 0, 200, 100))
    kopya = N.cogalt(d, 0, rect)
    assert kopya != rect
    N.sil(d, 0, kopya)
    pg = d[0]
    assert N.annot_bul(pg, kopya) is None
    assert N.noktadaki(d, 0, (125, 160)) == rect


def test_isaretleme_ve_not():
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((60, 100), "Fosforlu kalem deneme metni", fontsize=14)
    for alt in ("vurgu", "alt", "ustu", "dalga"):
        x = N.isaretle(d, 0, alt, pymupdf.Rect(55, 85, 300, 105), (1, 1, 0))
        assert N.spec_oku(d, x)["tur"] == "isaretleme"
    with pytest.raises(ValueError):
        N.tasi(d, 0, x, 10, 10)
    n = N.not_ekle(d, 0, (400, 400), "Not içeriği")
    n = N.tasi(d, 0, n, 10, 10)
    assert N.spec_oku(d, n)["nokta"] == [410, 410]


def test_resim_nesnesi():
    from PIL import Image
    import io
    b = io.BytesIO()
    Image.new("RGB", (200, 100), (255, 0, 0)).save(b, "PNG")
    d = pymupdf.open()
    d.new_page()
    x = N.resim_ekle(d, 0, pymupdf.Rect(100, 100, 300, 300), b.getvalue())
    G = N.gorsel_sinir(d, 0, x)
    assert abs(G.width / G.height - 2) < 0.05  # oran korundu
    x = N.tasi(d, 0, x, 10, 10)
    x = N.boyutlandir(d, 0, x, gorsel_rect=pymupdf.Rect(0, 0, 100, 50))
    c = N.cogalt(d, 0, x)
    assert N.spec_oku(d, c)["tur"] == "resim"


def test_mevcut_metni_nesneye_cevir():
    d = pymupdf.open()
    p = d.new_page()
    p.insert_text((72, 100), "Eski yazı burada", fontsize=16)
    x = N.metni_nesneye_cevir(d, 0, pymupdf.Rect(60, 80, 300, 110))
    assert x is not None
    e = pymupdf.open("pdf", d.tobytes())
    pg = e[0]
    for a in list(pg.annots()):
        pg.delete_annot(a)
    assert "Eski" not in pg.get_text()  # sayfa içeriğinden silindi
    assert "Eski" in N.spec_oku(d, x)["html"]  # kutuya taşındı


def test_sutunlu_metin_kutusu_kucult():
    d = pymupdf.open()
    d.new_page()
    html = N.duz_metinden_html("Sütunlu metin kutusu. " * 60, "Crimson Text", 12)
    x = N.metin_kutusu_ekle(d, 0, pymupdf.Rect(50, 500, 450, 600), html, sutun=3, sutun_cizgi=True,
                            tasma="kucult")
    G = N.gorsel_sinir(d, 0, x)
    assert abs(G.height - 100) < 0.5  # küçültme modunda yükseklik sabit


def test_yeni_pdf_sutun_ve_sablon():
    html = N.duz_metinden_html("Işık bir enerji türüdür. " * 400, "Andika", 11)
    doc = O.yeni_pdf("A4", False, 1, 18, 2, 8, "kesikli", "cizgili", 8, ["Ad Soyad", "Sınıf"], html)
    assert doc.page_count >= 2
    assert "Sınıf" in doc[0].get_text()
    bos = O.yeni_pdf("A5", True, 3, 15, 3, 6, "duz", "kareli")
    assert bos.page_count == 3 and bos[0].rect.width > bos[0].rect.height


@pytest.mark.parametrize("bicim,yontem", [("docx", "metin"), ("docx", "gorsel"), ("doc", "metin"),
                                          ("rtf", "gorsel")])
def test_word_aktar(tmp_path, bicim, yontem):
    d = pymupdf.open()
    p = d.new_page()
    p.insert_htmlbox(pymupdf.Rect(50, 50, 550, 300),
                     "<h2>Başlık</h2><p>Öğrenciler <b>ışık</b> ve <i>gölge</i> konusunu çalışıyor.</p>")
    N.metin_kutusu_ekle(d, 0, pymupdf.Rect(50, 400, 300, 420),
                        N.duz_metinden_html("Kutudaki yazı", "Lato", 14), oto_yukseklik=True)
    cikti = str(tmp_path / f"c.{bicim}")
    D.aktar(d, cikti, bicim, yontem)
    assert os.path.getsize(cikti) > 300
    if bicim == "docx" and yontem == "metin":
        import docx
        metin = " ".join(p.text for p in docx.Document(cikti).paragraphs)
        assert "Öğrenciler" in metin and "Kutudaki yazı" in metin
    if bicim == "doc":
        veri = open(cikti, "rb").read()
        assert veri.startswith(b"{\\rtf1") and b"Kutudaki" in veri and b"\\u287" in veri  # ğ
