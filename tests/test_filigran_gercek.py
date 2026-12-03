"""Gerçek dünyadaki (işaretsiz) filigranlar: bulunur, kaldırılır, gövde bozulmaz."""
import io
import os
import shutil
import subprocess

import pymupdf
import pytest

from pdfaraci import filigran as F
from pdfaraci import icerik

SAYFA = 4


# ---------------------------------------------------------------- yardımcılar

def _logo_png(rgba=False, boyut=40):
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, boyut, boyut), rgba)
    pix.clear_with(255)
    pix.set_rect(pix.irect, (0, 90, 200) + ((255,) if rgba else ()))
    return pix.tobytes("png")


def _saydam_png():
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 60), True)
    pix.clear_with(0)
    pix.set_rect(pix.irect, (200, 0, 0, 70))
    return pix.tobytes("png")


def govde(d, n=SAYFA, sayfa_no_buyuk=False):
    """Filigran dışındaki gerçek içerik: üstbilgi, başlık, metin, tablo, logo, altbilgi."""
    logo = _logo_png()
    for i in range(n):
        p = d.new_page()
        p.insert_text((72, 50), "ACME Kurumsal Rapor", fontsize=14)
        p.insert_text((72, 120), "Yillik Degerlendirme", fontsize=26)
        for k in range(8):
            p.insert_text((72, 170 + 18 * k), f"Bu {i + 1}. sayfadaki {k + 1}. satir gercek govde metnidir.",
                          fontsize=11)
        for r in range(5):
            p.draw_line((72, 360 + 24 * r), (520, 360 + 24 * r), color=(0, 0, 0), width=0.8)
        for c in range(4):
            p.draw_line((72 + 150 * c, 360), (72 + 150 * c, 480), color=(0, 0, 0), width=0.8)
        p.insert_text((80, 376), "Kalem", fontsize=10)
        p.insert_text((230, 376), "Tutar", fontsize=10)
        p.insert_image(pymupdf.Rect(480, 30, 530, 80), stream=logo)
        p.insert_text((260, 810), f"Sayfa {i + 1} / {n}", fontsize=9)


def _akis_ekle(d, sayfa, veri):
    nx = d.get_new_xref()
    d.update_object(nx, "<<>>")
    d.update_stream(nx, veri)
    mevcut = sayfa.get_contents()
    d.xref_set_key(sayfa.xref, "Contents", "[" + " ".join(f"{x} 0 R" for x in mevcut + [nx]) + "]")


def _kaynak_ekle(d, sayfa, yol, deger):
    F._anahtar_ayarla(d, sayfa.xref, "Resources/" + yol, deger)


def _form(d, bbox, akis, font=True, gs=None, matris=None):
    x = d.get_new_xref()
    res = "/Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold>>>>"
    if gs:
        res += f"/ExtGState<</G1<</ca {gs}>>>>"
    m = f"/Matrix[{matris}]" if matris else ""
    d.update_object(x, f"<</Type/XObject/Subtype/Form/BBox[{bbox}]{m}/Resources<<{res}>>>>")
    d.update_stream(x, akis)
    return x


# --- filigran türleri (belgeye uygulanır) ---

def wm_egik_saydam(d):
    for p in d:
        p.insert_text((130, 640), "TASLAK", fontsize=110, color=(0.7, 0.7, 0.7), fill_opacity=0.3,
                      morph=(pymupdf.Point(130, 640), pymupdf.Matrix(45)))


def wm_egik_opak(d):
    for p in d:
        p.insert_text((130, 640), "GIZLI", fontsize=100, color=(0.85, 0.85, 0.85),
                      morph=(pymupdf.Point(130, 640), pymupdf.Matrix(35)))


def wm_saydam_duz(d):
    for p in d:
        p.insert_text((90, 560), "SAMPLE", fontsize=90, color=(0.3, 0.3, 0.3), fill_opacity=0.2)


def wm_tekrar_acik(d):
    for p in d:
        p.insert_text((100, 700), "www.ornek-site.com", fontsize=40, color=(0.85, 0.85, 0.85))


def wm_form_tekrar(d):
    x = _form(d, "0 0 500 80", b"0.82 g BT /F1 44 Tf 10 20 Td (KURUM ICIN) Tj ET")
    for p in d:
        _kaynak_ekle(d, p, "XObject/WM", f"{x} 0 R")
        _akis_ekle(d, p, b"q 1 0 0 1 80 650 cm /WM Do Q")


def wm_form_egik(d):
    x = _form(d, "0 0 600 600",
              b"0.2 g BT /F1 72 Tf 0.7071 0.7071 -0.7071 0.7071 80 80 Tm (KOPYALAMAYIN) Tj ET")
    for p in d:
        _kaynak_ekle(d, p, "XObject/WM", f"{x} 0 R")
        _akis_ekle(d, p, b"q /WM Do Q")


def wm_resim_maskeli(d):
    png = _saydam_png()
    for p in d:
        p.insert_image(pymupdf.Rect(60, 220, 540, 700), stream=png)


def wm_resim_gs_alfa(d):
    png = _logo_png(boyut=200)
    for p in d:
        p.insert_image(pymupdf.Rect(40, 180, 560, 760), stream=png)
        _kaynak_ekle(d, p, "ExtGState/Ya", "<</ca 0.25>>")
    # alfa, Do'dan önce ayarlanmalı: akışı yeniden kur
    for p in d:
        veri = d.xref_stream(p.get_contents()[-1])
        d.update_stream(p.get_contents()[-1], b"q /Ya gs " + veri + b" Q")


def wm_damga(d):
    x = _form(d, "0 0 400 120", b"1 0 0 RG 4 w 2 2 396 116 re S 1 0 0 rg BT /F1 60 Tf 20 35 Td (KOPYA) Tj ET",
              matris="0.7071 0.7071 -0.7071 0.7071 0 0")
    for p in d:
        a = p.add_stamp_annot(pymupdf.Rect(100, 300, 500, 600), stamp=0)
        d.xref_set_key(a.xref, "AP", f"<</N {x} 0 R>>")
        d.xref_set_key(a.xref, "Contents", "(KOPYA)")
        d.xref_set_key(a.xref, "Name", "null")


def wm_tek_sayfa_egik(d):
    p = d[0]
    p.insert_text((150, 600), "ONAYLANMADI", fontsize=70, color=(0.6, 0.6, 0.6), fill_opacity=0.4,
                  morph=(pymupdf.Point(150, 600), pymupdf.Matrix(40)))


TURLER = {
    # ad: (uygulayıcı, beklenen id öneki, beklenen tür, beklenen metin parçası)
    "egik_saydam": (wm_egik_saydam, "metin:", "metin", "TASLAK"),
    "egik_opak": (wm_egik_opak, "metin:", "metin", "GIZLI"),
    "saydam_duz": (wm_saydam_duz, "metin:", "metin", "SAMPLE"),
    "tekrar_acik": (wm_tekrar_acik, "metin:", "metin", "ornek-site"),
    "form_tekrar": (wm_form_tekrar, "metin:", "metin", "KURUM"),
    "form_egik": (wm_form_egik, "metin:", "metin", "KOPYALAMAYIN"),
    "resim_maskeli": (wm_resim_maskeli, "xobj:", "tekrar", "maskeli"),
    "resim_gs_alfa": (wm_resim_gs_alfa, "xobj:", "tekrar", "saydam"),
    "damga": (wm_damga, "damga:", "damga", "KOPYA"),
    "tek_sayfa_egik": (wm_tek_sayfa_egik, "metin:", "metin", "ONAYLANMADI"),
}


def _pix(d):
    return [p.get_pixmap(dpi=50, alpha=False).samples for p in d]


def _benzer(a, b, tol=8):
    """İki belgenin görüntüleri (kenar yumuşatma farkı dışında) aynı mı?"""
    for x, y in zip(_pix(a), _pix(b)):
        if len(x) != len(y) or max((abs(p - q) for p, q in zip(x, y)), default=0) > tol:
            return False
    return True


def _referans(n=SAYFA):
    d = pymupdf.open()
    govde(d, n)
    return d


def _tekrar_ac(d):
    """Kaydet-aç döngüsü: belge geçerli kalmalı."""
    return pymupdf.open("pdf", d.tobytes(garbage=3))


# ---------------------------------------------------------------- testler

def test_temiz_belge_yanlis_pozitif_yok():
    d = _referans()
    assert F.filigran_bul(d) == []


def test_buyuk_siyah_baslik_ve_kucuk_acik_metin_aday_degil():
    d = _referans()
    for p in d:
        p.insert_text((72, 240), "BUYUK SIYAH BASLIK", fontsize=40, color=(0, 0, 0))
        p.insert_text((72, 780), "dipnot acik gri", fontsize=9, color=(0.8, 0.8, 0.8))
        p.insert_text((400, 780), "kucuk acik", fontsize=14, color=(0.85, 0.85, 0.85))
    assert F.filigran_bul(d) == []


def test_egik_kucuk_metin_ve_dik_metin_aday_degil():
    d = _referans()
    p = d[0]
    p.insert_text((40, 400), "dikey eksen etiketi", fontsize=11, rotate=90)
    p.insert_text((200, 600), "kucuk egik not", fontsize=10, morph=(pymupdf.Point(200, 600), pymupdf.Matrix(30)))
    assert F.filigran_bul(d) == []


def test_ocr_gorunmez_metin_aday_degil():
    d = _referans()
    for p in d:
        _akis_ekle(d, p, b"BT 3 Tr /F1 100 Tf 0.7071 0.7071 -0.7071 0.7071 100 100 Tm (GIZLI OCR) Tj ET")
        _kaynak_ekle(d, p, "Font/F1", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    assert F.filigran_bul(d) == []


def test_taranmis_tam_sayfa_resimler_aday_degil():
    d = pymupdf.open()
    for i in range(SAYFA):
        p = d.new_page()
        pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False)
        pix.clear_with(255 - i * 20)
        p.insert_image(p.rect, stream=pix.tobytes("png"))
    assert F.filigran_bul(d) == []


@pytest.mark.parametrize("ad", sorted(TURLER))
def test_tur_bul_kaldir_govde_bozulmaz(ad):
    uygula, onek, tur, parca = TURLER[ad]
    ref = _referans()
    d = _referans()
    govde_metin = [p.get_text() for p in d]
    uygula(d)
    adaylar = F.filigran_bul(d)
    assert len(adaylar) == 1, [a["aciklama"] for a in adaylar]
    a = adaylar[0]
    assert a["id"].startswith(onek) and a["tur"] == tur
    assert parca in a["aciklama"] or parca in a.get("metin", "")
    assert a["guven"] in ("yuksek", "orta", "dusuk")
    assert a["sayfalar"] == (list(range(SAYFA)) if ad != "tek_sayfa_egik" else [0])
    assert F.filigran_kaldir(d, [a]) >= 1
    d2 = _tekrar_ac(d)
    for dd in (d, d2):
        assert [p.get_text() for p in dd] == govde_metin
        assert _benzer(dd, ref), "gövde bozuldu"
        assert F.filigran_bul(dd) == []


def test_aciklama_metni_egik_saydam():
    d = _referans()
    wm_egik_saydam(d)
    a = F.filigran_bul(d)[0]
    assert a["guven"] == "yuksek" and a["kural"] == "egik"
    assert "Eğik yazı filigranı" in a["aciklama"] and "“TASLAK”" in a["aciklama"]
    assert "%70 saydam" in a["aciklama"] and "°" in a["aciklama"]
    assert a["metin"] == "TASLAK" and abs(a["saydamlik"] - 0.7) < 0.01
    assert 40 <= a["aci"] <= 50 or 130 <= a["aci"] <= 140


def test_iki_ayri_filigran_birlikte():
    ref = _referans()
    d = _referans()
    wm_egik_saydam(d)
    wm_tekrar_acik(d)
    adaylar = F.filigran_bul(d)
    assert len(adaylar) == 2
    assert F.filigran_kaldir(d, [adaylar[0]]) >= 1
    kalan = F.filigran_bul(d)
    assert len(kalan) == 1 and kalan[0]["id"] == adaylar[1]["id"]
    F.filigran_kaldir(d, kalan)
    assert _benzer(d, ref)


def test_govde_ile_ayni_metin_filigran_degilse_silinmez():
    """Aynı sözcük gövdede normal yazıyla geçiyorsa yalnız filigran olan silinir."""
    d = _referans()
    wm_egik_saydam(d)
    for p in d:
        p.insert_text((72, 330), "TASLAK", fontsize=11)
    a = F.filigran_bul(d)
    assert len(a) == 1
    F.filigran_kaldir(d, a)
    for p in d:
        assert "TASLAK" in p.get_text()
        assert not any(sp["size"] > 50 for b in p.get_text("dict")["blocks"] if b["type"] == 0
                       for l in b["lines"] for sp in l["spans"])


def test_q_disi_durum_sonrakini_bozmaz():
    """Filigran q..Q içinde değilse renk durumu sonraki yazıyı etkilememeli."""
    d = pymupdf.open()
    p = d.new_page()
    _kaynak_ekle(d, p, "Font/F1", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
    _kaynak_ekle(d, p, "ExtGState/G", "<</ca 0.3>>")
    _akis_ekle(d, p, b"/G gs BT /F1 90 Tf 0.8 g 0.7071 0.7071 -0.7071 0.7071 100 200 Tm (TASLAK) Tj ET "
                     b"BT /F1 12 Tf 1 0 0 1 72 700 Tm (gercek metin) Tj ET")
    # Not: gs ve renk sonraki metne uygulanır (kasıtlı bozuk üretici); kaldırınca durum korunur.
    a = F.filigran_bul(d)
    assert len(a) == 1
    F.filigran_kaldir(d, a)
    assert "gercek metin" in d[0].get_text() and "TASLAK" not in d[0].get_text()
    assert b"Tj" in d.xref_stream(d[0].get_contents()[-1])
    d2 = _tekrar_ac(d)
    assert "gercek metin" in d2[0].get_text()


def test_tek_sayfalik_belgede_tekrar_kurali_yok_egik_var():
    d = pymupdf.open()
    govde(d, 1)
    d[0].insert_text((100, 700), "www.ornek-site.com", fontsize=40, color=(0.85, 0.85, 0.85))
    assert F.filigran_bul(d) == []        # tek sayfada "tekrar" kanıtı yok
    wm_tek_sayfa_egik(d)
    assert len(F.filigran_bul(d)) == 1


def test_pedefe_filigrani_ek_aday_uretmez():
    d = _referans()
    F.metin_filigrani_ekle(d, "GIZLI", renk=(0.7, 0.7, 0.7), aci=45, boyut=80)
    assert [a["id"] for a in F.filigran_bul(d)] == ["pedefe"]


# ---------------------------------------------------------------- reportlab

def _reportlab(yol, filigran):
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(yol, pagesize=A4, invariant=1)
    logo = io.BytesIO(_logo_png())
    from reportlab.lib.utils import ImageReader
    for i in range(3):
        if filigran:
            c.saveState()
            c.translate(300, 400)
            c.rotate(45)
            c.setFillGray(0.5)
            c.setFillAlpha(0.25)
            c.setFont("Helvetica-Bold", 90)
            c.drawCentredString(0, 0, "CONFIDENTIAL")
            c.restoreState()
        c.setFont("Helvetica", 11)
        for k in range(10):
            c.drawString(72, 760 - 16 * k, f"Reportlab govde satiri {k} sayfa {i}")
        c.line(72, 560, 520, 560)
        c.rect(72, 500, 448, 60)
        c.drawImage(ImageReader(logo), 480, 770, 50, 50)
        c.drawString(260, 30, f"Sayfa {i + 1}")
        c.showPage()
    c.save()


def test_reportlab_filigrani(tmp_path):
    pytest.importorskip("reportlab")
    _reportlab(str(tmp_path / "w.pdf"), True)
    _reportlab(str(tmp_path / "r.pdf"), False)
    d = pymupdf.open(str(tmp_path / "w.pdf"))
    ref = pymupdf.open(str(tmp_path / "r.pdf"))
    a = F.filigran_bul(d)
    assert len(a) == 1 and a[0]["metin"] == "CONFIDENTIAL" and a[0]["guven"] == "yuksek"
    assert F.filigran_kaldir(d, a) >= 3
    assert _benzer(d, ref)
    assert [p.get_text() for p in d] == [p.get_text() for p in ref]
    assert F.filigran_bul(_tekrar_ac(d)) == []


# ---------------------------------------------------------------- LibreOffice / Word

VML_FILIGRAN = (
    '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
    'xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office" '
    'xmlns:w10="urn:schemas-microsoft-com:office:word"><w:pPr><w:pStyle w:val="Header"/></w:pPr>'
    '<w:r><w:pict><v:shapetype id="_x0000_t136" coordsize="21600,21600" o:spt="136" adj="10800" '
    'path="m@7,l@8,m@5,21600l@6,21600e"><v:path textpathok="t" o:connecttype="custom"/>'
    '<v:textpath on="t" fitshape="t"/></v:shapetype>'
    '<v:shape id="PowerPlusWaterMarkObject1" o:spid="_x0000_s2049" type="#_x0000_t136" '
    'style="position:absolute;margin-left:0;margin-top:0;width:412pt;height:247pt;rotation:315;'
    'z-index:-251658752;mso-position-horizontal:center;mso-position-horizontal-relative:margin;'
    'mso-position-vertical:center;mso-position-vertical-relative:margin" o:allowincell="f" '
    'fillcolor="silver" stroked="f"><v:fill opacity=".5"/>'
    '<v:textpath style="font-family:&quot;Calibri&quot;;font-size:1pt" string="DRAFT"/>'
    '<w10:wrap anchorx="margin" anchory="margin"/></v:shape></w:pict></w:r></w:p>')


def _docx(yol, filigran):
    docx = pytest.importorskip("docx")
    from lxml import etree
    d = docx.Document()
    d.add_heading("Yillik Rapor", 1)
    for i in range(60):
        d.add_paragraph(f"Bu {i} numarali govde paragrafidir ve gercek icerik tasir.")
    t = d.add_table(rows=3, cols=3)
    t.style = "Table Grid"
    for r in range(3):
        for c in range(3):
            t.cell(r, c).text = f"h{r}{c}"
    if filigran:
        baslik = d.sections[0].header
        baslik.is_linked_to_previous = False
        p = baslik.paragraphs[0]
        p._p.getparent().replace(p._p, etree.fromstring(VML_FILIGRAN))
    d.save(yol)


def _pdf_cevir(docx_yol, cikti_dizin):
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", cikti_dizin, docx_yol],
                   check=True, capture_output=True, timeout=180,
                   env={**os.environ, "HOME": cikti_dizin})
    return os.path.join(cikti_dizin, os.path.splitext(os.path.basename(docx_yol))[0] + ".pdf")


@pytest.mark.skipif(not shutil.which("soffice"), reason="LibreOffice kurulu değil")
def test_libreoffice_word_taslak_filigrani(tmp_path):
    pytest.importorskip("docx")
    _docx(str(tmp_path / "f.docx"), True)
    _docx(str(tmp_path / "r.docx"), False)
    try:
        yol = _pdf_cevir(str(tmp_path / "f.docx"), str(tmp_path))
        ref = _pdf_cevir(str(tmp_path / "r.docx"), str(tmp_path))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"LibreOffice dönüştüremedi: {e}")
    d, r = pymupdf.open(yol), pymupdf.open(ref)
    assert F.filigran_bul(r) == []          # filigransız LibreOffice çıktısında yanlış pozitif yok
    a = F.filigran_bul(d)
    if not a:
        pytest.skip("LibreOffice bu WordArt filigranını yazı olarak değil eğri olarak çizdi")
    assert len(a) == 1
    F.filigran_kaldir(d, a)
    assert [p.get_text() for p in d] == [p.get_text() for p in r]
    assert _benzer(d, r)


# ---------------------------------------------------------------- ayni_ogeleri_sil

def _ogeler_metin(d, pno, parca):
    return next(o for o in icerik.ogeler(d[pno]) if o["tur"] == "yazi" and parca in o["metin"])


def test_ayni_ogeleri_sil_metin():
    d = _referans()
    for p in d:
        p.insert_text((72, 700), "Gizli kurum bilgisi", fontsize=18, color=(0.3, 0.3, 0.3))
    ornek = _ogeler_metin(d, 1, "Gizli kurum")
    assert F.ornek_benzer_sayfalar(d, ornek) == list(range(SAYFA))
    assert F.ayni_ogeleri_sil(d, ornek) == SAYFA
    for p in d:
        assert "Gizli kurum" not in p.get_text()
        assert "gercek govde metnidir" in p.get_text() and "Kalem" in p.get_text()
    ref = _referans()
    assert _benzer(d, ref)
    assert F.ornek_benzer_sayfalar(d, ornek) == []
    _tekrar_ac(d)


def test_ayni_ogeleri_sil_metin_secili_sayfa_ve_boyut_toleransi():
    d = _referans()
    for p in d:
        p.insert_text((72, 700), "Damga yazisi", fontsize=18)
    d[2].insert_text((72, 740), "Damga yazisi", fontsize=11)     # farklı punto: dokunulmaz
    ornek = _ogeler_metin(d, 0, "Damga")
    assert F.ayni_ogeleri_sil(d, ornek, sayfalar=[0, 1]) == 2
    assert "Damga" not in d[0].get_text() and "Damga" not in d[1].get_text()
    assert "Damga" in d[2].get_text() and "Damga" in d[3].get_text()
    assert F.ayni_ogeleri_sil(d, ornek) == 2          # 2. ve 3. sayfadaki 18 puntolar
    assert d[2].get_text().count("Damga") == 1        # 11 puntoluk kaldı


def test_ayni_ogeleri_sil_egik_metin_filigrani_aciya_gore():
    d = _referans()
    wm_egik_saydam(d)
    d[0].insert_text((40, 700), "TASLAK", fontsize=110, color=(0.7, 0.7, 0.7), fill_opacity=0.3)
    ornek = next(o for o in icerik.ogeler(d[1]) if o["tur"] == "yazi" and "TASLAK" in o["metin"])
    n = F.ayni_ogeleri_sil(d, ornek)
    assert n == SAYFA                      # düz olan (0°) 1. sayfa kopyası aynı açıda değil
    assert d[0].get_text().count("TASLAK") == 1


def test_ayni_ogeleri_sil_metin_tj_parcalari_ve_bosluk():
    d = pymupdf.open()
    govde(d, 2)
    for p in d:
        _kaynak_ekle(d, p, "Font/F1", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>")
        _akis_ekle(d, p, b"BT /F1 20 Tf 1 0 0 1 100 650 Tm [(Ya)-30(yin) -500 (Ev)] TJ ET")
    ornek = _ogeler_metin(d, 0, "Ya")
    assert F.ayni_ogeleri_sil(d, ornek) == 2
    for p in d:
        assert "Ev" not in p.get_text()
        assert "gercek govde" in p.get_text()


def test_ayni_ogeleri_sil_resim():
    d = _referans()
    png = _logo_png(rgba=False, boyut=60)
    for p in d:
        p.insert_image(pymupdf.Rect(300, 600, 400, 700), stream=png)
    ornek = next(o for o in icerik.ogeler(d[0]) if o["tur"] == "resim" and 250 < o["u"].x0 < 350)
    assert F.ornek_benzer_sayfalar(d, ornek) == list(range(SAYFA))
    assert F.ayni_ogeleri_sil(d, ornek) == SAYFA
    ref = _referans()
    assert _benzer(d, ref)             # üstbilgi logosu (başka resim) yerinde
    assert len(d[0].get_image_info()) == 1
    _tekrar_ac(d)


def test_ayni_ogeleri_sil_cizim():
    d = _referans()
    for p in d:
        p.draw_rect(pymupdf.Rect(300, 600, 500, 700), color=(0.8, 0, 0), fill=(1, 0.9, 0.9), width=2)
    ornek = next(o for o in icerik.ogeler(d[0]) if o["tur"] == "cizim" and o["u"].y0 > 590)
    assert F.ornek_benzer_sayfalar(d, ornek) == list(range(SAYFA))
    assert F.ayni_ogeleri_sil(d, ornek) == SAYFA
    ref = _referans()
    assert _benzer(d, ref)             # tablo çizgileri ve metin bozulmadı
    assert F.ornek_benzer_sayfalar(d, ornek) == []
    assert [p.get_text() for p in d] == [p.get_text() for p in ref]


def test_ayni_ogeleri_sil_baska_cizimi_kapsayan_atlanir():
    d = _referans()
    # tüm tabloyu çevreleyen çerçeve: silinirse tablo çizgileri de giderdi
    d[0].draw_rect(pymupdf.Rect(70, 358, 522, 482), color=(0, 0, 1), width=1)
    ornek = next(o for o in icerik.ogeler(d[0]) if o["tur"] == "cizim"
                 and o["cizim"].get("color") == (0.0, 0.0, 1.0))
    assert F.ayni_ogeleri_sil(d, ornek) == 0
    assert len([o for o in icerik.ogeler(d[0]) if o["tur"] == "cizim"]) >= 9
