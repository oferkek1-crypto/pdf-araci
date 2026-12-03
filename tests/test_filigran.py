import math

import pymupdf
import pytest

from pdfaraci import filigran as F

TR_METIN = "GİZLİ — ÖĞRETMEN ŞÜPHE ığ"
KIRMIZI = (1, 0, 0)


# ---------------------------------------------------------------- yardımcılar

def _belge(n=1, rotasyon=0, resim=False, siyah_kutu=False):
    d = pymupdf.open()
    for i in range(n):
        p = d.new_page()
        p.insert_text((72, 100), f"Asil metin {i + 1} merhaba", fontsize=16)
        if siyah_kutu:
            p.draw_rect(pymupdf.Rect(280, 400, 315, 440), color=None, fill=(0, 0, 0))
        if resim:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 20, 20), False)
            pix.clear_with(0)
            pix.set_rect(pix.irect, (0, 200, 0))
            p.insert_image(pymupdf.Rect(400, 60, 500, 160), stream=pix.tobytes("png"))
        if rotasyon:
            p.set_rotation(rotasyon)
    return d


def _pikseller(sayfa, kosul, dpi=36):
    pix = sayfa.get_pixmap(dpi=dpi, alpha=False)
    s, n, w = pix.samples, pix.n, pix.width
    sonuc = []
    for idx in range(0, len(s), n):
        r, g, b = s[idx], s[idx + 1], s[idx + 2]
        if kosul(r, g, b):
            k = idx // n
            sonuc.append((k % w, k // w, r, g, b))
    return pix, sonuc


def _kirmizi(r, g, b):
    return r > 200 and r - g > 40 and abs(g - b) < 30


def _merkez_ve_aci(noktalar):
    m = len(noktalar)
    mx = sum(p[0] for p in noktalar) / m
    my = sum(p[1] for p in noktalar) / m
    cxx = sum((p[0] - mx) ** 2 for p in noktalar) / m
    cyy = sum((p[1] - my) ** 2 for p in noktalar) / m
    cxy = sum((p[0] - mx) * (p[1] - my) for p in noktalar) / m
    # görüntüde y aşağı; ekranda saat yönü tersine açı
    aci = -math.degrees(0.5 * math.atan2(2 * cxy, cxx - cyy))
    return mx, my, aci % 180


def _aci_farki(a, b):
    f = abs(a - b) % 180
    return min(f, 180 - f)


def _pix_at(pix, x, y):
    i = (y * pix.width + x) * pix.n
    return tuple(pix.samples[i:i + 3])


# ---------------------------------------------------------------- metin filigranı

@pytest.mark.parametrize("rotasyon", [0, 90, 180, 270])
@pytest.mark.parametrize("aci", [45, 30])
def test_metin_filigrani_aci_konum(rotasyon, aci):
    d = _belge(rotasyon=rotasyon)
    assert F.metin_filigrani_ekle(d, TR_METIN, renk=KIRMIZI, aci=aci, boyut=40) == 1
    sayfa = d[0]
    pix, kirmizi = _pikseller(sayfa, _kirmizi)
    assert len(kirmizi) > 200
    mx, my, a = _merkez_ve_aci(kirmizi)
    assert abs(mx - pix.width / 2) < pix.width * 0.06
    assert abs(my - pix.height / 2) < pix.height * 0.06
    assert _aci_farki(a, aci) < 6, (a, aci)
    # saydamlık: kırmızının en koyu hâli bile tam doygun değil
    assert min(p[3] for p in kirmizi) > 120
    metin = sayfa.get_text()
    assert "Asil metin 1 merhaba" in metin
    assert "ÖĞRETMEN ŞÜPHE ığ" in metin  # yazı tipi gömülü, Türkçe harfler doğru


def test_turkce_yazi_tipi_gomulu():
    d = _belge()
    F.metin_filigrani_ekle(d, TR_METIN)
    yazilar = [f for x in range(1, d.xref_length())
               for f in [d.xref_get_key(x, "FontFile2")] if f[0] == "xref"]
    assert yazilar, "yazı tipi gömülmemiş"


def test_arkada_onde():
    for arkada in (True, False):
        d = _belge(siyah_kutu=True)
        # Tam blok (█) her yazı tipinde yok (Windows Calibri'de yok); kalın "M" dizisi kullanılır ve
        # siyah kutunun içindeki tüm pikseller taranır.
        F.metin_filigrani_ekle(d, "MMMMMMMM", aile="PT Sans", kalin=True, renk=KIRMIZI, aci=0, boyut=80,
                               arkada=arkada)
        pix = d[0].get_pixmap(dpi=72, alpha=False)
        kirmizilar = [_pix_at(pix, x, y) for x in range(250, 345, 3) for y in range(395, 445, 3)]
        kirmizilar = [c for c in kirmizilar if c[0] > 40 and c[1] < 20]
        if arkada:
            assert not kirmizilar  # siyah kutu filigranı örter
        else:
            assert kirmizilar  # siyahın üstünde yarı saydam kırmızı


def test_dosenmis_ve_cok_satir():
    d = _belge()
    F.metin_filigrani_ekle(d, "TASLAK\nikinci satır", renk=KIRMIZI, aci=30, boyut=30,
                           dosen=True)
    pix, kirmizi = _pikseller(d[0], _kirmizi)
    w, h = pix.width, pix.height
    dortte = {(p[0] * 2 // w, p[1] * 2 // h) for p in kirmizi}
    assert dortte == {(0, 0), (0, 1), (1, 0), (1, 1)}
    assert d[0].get_text().count("TASLAK") >= 4


def test_konumlar():
    for konum, bolge in (("sol_ust", (0, 0)), ("sag_alt", (1, 1)), ("ust", None)):
        d = _belge()
        F.metin_filigrani_ekle(d, "ABC", renk=KIRMIZI, aci=0, boyut=40, konum=konum)
        pix, kirmizi = _pikseller(d[0], _kirmizi)
        mx, my, _ = _merkez_ve_aci(kirmizi)
        if bolge:
            assert (int(mx * 2 // pix.width), int(my * 2 // pix.height)) == bolge
        else:
            assert abs(mx - pix.width / 2) < pix.width * 0.05 and my < pix.height * 0.2
    with pytest.raises(ValueError):
        F.metin_filigrani_ekle(_belge(), "X", konum="yanlis")


def test_secili_sayfalar_ve_ocg():
    d = _belge(n=3)
    assert F.metin_filigrani_ekle(d, "X", sayfalar=[0, 2]) == 2
    adaylar = F.filigran_bul(d)
    assert adaylar[0]["id"] == "pedefe" and adaylar[0]["sayfalar"] == [0, 2]
    assert adaylar[0]["guven"] == "yuksek"
    assert F.PEDEFE_OCG_ADI in [b["name"] for b in d.get_ocgs().values()]
    # ikinci ekleme aynı OCG'yi kullanır
    F.metin_filigrani_ekle(d, "Y", sayfalar=[1])
    assert [b["name"] for b in d.get_ocgs().values()].count(F.PEDEFE_OCG_ADI) == 1


# ---------------------------------------------------------------- resim filigranı

def _mavi_png():
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pix.set_rect(pix.irect, (0, 0, 255))
    return pix.tobytes("png")


def _mavi(r, g, b):
    return b > 200 and b - r > 40 and abs(r - g) < 30


@pytest.mark.parametrize("rotasyon", [0, 90])
def test_resim_filigrani(rotasyon):
    d = _belge(rotasyon=rotasyon)
    assert F.resim_filigrani_ekle(d, _mavi_png(), olcek=0.5, saydam=0.4, aci=0) == 1
    pix, mavi = _pikseller(d[0], _mavi)
    mx, my, _ = _merkez_ve_aci(mavi)
    assert abs(mx - pix.width / 2) < 3 and abs(my - pix.height / 2) < 3
    xs = [p[0] for p in mavi]
    assert abs((max(xs) - min(xs)) - pix.width * 0.5) < 4  # genişlik = sayfa × ölçek
    assert min(p[0 + 2] for p in mavi) > 100  # yarı saydam (r kanalı)
    assert "Asil metin" in d[0].get_text()
    with pytest.raises(ValueError):
        F.resim_filigrani_ekle(d, b"resim degil")


# ---------------------------------------------------------------- bul / kaldır

def test_pedefe_kaldir_resim_ve_metin_kalir():
    d = _belge(n=2, resim=True, rotasyon=0)
    d[1].set_rotation(90)
    F.metin_filigrani_ekle(d, TR_METIN, renk=KIRMIZI, aci=45, dosen=True, boyut=30)
    F.metin_filigrani_ekle(d, "ÖNDE", renk=KIRMIZI, arkada=False)
    assert _pikseller(d[0], _kirmizi)[1]
    adaylar = F.filigran_bul(d)
    assert [a["id"] for a in adaylar] == ["pedefe"]
    assert F.filigran_kaldir(d, adaylar) >= 4
    d = pymupdf.open("pdf", d.tobytes(garbage=3, deflate=True))
    for i, sayfa in enumerate(d):
        assert not _pikseller(sayfa, _kirmizi)[1]
        assert _pikseller(sayfa, lambda r, g, b: g > 150 and r < 60 and b < 60)[1]
        metin = sayfa.get_text()
        assert f"Asil metin {i + 1} merhaba" in metin
        assert "GİZLİ" not in metin and "ÖNDE" not in metin
        assert len(sayfa.get_images()) == 1
    assert F.filigran_bul(d) == []
    assert F.PEDEFE_OCG_ADI not in [b["name"] for b in d.get_ocgs().values()]


def test_pedefe_kisayol():
    d = _belge(n=2)
    F.resim_filigrani_ekle(d, _mavi_png())
    assert F.pedefe_filigranlari_kaldir(d) == 2
    assert not _pikseller(d[0], _mavi)[1]
    assert F.pedefe_filigranlari_kaldir(d) == 0


def _yazi_kaynagi(d, sayfa, ad="WMF"):
    F._anahtar_ayarla(d, sayfa.xref, f"Resources/Font/{ad}",
                      "<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>")


def _akis_ekle(d, sayfa, veri):
    x = sayfa.get_contents()[-1]
    d.update_stream(x, d.xref_stream(x) + b"\n" + veri)


def test_acrobat_artifact_filigrani():
    d = _belge(n=3)
    for sayfa in d:
        _yazi_kaynagi(d, sayfa)
        _akis_ekle(d, sayfa, (
            b"/Artifact <</Subtype /Watermark /Type /Pagination>> BDC q 1 0 0 rg "
            b"BT /WMF 60 Tf 1 0 0 1 150 400 Tm (TASLAK \\(\\) \\)>>) Tj ET "
            b"/Span <</ActualText (x)>> BDC BT /WMF 20 Tf 1 0 0 1 150 300 Tm (IC) Tj ET EMC "
            b"BI /W 1 /H 1 /CS /G /BPC 8 ID \xff EI "
            b"Q EMC\n"
            b"/P <</MCID 0>> BDC BT /WMF 12 Tf 1 0 0 1 72 200 Tm (Korunacak) Tj ET EMC"))
    assert "TASLAK" in d[0].get_text()
    adaylar = F.filigran_bul(d)
    assert [a["id"] for a in adaylar] == ["artifact"]
    a = adaylar[0]
    assert a["guven"] == "yuksek" and a["sayfalar"] == [0, 1, 2] and "TASLAK" in a["aciklama"]
    assert F.filigran_kaldir(d, ["artifact"]) == 3
    d = pymupdf.open("pdf", d.tobytes())
    for sayfa in d:
        metin = sayfa.get_text()
        assert "TASLAK" not in metin and "IC" not in metin.split()
        assert "Korunacak" in metin and "Asil metin" in metin
        assert not _pikseller(sayfa, _kirmizi)[1]
    assert F.filigran_bul(d) == []


def test_form_xobject_icindeki_artifact():
    d = _belge(n=1)
    sayfa = d[0]
    fx = d.get_new_xref()
    d.update_object(fx, "<</Type/XObject/Subtype/Form/BBox[0 0 595 842]/Resources<</Font"
                        "<</WMF<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    d.update_stream(fx, b"/Artifact <</Subtype/Watermark>> BDC BT /WMF 50 Tf 100 400 Td "
                        b"(GIZLI) Tj ET EMC BT /WMF 12 Tf 72 300 Td (FormMetni) Tj ET")
    F._anahtar_ayarla(d, sayfa.xref, "Resources/XObject/Fm9", f"{fx} 0 R")
    _akis_ekle(d, sayfa, b"q /Fm9 Do Q")
    assert "GIZLI" in sayfa.get_text()
    assert [a["id"] for a in F.filigran_bul(d)] == ["artifact"]
    assert F.filigran_kaldir(d, F.filigran_bul(d)) == 1
    metin = d[0].get_text()
    assert "GIZLI" not in metin and "FormMetni" in metin


def test_watermark_aciklamasi():
    d = _belge(n=2)
    sayfa = d[0]
    ap = d.get_new_xref()
    d.update_object(ap, "<</Type/XObject/Subtype/Form/BBox[0 0 200 100]/Resources<</Font"
                        "<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>")
    d.update_stream(ap, b"1 0 0 rg 0 0 200 100 re f")
    an = d.get_new_xref()
    d.update_object(an, f"<</Type/Annot/Subtype/Watermark/Rect[200 400 400 500]/F 4"
                        f"/AP<</N {ap} 0 R>>/P {sayfa.xref} 0 R>>")
    d.xref_set_key(sayfa.xref, "Annots", f"[{an} 0 R]")
    sayfa = d.reload_page(sayfa)
    assert _pikseller(sayfa, _kirmizi)[1]
    adaylar = F.filigran_bul(d)
    assert [(a["id"], a["sayfalar"], a["guven"]) for a in adaylar] == [("aciklama", [0], "yuksek")]
    assert F.filigran_kaldir(d, adaylar) == 1
    d = pymupdf.open("pdf", d.tobytes(garbage=3))
    assert not _pikseller(d[0], _kirmizi)[1]
    assert "Asil metin 1" in d[0].get_text()
    assert F.filigran_bul(d) == []


def test_ocg_katmani():
    d = _belge(n=2)
    ocg = d.add_ocg("Watermark")
    normal = d.add_ocg("Notlar")
    for sayfa in d:
        sayfa.insert_text((100, 400), "WATERMARKTEXT", fontsize=40, color=KIRMIZI, oc=ocg)
        sayfa.insert_text((100, 600), "Notmetni", fontsize=12, oc=normal)
    adaylar = F.filigran_bul(d)
    assert [(a["id"], a["guven"], a["sayfalar"]) for a in adaylar] == \
        [(f"ocg:{ocg}", "orta", [0, 1])]
    assert "Watermark" in adaylar[0]["aciklama"]
    assert F.filigran_kaldir(d, adaylar) == 2
    d = pymupdf.open("pdf", d.tobytes())
    for sayfa in d:
        metin = sayfa.get_text()
        assert "WATERMARKTEXT" not in metin
        assert "Notmetni" in metin and "Asil metin" in metin


def test_tekrar_eden_saydam_xobject():
    d = _belge(n=3)
    fx = d.get_new_xref()
    d.update_object(fx, "<</Type/XObject/Subtype/Form/BBox[0 0 100 100]>>")
    d.update_stream(fx, b"1 0 0 rg 0 0 100 100 re f")
    for sayfa in d:
        F._anahtar_ayarla(d, sayfa.xref, "Resources/XObject/Logo", f"{fx} 0 R")
        F._anahtar_ayarla(d, sayfa.xref, "Resources/ExtGState/Yari", "<</ca 0.3/CA 0.3>>")
        _akis_ekle(d, sayfa, b"q /Yari gs 0.7071 0.7071 -0.7071 0.7071 300 300 cm /Logo Do Q")
    adaylar = F.filigran_bul(d)
    assert len(adaylar) == 1 and adaylar[0]["tur"] == "tekrar"
    assert adaylar[0]["guven"] == "orta" and "logo olabilir" in adaylar[0]["aciklama"]
    assert F.filigran_kaldir(d, adaylar) == 3
    for sayfa in d:
        assert not _pikseller(sayfa, _kirmizi)[1]
        assert "Asil metin" in sayfa.get_text()


def test_tokenizer_yaniltici_icerik():
    veri = (b"q (metin EMC ( ic ) \\) Do) Tj <454D43> Tj /Ad <</A [1 (EMC) 2]>> BDC "
            b"BI /W 2 /H 1 /BPC 8 /CS /G ID \x00EMC EI Q EMC % yorum EMC\nQ")
    ops = F._islemler(veri)
    assert [o.op for o in ops] == [b"q", b"Tj", b"Tj", b"BDC", b"BI", b"Q", b"EMC", b"Q"]
    bloklar = F._bloklar(ops)
    assert len(bloklar) == 1


def test_kaydet_ac_gecerli(tmp_path):
    d = _belge(n=2, rotasyon=90)
    F.metin_filigrani_ekle(d, TR_METIN, dosen=True)
    F.resim_filigrani_ekle(d, _mavi_png(), konum="sag_alt", aci=15)
    yol = tmp_path / "f.pdf"
    d.save(str(yol), garbage=3, deflate=True)
    d2 = pymupdf.open(str(yol))
    assert d2.page_count == 2
    assert [a["id"] for a in F.filigran_bul(d2)] == ["pedefe"]
    F.pedefe_filigranlari_kaldir(d2)
    d3 = pymupdf.open("pdf", d2.tobytes(garbage=3))
    for sayfa in d3:
        sayfa.get_pixmap(dpi=20)
        assert "Asil metin" in sayfa.get_text()
    assert F.filigran_bul(d3) == []
