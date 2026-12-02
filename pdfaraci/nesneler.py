"""Sayfaya eklenen, sonradan taşınabilen ve düzenlenebilen nesneler.

Her nesne bir PDF açıklaması (annotation) olarak saklanır ve kendi ayarlarını
"/PDFAraci" anahtarında JSON olarak taşır. Böylece dosya kapatılıp açılsa da
taşınabilir, yeniden düzenlenebilir. Diğer PDF okuyucular nesneleri normal
görür ve yazdırır.

Koordinatlar: "görsel" = ekranda görünen (döndürülmüş) sayfa koordinatı;
saklanan geometri = döndürülmemiş sayfa koordinatı (PDF'nin kendi düzeni).
"""
import io
import json
import math
import re
import uuid

import pymupdf

from . import yazitipleri

ANAHTAR = "PDFAraci"

KESIKLER = {
    "duz": None,
    "kesikli": (6, 3),
    "uzun": (12, 4),
    "noktali": (1, 2),
    "kesiknokta": (8, 3, 1, 3),
}
KESIK_ADLARI = {"duz": "Düz", "kesikli": "Kesikli", "uzun": "Uzun kesikli",
                "noktali": "Noktalı", "kesiknokta": "Kesik-nokta"}

UCLAR = {
    "yok": pymupdf.PDF_ANNOT_LE_NONE,
    "acik": pymupdf.PDF_ANNOT_LE_OPEN_ARROW,
    "kapali": pymupdf.PDF_ANNOT_LE_CLOSED_ARROW,
    "ters": pymupdf.PDF_ANNOT_LE_R_OPEN_ARROW,
    "terskapali": pymupdf.PDF_ANNOT_LE_R_CLOSED_ARROW,
    "daire": pymupdf.PDF_ANNOT_LE_CIRCLE,
    "kare": pymupdf.PDF_ANNOT_LE_SQUARE,
    "elmas": pymupdf.PDF_ANNOT_LE_DIAMOND,
    "cizgi": pymupdf.PDF_ANNOT_LE_BUTT,
    "egik": pymupdf.PDF_ANNOT_LE_SLASH,
}
UC_ADLARI = {"yok": "Yok", "acik": "Açık ok", "kapali": "Dolu ok", "ters": "Ters ok",
             "terskapali": "Ters dolu ok", "daire": "Daire", "kare": "Kare",
             "elmas": "Elmas", "cizgi": "Dik çizgi", "egik": "Eğik çizgi"}

# Taşınabilen nesne türleri
TASINIR = {"metin", "resim", "cizgi", "dikdortgen", "elips", "kalem", "cokgen", "not"}
AP_TURLERI = {"metin", "resim"}  # görünümü kendimiz ürettiğimiz türler


# --------------------------------------------------------------------------
# Yardımcılar
# --------------------------------------------------------------------------

def _r(rect):
    return [round(v, 3) for v in pymupdf.Rect(rect)]


def _p(pt):
    pt = pymupdf.Point(pt)
    return [round(pt.x, 3), round(pt.y, 3)]


def gorselden(page, x):
    """Görsel koordinatı (nokta ya da dikdörtgen) döndürülmemiş koordinata çevirir."""
    m = page.derotation_matrix
    if isinstance(x, pymupdf.Rect) or (hasattr(x, "__len__") and len(x) == 4):
        r = pymupdf.Rect(x) * m
        r.normalize()
        return r
    return pymupdf.Point(x) * m


def gorsele(page, x):
    m = page.rotation_matrix
    if isinstance(x, pymupdf.Rect) or (hasattr(x, "__len__") and len(x) == 4):
        r = pymupdf.Rect(x) * m
        r.normalize()
        return r
    return pymupdf.Point(x) * m


def _vektor(page, dx, dy):
    m = page.derotation_matrix
    a = pymupdf.Point(dx, dy) * m
    b = pymupdf.Point(0, 0) * m
    return a.x - b.x, a.y - b.y


def spec_oku(doc, xref):
    try:
        tur, deger = doc.xref_get_key(xref, ANAHTAR)
    except Exception:  # noqa: BLE001
        return None
    if tur != "string" or not deger:
        return None
    try:
        return json.loads(deger)
    except ValueError:
        return None


def _spec_yaz(doc, xref, spec):
    doc.xref_set_key(xref, ANAHTAR, pymupdf.get_pdf_str(json.dumps(spec, ensure_ascii=True)))


def _rect_yaz(doc, page, xref, rect):
    pr = pymupdf.Rect(rect) * ~page.transformation_matrix
    pr.normalize()
    doc.xref_set_key(xref, "Rect", "[%g %g %g %g]" % tuple(pr))


def annot_bul(page, xref):
    for a in page.annots() or []:
        if a.xref == xref:
            return a
    return None


def _kesik(ad, kalinlik):
    d = KESIKLER.get(ad or "duz")
    if not d:
        return None
    k = max(1.0, float(kalinlik) * 0.7)
    return [max(1, int(round(v * k))) for v in d]  # PDF açıklamaları tam sayı ister


def _renk(r):
    return tuple(r) if r else None


# --------------------------------------------------------------------------
# Metin kutusu: HTML -> sayfa
# --------------------------------------------------------------------------

def _escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def renk_hex(r):
    return "#%02x%02x%02x" % tuple(int(round(max(0, min(1, v)) * 255)) for v in r)


def duz_metinden_html(metin, aile=None, boyut=12, renk=(0, 0, 0), kalin=False,
                      italik=False, alti=False, ustu=False, hiza="left", arka=None):
    """Düz metni tek biçimli HTML'e çevirir (programla oluşturmak için)."""
    aile = aile or yazitipleri.kayit().varsayilan()
    stil = [f"font-family:'{aile}'", f"font-size:{boyut:g}pt", f"color:{renk_hex(renk)}"]
    if kalin:
        stil.append("font-weight:bold")
    if italik:
        stil.append("font-style:italic")
    dek = [d for d, v in (("underline", alti), ("line-through", ustu)) if v]
    if dek:
        stil.append("text-decoration:" + " ".join(dek))
    if arka:
        stil.append(f"background-color:{renk_hex(arka)}")
    paragraflar = []
    for satir in (metin or "").split("\n"):
        ic = _escape(satir) if satir else "&#160;"
        paragraflar.append(f'<p style="text-align:{hiza}"><span style="{";".join(stil)}">{ic}</span></p>')
    return "".join(paragraflar)


_AILE_RE = re.compile(r"font-family\s*:\s*['\"]?([^;'\"]+)['\"]?")


def _css_ve_arsiv(html, satir=1.2):
    kayit = yazitipleri.kayit()
    aileler = {m.group(1).strip() for m in _AILE_RE.finditer(html)}
    varsayilan = kayit.varsayilan()
    aileler.add(varsayilan)
    arc = pymupdf.Archive()
    kurallar = []
    for i, ad in enumerate(sorted(aileler)):
        aile = kayit.aileler.get(ad)
        if aile is None:
            continue
        for stil, agirlik, bicim in (("r", "normal", "normal"), ("b", "bold", "normal"),
                                     ("i", "normal", "italic"), ("bi", "bold", "italic")):
            yol = aile.dosya(kalin="b" in stil, italik="i" in stil)
            ad_dosya = f"f{i}{stil}.ttf"
            with open(yol, "rb") as f:
                arc.add((f.read(), ad_dosya))
            kurallar.append(
                f"@font-face{{font-family:'{ad}';font-weight:{agirlik};font-style:{bicim};"
                f"src:url({ad_dosya});}}")
    kurallar.append(
        f"body{{margin:0;padding:0;font-family:'{varsayilan}';font-size:12pt;}}"
        f"p{{margin:0;padding:0;white-space:pre-wrap;line-height:{satir};}}")
    return "\n".join(kurallar), arc


def _sutunlar(ic, sayi, aralik):
    sayi = max(1, int(sayi))
    g = (ic.width - aralik * (sayi - 1)) / sayi
    return [pymupdf.Rect(ic.x0 + i * (g + aralik), ic.y0, ic.x0 + i * (g + aralik) + g, ic.y1)
            for i in range(sayi)]


def _olcekle(html, oran):
    return re.sub(r"font-size\s*:\s*([\d.]+)pt",
                  lambda m: f"font-size:{float(m.group(1)) * oran:.2f}pt", html)


def _yerlestir(html, css, arc, w, h, ped, sutun, aralik, ciz=True):
    """Hikâyeyi sütunlara yerleştirir. (pdf baytları | None, taştı mı, kullanılan yükseklik)"""
    story = pymupdf.Story(html, user_css=css, archive=arc)
    ic = pymupdf.Rect(ped, ped, w - ped, h - ped)
    buf = io.BytesIO()
    wr = pymupdf.DocumentWriter(buf) if ciz else None
    dev = wr.begin_page(pymupdf.Rect(0, 0, w, h)) if ciz else None
    more, en_alt = 1, ped
    for c in _sutunlar(ic, sutun, aralik):
        more, filled = story.place(c)
        en_alt = max(en_alt, pymupdf.Rect(filled).y1)
        if ciz:
            story.draw(dev)
        if not more:
            break
    if ciz:
        wr.end_page()
        wr.close()
        return buf.getvalue(), bool(more), en_alt + ped
    return None, bool(more), en_alt + ped


def metin_olc(html, genislik, ped=4, sutun=1, aralik=12, satir=1.2):
    """Verilen genişlikte metnin kaplayacağı yükseklik (tek sütun için)."""
    css, arc = _css_ve_arsiv(html, satir)
    story = pymupdf.Story(html, user_css=css, archive=arc)
    g = (genislik - 2 * ped - aralik * (sutun - 1)) / max(1, sutun)
    _, filled = story.place(pymupdf.Rect(0, 0, max(g, 5), 100000))
    return pymupdf.Rect(filled).y1 / max(1, sutun) + 2 * ped


def metin_sayfasi(spec, w, h):
    """Metin kutusu ayarlarından tek sayfalık PDF üretir.
    Döner: (belge, son yükseklik, taştı mı)"""
    html = spec["html"]
    ped = float(spec.get("ic_bosluk", 4))
    sutun = int(spec.get("sutun", 1))
    aralik = float(spec.get("sutun_bosluk", 12))
    satir = float(spec.get("satir", 1.2))
    tasma = spec.get("tasma", "uzat")
    css, arc = _css_ve_arsiv(html, satir)
    tasti = False
    if spec.get("oto_yukseklik") and sutun == 1:
        _, _, kullanilan = _yerlestir(html, css, arc, w, 100000, ped, 1, aralik, ciz=False)
        h = max(kullanilan, 12)
    veri, tasti, _ = _yerlestir(html, css, arc, w, h, ped, sutun, aralik)
    if tasti and tasma == "uzat":
        for _ in range(40):
            h *= 1.15
            veri, tasti, _ = _yerlestir(html, css, arc, w, h, ped, sutun, aralik)
            if not tasti:
                break
    elif tasti and tasma == "kucult":
        alt, ust = 0.15, 1.0
        en_iyi = None
        for _ in range(10):
            orta = (alt + ust) / 2
            v, t, _ = _yerlestir(_olcekle(html, orta), css, arc, w, h, ped, sutun, aralik)
            if t:
                ust = orta
            else:
                alt, en_iyi = orta, v
        if en_iyi is not None:
            veri, tasti = en_iyi, False
    belge = pymupdf.open("pdf", veri)
    sayfa = belge[0]
    dolgu = _renk(spec.get("dolgu"))
    kenar = _renk(spec.get("kenar"))
    kk = float(spec.get("kenar_kalin", 1)) if kenar else 0
    if dolgu or kenar:
        r = sayfa.rect + (kk / 2, kk / 2, -kk / 2, -kk / 2)
        sayfa.draw_rect(r, color=kenar, fill=dolgu, width=kk,
                        dashes=_dash_str(_kesik(spec.get("kenar_kesik"), kk)),
                        fill_opacity=float(spec.get("dolgu_saydam", 1)),
                        radius=0.08 if spec.get("yuvarlak") else None, overlay=False)
    # sütun ayırıcı
    if sutun > 1 and spec.get("sutun_cizgi"):
        ic = pymupdf.Rect(ped, ped, w - ped, h - ped)
        for c in _sutunlar(ic, sutun, aralik)[:-1]:
            x = c.x1 + aralik / 2
            sayfa.draw_line((x, ic.y0), (x, ic.y1), color=(0.5, 0.5, 0.5), width=0.6)
    try:
        belge.subset_fonts()
    except Exception:  # noqa: BLE001
        pass
    return belge, h, tasti


def _dash_str(d):
    if not d:
        return None
    return "[" + " ".join(f"{v:g}" for v in d) + "] 0"


# --------------------------------------------------------------------------
# Görünümü bizim ürettiğimiz damga nesneleri (metin, resim)
# --------------------------------------------------------------------------

_MATRIS = {0: lambda w, h: (1, 0, 0, 1, 0, 0),
           90: lambda w, h: (0, 1, -1, 0, h, 0),
           180: lambda w, h: (-1, 0, 0, -1, w, h),
           270: lambda w, h: (0, -1, 1, 0, 0, w)}


def _form_olustur(doc, kaynak, rot):
    """Kaynak belgenin ilk sayfasından, verilen açıyla döndürülmüş Form XObject üretir."""
    w, h = kaynak[0].rect.width, kaynak[0].rect.height
    gecici = doc.new_page(width=w, height=h)
    ic = gecici.show_pdf_page(gecici.rect, kaynak, 0)
    doc.delete_page(doc.page_count - 1)
    rot = rot % 360
    bw, bh = (w, h) if rot in (0, 180) else (h, w)
    x = doc.get_new_xref()
    doc.update_object(x, "<< /Type /XObject /Subtype /Form /BBox [0 0 %g %g] "
                         "/Resources << /XObject << /X %d 0 R >> >> >>" % (bw, bh, ic))
    doc.update_stream(x, ("q %g %g %g %g %g %g cm /X Do Q" % _MATRIS[rot](w, h)).encode())
    return x


def _damga_ekle(doc, pno, rect, form_xref, spec):
    page = doc[pno]
    a = page.add_stamp_annot(pymupdf.Rect(rect), stamp=0)
    xr = a.xref
    page = doc[pno]
    _rect_yaz(doc, page, xr, rect)
    doc.xref_set_key(xr, "AP", "<</N %d 0 R>>" % form_xref)
    for k in ("Name", "Contents", "C"):
        doc.xref_set_key(xr, k, "null")
    doc.xref_set_key(xr, "F", "4")
    doc.xref_set_key(xr, "NM", pymupdf.get_pdf_str("pdfaraci-" + uuid.uuid4().hex[:12]))
    _spec_yaz(doc, xr, spec)
    return xr


def _metin_olustur(doc, pno, spec):
    page = doc[pno]
    rot = int(spec.get("rot", page.rotation)) % 360
    U = pymupdf.Rect(spec["rect"])
    w, h = (U.width, U.height) if rot in (0, 180) else (U.height, U.width)
    belge, yeni_h, _ = metin_sayfasi(spec, w, h)
    if abs(yeni_h - h) > 0.5:  # yükseklik değişti: metnin kendi "aşağı" yönünde uzat
        vx, vy = _asagi(rot)
        dh = yeni_h - h
        if vx > 0.5:
            U.x1 += dh
        elif vx < -0.5:
            U.x0 -= dh
        elif vy > 0.5:
            U.y1 += dh
        else:
            U.y0 -= dh
        spec["rect"] = _r(U)
    form = _form_olustur(doc, belge, rot)
    belge.close()
    spec["rot"] = rot
    return _damga_ekle(doc, pno, U, form, spec)


_ASAGI = {}


def _asagi(rot):
    """Verilen açıda, metnin görsel 'aşağı' yönünün döndürülmemiş karşılığı."""
    if rot not in _ASAGI:
        t = pymupdf.open()
        p = t.new_page()
        p.set_rotation(rot)
        _ASAGI[rot] = _vektor(p, 0, 1)
        t.close()
    return _ASAGI[rot]


def _resim_olustur(doc, pno, spec, veri):
    page = doc[pno]
    rot = int(spec.get("rot", page.rotation)) % 360
    U = pymupdf.Rect(spec["rect"])
    w, h = (U.width, U.height) if rot in (0, 180) else (U.height, U.width)
    t = pymupdf.open()
    tp = t.new_page(width=w, height=h)
    tp.insert_image(tp.rect, stream=veri, keep_proportion=bool(spec.get("oran", True)))
    form = _form_olustur(doc, t, rot)
    spec["rot"] = rot
    return _damga_ekle(doc, pno, U, form, spec)


def resim_ekle(doc, pno, gorsel_rect, veri, oran_koru=True):
    page = doc[pno]
    U = gorselden(page, gorsel_rect)
    if oran_koru:  # dikdörtgeni resmin oranına daralt
        pix = pymupdf.Pixmap(veri)
        G = pymupdf.Rect(gorsel_rect)
        oran = pix.width / max(1, pix.height)
        if G.width / max(G.height, 1) > oran:
            yeni_w = G.height * oran
            G = pymupdf.Rect(G.x0 + (G.width - yeni_w) / 2, G.y0, G.x0 + (G.width + yeni_w) / 2, G.y1)
        else:
            yeni_h = G.width / oran
            G = pymupdf.Rect(G.x0, G.y0 + (G.height - yeni_h) / 2, G.x1, G.y0 + (G.height + yeni_h) / 2)
        U = gorselden(page, G)
    return _resim_olustur(doc, pno, {"tur": "resim", "rect": _r(U), "rot": page.rotation}, veri)


def metin_kutusu_ekle(doc, pno, gorsel_rect, html, **ayar):
    """Görsel dikdörtgene metin kutusu ekler, xref döner."""
    page = doc[pno]
    spec = {"tur": "metin", "html": html, "rot": page.rotation,
            "rect": _r(gorselden(page, gorsel_rect))}
    spec.update(ayar)
    return _metin_olustur(doc, pno, spec)


# --------------------------------------------------------------------------
# Yerel PDF açıklamalarıyla çizilen nesneler
# --------------------------------------------------------------------------

def _ortak(annot, spec, dolgu_var=False):
    renk = _renk(spec.get("renk")) or (0, 0, 0)
    dolgu = _renk(spec.get("dolgu")) if dolgu_var else None
    k = float(spec.get("kalinlik", 2))
    annot.set_colors(stroke=renk, fill=dolgu)
    annot.set_border(width=k, dashes=_kesik(spec.get("kesik"), k))
    annot.set_opacity(float(spec.get("saydam", 1)))
    if spec.get("fosforlu"):
        try:
            annot.set_blendmode(pymupdf.PDF_BM_Multiply)
        except Exception:  # noqa: BLE001
            pass
    annot.update()


def _yerel_olustur(doc, pno, spec):
    page = doc[pno]
    tur = spec["tur"]
    if tur == "cizgi":
        a = page.add_line_annot(pymupdf.Point(spec["p1"]), pymupdf.Point(spec["p2"]))
        a.set_line_ends(UCLAR.get(spec.get("uc1", "yok"), 0), UCLAR.get(spec.get("uc2", "yok"), 0))
        _ortak(a, spec, dolgu_var=True if spec.get("dolgu") else False)
        if not spec.get("dolgu"):  # dolu ok uçları çizgi rengiyle dolsun
            a.set_colors(stroke=_renk(spec.get("renk")) or (0, 0, 0),
                         fill=_renk(spec.get("renk")) or (0, 0, 0))
            a.update()
    elif tur == "dikdortgen":
        a = page.add_rect_annot(pymupdf.Rect(spec["rect"]))
        _ortak(a, spec, dolgu_var=True)
    elif tur == "elips":
        a = page.add_circle_annot(pymupdf.Rect(spec["rect"]))
        _ortak(a, spec, dolgu_var=True)
    elif tur == "kalem":
        a = page.add_ink_annot([[tuple(p) for p in s] for s in spec["cizgiler"]])
        _ortak(a, spec)
    elif tur == "cokgen":
        a = page.add_polygon_annot([tuple(p) for p in spec["noktalar"]])
        _ortak(a, spec, dolgu_var=True)
    elif tur == "isaretleme":
        quads = [pymupdf.Rect(r).quad for r in spec["alanlar"]]
        fn = {"vurgu": page.add_highlight_annot, "alt": page.add_underline_annot,
              "ustu": page.add_strikeout_annot, "dalga": page.add_squiggly_annot}[spec["alt"]]
        a = fn(quads)
        a.set_colors(stroke=_renk(spec.get("renk")) or (1, 0.9, 0))
        a.set_opacity(float(spec.get("saydam", 1)))
        a.update()
    elif tur == "not":
        a = page.add_text_annot(pymupdf.Point(spec["nokta"]), spec.get("metin", ""), icon="Note")
        a.set_colors(stroke=_renk(spec.get("renk")) or (1, 0.85, 0))
        a.update()
    else:
        raise ValueError(f"Bilinmeyen nesne türü: {tur}")
    xr = a.xref
    _spec_yaz(doc, xr, spec)
    return xr


def olustur(doc, pno, spec, veri=None):
    tur = spec["tur"]
    if tur == "metin":
        return _metin_olustur(doc, pno, spec)
    if tur == "resim":
        return _resim_olustur(doc, pno, spec, veri)
    return _yerel_olustur(doc, pno, spec)


# Görsel girdiden nesne oluşturucular ------------------------------------------

def cizgi_ekle(doc, pno, g1, g2, **stil):
    page = doc[pno]
    spec = {"tur": "cizgi", "p1": _p(gorselden(page, g1)), "p2": _p(gorselden(page, g2))}
    spec.update(stil)
    return olustur(doc, pno, spec)


def sekil_ekle(doc, pno, tur, gorsel_rect, **stil):
    page = doc[pno]
    spec = {"tur": tur, "rect": _r(gorselden(page, gorsel_rect))}
    spec.update(stil)
    return olustur(doc, pno, spec)


def kalem_ekle(doc, pno, gorsel_cizgiler, **stil):
    page = doc[pno]
    spec = {"tur": "kalem",
            "cizgiler": [[_p(gorselden(page, p)) for p in c] for c in gorsel_cizgiler if len(c) > 1]}
    spec.update(stil)
    return olustur(doc, pno, spec)


def isaret_ekle(doc, pno, alt, gorsel_rect, **stil):
    """✓, ✗ ve ★ işaretleri (vektör çizim)."""
    G = pymupdf.Rect(gorsel_rect)
    x0, y0, w, h = G.x0, G.y0, G.width, G.height
    page = doc[pno]
    if alt == "yildiz":
        cx, cy = x0 + w / 2, y0 + h / 2
        R, r = min(w, h) / 2, min(w, h) / 2 * 0.42
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            rr = R if i % 2 == 0 else r
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        spec = {"tur": "cokgen", "noktalar": [_p(gorselden(page, p)) for p in pts], "alt": "yildiz"}
    else:
        if alt == "tik":
            cizgiler = [[(x0 + 0.05 * w, y0 + 0.55 * h), (x0 + 0.38 * w, y0 + 0.9 * h),
                         (x0 + 0.95 * w, y0 + 0.1 * h)]]
        else:  # carpi
            cizgiler = [[(x0 + 0.1 * w, y0 + 0.1 * h), (x0 + 0.9 * w, y0 + 0.9 * h)],
                        [(x0 + 0.9 * w, y0 + 0.1 * h), (x0 + 0.1 * w, y0 + 0.9 * h)]]
        spec = {"tur": "kalem", "alt": alt,
                "cizgiler": [[_p(gorselden(page, p)) for p in c] for c in cizgiler]}
    spec.update(stil)
    return olustur(doc, pno, spec)


def isaretle(doc, pno, alt, gorsel_rect, renk, saydam=1.0):
    """Fosforlu kalem / altı çizili / üstü çizili / dalgalı: alandaki sözcüklere
    yapışır. Sözcük yoksa alanın kendisi işaretlenir. Satır satır birleştirir."""
    page = doc[pno]
    U = gorselden(page, gorsel_rect)
    kelimeler = [w for w in page.get_text("words") if pymupdf.Rect(w[:4]).intersects(U)]
    if kelimeler:
        satirlar = {}
        for w in kelimeler:
            satirlar.setdefault((w[5], w[6]), pymupdf.Rect(w[:4]))
            satirlar[(w[5], w[6])] |= pymupdf.Rect(w[:4])
        alanlar = [_r(r) for r in satirlar.values()]
    else:
        alanlar = [_r(U)]
    spec = {"tur": "isaretleme", "alt": alt, "alanlar": alanlar, "renk": list(renk),
            "saydam": saydam}
    return olustur(doc, pno, spec)


def not_ekle(doc, pno, gorsel_nokta, metin, renk=(1, 0.85, 0)):
    page = doc[pno]
    spec = {"tur": "not", "nokta": _p(gorselden(page, gorsel_nokta)), "metin": metin,
            "renk": list(renk)}
    return olustur(doc, pno, spec)


# --------------------------------------------------------------------------
# Taşıma, boyutlandırma, güncelleme
# --------------------------------------------------------------------------

def _kaydir(spec, dx, dy):
    s = dict(spec)
    if "rect" in s:
        r = pymupdf.Rect(s["rect"]) + (dx, dy, dx, dy)
        s["rect"] = _r(r)
    for k in ("p1", "p2", "nokta"):
        if k in s:
            s[k] = [s[k][0] + dx, s[k][1] + dy]
    if "cizgiler" in s:
        s["cizgiler"] = [[[x + dx, y + dy] for x, y in c] for c in s["cizgiler"]]
    if "noktalar" in s:
        s["noktalar"] = [[x + dx, y + dy] for x, y in s["noktalar"]]
    if "alanlar" in s:
        s["alanlar"] = [_r(pymupdf.Rect(r) + (dx, dy, dx, dy)) for r in s["alanlar"]]
    return s


def _ap_kopyala(doc, xref):
    t, v = doc.xref_get_key(xref, "AP/N")
    return int(v.split()[0]) if t == "xref" else None


def sil(doc, pno, xref):
    page = doc[pno]
    a = annot_bul(page, xref)
    if a is not None:
        page.delete_annot(a)


def tasi(doc, pno, xref, dx, dy):
    """Görsel (dx, dy) kadar taşır; yeni xref döner (değişebilir)."""
    page = doc[pno]
    ux, uy = _vektor(page, dx, dy)
    spec = spec_oku(doc, xref)
    if spec is None:
        a = annot_bul(page, xref)
        if a is None:
            return xref
        if a.type[0] in (pymupdf.PDF_ANNOT_SQUARE, pymupdf.PDF_ANNOT_CIRCLE,
                         pymupdf.PDF_ANNOT_FREE_TEXT, pymupdf.PDF_ANNOT_TEXT):
            a.set_rect(a.rect + (ux, uy, ux, uy))
            a.update()
            return xref
        raise ValueError("Bu nesne taşınamıyor (başka bir programla eklenmiş).")
    if spec["tur"] not in TASINIR:
        raise ValueError("İşaretlemeler metne bağlıdır, taşınamaz.")
    yeni = _kaydir(spec, ux, uy)
    if spec["tur"] in AP_TURLERI:
        _rect_yaz(doc, page, xref, yeni["rect"])
        _spec_yaz(doc, xref, yeni)
        return xref
    sil(doc, pno, xref)
    return olustur(doc, pno, yeni)


def boyutlandir(doc, pno, xref, gorsel_rect=None, gorsel_uclar=None):
    page = doc[pno]
    spec = spec_oku(doc, xref)
    if spec is None:
        a = annot_bul(page, xref)
        if a is not None and gorsel_rect is not None and a.type[0] in (
                pymupdf.PDF_ANNOT_SQUARE, pymupdf.PDF_ANNOT_CIRCLE, pymupdf.PDF_ANNOT_FREE_TEXT):
            a.set_rect(gorselden(page, gorsel_rect))
            a.update()
        return xref
    s = dict(spec)
    if gorsel_uclar is not None and s["tur"] == "cizgi":
        s["p1"], s["p2"] = _p(gorselden(page, gorsel_uclar[0])), _p(gorselden(page, gorsel_uclar[1]))
    elif gorsel_rect is not None:
        U = gorselden(page, gorsel_rect)
        if s["tur"] in ("kalem", "cokgen"):
            eski = nesne_siniri_u(s)
            s = _olcekle_noktalar(s, eski, U)
        elif "rect" in s:
            s["rect"] = _r(U)
            if s["tur"] == "metin":
                s["oto_yukseklik"] = False
    else:
        return xref
    if s["tur"] == "resim":
        _rect_yaz(doc, page, xref, s["rect"])
        _spec_yaz(doc, xref, s)
        return xref
    sil(doc, pno, xref)
    return olustur(doc, pno, s)


def nesne_siniri_u(spec):
    pts = []
    for c in spec.get("cizgiler", []):
        pts += c
    pts += spec.get("noktalar", [])
    if not pts:
        return pymupdf.Rect(spec.get("rect", (0, 0, 1, 1)))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return pymupdf.Rect(min(xs), min(ys), max(xs), max(ys))


def _olcekle_noktalar(s, eski, yeni):
    sx = yeni.width / max(eski.width, 0.01)
    sy = yeni.height / max(eski.height, 0.01)

    def f(p):
        return [yeni.x0 + (p[0] - eski.x0) * sx, yeni.y0 + (p[1] - eski.y0) * sy]
    if "cizgiler" in s:
        s["cizgiler"] = [[f(p) for p in c] for c in s["cizgiler"]]
    if "noktalar" in s:
        s["noktalar"] = [f(p) for p in s["noktalar"]]
    return s


def guncelle(doc, pno, xref, **degisiklik):
    """Nesnenin ayarlarını değiştirir (renk, kalınlık, html…); yeni xref döner."""
    spec = spec_oku(doc, xref)
    if spec is None:
        page = doc[pno]
        a = annot_bul(page, xref)
        if a is not None and "renk" in degisiklik:
            a.set_colors(stroke=degisiklik["renk"])
            a.update()
        return xref
    spec.update(degisiklik)
    if spec["tur"] == "resim":
        _spec_yaz(doc, xref, spec)
        return xref
    sil(doc, pno, xref)
    return olustur(doc, pno, spec)


def cogalt(doc, pno, xref, dx=14, dy=14):
    spec = spec_oku(doc, xref)
    if spec is None:
        raise ValueError("Bu nesne çoğaltılamıyor.")
    page = doc[pno]
    ux, uy = _vektor(page, dx, dy)
    yeni = _kaydir(spec, ux, uy)
    if spec["tur"] in AP_TURLERI:
        form = _ap_kopyala(doc, xref)
        return _damga_ekle(doc, pno, pymupdf.Rect(yeni["rect"]), form, yeni)
    return olustur(doc, pno, yeni)


def one_getir(doc, pno, xref):
    """Nesneyi en üste taşır (yeniden oluşturarak)."""
    spec = spec_oku(doc, xref)
    if spec is None:
        return xref
    if spec["tur"] in AP_TURLERI:
        form = _ap_kopyala(doc, xref)
        page = doc[pno]
        r = annot_bul(page, xref).rect
        sil(doc, pno, xref)
        return _damga_ekle(doc, pno, r, form, spec)
    sil(doc, pno, xref)
    return olustur(doc, pno, spec)


def gorsel_sinir(doc, pno, xref):
    page = doc[pno]
    a = annot_bul(page, xref)
    if a is None:
        return None
    return gorsele(page, a.rect)


def cizgi_uclari(doc, pno, xref):
    spec = spec_oku(doc, xref)
    if not spec or spec["tur"] != "cizgi":
        return None
    page = doc[pno]
    return gorsele(page, pymupdf.Point(spec["p1"])), gorsele(page, pymupdf.Point(spec["p2"]))


def noktadaki(doc, pno, gorsel_nokta, tolerans=4):
    """Görsel noktadaki en üstteki nesnenin xref'i (yoksa None)."""
    page = doc[pno]
    p = gorselden(page, gorsel_nokta)
    secilen = None
    for a in page.annots() or []:
        r = a.rect + (-tolerans, -tolerans, tolerans, tolerans)
        if p in r:
            secilen = a.xref  # sonraki (üstteki) kazanır
    return secilen


def tur_adi(doc, pno, xref):
    spec = spec_oku(doc, xref)
    adlar = {"metin": "Metin kutusu", "resim": "Resim", "cizgi": "Çizgi / ok",
             "dikdortgen": "Dikdörtgen", "elips": "Daire / elips", "kalem": "Çizim",
             "cokgen": "Şekil", "isaretleme": "İşaretleme", "not": "Not"}
    if spec:
        return adlar.get(spec["tur"], spec["tur"])
    page = doc[pno]
    a = annot_bul(page, xref)
    return a.type[1] if a else "?"


# --------------------------------------------------------------------------
# Mevcut metni taşınabilir metin kutusuna çevirme
# --------------------------------------------------------------------------

def _yakin_aile(font_adi):
    k = yazitipleri.kayit()
    f = (font_adi or "").lower()
    adaylar = []
    if any(s in f for s in ("times", "serif", "roman", "georgia", "garamond", "minion", "cambria")):
        adaylar = ["Times New Roman", "Liberation Serif", "Crimson Text"]
    elif any(s in f for s in ("courier", "mono", "consol")):
        adaylar = ["Courier New", "Consolas", "Ubuntu"]
    elif "calibri" in f:
        adaylar = ["Calibri", "PT Sans"]
    elif "verdana" in f:
        adaylar = ["Verdana", "PT Sans"]
    elif "tahoma" in f:
        adaylar = ["Tahoma", "PT Sans"]
    adaylar += ["Arial", "Liberation Sans", "PT Sans"]
    for a in adaylar:
        if a in k.aileler:
            return a
    return k.varsayilan()


def alan_metnini_html(page, gorsel_rect):
    """Alandaki metni biçimiyle (boyut, kalın, italik, renk) HTML'e çevirir.
    Döner: (html, görsel sınır dikdörtgeni) ya da (None, None)."""
    U = gorselden(page, gorsel_rect)
    d = page.get_text("dict", clip=U, flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    paragraflar, sinir = [], None
    for blok in d.get("blocks", []):
        for satir in blok.get("lines", []):
            parcalar = []
            for sp in satir.get("spans", []):
                if not sp["text"].strip() and not parcalar:
                    continue
                r = pymupdf.Rect(sp["bbox"])
                sinir = r if sinir is None else sinir | r
                c = sp["color"]
                renk = ((c >> 16) & 255) / 255, ((c >> 8) & 255) / 255, (c & 255) / 255
                stil = [f"font-family:'{_yakin_aile(sp['font'])}'",
                        f"font-size:{round(sp['size'], 1):g}pt", f"color:{renk_hex(renk)}"]
                if sp["flags"] & 16 or "bold" in sp["font"].lower():
                    stil.append("font-weight:bold")
                if sp["flags"] & 2 or "italic" in sp["font"].lower() or "oblique" in sp["font"].lower():
                    stil.append("font-style:italic")
                parcalar.append(f'<span style="{";".join(stil)}">{_escape(sp["text"])}</span>')
            if parcalar:
                paragraflar.append('<p style="text-align:left">' + "".join(parcalar) + "</p>")
    if not paragraflar:
        return None, None
    return "".join(paragraflar), gorsele(page, sinir)


def metni_nesneye_cevir(doc, pno, gorsel_rect):
    """Alandaki metni siler ve aynı yere taşınabilir metin kutusu koyar."""
    page = doc[pno]
    html, sinir = alan_metnini_html(page, gorsel_rect)
    if html is None:
        return None
    U = gorselden(page, sinir)
    page.add_redact_annot(U, fill=False)
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                          graphics=getattr(pymupdf, "PDF_REDACT_LINE_ART_NONE", 0))
    G = pymupdf.Rect(sinir) + (-2, -2, 30, 2)
    return metin_kutusu_ekle(doc, pno, G, html, ic_bosluk=2, oto_yukseklik=True)
