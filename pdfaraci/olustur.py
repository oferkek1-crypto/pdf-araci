"""Yeni PDF oluşturma: sayfa boyutu, yön, sütun düzeni, şablon ve akan metin."""
import io

import pymupdf

from . import nesneler as N

MM = 72 / 25.4

BOYUTLAR = {
    "A4": (210, 297), "A5": (148, 210), "A3": (297, 420),
    "B5": (176, 250), "Letter": (215.9, 279.4), "Legal": (215.9, 355.6),
}
SABLONLAR = {"bos": "Boş", "cizgili": "Çizgili (defter)", "kareli": "Kareli",
             "noktali": "Noktalı", "cift": "Çift çizgili (yazı)"}


def sayfa_olcusu(boyut="A4", yatay=False):
    w, h = BOYUTLAR.get(boyut, BOYUTLAR["A4"])
    w, h = w * MM, h * MM
    return (h, w) if yatay else (w, h)


def sutun_kutulari(w, h, kenar_mm=20, sutun=1, aralik_mm=8, ust_ek=0):
    k, a = kenar_mm * MM, aralik_mm * MM
    ic = pymupdf.Rect(k, k + ust_ek, w - k, h - k)
    return N._sutunlar(ic, sutun, a)


def _sablon_ciz(page, sablon, alan, aralik_mm=8):
    a = aralik_mm * MM
    renk = (0.72, 0.8, 0.9)
    if sablon == "cizgili":
        y = alan.y0 + a
        while y <= alan.y1:
            page.draw_line((alan.x0, y), (alan.x1, y), color=renk, width=0.5)
            y += a
    elif sablon == "cift":
        y = alan.y0 + a
        while y + a / 2 <= alan.y1:
            page.draw_line((alan.x0, y), (alan.x1, y), color=renk, width=0.5)
            page.draw_line((alan.x0, y + a / 2), (alan.x1, y + a / 2), color=renk, width=0.3,
                           dashes="[2 2] 0")
            y += a * 1.6
    elif sablon == "kareli":
        x = alan.x0
        while x <= alan.x1 + 0.1:
            page.draw_line((x, alan.y0), (x, alan.y1), color=renk, width=0.35)
            x += a / 1.6
        y = alan.y0
        while y <= alan.y1 + 0.1:
            page.draw_line((alan.x0, y), (alan.x1, y), color=renk, width=0.35)
            y += a / 1.6
    elif sablon == "noktali":
        y = alan.y0
        while y <= alan.y1:
            x = alan.x0
            while x <= alan.x1:
                page.draw_circle((x, y), 0.6, color=None, fill=(0.6, 0.65, 0.7))
                x += a / 1.6
            y += a / 1.6


def _ust_bilgi(page, k, alanlar):
    """'Ad Soyad: ……  Tarih: ……' gibi doldurulacak satır."""
    from . import yazitipleri
    w = page.rect.width
    y = k + 14
    aile = yazitipleri.kayit().aile(yazitipleri.kayit().varsayilan())
    page.insert_font(fontname="trust", fontfile=aile.dosya())
    olcer = pymupdf.Font(fontfile=aile.dosya())
    x = k
    bolum = (w - 2 * k) / max(1, len(alanlar))
    for ad in alanlar:
        page.insert_text((x, y), ad + ":", fontsize=10, fontname="trust", color=(0.25, 0.25, 0.25))
        tl = olcer.text_length(ad + ":", fontsize=10)
        page.draw_line((x + tl + 4, y + 2), (x + bolum - 12, y + 2), color=(0.5, 0.5, 0.5),
                       width=0.5, dashes="[1 2] 0")
        x += bolum
    return 26


def yeni_pdf(boyut="A4", yatay=False, sayfa_sayisi=1, kenar_mm=20, sutun=1, aralik_mm=8,
             ayirici="yok", sablon="bos", satir_mm=8, ust_bilgi=None, html=None,
             satir_araligi=1.3):
    """Yeni PDF belgesi döndürür. html verilirse metin sütunlara ve sayfalara akar."""
    w, h = sayfa_olcusu(boyut, yatay)
    k = kenar_mm * MM
    ust_ek = 30 if ust_bilgi else 0
    kolonlar = sutun_kutulari(w, h, kenar_mm, sutun, aralik_mm, ust_ek)

    if html:
        css, arc = N._css_ve_arsiv(html, satir_araligi)
        story = pymupdf.Story(html, user_css=css, archive=arc)
        buf = io.BytesIO()
        wr = pymupdf.DocumentWriter(buf)
        more, n = 1, 0
        while more or n < sayfa_sayisi:
            dev = wr.begin_page(pymupdf.Rect(0, 0, w, h))
            for c in kolonlar:
                if not more:
                    break
                more, _ = story.place(c)
                story.draw(dev)
            wr.end_page()
            n += 1
            if n > 500:
                break
        wr.close()
        doc = pymupdf.open("pdf", buf.getvalue())
    else:
        doc = pymupdf.open()
        for _ in range(max(1, sayfa_sayisi)):
            doc.new_page(width=w, height=h)

    for page in doc:
        if sablon != "bos":
            for c in kolonlar:
                # şablonu içeriğin altına çizmek için ayrı bir katmanda (arka plan)
                _sablon_arka(page, sablon, c, satir_mm)
        if ust_bilgi:
            _ust_bilgi(page, k, ust_bilgi)
        if sutun > 1 and ayirici != "yok":
            for c in kolonlar[:-1]:
                x = c.x1 + aralik_mm * MM / 2
                page.draw_line((x, kolonlar[0].y0), (x, kolonlar[0].y1), color=(0.55, 0.55, 0.55),
                               width=0.6, dashes="[4 3] 0" if ayirici == "kesikli" else None)
    from . import ligatur
    ligatur.duzelt(doc)
    try:
        doc.subset_fonts()
    except Exception:  # noqa: BLE001
        pass
    return doc


def _sablon_arka(page, sablon, alan, satir_mm):
    """Şablon çizgilerini metnin arkasına koyar."""
    t = pymupdf.open()
    tp = t.new_page(width=page.rect.width, height=page.rect.height)
    _sablon_ciz(tp, sablon, alan, satir_mm)
    page.show_pdf_page(page.rect, t, 0, overlay=False)
