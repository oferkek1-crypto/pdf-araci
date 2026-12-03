"""PDF -> ODT / HTML / TXT dışa aktarma testleri."""
import os
import shutil
import subprocess
import zipfile

import pymupdf
import pytest

from pdfaraci import disaaktar as D
from pdfaraci import nesneler as N

TR = "Öğrenciler ışığın gölgesini çiziyor: ğüşıöç İĞÜŞÖÇ"
SOFFICE = shutil.which("soffice") or shutil.which("libreoffice")


def _png():
    d = pymupdf.open()
    p = d.new_page(width=80, height=40)
    p.draw_rect(p.rect, fill=(0.9, 0.2, 0.1))
    return p.get_pixmap().tobytes("png")


@pytest.fixture
def kaynak():
    d = pymupdf.open()
    for i in range(2):
        p = d.new_page()
        p.insert_htmlbox(pymupdf.Rect(50, 50, 550, 200),
                         "<h2>Bölüm %d</h2><p>%s <b>kalın</b> <i>eğik</i> "
                         "<span style='color:#c00000'>kırmızı</span></p>" % (i + 1, TR))
        if i == 0:
            p.insert_image(pymupdf.Rect(100, 250, 260, 330), stream=_png())
    # Metin kutusu (açıklama) da bake edilip aktarılmalı
    N.metin_kutusu_ekle(d, 1, pymupdf.Rect(50, 400, 300, 420),
                        N.duz_metinden_html("Kutudaki yazı", "Lato", 14), oto_yukseklik=True)
    return d


def test_bicimler_sozlugu():
    assert set(D.BICIMLER) == {"docx", "doc", "rtf", "odt", "html", "txt"}
    for kod, (ad, uz) in D.BICIMLER.items():
        assert ad and uz == "." + kod


def _soffice_pdf(yol, tmp_path):
    """LibreOffice ile dosyayı PDF'ye çevirip açar (açılabildiğinin kanıtı)."""
    klasor = tmp_path / ("lo_" + os.path.basename(yol).replace(".", "_"))
    klasor.mkdir()
    profil = (tmp_path / "profil").as_uri()
    subprocess.run([SOFFICE, "-env:UserInstallation=" + profil, "--headless", "--convert-to",
                    "pdf", "--outdir", str(klasor), yol], capture_output=True, timeout=180)
    pdfler = list(klasor.glob("*.pdf"))
    assert pdfler, "LibreOffice dosyayı açamadı"
    return pymupdf.open(str(pdfler[0]))


@pytest.mark.parametrize("yontem", ["metin", "gorsel"])
def test_odt(kaynak, tmp_path, yontem):
    cikti = str(tmp_path / ("a_%s.odt" % yontem))
    D.aktar(kaynak, cikti, "odt", yontem)
    with zipfile.ZipFile(cikti) as z:
        bilgi = z.infolist()
        assert bilgi[0].filename == "mimetype" and bilgi[0].compress_type == zipfile.ZIP_STORED
        assert z.read("mimetype") == b"application/vnd.oasis.opendocument.text"
        adlar = z.namelist()
        for ad in ("META-INF/manifest.xml", "content.xml", "styles.xml"):
            assert ad in adlar
        icerik = z.read("content.xml").decode("utf-8").replace("\xa0", " ")
        manifest = z.read("META-INF/manifest.xml").decode("utf-8")
        resimler = [a for a in adlar if a.startswith("Pictures/")]
        for r in resimler:
            assert r in manifest
        # XML geçerli mi
        from xml.dom import minidom
        for ad in ("content.xml", "styles.xml", "META-INF/manifest.xml", "meta.xml"):
            minidom.parseString(z.read(ad))
    if yontem == "metin":
        assert "ışığın gölgesini" in icerik and "Kutudaki yazı" in icerik
        assert 'fo:font-weight="bold"' in icerik and 'fo:color="#c00000"' in icerik
        assert len(resimler) == 1
    else:
        assert len(resimler) == 2
    if SOFFICE:
        d = _soffice_pdf(cikti, tmp_path)
        assert d.page_count == 2
        if yontem == "metin":
            assert "ışığın gölgesini" in d[0].get_text()
            assert "Kutudaki" in d[1].get_text()
            assert d[0].get_images()


def test_odt_sayfa_secimi(kaynak, tmp_path):
    cikti = str(tmp_path / "s.odt")
    D.aktar(kaynak, cikti, "odt", "metin", sayfalar=[1])
    with zipfile.ZipFile(cikti) as z:
        icerik = z.read("content.xml").decode("utf-8").replace("\xa0", " ")
    assert "Bölüm 2" in icerik and "Bölüm 1" not in icerik


@pytest.mark.parametrize("yontem", ["metin", "gorsel"])
def test_html(kaynak, tmp_path, yontem):
    cikti = str(tmp_path / ("a_%s.html" % yontem))
    D.aktar(kaynak, cikti, "html", yontem)
    metin = open(cikti, encoding="utf-8").read().replace("\xa0", " ")
    assert metin.startswith("<!DOCTYPE html>") and '<meta charset="utf-8"/>' in metin
    assert "data:image/png;base64," in metin
    assert "page-break-before:always" in metin
    if yontem == "metin":
        assert "ışığın gölgesini" in metin and "Kutudaki yazı" in metin
        assert "font-weight:bold" in metin and "color:#c00000" in metin
    else:
        assert metin.count("<img") == 2
    if SOFFICE:
        d = _soffice_pdf(cikti, tmp_path)
        assert d.page_count >= 2
        if yontem == "metin":
            assert "ışığın gölgesini" in d[0].get_text()


def test_txt(kaynak, tmp_path):
    cikti = str(tmp_path / "a.txt")
    D.aktar(kaynak, cikti, "txt", "metin")
    veri = open(cikti, "rb").read()
    assert veri.startswith(b"\xef\xbb\xbf")
    metin = veri[3:].decode("utf-8").replace("\xa0", " ")
    assert "ışığın gölgesini" in metin and "Kutudaki yazı" in metin
    assert "Sayfa 2" in metin and "\r\n" in metin
    assert metin.index("Bölüm 1") < metin.index("Sayfa 2") < metin.index("Bölüm 2")


def test_eski_bicimler_bozulmadi(kaynak, tmp_path):
    for bicim in ("doc", "rtf"):
        cikti = str(tmp_path / ("a." + bicim))
        D.aktar(kaynak, cikti, bicim, "metin")
        veri = open(cikti, "rb").read()
        assert veri.startswith(b"{\\rtf1") and b"Kutudaki" in veri


def test_kaynak_degismez(kaynak, tmp_path):
    once = kaynak.tobytes()
    D.aktar(kaynak, str(tmp_path / "a.odt"), "odt", "metin")
    assert kaynak[1].first_annot is not None  # bake yalnız kopyada yapılır
    assert len(kaynak.tobytes()) == len(once)


def test_bilinmeyen_bicim(kaynak, tmp_path):
    with pytest.raises(ValueError):
        D.aktar(kaynak, str(tmp_path / "a.xyz"), "xyz", "metin")
