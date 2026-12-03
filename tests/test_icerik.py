"""PDF'nin kendi nesnelerini tanıma, çevirme, düzenleme ve kilitleme."""
import pymupdf
import pytest

from pdfaraci import icerik as C
from pdfaraci import nesneler as N


@pytest.fixture
def belge(tmp_path):
    from PIL import Image
    yol = str(tmp_path / "r.png")
    Image.new("RGB", (60, 40), (200, 30, 30)).save(yol)
    d = pymupdf.open()
    p = d.new_page()
    p.draw_rect((50, 50, 250, 150), color=(1, 0, 0), fill=(1, 1, 0), width=3)
    p.insert_text((70, 100), "Kutu içinde yazı", fontsize=14)
    p.draw_circle((400, 100), 40, color=(0, 0, 1), width=2, dashes="[4 2] 0")
    p.draw_line((50, 300), (500, 300), color=(0, 0.5, 0), width=4)
    p.draw_rect((300, 400, 350, 450), color=None, fill=(0, 0, 1))
    p.insert_image(pymupdf.Rect(60, 400, 200, 500), filename=yol)
    p.insert_text((60, 700), "Serbest paragraf yazısı", fontsize=12)
    return pymupdf.open("pdf", d.tobytes())


def _say(page, tur):
    return sum(1 for o in C.ogeler(page) if o["tur"] == tur)


def test_ogeleri_tanir(belge):
    o = C.ogeler(belge[0])
    assert {x["tur"] for x in o} == {"cizim", "resim", "yazi"}
    assert _say(belge[0], "cizim") == 4 and _say(belge[0], "resim") == 1
    assert C.noktadaki(belge[0], (420, 70))["tur"] == "cizim"
    assert C.noktadaki(belge[0], (100, 450))["tur"] == "resim"
    assert C.noktadaki(belge[0], (100, 95))["tur"] == "yazi"


def test_cizimi_cevir_tasi_stil_doku_sekil_kilit(belge):
    o = C.noktadaki(belge[0], (420, 70))
    xr = C.cevir(belge, 0, o)
    assert N.spec_oku(belge, xr)["tur"] == "vektor"
    assert _say(belge[0], "cizim") == 3  # yalnız hedef çizim içerikten çıktı
    assert "Kutu" in belge[0].get_text() and _say(belge[0], "resim") == 1
    xr = N.tasi(belge, 0, xr, 0, 300)
    assert abs(N.gorsel_sinir(belge, 0, xr).y0 - 358) < 3
    xr = N.guncelle(belge, 0, xr, renk=[0, 0, 0], kalinlik=5, dolgu=[1, 0.8, 0], doku="capraz", kesik="duz")
    pc = N.spec_oku(belge, xr)["parcalar"][0]
    assert pc["kalinlik"] == 5 and pc["dolgu"] == [1, 0.8, 0] and N.spec_oku(belge, xr)["doku"] == "capraz"
    xr = N.sekil_degistir(belge, 0, xr, "ucgen")
    assert N.spec_oku(belge, xr)["parcalar"][0]["dolgu"] == [1, 0.8, 0]  # stil korundu
    xr = N.kilitle(belge, 0, xr, True)
    with pytest.raises(N.KilitHatasi):
        N.tasi(belge, 0, xr, 10, 10)
    with pytest.raises(N.KilitHatasi):
        N.boyutlandir(belge, 0, xr, gorsel_rect=pymupdf.Rect(0, 0, 50, 50))
    xr = N.guncelle(belge, 0, xr, renk=[1, 0, 0])  # kilitliyken stil değişebilir
    assert N.kilitli_mi(belge, 0, xr)
    e = pymupdf.open("pdf", pymupdf.open("pdf", belge.tobytes()).tobytes(garbage=3, deflate=True))
    a = [a for a in e[0].annots()][-1]
    assert N.kilitli_mi(e, 0, a.xref) and int(e.xref_get_key(a.xref, "F")[1]) & 128
    xr = N.kilitle(belge, 0, xr, False)
    N.tasi(belge, 0, xr, 5, 5)


def test_dolu_sekil_ustundeki_yazi_kutuya_gecer(belge):
    o = C.noktadaki(belge[0], (60, 60))
    xr = C.cevir(belge, 0, o)
    turler = [N.spec_oku(belge, a.xref)["tur"] for a in belge[0].annots()]
    assert turler == ["vektor", "metin"]  # yazı şeklin üstünde kalır
    pg = belge[0]
    with C.yalniz_icerik(pg):
        assert "Kutu" not in pg.get_text()
    N.tasi(belge, 0, xr, 100, 100)


def test_resim_ve_yazi_cevir(belge):
    xr = C.cevir(belge, 0, C.noktadaki(belge[0], (100, 450)))
    assert N.spec_oku(belge, xr)["tur"] == "resim" and _say(belge[0], "resim") == 0
    xr = N.tasi(belge, 0, xr, 200, 0)
    yz = C.cevir(belge, 0, C.noktadaki(belge[0], (80, 695)))
    assert "Serbest" in N.spec_oku(belge, yz)["html"]


def test_dondurulmus_sayfa(belge):
    belge[0].set_rotation(90)
    o = C.noktadaki(belge[0], N.gorsele(belge[0], pymupdf.Point(420, 62)))
    assert o["tur"] == "cizim"
    xr = C.cevir(belge, 0, o)
    xr = N.tasi(belge, 0, xr, 0, 50)
    assert N.spec_oku(belge, xr)["tur"] == "vektor"


def test_sayfayi_ayristir(belge):
    n = C.sayfayi_ayristir(belge, 0)
    assert n >= 5
    assert _say(belge[0], "cizim") == 0 and _say(belge[0], "resim") == 0
    n2 = C.sayfayi_ayristir(belge, 0, yazilar=True)
    assert _say(belge[0], "yazi") == 0 and n2 >= 1


def test_ozel_sekiller():
    d = pymupdf.open()
    d.new_page()
    for tur in N.SEKIL_TURLERI:
        xr = N.sekil_ekle_ozel(d, 0, tur, pymupdf.Rect(100, 100, 220, 200), renk=[0, 0, 0], dolgu=[0.9, 0.9, 1],
                               doku="kareli")
        G = N.gorsel_sinir(d, 0, xr)
        assert G.width > 100 and G.height > 80, tur
