"""Calibri benzeri yazı tiplerinde birleşik harfler (ti, tı, fi, ff) doğru kopyalanmalı."""
import os

import pymupdf
import pytest

from pdfaraci import ligatur, nesneler as N, yazitipleri as Y

ADAYLAR = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "calibri.ttf"),
           "/usr/share/fonts/truetype/crosextra/Carlito-Regular.ttf"]
FONT = next((y for y in ADAYLAR if os.path.isfile(y)), None)
METIN = "metin Satır tıp fit ofis kaffe Stt"


@pytest.mark.skipif(FONT is None, reason="Calibri/Carlito yok")
def test_ligatur_duzeltme():
    arc = pymupdf.Archive()
    arc.add((open(FONT, "rb").read(), "c.ttf"))
    css = "@font-face{font-family:C;src:url(c.ttf);} body{font-family:C;font-size:20pt}"
    d = pymupdf.open()
    p = d.new_page()
    p.insert_htmlbox(p.rect, f"<p>{METIN}</p>", css=css, archive=arc)
    ligatur.duzelt(d)
    d.subset_fonts()
    d = pymupdf.open("pdf", d.tobytes())
    assert d[0].get_text().strip() == METIN
    assert d[0].search_for("metin")


@pytest.mark.skipif(FONT is None, reason="Calibri/Carlito yok")
def test_metin_kutusu_ligatur(monkeypatch):
    k = Y.kayit()
    k.aileler["LigTest"] = Y.Aile("LigTest", {"r": FONT}, "Eklenen")
    try:
        d = pymupdf.open()
        d.new_page()
        x = N.metin_kutusu_ekle(d, 0, pymupdf.Rect(50, 50, 500, 70), N.duz_metinden_html(METIN, "LigTest", 14),
                                oto_yukseklik=True)
        e = pymupdf.open("pdf", d.tobytes())
        e.bake()
        assert METIN in e[0].get_text()
    finally:
        del k.aileler["LigTest"]
