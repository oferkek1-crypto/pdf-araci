"""PDF sayfasının kendi içeriğindeki nesneleri (çizimler, resimler, yazılar) tanır ve
istenince taşınabilir, düzenlenebilir Pedefe nesnelerine çevirir.

Çevirme hassastır: yalnız hedef öğe sayfa içeriğinden silinir (redaksiyon:
çizim için "tamamen kapsananı sil", yazı ve resimlere dokunmadan). Aynı alana
tamamen sığan başka çizimler de silinirse onlar da ayrı nesne olarak, özgün
sıralarıyla yeniden oluşturulur. Dolu bir şeklin üstündeki yazılar da kutuya
çevrilir; böylece şekil yazının üstüne çıkıp onu örtmez.
"""
import contextlib

import pymupdf

from . import nesneler as N

GORUNMEZ_ESIK = 0.5  # pt


def _imza(dr):
    """Bir çizimi önce/sonra karşılaştırmak için kimlik."""
    r = dr["rect"]
    return (round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1), dr.get("type"),
            tuple(it[0] for it in dr["items"]), dr.get("color"), dr.get("fill"))


def _cizim_kutusu(dr):
    r = pymupdf.Rect(dr["rect"])
    w = float(dr.get("width") or 0) if "s" in (dr.get("type") or "") else 0
    return r + (-w / 2 - 0.6, -w / 2 - 0.6, w / 2 + 0.6, w / 2 + 0.6)


@contextlib.contextmanager
def yalniz_icerik(page):
    """Açıklamaları (Pedefe nesneleri dahil) geçici olarak gizler; böylece çizim, resim ve yazı
    listeleri yalnız sayfanın kendi içeriğini verir."""
    doc = page.parent
    eski = []
    for a in page.annots() or []:
        try:
            t, v = doc.xref_get_key(a.xref, "F")
            f = int(v) if t == "int" else 0
        except Exception:  # noqa: BLE001
            f = 0
        eski.append((a.xref, t, v, f))
    for xr, _, _, f in eski:
        doc.xref_set_key(xr, "F", str(f | 2))
    try:
        yield
    finally:
        for xr, t, v, f in eski:
            try:
                doc.xref_set_key(xr, "F", v if t == "int" else "null")
            except Exception:  # noqa: BLE001
                pass


def ogeler(page):
    """Sayfadaki içerik öğeleri: [{"tur", "u" (döndürülmemiş dikdörtgen), "sira", ...}]"""
    with yalniz_icerik(page):
        return _ogeler(page)


def _ogeler(page):
    sonuc = []
    for dr in page.get_drawings():
        r = _cizim_kutusu(dr)
        if r.is_empty or (r.width < GORUNMEZ_ESIK and r.height < GORUNMEZ_ESIK):
            continue
        if not dr.get("color") and not dr.get("fill"):
            continue
        sonuc.append({"tur": "cizim", "u": r, "sira": dr["seqno"], "cizim": dr})
    for info in page.get_image_info(xrefs=True):
        r = pymupdf.Rect(info["bbox"])
        if r.is_empty:
            continue
        sonuc.append({"tur": "resim", "u": r, "sira": None, "xref": info.get("xref", 0),
                      "bilgi": info})
    d = page.get_text("dict")
    for blok in d.get("blocks", []):
        if blok.get("type") != 0:
            continue
        for satir in blok.get("lines", []):
            metin = "".join(sp["text"] for sp in satir["spans"]).strip()
            if metin:
                sonuc.append({"tur": "yazi", "u": pymupdf.Rect(satir["bbox"]), "sira": None,
                              "metin": metin, "blok": pymupdf.Rect(blok["bbox"])})
    return sonuc


def noktadaki(page, gorsel_nokta, tolerans=3):
    """Görsel noktadaki içerik öğesi (yazı > resim > en küçük çizim önceliğiyle)."""
    p = N.gorselden(page, gorsel_nokta)
    adaylar = []
    for o in ogeler(page):
        r = o["u"] + (-tolerans, -tolerans, tolerans, tolerans)
        if p in r:
            oncelik = {"yazi": 0, "resim": 2, "cizim": 1}[o["tur"]]
            alan = max(o["u"].width, 1) * max(o["u"].height, 1)
            # ince çizgilerde noktaya yakınlık önemli; büyük arka plan şekilleri en sona
            adaylar.append((oncelik if o["tur"] != "cizim" or alan < 0.6 * page.rect.get_area() else 3,
                            alan, o))
    if not adaylar:
        return None
    adaylar.sort(key=lambda t: (t[0], t[1]))
    return adaylar[0][2]


def gorsel_kutu(page, oge):
    return N.gorsele(page, oge["u"])


def oge_adi(oge):
    if oge["tur"] == "yazi":
        m = oge["metin"]
        return f"PDF yazısı: “{m[:28]}{'…' if len(m) > 28 else ''}”"
    if oge["tur"] == "resim":
        return "PDF resmi"
    dr = oge["cizim"]
    turler = {it[0] for it in dr["items"]}
    if turler == {"re"}:
        ad = "dikdörtgen"
    elif turler == {"l"} and len(dr["items"]) == 1:
        ad = "çizgi"
    elif "c" in turler:
        ad = "eğri / daire"
    else:
        ad = "çizim"
    return f"PDF şekli ({ad})"


def _redakte(page, rect, cizim=False, resim=False):
    page.add_redact_annot(rect, fill=False)
    page.apply_redactions(
        images=pymupdf.PDF_REDACT_IMAGE_REMOVE if resim else pymupdf.PDF_REDACT_IMAGE_NONE,
        graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED if cizim else pymupdf.PDF_REDACT_LINE_ART_NONE,
        text=pymupdf.PDF_REDACT_TEXT_NONE)


def _resim_baytlari(doc, xref):
    pix = pymupdf.Pixmap(doc, xref)
    try:
        smask = doc.extract_image(xref).get("smask", 0)
        if smask:
            pix = pymupdf.Pixmap(pix, pymupdf.Pixmap(doc, smask))
    except Exception:  # noqa: BLE001
        pass
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    return pix.tobytes("png")


def _ustteki_yazilari_tasi(doc, pno, alanlar):
    """Dolu şekillerin/resimlerin üstündeki yazı satırlarını metin kutusuna çevirir."""
    page = doc[pno]
    satirlar = [o for o in ogeler(page) if o["tur"] == "yazi"
                and any(o["u"].intersects(a) for a in alanlar)]
    sonuc = []
    for o in satirlar:
        G = N.gorsele(doc[pno], o["u"] + (-0.5, -0.5, 0.5, 0.5))
        xr = N.metni_nesneye_cevir(doc, pno, G)
        if xr:
            sonuc.append(xr)
    return sonuc


def cizimi_cevir(doc, pno, seqno, ustteki_yazilar=True):
    """seqno'lu çizimi vektör nesneye çevirir; yeni nesnenin xref'ini döndürür."""
    page = doc[pno]
    with yalniz_icerik(page):
        once = page.get_drawings()
        log = page.get_bboxlog()  # MuPDF'nin kendi sınırı (gönye payı dahil) — sıra no ile eşleşir
    hedef = next((d for d in once if d["seqno"] == seqno), None)
    if hedef is None:
        raise ValueError("Çizim bulunamadı (sayfa değişmiş olabilir).")
    alan = _cizim_kutusu(hedef)
    for k in (seqno, seqno + 1):
        if 0 <= k < len(log) and log[k][0] in ("fill-path", "stroke-path") and \
                (k == seqno or "f" in (hedef.get("type") or "") and log[k][0] == "stroke-path"):
            alan |= pymupdf.Rect(log[k][1])
    _redakte(page, alan + (-1, -1, 1, 1), cizim=True)
    page = doc[pno]
    with yalniz_icerik(page):
        kalan = {_imza(d) for d in page.get_drawings()}
    silinen = [d for d in once if _imza(d) not in kalan]
    if not silinen:
        raise ValueError("Bu çizim ayrılamadı.")
    hedef_xr, alanlar = None, []
    for d in sorted(silinen, key=lambda x: x["seqno"]):
        pc = N.cizimden_parca(d)
        if not pc["ogeler"]:
            continue
        xr = N.vektor_ekle(doc, pno, [pc], kaynak="pdf")
        if d["seqno"] == seqno:
            hedef_xr = xr
        if pc.get("dolgu"):
            alanlar.append(pymupdf.Rect(d["rect"]))
    if ustteki_yazilar and alanlar:
        _ustteki_yazilari_tasi(doc, pno, alanlar)
    return hedef_xr


def resmi_cevir(doc, pno, oge, ustteki_yazilar=True):
    """İçerikteki bir resmi taşınabilir resim nesnesine çevirir."""
    page = doc[pno]
    with yalniz_icerik(page):
        once = page.get_image_info(xrefs=True)
    hedef_r = pymupdf.Rect(oge["u"])
    _redakte(page, hedef_r + (0.5, 0.5, -0.5, -0.5), resim=True)
    page = doc[pno]
    with yalniz_icerik(page):
        sonra = {(i.get("xref"), tuple(round(v, 1) for v in i["bbox"]))
                 for i in page.get_image_info(xrefs=True)}
    silinen = [i for i in once if (i.get("xref"), tuple(round(v, 1) for v in i["bbox"])) not in sonra]
    hedef_xr, alanlar = None, []
    for i in silinen:
        xref = i.get("xref", 0)
        if not xref:
            continue
        r = pymupdf.Rect(i["bbox"])
        veri = _resim_baytlari(doc, xref)
        spec = {"tur": "resim", "rect": N._r(r), "rot": 0, "oran": False, "kaynak": "pdf"}
        xr = N.olustur(doc, pno, spec, veri)
        alanlar.append(r)
        if r == pymupdf.Rect(oge["u"]) or (hedef_xr is None and r.intersects(hedef_r)):
            hedef_xr = xr
    if hedef_xr is None:
        raise ValueError("Bu resim ayrılamadı (resim bir desen ya da maske olabilir).")
    if ustteki_yazilar and alanlar:
        _ustteki_yazilari_tasi(doc, pno, alanlar)
    return hedef_xr


def yaziyi_cevir(doc, pno, oge, blok=True):
    """Yazı satırını (ya da bütün paragrafı) taşınabilir metin kutusuna çevirir."""
    r = oge["blok"] if blok else oge["u"]
    xr = N.metni_nesneye_cevir(doc, pno, N.gorsele(doc[pno], r + (-0.5, -0.5, 0.5, 0.5)))
    if xr is None:
        raise ValueError("Bu yazı ayrılamadı.")
    return xr


def cevir(doc, pno, oge):
    if oge["tur"] == "cizim":
        return cizimi_cevir(doc, pno, oge["sira"])
    if oge["tur"] == "resim":
        return resmi_cevir(doc, pno, oge)
    return yaziyi_cevir(doc, pno, oge)


def sil(doc, pno, oge):
    """İçerik öğesini sayfadan siler (çevirmeden)."""
    page = doc[pno]
    if oge["tur"] == "cizim":
        xr = cizimi_cevir(doc, pno, oge["sira"], ustteki_yazilar=False)
        N.sil(doc, pno, xr)
    elif oge["tur"] == "resim":
        xr = resmi_cevir(doc, pno, oge, ustteki_yazilar=False)
        N.sil(doc, pno, xr)
    else:
        page.add_redact_annot(oge["blok"], fill=False)
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                              graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)


def sayfayi_ayristir(doc, pno, yazilar=False, sinir=600):
    """Sayfadaki tüm çizim ve resimleri (istenirse yazıları da) nesnelere ayırır.
    Döner: oluşturulan nesne sayısı."""
    page = doc[pno]
    with yalniz_icerik(page):
        cizimler = [d for d in page.get_drawings() if d.get("color") or d.get("fill")]
        resimler = page.get_image_info(xrefs=True)
        log = page.get_bboxlog()
    if len(cizimler) > sinir:
        raise ValueError(f"Bu sayfada {len(cizimler)} çizim var; tek tek ayırmak belgeyi çok "
                         f"yavaşlatır (sınır {sinir}). Nesneleri tıklayarak tek tek düzenle.")
    sira = []  # (sıra numarası, tür, veri)
    for i in resimler:
        r = pymupdf.Rect(i["bbox"])
        no = next((k for k, (t, b) in enumerate(log) if t == "fill-image" and pymupdf.Rect(b) == r), 10 ** 6)
        sira.append((no, "resim", i))
    for d in cizimler:
        sira.append((d["seqno"], "cizim", d))
    sira.sort(key=lambda t: t[0])
    veriler = {}
    for _, tur, i in sira:
        if tur == "resim" and i.get("xref"):
            try:
                veriler[(i["xref"], tuple(i["bbox"]))] = _resim_baytlari(doc, i["xref"])
            except Exception:  # noqa: BLE001
                pass
    _redakte(page, page.mediabox if not page.rotation else page.rect * page.derotation_matrix,
             cizim=True, resim=True)
    sayi, alanlar = 0, []
    for _, tur, i in sira:
        if tur == "cizim":
            pc = N.cizimden_parca(i)
            if pc["ogeler"]:
                N.vektor_ekle(doc, pno, [pc], kaynak="pdf")
                sayi += 1
                if pc.get("dolgu"):
                    alanlar.append(pymupdf.Rect(i["rect"]))
        else:
            veri = veriler.get((i.get("xref"), tuple(i["bbox"])))
            if veri:
                spec = {"tur": "resim", "rect": N._r(pymupdf.Rect(i["bbox"])), "rot": 0, "oran": False,
                        "kaynak": "pdf"}
                N.olustur(doc, pno, spec, veri)
                sayi += 1
                alanlar.append(pymupdf.Rect(i["bbox"]))
    if yazilar:
        bloklar = {}
        for o in ogeler(doc[pno]):
            if o["tur"] == "yazi":
                bloklar[tuple(o["blok"])] = o
        for o in bloklar.values():
            try:
                yaziyi_cevir(doc, pno, o)
                sayi += 1
            except ValueError:
                pass
    elif alanlar:
        sayi += len(_ustteki_yazilari_tasi(doc, pno, alanlar))
    return sayi
