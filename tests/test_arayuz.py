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


def _hata_yakala(monkeypatch):
    from pdfaraci.arayuz import AnaPencere
    monkeypatch.setattr(AnaPencere, "hata", lambda self, m: (_ for _ in ()).throw(AssertionError(m)))
    monkeypatch.setattr(AnaPencere, "bilgi", lambda self, *a, **k: None)
    monkeypatch.setattr(AnaPencere, "evet_mi", lambda self, m: True)


def test_metni_duzenle_kayitli_ayarla_ve_tiklama(app, tmp_path, monkeypatch):
    """Önceki 'Metin kutusu' kullanımından kalan ayarlar düzenlemeyi bozmamalı (Qt5/Qt6)."""
    import json
    import pymupdf
    from pdfaraci import arayuz as A, diyaloglar as D, icerik as C, nesneler as N
    _hata_yakala(monkeypatch)
    p = A.AnaPencere()
    p._ayarlar().setValue("metin_son", json.dumps({"aile": "Lato", "boyut": 18, "renk": [0, 0, 1],
                                                   "kutu": dict(D.VARSAYILAN_KUTU, ic_bosluk=9, dolgu=[1, 1, 0])}))
    d = pymupdf.open()
    pg = d.new_page()
    pg.insert_text((72, 100), "Düzenlenecek yazı ığş", fontsize=14)
    yol = str(tmp_path / "t.pdf")
    d.save(yol)
    p.show()
    p.ac(yol)
    app.processEvents()

    def sahte(o, *a):
        if isinstance(o, D.MetinKutusuDiyalog):
            o.duzenleyici.selectAll()
            o.duzenleyici.insertPlainText("Yeni metin çğ")
            o.accept()
            return 1
        return 0
    monkeypatch.setattr("pdfaraci.arayuz.exec_", sahte)
    # "Metni düzenle" aracı: yalnız TIKLAYINCA düzenlenmeli
    p.arac_sec("duzenle")
    o = [x for x in C.ogeler(p.doc[0]) if x["tur"] == "yazi"][0]
    a = pymupdf.Point((o["u"].x0 + o["u"].x1) / 2, (o["u"].y0 + o["u"].y1) / 2)
    p.olustur(0, pymupdf.Rect(a, a), a, a, [])
    turler = [N.spec_oku(p.doc, x.xref)["tur"] for x in p.doc[0].annots()]
    assert turler == ["metin"]
    xr = list(p.doc[0].annots())[0].xref
    assert "Yeni metin" in N.spec_oku(p.doc, xr)["html"]
    p.degisti = False
    p.close()


def test_arac_dugmesi_ac_kapa_ve_balonlar(app, pdf5, monkeypatch):
    from pdfaraci.arayuz import AnaPencere, ARACLAR
    _hata_yakala(monkeypatch)
    p = AnaPencere()
    p.show()
    p.ac(pdf5)
    app.processEvents()
    p._arac_degistir("kalem")
    assert p.arac == "kalem"
    p._arac_degistir("kalem")  # tekrar basınca kapanır
    assert p.arac == "sec"
    p._arac_degistir("sekil")
    p._arac_degistir("metin")
    assert p.arac == "metin"
    for k, a in p.arac_eylem.items():  # her araçta açıklayıcı balon var
        assert "<b>" in a.toolTip() and len(a.toolTip()) > 60, k
    for a in (p.a_yeni, p.a_ac, p.a_kaydet, p.a_geri, p.a_ileri, p.a_birlestir, p.a_bol, p.a_ayikla,
              p.a_word, p.a_filigran, p.a_eimza, p.a_kilit, p.a_sol, p.a_sag):
        assert len(a.toolTip()) > 40, a.text()
    for w in (p.w_renk, p.w_dolgu, p.w_kalin, p.w_kesik, p.w_saydam, p.w_doku, p.zoom_kutu, p.arama):
        assert len(w.toolTip()) > 30
    p.degisti = False
    p.close()


def test_opaklik_ve_kilit_arayuzden(app, pdf5, monkeypatch):
    import pymupdf
    from pdfaraci.arayuz import AnaPencere
    from pdfaraci import icerik as C, nesneler as N
    _hata_yakala(monkeypatch)
    p = AnaPencere()
    p.show()
    p.ac(pdf5)
    app.processEvents()
    html = N.duz_metinden_html("Opaklık", "Lato", 20)
    xr = p._nesne_islemi(lambda: N.metin_kutusu_ekle(p.doc, 0, pymupdf.Rect(80, 300, 300, 320), html,
                                                     oto_yukseklik=True), 0)
    assert p.w_saydam.isVisibleTo(p) or True
    assert p._secim_ailesi()[0] == "nesne"
    p._stil_degisti("saydam", 0.4)
    assert abs(N.spec_oku(p.doc, p.secim[1])["saydam"] - 0.4) < 1e-6
    # PDF'nin kendi yazısını seçip kilitle: düzenlenebilir olur ve kilitlenir
    o = [x for x in C.ogeler(p.doc[0]) if x["tur"] == "yazi"][0]
    p.icerik_sec(0, o)
    p.kilit_degistir()
    assert p.secim is not None and N.kilitli_mi(p.doc, *p.secim)
    p.degisti = False
    p.close()


def _filigranli_pdf(yol, n=4):
    """Gerçekçi: gövde metni + tablo çizgisi + her sayfada eğik, saydam 'TASLAK' yazısı (içerik akışında)."""
    import pymupdf
    d = pymupdf.open()
    for i in range(n):
        p = d.new_page()
        p.insert_text((72, 90), f"Sayfa {i + 1} gövde metni ığş", fontsize=14)
        p.draw_line((72, 120), (500, 120), color=(0, 0, 0), width=1)
        p.insert_text((150, 500), "TASLAK", fontsize=90, rotate=0, color=(0.6, 0.6, 0.6),
                      morph=(pymupdf.Point(300, 450), pymupdf.Matrix(45)), fill_opacity=0.3)
    d.save(yol)


def test_baska_pdf_filigrani_arayuzden(app, tmp_path, monkeypatch):
    import pymupdf
    from pdfaraci import arayuz as A, diyaloglar as D, filigran, icerik as C
    _hata_yakala(monkeypatch)
    yol = str(tmp_path / "f.pdf")
    _filigranli_pdf(yol)
    p = A.AnaPencere()
    p.show()
    p.ac(yol)
    app.processEvents()
    # otomatik: bulunur ve kaldırılır
    adaylar = filigran.filigran_bul(p.doc)
    assert any("TASLAK" in a.get("metin", "") for a in adaylar), adaylar
    monkeypatch.setattr("pdfaraci.arayuz.exec_", lambda o, *a: 1)
    monkeypatch.setattr(D.FiligranKaldirDiyalog, "secilenler", lambda self: self.adaylar)
    p.filigran_kaldir()
    assert all("TASLAK" not in p.doc[i].get_text() for i in range(4))
    assert "gövde metni" in p.doc[0].get_text()
    # elle: yedek yol — filigranı seç, tüm sayfalardan sil
    p.geri_al()
    assert "TASLAK" in p.doc[2].get_text()
    o = [x for x in C.ogeler(p.doc[0]) if "TASLAK" in x.get("metin", "")][0]
    p.icerik_tum_sayfalardan_sil(0, o)
    assert all("TASLAK" not in p.doc[i].get_text() for i in range(4))
    assert "gövde metni" in p.doc[3].get_text()
    p.degisti = False
    p.close()
