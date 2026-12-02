import os

import pymupdf
import pytest

from pdfaraci import islemler as I


def metin(doc, i):
    return doc[i].get_text().strip().split("\n")[0]


def test_aralik_coz():
    assert I.aralik_coz("", 3) == [[0, 1, 2]]
    assert I.aralik_coz("1-2, 4, 6-", 7) == [[0, 1], [3], [5, 6]]
    assert I.aralik_coz("-2", 5) == [[0, 1]]
    for kotu in ("0", "3-1", "9", "a-b"):
        with pytest.raises(I.AralikHatasi):
            I.aralik_coz(kotu, 5)


def test_birlestir(pdf5, pdf3, tmp_path):
    cikti = str(tmp_path / "b.pdf")
    assert I.birlestir([pdf5, pdf3], cikti) == 8
    d = pymupdf.open(cikti)
    assert metin(d, 5) == "Ek 1 merhaba"


def test_birlestir_resim(pdf5, tmp_path):
    from PIL import Image
    r = str(tmp_path / "r.png")
    Image.new("RGB", (100, 50), (0, 128, 0)).save(r)
    cikti = str(tmp_path / "b.pdf")
    assert I.birlestir([r, pdf5], cikti) == 6


def test_ayikla_ve_bol(pdf5, tmp_path):
    d = I.ac(pdf5)
    cikti = str(tmp_path / "a.pdf")
    I.sayfalari_ayikla(d, [4, 0], cikti)
    a = pymupdf.open(cikti)
    assert [metin(a, 0), metin(a, 1)] == ["Sayfa 5 merhaba", "Sayfa 1 merhaba"]
    yollar = I.bol(d, str(tmp_path), "x", I.her_n_sayfa(5, 2))
    assert [pymupdf.open(y).page_count for y in yollar] == [2, 2, 1]


def test_sayfa_islemleri(pdf5, pdf3):
    d = I.ac(pdf5)
    I.dondur(d, [0, 1], 90)
    I.dondur(d, [0], -90)
    assert d[0].rotation == 0 and d[1].rotation == 90
    I.sil(d, [1, 3])
    assert d.page_count == 3
    I.yeniden_sirala(d, [2, 0, 1])
    assert metin(d, 0) == "Sayfa 5 merhaba"
    I.bos_sayfa_ekle(d, 1, 0)
    assert d.page_count == 4 and d[1].get_text().strip() == ""
    assert I.sayfa_ekle_pdf(d, pdf3, 0) == 3
    assert metin(d, 0) == "Ek 1 merhaba"


def test_ayni_dosyaya_kaydet(pdf5):
    d = I.ac(pdf5)
    I.sil(d, [0])
    I.kaydet(d, pdf5)  # açıkken aynı dosyaya yazılabilmeli
    assert pymupdf.open(pdf5).page_count == 4


def test_sifreli(pdf5, tmp_path):
    d = I.ac(pdf5)
    yol = str(tmp_path / "s.pdf")
    I.kaydet(d, yol, sifre="1234")
    s = I.ac(yol)
    assert s.needs_pass
    with pytest.raises(PermissionError):
        I.ac(yol, "yanlis")
    assert I.ac(yol, "1234").page_count == 5


def test_duzenleme_araclari(pdf5):
    d = I.ac(pdf5)
    for rot in (0, 90, 180, 270):
        p = d[0]
        p.set_rotation(rot)
        I.metin_yaz(p, pymupdf.Point(100, 300), "Öğrenci şçğüıİ", 14)
        assert "Öğrenci şçğüıİ" in p.get_text().replace("\xa0", " ")
    p = d[1]
    I.vurgula(p, pymupdf.Rect(60, 80, 200, 110))
    I.kutu(p, pymupdf.Rect(50, 200, 150, 260))
    I.kalem(p, [(10, 10), (50, 60), (90, 20)])
    I.not_ekle(p, pymupdf.Point(300, 300), "not")
    assert len(list(p.annots())) == 4
    assert I.nokta_altindaki_not(p, pymupdf.Point(100, 230)) is not None
    assert "Sayfa 2" in I.alan_metni(p, pymupdf.Rect(60, 80, 300, 110))
    I.beyazlat(d[2], pymupdf.Rect(60, 80, 400, 110))
    assert "Sayfa 3" not in d[2].get_text()


def test_resim_donusum(pdf5, tmp_path):
    d = I.ac(pdf5)
    yollar = I.pdf_to_resim(d, [0, 2], str(tmp_path), "x", dpi=50, bicim="jpg")
    assert all(os.path.isfile(y) for y in yollar)
    cikti = str(tmp_path / "r.pdf")
    I.resim_to_pdf(yollar, cikti, a4=True)
    assert pymupdf.open(cikti).page_count == 2


def test_metin_ve_kucult(pdf5, tmp_path):
    d = I.ac(pdf5)
    t = str(tmp_path / "m.txt")
    I.metni_disa_aktar(d, t)
    assert "Sayfa 3 merhaba" in open(t, encoding="utf-8-sig").read()
    k = str(tmp_path / "k.pdf")
    I.kucult(d, k)
    assert pymupdf.open(k).page_count == 5
