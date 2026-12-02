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
    monkeypatch.setattr(QtWidgets.QMessageBox, "question",
                        staticmethod(lambda *a, **k: QtWidgets.QMessageBox.Yes))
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
    p.alan_islemi("vurgu", 0, pymupdf.Rect(0, 0, 400, 400))
    assert len(list(p.doc[0].annots())) == 1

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
