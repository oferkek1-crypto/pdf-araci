"""PDF'yi Word belgesine aktarma.

Biçimler:
  docx : Word 2007 ve sonrası. Düzenlenebilir aktarım pdf2docx ile yapılır
         (paragraf, tablo, resim, yazı biçimi korunur).
  doc  : Word 97-2003 uyumlu. İçerik RTF biçimindedir; Word 97, 2000, XP,
         2003 ve sonrası ile LibreOffice doğrudan açar.
  rtf  : Zengin Metin Biçimi (aynı içerik, .rtf uzantılı).

Yöntemler:
  metin  : Düzenlenebilir metin (yazı tipi, boyut, kalın, italik, renk, resimler).
  gorsel : Her sayfa birebir görüntü olarak (düzenlenemez ama görünüm aynıdır).
"""
import io
import os

import pymupdf

TWIP = 20  # 1 pt = 20 twip


# --------------------------------------------------------------------------
# RTF (Word 97-2003)
# --------------------------------------------------------------------------

def _rtf_metin(s):
    """Metni RTF'e kaçışlı yazar: Türkçe karakterler hem Unicode hem cp1254."""
    out = []
    for ch in s:
        o = ord(ch)
        if ch in "\\{}":
            out.append("\\" + ch)
        elif ch == "\t":
            out.append("\\tab ")
        elif ch == "\n":
            out.append("\\line ")
        elif 32 <= o < 128:
            out.append(ch)
        elif o < 32:
            continue
        else:
            try:
                yedek = "\\'%02x" % ch.encode("cp1254")[0]
            except UnicodeEncodeError:
                yedek = "?"
            if o > 32767:
                o -= 65536
            out.append("\\u%d%s" % (o, yedek))
    return "".join(out)


class _Tablolar:
    def __init__(self):
        self.fontlar = []
        self.renkler = [(0, 0, 0)]

    def font(self, ad):
        ad = _sade_font(ad)
        if ad not in self.fontlar:
            self.fontlar.append(ad)
        return self.fontlar.index(ad)

    def renk(self, rgb):
        if rgb not in self.renkler:
            self.renkler.append(rgb)
        return self.renkler.index(rgb) + 1  # 0 = otomatik

    def baslik(self):
        f = "".join("{\\f%d\\fnil\\fcharset162 %s;}" % (i, _rtf_metin(a))
                    for i, a in enumerate(self.fontlar or ["Arial"]))
        c = ";" + "".join("\\red%d\\green%d\\blue%d;" % r for r in self.renkler)
        return "{\\fonttbl%s}{\\colortbl%s}" % (f, c)


def _sade_font(ad):
    ad = (ad or "Arial").split("+")[-1]
    for ek in ("-BoldItalic", "-BoldOblique", "-Bold", "-Italic", "-Oblique", "-Regular",
               ",BoldItalic", ",Bold", ",Italic", " Bold Italic", " Bold", " Italic",
               " Regular", "MT", "PSMT", "PS"):
        if ad.endswith(ek):
            ad = ad[: -len(ek)]
    ad = ad.replace("-", " ").strip()
    eslesme = {"Helvetica": "Arial", "Times": "Times New Roman", "TimesNewRoman": "Times New Roman",
               "Courier": "Courier New", "CourierNew": "Courier New", "ArialMT": "Arial"}
    return eslesme.get(ad, ad) or "Arial"


def _png_hex(pix):
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if pix.alpha:  # saydam alanları beyaza oturt (Word 97 saydamlık bilmez)
        t = pymupdf.open()
        tp = t.new_page(width=pix.width, height=pix.height)
        tp.insert_image(tp.rect, pixmap=pix)
        pix = tp.get_pixmap(alpha=False)
    elif pix.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    veri = pix.tobytes("png")
    return veri.hex(), pix.width, pix.height


def _resim_rtf(hexveri, px_w, px_h, hedef_w_pt, hedef_h_pt):
    return ("{\\pict\\pngblip\\picw%d\\pich%d\\picwgoal%d\\pichgoal%d\n%s}"
            % (px_w, px_h, int(hedef_w_pt * TWIP), int(hedef_h_pt * TWIP), hexveri))


def _bolum_ayari(r, kenar_pt):
    k = int(kenar_pt * TWIP)
    yatay = "\\lndscpsxn" if r.width > r.height else ""
    return ("\\sectd\\pgwsxn%d\\pghsxn%d\\marglsxn%d\\margrsxn%d\\margtsxn%d\\margbsxn%d%s"
            % (int(r.width * TWIP), int(r.height * TWIP), k, k, k, k, yatay))


def _hiza_tahmin(satir_kutulari, sayfa_w, kenar):
    """Bloğun satırlarına bakarak hizalamayı tahmin eder."""
    if not satir_kutulari:
        return "\\ql"
    sol = [b[0] for b in satir_kutulari]
    sag = [b[2] for b in satir_kutulari]
    ortalar = [(b[0] + b[2]) / 2 for b in satir_kutulari]
    if len(satir_kutulari) >= 2 and max(sol) - min(sol) < 3 and max(sag[:-1]) - min(sag[:-1]) < 3 \
            and len(satir_kutulari) > 2:
        return "\\qj"
    if all(abs(o - sayfa_w / 2) < 8 for o in ortalar) and min(sol) > kenar + 20:
        return "\\qc"
    if min(sol) > sayfa_w / 2 and max(sag) > sayfa_w - kenar - 40:
        return "\\qr"
    return "\\ql"


def rtf_uret(doc, sayfalar=None, yontem="metin", dpi=150):
    sayfalar = list(range(doc.page_count)) if sayfalar is None else list(sayfalar)
    tab = _Tablolar()
    govde = []
    for sira, pno in enumerate(sayfalar):
        page = doc[pno]
        r = page.rect
        if yontem == "gorsel":
            govde.append(_bolum_ayari(r, 0) + "\n")
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            hx, w, h = _png_hex(pix)
            govde.append("{\\pard\\ql\\sl0 " + _resim_rtf(hx, w, h, r.width - 1, r.height - 1) + "\\par}\n")
        else:
            kenar = 36
            govde.append(_bolum_ayari(r, kenar) + "\n")
            d = page.get_text("dict", sort=True)
            for blok in d["blocks"]:
                if blok["type"] == 1:
                    try:
                        pix = pymupdf.Pixmap(blok["image"])
                    except Exception:  # noqa: BLE001
                        continue
                    bb = pymupdf.Rect(blok["bbox"])
                    if bb.width < 2 or bb.height < 2:
                        continue
                    hx, w, h = _png_hex(pix)
                    olcek = min(1.0, (r.width - 2 * kenar) / bb.width)
                    govde.append("{\\pard\\qc " + _resim_rtf(hx, w, h, bb.width * olcek,
                                                               bb.height * olcek) + "\\par}\n")
                    continue
                satirlar = blok.get("lines", [])
                if not satirlar:
                    continue
                hiza = _hiza_tahmin([ln["bbox"] for ln in satirlar], r.width, kenar)
                sol_girinti = max(0, int((blok["bbox"][0] - kenar) * TWIP)) if hiza == "\\ql" else 0
                parca = ["{\\pard%s\\li%d\\sa80 " % (hiza, min(sol_girinti, 4000))]
                for i, ln in enumerate(satirlar):
                    for sp in ln["spans"]:
                        if not sp["text"]:
                            continue
                        c = sp["color"]
                        rgb = ((c >> 16) & 255, (c >> 8) & 255, c & 255)
                        fi = tab.font(sp["font"])
                        ci = tab.renk(rgb)
                        kalin = sp["flags"] & 16 or "bold" in sp["font"].lower()
                        italik = sp["flags"] & 2 or "italic" in sp["font"].lower()
                        ustsimge = sp["flags"] & 1
                        parca.append("{\\f%d\\fs%d\\cf%d%s%s%s %s}" % (
                            fi, max(2, int(round(sp["size"] * 2))), ci,
                            "\\b" if kalin else "", "\\i" if italik else "",
                            "\\super" if ustsimge else "", _rtf_metin(sp["text"])))
                    if i < len(satirlar) - 1:
                        metin = "".join(s["text"] for s in ln["spans"]).rstrip()
                        if metin.endswith("-"):
                            continue
                        parca.append(" ")
                parca.append("\\par}\n")
                govde.append("".join(parca))
        if sira < len(sayfalar) - 1:
            govde.append("\\sect\n")
    bas = "{\\rtf1\\ansi\\ansicpg1254\\deff0\\uc1" + tab.baslik() + \
          "{\\info{\\title PDF Aracı}}\\viewkind1\n"
    return (bas + "".join(govde) + "}").encode("cp1254", errors="replace")


# --------------------------------------------------------------------------
# DOCX
# --------------------------------------------------------------------------

def docx_gorsel(doc, cikti, sayfalar=None, dpi=150):
    import docx
    from docx.shared import Pt
    from docx.enum.section import WD_ORIENT, WD_SECTION
    sayfalar = list(range(doc.page_count)) if sayfalar is None else list(sayfalar)
    belge = docx.Document()
    for sira, pno in enumerate(sayfalar):
        page = doc[pno]
        r = page.rect
        bolum = belge.sections[0] if sira == 0 else belge.add_section(WD_SECTION.NEW_PAGE)
        bolum.page_width, bolum.page_height = Pt(r.width), Pt(r.height)
        bolum.orientation = WD_ORIENT.LANDSCAPE if r.width > r.height else WD_ORIENT.PORTRAIT
        for k in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(bolum, k, Pt(0))
        bolum.header_distance = bolum.footer_distance = Pt(0)
        pix = page.get_pixmap(dpi=dpi, alpha=False)
        par = belge.add_paragraph() if sira else (belge.paragraphs[0] if belge.paragraphs
                                                  else belge.add_paragraph())
        par.paragraph_format.space_before = par.paragraph_format.space_after = Pt(0)
        par.add_run().add_picture(io.BytesIO(pix.tobytes("png")), width=Pt(r.width - 1))
    belge.save(cikti)


def docx_metin(doc, cikti, sayfalar=None):
    from pdf2docx import Converter
    import logging
    logging.getLogger().setLevel(logging.ERROR)
    sayfalar = list(range(doc.page_count)) if sayfalar is None else list(sayfalar)
    veri = doc.tobytes()
    cv = Converter(stream=veri)
    try:
        cv.convert(cikti, pages=sayfalar)
    finally:
        cv.close()


def aktar(doc, cikti, bicim="docx", yontem="metin", sayfalar=None):
    """Tek giriş noktası. bicim: docx | doc | rtf; yontem: metin | gorsel"""
    # Eklenen nesneler (metin kutuları, şekiller) sayfa içeriğine gömülmüş bir kopyadan aktarılır;
    # böylece metin kutularındaki yazılar da Word'e geçer.
    kopya = pymupdf.open("pdf", doc.tobytes())
    try:
        kopya.bake(annots=True, widgets=True)
    except Exception:  # noqa: BLE001
        pass
    doc = kopya
    if bicim == "docx":
        if yontem == "gorsel":
            docx_gorsel(doc, cikti, sayfalar)
        else:
            docx_metin(doc, cikti, sayfalar)
    else:
        veri = rtf_uret(doc, sayfalar, yontem)
        gecici = cikti + ".tmp"
        with open(gecici, "wb") as f:
            f.write(veri)
        os.replace(gecici, cikti)
    return cikti
