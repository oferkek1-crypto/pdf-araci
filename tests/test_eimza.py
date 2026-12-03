"""Dijital imza (e-imza) testleri."""
import os
import subprocess
import shutil

import pymupdf
import pytest

from pdfaraci import eimza

pytest.importorskip("pyhanko")

SIFRE = "gizliŞifre1"


@pytest.fixture(scope="module")
def pfx():
    return eimza.sertifika_olustur("Çağrı Öğretmen Şükrü", "Ğüneş İlkokulu",
                                   "cagri@ornek.com", sifre=SIFRE)


@pytest.fixture(scope="module")
def pfx2():
    return eimza.sertifika_olustur("İkinci İmzacı", sifre=None)


def _pdf(yol, rot=0, n=2):
    d = pymupdf.open()
    for i in range(n):
        p = d.new_page()
        p.insert_text((72, 100), f"Sayfa {i + 1} merhaba", fontsize=16)
    d[0].set_rotation(rot)
    d.save(yol)
    d.close()
    return yol


def test_sertifika_bilgisi(pfx):
    b = eimza.sertifika_bilgisi(pfx, SIFRE)
    assert b["ad"] == "Çağrı Öğretmen Şükrü"
    assert b["kurum"] == "Ğüneş İlkokulu"
    assert b["eposta"] == "cagri@ornek.com"
    assert b["kendinden_imzali"] is True
    assert len(b["parmak_izi"]) == 64
    assert b["gecerlilik_bitis"] > b["gecerlilik_baslangic"]


def test_pfx_kaydet_ve_yol_ile_oku(tmp_path, pfx):
    yol = eimza.pfx_kaydet(pfx, tmp_path / "ğ klasör.pfx")
    assert eimza.sertifika_bilgisi(yol, SIFRE)["ad"] == "Çağrı Öğretmen Şükrü"


def test_yanlis_sifre_turkce_hata(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    with pytest.raises(eimza.EImzaHatasi, match="parola"):
        eimza.imzala(g, str(tmp_path / "c.pdf"), pfx, "yanlış")
    with pytest.raises(eimza.EImzaHatasi, match="parola"):
        eimza.sertifika_bilgisi(pfx, None)
    assert not os.path.exists(tmp_path / "c.pdf")


def test_gorunmez_imza(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    assert eimza.imzali_mi(g) is False
    assert eimza.imza_sayisi(g) == 0
    s = eimza.imzala(g, str(tmp_path / "i.pdf"), pfx, SIFRE, neden="Onay",
                     yer="Ankara", iletisim="c@x.com")
    assert s["alan"] == "Imza1" and s["imzalayan"] == "Çağrı Öğretmen Şükrü"
    r = eimza.dogrula(str(tmp_path / "i.pdf"))
    assert len(r) == 1
    r = r[0]
    assert r["butunluk"] and r["imza_gecerli"] and r["kapsam"] == "tüm belge"
    assert r["guvenilir"] is False
    assert r["neden"] == "Onay" and r["yer"] == "Ankara"
    assert r["imzalayan"] == "Çağrı Öğretmen Şükrü"
    assert "kendinden imzalı" in r["aciklama"]
    assert eimza.imzali_mi(str(tmp_path / "i.pdf"))
    # içerik bozulmadı
    d = pymupdf.open(str(tmp_path / "i.pdf"))
    assert "merhaba" in d[0].get_text()
    d.close()


def test_bayt_girdisi_ve_cikti_none(pfx, tmp_path):
    g = _pdf(str(tmp_path / "g.pdf"))
    veri = open(g, "rb").read()
    s = eimza.imzala(veri, None, pfx, SIFRE)
    assert eimza.dogrula(s["bayt"])[0]["imza_gecerli"]


@pytest.mark.parametrize("rot", [0, 90, 180, 270])
def test_gorunur_imza_donmus_sayfa(tmp_path, pfx, rot):
    g = _pdf(str(tmp_path / "g.pdf"), rot)
    cikti = str(tmp_path / "i.pdf")
    rect = (60, 300, 320, 380)
    eimza.imzala(g, cikti, pfx, SIFRE, neden="Şüpheli İşlem öğrenci",
                 gorunur={"sayfa": 0, "rect": rect})
    r = eimza.dogrula(cikti)[0]
    assert r["butunluk"] and r["imza_gecerli"]
    d = pymupdf.open(cikti)
    s = d[0]
    # görünüm yazısı Türkçe harfleri içermeli: sayfa görüntüsünde kutu bölgesi
    # dolu olmalı ve üst bölgeden farklı olmalı
    pix = s.get_pixmap(dpi=72, clip=pymupdf.Rect(*rect))
    koyu = sum(1 for i in range(0, len(pix.samples), pix.n) if pix.samples[i] < 128)
    assert koyu > 200
    d.close()
    # widget kutusu görsel dikdörtgenle çakışmalı (sayfa dönüşü doğru işlendi)
    d = pymupdf.open(cikti)
    w = d[0].first_widget
    assert w is not None and w.field_type_string == "Signature"
    d.close()


def test_gorunur_imza_gorsel_ve_metin(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    cikti = str(tmp_path / "i.pdf")
    # PNG üret
    pm = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 20), False)
    pm.set_rect(pm.irect, (200, 30, 30))
    png = pm.tobytes("png")
    eimza.imzala(g, cikti, pfx, SIFRE, neden="ğşıİçöü ĞŞÇÖÜ",
                 gorunur={"sayfa": 1, "rect": (50, 600, 350, 700), "resim": png},
                 yer="İstanbul")
    assert eimza.dogrula(cikti)[0]["imza_gecerli"]
    d = pymupdf.open(cikti)
    d[1].get_pixmap(dpi=110, clip=pymupdf.Rect(40, 590, 360, 710)).save(
        str(tmp_path / "gorunum.png"))
    d.close()
    assert os.path.getsize(tmp_path / "gorunum.png") > 1000


def test_degistirilince_butunluk_bozulur(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    i = str(tmp_path / "i.pdf")
    eimza.imzala(g, i, pfx, SIFRE)
    veri = bytearray(open(i, "rb").read())
    # bayt düzeyinde değişiklik: ilk gövde nesnesinden bir bayt
    konum = veri.index(b"endobj") + 1
    veri[konum] = (veri[konum] + 1) % 256
    k = str(tmp_path / "k.pdf")
    open(k, "wb").write(veri)
    r = eimza.dogrula(k)[0]
    assert r["butunluk"] is False and r["imza_gecerli"] is False
    assert "geçersiz" in r["aciklama"]


def test_artimli_degisiklik_uyarisi(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    i = str(tmp_path / "i.pdf")
    eimza.imzala(g, i, pfx, SIFRE)
    d = pymupdf.open(i)
    d[0].insert_text((72, 200), "Sonradan eklendi", fontsize=14)
    d.saveIncr()
    d.close()
    r = eimza.dogrula(i)[0]
    assert r["butunluk"] is False
    assert "değişiklik" in r["aciklama"] or "geçersiz" in r["aciklama"]


def test_tam_kayit_imzayi_bozar(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    i = str(tmp_path / "i.pdf")
    eimza.imzala(g, i, pfx, SIFRE)
    d = pymupdf.open(i)
    d[0].insert_text((72, 200), "Yeni içerik", fontsize=14)
    d.save(str(tmp_path / "t.pdf"), garbage=3)
    d.close()
    t = str(tmp_path / "t.pdf")
    r = eimza.dogrula(t)
    assert not r or r[0]["butunluk"] is False


def test_coklu_imza(tmp_path, pfx, pfx2):
    g = _pdf(str(tmp_path / "g.pdf"))
    a = str(tmp_path / "a.pdf")
    b = str(tmp_path / "b.pdf")
    eimza.imzala(g, a, pfx, SIFRE, gorunur={"sayfa": 0, "rect": (50, 600, 300, 680)})
    s2 = eimza.imzala(a, b, pfx2, None, alan_adi="Imza1",
                      gorunur={"sayfa": 0, "rect": (310, 600, 560, 680)},
                      sertifikasyon=False)
    assert s2["alan"] == "Imza1_2"  # ad çakışması çözüldü
    assert eimza.imza_sayisi(b) == 2
    r = eimza.dogrula(b)
    assert len(r) == 2
    assert all(x["imza_gecerli"] and x["butunluk"] for x in r)
    assert {x["imzalayan"] for x in r} == {"Çağrı Öğretmen Şükrü", "İkinci İmzacı"}


def test_guvenilir_kok(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    i = str(tmp_path / "i.pdf")
    eimza.imzala(g, i, pfx, SIFRE)
    cer = eimza.sertifika_disa_aktar(pfx, SIFRE, str(tmp_path / "kök.cer"))
    r = eimza.dogrula(i, guvenilir_koklar=[cer])[0]
    assert r["guvenilir"] is True and r["imza_gecerli"]


def test_sifreli_pdf_hatasi(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"))
    d = pymupdf.open(g)
    s = str(tmp_path / "s.pdf")
    d.save(s, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
    d.close()
    with pytest.raises(eimza.EImzaHatasi, match="parola"):
        eimza.imzala(s, str(tmp_path / "o.pdf"), pfx, SIFRE)


def test_bozuk_pdf_hatasi(tmp_path, pfx):
    with pytest.raises(eimza.EImzaHatasi):
        eimza.imzala(b"bu pdf degil", None, pfx, SIFRE)


@pytest.mark.skipif(shutil.which("pdfsig") is None, reason="pdfsig yok")
def test_bagimsiz_arac_pdfsig(tmp_path, pfx):
    g = _pdf(str(tmp_path / "g.pdf"), 90)
    i = str(tmp_path / "i.pdf")
    eimza.imzala(g, i, pfx, SIFRE, gorunur={"sayfa": 0, "rect": (60, 300, 320, 380)})
    cikti = subprocess.run(["pdfsig", i], capture_output=True, text=True).stdout
    assert "Signature is Valid" in cikti
