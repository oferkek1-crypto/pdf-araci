"""Pencereyi ekransız (offscreen) açıp temel akışları dener."""
import pymupdf
import pytest

from pdfaraci.qt import QtWidgets


@pytest.fixture(scope="module")
def app():
    a = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])
    yield a


def test_pencere_akisi(app, pdf5, pdf3, tmp_path, monkeypatch):
    from pdfaraci.arayuz import AnaPencere
    monkeypatch.setattr(AnaPencere, "evet_mi", lambda self, metin: True)
    monkeypatch.setattr(AnaPencere, "hata", lambda self, metin: (_ for _ in ()).throw(AssertionError(metin)))
    monkeypatch.setattr(AnaPencere, "bilgi", lambda self, *a, **k: None)
    p = AnaPencere()
    p.resize(1000, 800)
    p.show()
    app.processEvents()
    p.ac(pdf5)
    app.processEvents()
    assert p.doc.page_count == 5 and len(p.sayfalar) == 5
    p.genislige_sigdir()
    p.zoom_ayarla(1.5)
    app.processEvents()
    p.gorunenleri_ciz()
    assert p.sayfalar[0].resim is not None
    p.sayfaya_git(3)
    assert p.gecerli == 3

    p.sayfa_dondur([0], 90)
    assert p.doc[0].rotation == 90 and p.degisti
    p.sayfa_sil([1, 2])
    assert p.doc.page_count == 3
    p.geri_al()
    assert p.doc.page_count == 5
    p.yinele()
    assert p.doc.page_count == 3
    p.geri_al()

    p.duzenle(lambda pg: __import__("pdfaraci.islemler").islemler.metin_yaz(
        pg, pymupdf.Point(80, 400), "Çalışıyor", 12), 4)
    assert "Çalışıyor" in p.doc[4].get_text()
    p.arac_sec("fosforlu")
    p.olustur(0, pymupdf.Rect(0, 0, 400, 400), pymupdf.Point(0, 0), pymupdf.Point(400, 400), [])
    assert len(list(p.doc[0].annots())) == 1

    # şekil aracı: ok çiz, seç, taşı, stil değiştir, sil, geri al
    p.alt_sec("sekil", "ok")
    p.olustur(0, pymupdf.Rect(100, 500, 300, 550), pymupdf.Point(100, 500), pymupdf.Point(300, 550), [])
    assert p.secim is not None
    pno, xr = p.secim
    p.nesne_tasi(pno, xr, 20, 20)
    p._stil_degisti("renk", [0, 0.5, 0])
    from pdfaraci import nesneler as N
    assert N.spec_oku(p.doc, p.secim[1])["renk"] == [0, 0.5, 0]
    p.akilli_sil()
    assert len(list(p.doc[0].annots())) == 1
    p.geri_al()
    assert len(list(p.doc[0].annots())) == 2
    p.arac_sec("sec")

    p.arama.setText("merhaba")
    p.ara(1)
    assert len(p.arama_sonuclari) == 5

    # sürükle-bırak sıralamayı taklit et
    it = p.kucukler.takeItem(4)
    p.kucukler.insertItem(0, it)
    p._kucuk_siralandi()
    assert "Çalışıyor" in p.doc[0].get_text()

    yol = str(tmp_path / "son.pdf")
    assert p._kaydet_yol(yol)
    assert pymupdf.open(yol).page_count == 5 and not p.degisti

    p.bos_sayfa()
    assert p.doc.page_count == 6
    p.degisti = False
    p.close()


def test_gorsel_ekle_ve_yapistir(app, pdf5, tmp_path, monkeypatch):
    from pdfaraci.arayuz import AnaPencere
    monkeypatch.setattr(AnaPencere, "hata", lambda self, metin: (_ for _ in ()).throw(AssertionError(metin)))
    from pdfaraci import nesneler as N
    from pdfaraci.qt import QtGui
    p = AnaPencere()
    p.resize(1000, 800)
    p.show()
    app.processEvents()
    p.ac(pdf5)
    app.processEvents()
    # dosyadan görsel
    from PIL import Image
    yol = str(tmp_path / "g.png")
    Image.new("RGB", (400, 200), (0, 120, 255)).save(yol)
    with open(yol, "rb") as f:
        xr = p.gorsel_ekle(0, f.read())
    assert xr is not None and N.spec_oku(p.doc, xr)["tur"] == "resim"
    G = N.gorsel_sinir(p.doc, 0, xr)
    assert abs(G.width / G.height - 2) < 0.05
    # panodan resim
    img = QtGui.QImage(120, 60, QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor("red"))
    QtWidgets.QApplication.clipboard().setImage(img)
    p.yapistir()
    turler = [N.spec_oku(p.doc, a.xref)["tur"] for a in p.doc[0].annots()]
    assert turler.count("resim") == 2
    # panodan yazı -> metin kutusu
    QtWidgets.QApplication.clipboard().setText("Panodan gelen yazı ğüş")
    p.yapistir()
    turler = [N.spec_oku(p.doc, a.xref)["tur"] for a in p.doc[0].annots()]
    assert "metin" in turler
    p.degisti = False
    p.close()
