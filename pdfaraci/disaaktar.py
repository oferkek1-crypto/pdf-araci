"""PDF'yi Word belgesine aktarma.

Biçimler:
  docx : Word 2007 ve sonrası. Düzenlenebilir aktarım pdf2docx ile yapılır
         (paragraf, tablo, resim, yazı biçimi korunur).
  doc  : Word 97-2003 uyumlu. İçerik RTF biçimindedir; Word 97, 2000, XP,
         2003 ve sonrası ile LibreOffice doğrudan açar.
  rtf  : Zengin Metin Biçimi (aynı içerik, .rtf uzantılı).
  odt  : OpenDocument Metin (LibreOffice; Word 2010 ve sonrası açar). Zip paketi
         doğrudan yazılır (paragraf, yazı biçimi, resimler, sayfa sonları).
  html : Word'ün açabildiği tek dosya web sayfası (resimler base64 gömülü).
  txt  : Düz metin (UTF-8 BOM'lu, sayfa ayırıcılı; yöntem yok sayılır).

Yöntemler:
  metin  : Düzenlenebilir metin (yazı tipi, boyut, kalın, italik, renk, resimler).
  gorsel : Her sayfa birebir görüntü olarak (düzenlenemez ama görünüm aynıdır).
"""
import io
import os
import re

import pymupdf

TWIP = 20  # 1 pt = 20 twip

# Arayüzün listelediği biçimler: kod -> (açıklama, uzantı)
BICIMLER = {
    "docx": ("Word 2007 ve sonrası", ".docx"),
    "doc": ("Word 97-2003 uyumlu", ".doc"),
    "rtf": ("Zengin Metin", ".rtf"),
    "odt": ("OpenDocument Metin", ".odt"),
    "html": ("Web sayfası (Word açar)", ".html"),
    "txt": ("Düz metin", ".txt"),
}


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
    veri, w, h = _png_bayt(pix)
    return veri.hex(), w, h


def _png_bayt(pix):
    """Pixmap'i (PNG baytları, px genişlik, px yükseklik) olarak döndürür."""
    if pix.colorspace and pix.colorspace.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    if pix.alpha:  # saydam alanları beyaza oturt (Word 97 saydamlık bilmez)
        t = pymupdf.open()
        tp = t.new_page(width=pix.width, height=pix.height)
        tp.insert_image(tp.rect, pixmap=pix)
        pix = tp.get_pixmap(alpha=False)
    elif pix.n > 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    return pix.tobytes("png"), pix.width, pix.height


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
          "{\\info{\\title Pedefe}}\\viewkind1\n"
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


# --------------------------------------------------------------------------
# Ortak: sayfa içeriğini paragraf/resim öğelerine ayırma (ODT ve HTML için)
# --------------------------------------------------------------------------

def _sayfa_ogeleri(page, kenar=36):
    """Sayfadaki blokları sırayla döndürür.

    ("resim", png baytları, genişlik pt, yükseklik pt) ya da
    ("par", hiza(css), sol girinti pt, [span sözlükleri]).
    Span: metin, font (sade ad), boyut, renk (r, g, b), kalin, italik, ust.
    """
    r = page.rect
    ogeler = []
    d = page.get_text("dict", sort=True)
    # Metnin gerçek sol/sağ sınırları (hizalama tahmini sayfa kenar boşluğuna göre yapılır)
    kutular = [ln["bbox"] for b in d["blocks"] if b["type"] == 0 for ln in b.get("lines", [])]
    sol_sinir = min((k[0] for k in kutular), default=kenar)
    sag_sinir = max((k[2] for k in kutular), default=r.width - kenar)
    for blok in d["blocks"]:
        if blok["type"] == 1:
            try:
                pix = pymupdf.Pixmap(blok["image"])
            except Exception:  # noqa: BLE001
                continue
            bb = pymupdf.Rect(blok["bbox"])
            if bb.width < 2 or bb.height < 2:
                continue
            veri, _, _ = _png_bayt(pix)
            olcek = min(1.0, (r.width - 2 * kenar) / bb.width)
            ogeler.append(("resim", veri, bb.width * olcek, bb.height * olcek))
            continue
        satirlar = blok.get("lines", [])
        if not satirlar:
            continue
        hiza = _hiza_bul([ln["bbox"] for ln in satirlar], sol_sinir, sag_sinir)
        girinti = max(0.0, blok["bbox"][0] - kenar) if hiza == "left" else 0.0
        spanlar = []
        for i, ln in enumerate(satirlar):
            for sp in ln["spans"]:
                if not sp["text"]:
                    continue
                c = sp["color"]
                spanlar.append({
                    "metin": sp["text"],
                    "font": _sade_font(sp["font"]),
                    "boyut": max(1.0, round(sp["size"] * 2) / 2),
                    "renk": ((c >> 16) & 255, (c >> 8) & 255, c & 255),
                    "kalin": bool(sp["flags"] & 16 or "bold" in sp["font"].lower()),
                    "italik": bool(sp["flags"] & 2 or "italic" in sp["font"].lower()),
                    "ust": bool(sp["flags"] & 1),
                })
            if i < len(satirlar) - 1 and spanlar:
                metin = "".join(s["text"] for s in ln["spans"]).rstrip()
                if not metin.endswith("-"):
                    spanlar[-1] = dict(spanlar[-1], metin=spanlar[-1]["metin"] + " ")
        if spanlar:
            ogeler.append(("par", hiza, min(girinti, 200.0), spanlar))
    return ogeler


def _hiza_bul(satir_kutulari, sol, sag):
    """Satır kutularından CSS hizalaması: metin alanının sınırlarına göre."""
    sollar = [b[0] for b in satir_kutulari]
    saglar = [b[2] for b in satir_kutulari]
    orta = (sol + sag) / 2
    if len(satir_kutulari) > 2 and max(sollar) - min(sollar) < 3 \
            and max(saglar[:-1]) - min(saglar[:-1]) < 3 and max(saglar[:-1]) > sag - 6:
        return "justify"
    if all(abs((b[0] + b[2]) / 2 - orta) < 8 for b in satir_kutulari) and min(sollar) > sol + 20:
        return "center"
    if min(sollar) > orta - 20 and all(abs(x - sag) < 4 for x in saglar):
        return "right"
    return "left"


def _xml(s):
    s = "".join(ch for ch in s if ch in "\t\n" or ord(ch) >= 32)
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def _pt(v):
    return "%.2fpt" % v


# --------------------------------------------------------------------------
# ODT (OpenDocument Metin)
# --------------------------------------------------------------------------

_ODT_NS = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" '
    'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" '
    'xmlns:draw="urn:oasis:names:tc:opendocument:xmlns:drawing:1.0" '
    'xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" '
    'xmlns:xlink="http://www.w3.org/1999/xlink" '
    'xmlns:dc="http://purl.org/dc/elements/1.1/" '
    'xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0" '
    'xmlns:svg="urn:oasis:names:tc:opendocument:xmlns:svg-compatible:1.0" '
    'xmlns:loext="urn:org:documentfoundation:names:experimental:office:xmlns:loext:1.0" '
    'office:version="1.2"')


class _OdtYazici:
    def __init__(self):
        self.fontlar = []            # aile adları
        self.metin_stilleri = {}     # anahtar -> ad
        self.par_stilleri = {}       # anahtar -> ad
        self.ana_sayfalar = {}       # (gen, yük, kenar) -> ad
        self.resimler = []           # (yol, bayt)
        self.govde = []
        self._cerceve = 0

    def font(self, ad):
        if ad not in self.fontlar:
            self.fontlar.append(ad)
        return ad

    def ana_sayfa(self, gen, yuk, kenar):
        anahtar = (round(gen, 1), round(yuk, 1), kenar)
        if anahtar not in self.ana_sayfalar:
            self.ana_sayfalar[anahtar] = "Sayfa%d" % (len(self.ana_sayfalar) + 1)
        return self.ana_sayfalar[anahtar]

    def par_stili(self, hiza="left", girinti=0.0, ana=None, sifir=False):
        anahtar = (hiza, round(girinti, 1), ana, sifir)
        if anahtar not in self.par_stilleri:
            self.par_stilleri[anahtar] = "P%d" % (len(self.par_stilleri) + 1)
        return self.par_stilleri[anahtar]

    def metin_stili(self, sp):
        anahtar = (self.font(sp["font"]), sp["boyut"], sp["renk"], sp["kalin"], sp["italik"],
                   sp["ust"])
        if anahtar not in self.metin_stilleri:
            self.metin_stilleri[anahtar] = "T%d" % (len(self.metin_stilleri) + 1)
        return self.metin_stilleri[anahtar]

    def resim(self, veri, gen, yuk):
        yol = "Pictures/resim%d.png" % (len(self.resimler) + 1)
        self.resimler.append((yol, veri))
        self._cerceve += 1
        return ('<draw:frame draw:name="Resim%d" text:anchor-type="as-char" svg:width="%s" '
                'svg:height="%s" draw:z-index="0"><draw:image xlink:href="%s" xlink:type="simple" '
                'xlink:show="embed" xlink:actuate="onLoad"/></draw:frame>'
                % (self._cerceve, _pt(gen), _pt(yuk), yol))

    # --- XML parçaları ---
    def _font_bildirimleri(self):
        return "<office:font-face-decls>%s</office:font-face-decls>" % "".join(
            '<style:font-face style:name="%s" svg:font-family="&apos;%s&apos;"/>'
            % (_xml(f), _xml(f)) for f in self.fontlar)

    def _otomatik_stiller(self):
        parca = []
        for (hiza, girinti, ana, sifir), ad in self.par_stilleri.items():
            hiza_odf = {"left": "start", "right": "end"}.get(hiza, hiza)
            ozellik = 'fo:text-align="%s" fo:margin-left="%s"' % (hiza_odf, _pt(girinti))
            if sifir:
                ozellik = ('fo:text-align="center" fo:margin-left="0pt" fo:margin-top="0pt" '
                           'fo:margin-bottom="0pt" fo:line-height="100%"')
            else:
                ozellik += ' fo:margin-top="0pt" fo:margin-bottom="4pt"'
            parca.append('<style:style style:name="%s" style:family="paragraph" '
                         'style:parent-style-name="Standard"%s><style:paragraph-properties %s/>'
                         '</style:style>'
                         % (ad, ' style:master-page-name="%s"' % ana if ana else "", ozellik))
        for (font, boyut, renk, kalin, italik, ust), ad in self.metin_stilleri.items():
            ozellik = ['style:font-name="%s"' % _xml(font), 'fo:font-size="%gpt"' % boyut,
                       'fo:color="#%02x%02x%02x"' % renk]
            if kalin:
                ozellik += ['fo:font-weight="bold"', 'style:font-weight-asian="bold"',
                            'style:font-weight-complex="bold"']
            if italik:
                ozellik += ['fo:font-style="italic"', 'style:font-style-asian="italic"',
                            'style:font-style-complex="italic"']
            if ust:
                ozellik.append('style:text-position="super 58%"')
            parca.append('<style:style style:name="%s" style:family="text">'
                         '<style:text-properties %s/></style:style>' % (ad, " ".join(ozellik)))
        parca.append('<style:style style:name="fr1" style:family="graphic">'
                     '<style:graphic-properties style:vertical-pos="top" '
                     'style:vertical-rel="baseline" fo:padding="0pt" fo:border="none"/>'
                     '</style:style>')
        return "<office:automatic-styles>%s</office:automatic-styles>" % "".join(parca)

    def content_xml(self):
        govde = "".join(self.govde).replace('draw:z-index="0">', 'draw:style-name="fr1" '
                                                                 'draw:z-index="0">')
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<office:document-content %s>%s%s<office:body><office:text>%s'
                '</office:text></office:body></office:document-content>'
                % (_ODT_NS, self._font_bildirimleri(), self._otomatik_stiller(), govde))

    def styles_xml(self):
        duzenler, anasayfalar = [], []
        for i, ((gen, yuk, kenar), ad) in enumerate(self.ana_sayfalar.items(), 1):
            yon = "landscape" if gen > yuk else "portrait"
            duzenler.append(
                '<style:page-layout style:name="pm%d"><style:page-layout-properties '
                'fo:page-width="%s" fo:page-height="%s" style:print-orientation="%s" '
                'fo:margin-top="%s" fo:margin-bottom="%s" fo:margin-left="%s" '
                'fo:margin-right="%s"/></style:page-layout>'
                % (i, _pt(gen), _pt(yuk), yon, _pt(kenar), _pt(kenar), _pt(kenar), _pt(kenar)))
            anasayfalar.append('<style:master-page style:name="%s" style:page-layout-name="pm%d"/>'
                               % (ad, i))
        varsayilan_font = self.fontlar[0] if self.fontlar else "Arial"
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<office:document-styles %s>%s<office:styles>'
                '<style:default-style style:family="paragraph"><style:text-properties '
                'style:font-name="%s" fo:font-size="11pt" fo:language="tr" fo:country="TR"/>'
                '</style:default-style>'
                '<style:style style:name="Standard" style:family="paragraph" '
                'style:class="text"/></office:styles>'
                '<office:automatic-styles>%s</office:automatic-styles>'
                '<office:master-styles>%s</office:master-styles></office:document-styles>'
                % (_ODT_NS, self._font_bildirimleri(), _xml(varsayilan_font),
                   "".join(duzenler), "".join(anasayfalar)))

    def manifest_xml(self):
        ogeler = ['<manifest:file-entry manifest:full-path="/" manifest:version="1.2" '
                  'manifest:media-type="application/vnd.oasis.opendocument.text"/>']
        for ad, tur in (("content.xml", "text/xml"), ("styles.xml", "text/xml"),
                        ("meta.xml", "text/xml")):
            ogeler.append('<manifest:file-entry manifest:full-path="%s" manifest:media-type="%s"/>'
                          % (ad, tur))
        for yol, _ in self.resimler:
            ogeler.append('<manifest:file-entry manifest:full-path="%s" '
                          'manifest:media-type="image/png"/>' % yol)
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:'
                'manifest:1.0" manifest:version="1.2">%s</manifest:manifest>' % "".join(ogeler))

    def meta_xml(self):
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
                '<office:document-meta %s><office:meta><meta:generator>Pedefe</meta:generator>'
                '<dc:title>Pedefe</dc:title><dc:language>tr-TR</dc:language></office:meta>'
                '</office:document-meta>' % _ODT_NS)

    def kaydet(self, cikti):
        import zipfile
        gecici = cikti + ".tmp"
        with zipfile.ZipFile(gecici, "w") as z:
            # mimetype ilk dosya ve sıkıştırmasız olmalı
            z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.text",
                       compress_type=zipfile.ZIP_STORED)
            z.writestr("META-INF/manifest.xml", self.manifest_xml(), zipfile.ZIP_DEFLATED)
            z.writestr("content.xml", self.content_xml(), zipfile.ZIP_DEFLATED)
            z.writestr("styles.xml", self.styles_xml(), zipfile.ZIP_DEFLATED)
            z.writestr("meta.xml", self.meta_xml(), zipfile.ZIP_DEFLATED)
            for yol, veri in self.resimler:
                z.writestr(yol, veri, zipfile.ZIP_STORED)
        os.replace(gecici, cikti)


def odt_yaz(doc, cikti, sayfalar=None, yontem="metin", dpi=150):
    sayfalar = list(range(doc.page_count)) if sayfalar is None else list(sayfalar)
    y = _OdtYazici()
    for pno in sayfalar:
        page = doc[pno]
        r = page.rect
        if yontem == "gorsel":
            ana = y.ana_sayfa(r.width, r.height, 0)
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            veri, _, _ = _png_bayt(pix)
            y.govde.append('<text:p text:style-name="%s">%s</text:p>'
                           % (y.par_stili(ana=ana, sifir=True),
                              y.resim(veri, r.width - 2, r.height - 2)))
            continue
        kenar = 36
        ana = y.ana_sayfa(r.width, r.height, kenar)
        ilk = True
        for oge in _sayfa_ogeleri(page, kenar):
            if oge[0] == "resim":
                _, veri, gen, yuk = oge
                stil = y.par_stili("center", 0, ana if ilk else None)
                y.govde.append('<text:p text:style-name="%s">%s</text:p>'
                               % (stil, y.resim(veri, gen, yuk)))
            else:
                _, hiza, girinti, spanlar = oge
                stil = y.par_stili(hiza, girinti, ana if ilk else None)
                ic = "".join('<text:span text:style-name="%s">%s</text:span>'
                             % (y.metin_stili(sp), _odt_metin(sp["metin"])) for sp in spanlar)
                y.govde.append('<text:p text:style-name="%s">%s</text:p>' % (stil, ic))
            ilk = False
        if ilk:  # boş sayfa
            y.govde.append('<text:p text:style-name="%s"/>' % y.par_stili(ana=ana))
    if not y.govde:
        y.ana_sayfa(595.3, 841.9, 36)
        y.govde.append("<text:p/>")
    y.kaydet(cikti)


def _odt_metin(s):
    """Metni ODT'ye yazar: art arda boşluklar text:s, sekme text:tab olur."""
    s = _xml(s)
    s = s.replace("\t", "<text:tab/>").replace("\n", "<text:line-break/>")
    return re.sub(r"  +", lambda m: " <text:s text:c=\"%d\"/>" % (len(m.group(0)) - 1), s)


# --------------------------------------------------------------------------
# HTML (Word açar) ve düz metin
# --------------------------------------------------------------------------

def html_uret(doc, sayfalar=None, yontem="metin", dpi=150):
    import base64
    sayfalar = list(range(doc.page_count)) if sayfalar is None else list(sayfalar)
    govde = []
    ilk_sayfa = doc[sayfalar[0]].rect if sayfalar else pymupdf.paper_rect("a4")
    for sira, pno in enumerate(sayfalar):
        page = doc[pno]
        r = page.rect
        kesme = ""
        if sira:  # Word'ün kendi kullandığı sayfa sonu biçimi
            govde.append('<br clear="all" style="page-break-before:always"/>\n')
        if yontem == "gorsel":
            pix = page.get_pixmap(dpi=dpi, alpha=False)
            veri, _, _ = _png_bayt(pix)
            govde.append('<div class="sayfa"%s><img alt="Sayfa %d" width="%d" height="%d" '
                         'style="width:%s;height:%s" src="data:image/png;base64,%s"/></div>\n'
                         % (kesme, pno + 1, round(r.width * 96 / 72), round(r.height * 96 / 72),
                            _pt(r.width - 2), _pt(r.height - 2),
                            base64.b64encode(veri).decode("ascii")))
            continue
        govde.append('<div class="sayfa"%s>\n' % kesme)
        for oge in _sayfa_ogeleri(page):
            if oge[0] == "resim":
                _, veri, gen, yuk = oge
                govde.append('<p style="text-align:center"><img width="%d" height="%d" '
                             'style="width:%s;height:%s" src="data:image/png;base64,%s"/></p>\n'
                             % (round(gen * 96 / 72), round(yuk * 96 / 72), _pt(gen), _pt(yuk),
                                base64.b64encode(veri).decode("ascii")))
                continue
            _, hiza, girinti, spanlar = oge
            parca = []
            for sp in spanlar:
                stil = ["font-family:'%s'" % _xml(sp["font"]), "font-size:%gpt" % sp["boyut"],
                        "color:#%02x%02x%02x" % sp["renk"]]
                if sp["kalin"]:
                    stil.append("font-weight:bold")
                if sp["italik"]:
                    stil.append("font-style:italic")
                if sp["ust"]:
                    stil.append("vertical-align:super")
                parca.append('<span style="%s">%s</span>' % (";".join(stil), _xml(sp["metin"])))
            govde.append('<p style="text-align:%s;margin-left:%s">%s</p>\n'
                         % (hiza, _pt(girinti), "".join(parca)))
        govde.append("</div>\n")
    kenar = "0" if yontem == "gorsel" else "36pt"
    bas = ('<!DOCTYPE html>\n<html lang="tr">\n<head>\n<meta charset="utf-8"/>\n'
           '<meta name="generator" content="Pedefe"/>\n<title>Pedefe</title>\n<style>\n'
           '@page { size: %s %s; margin: %s; }\n'
           'body { margin: 0; font-family: Arial, sans-serif; }\n'
           'p { margin: 0 0 4pt 0; }\n'
           'img { border: 0; }\n'
           '@media screen { .sayfa { margin: 12pt auto; max-width: %s; } }\n'
           '</style>\n</head>\n<body>\n'
           % (_pt(ilk_sayfa.width), _pt(ilk_sayfa.height), kenar, _pt(ilk_sayfa.width)))
    return (bas + "".join(govde) + "</body>\n</html>\n").encode("utf-8")


def txt_uret(doc, sayfalar=None):
    sayfalar = list(range(doc.page_count)) if sayfalar is None else list(sayfalar)
    parca = []
    for sira, pno in enumerate(sayfalar):
        if sira:
            parca.append("\n\n" + "-" * 20 + " Sayfa %d " % (pno + 1) + "-" * 20 + "\n\n")
        parca.append(doc[pno].get_text("text").rstrip())
    metin = "".join(parca).replace("\r\n", "\n").replace("\n", "\r\n") + "\r\n"
    return b"\xef\xbb\xbf" + metin.encode("utf-8")


def _bayt_yaz(cikti, veri):
    gecici = cikti + ".tmp"
    with open(gecici, "wb") as f:
        f.write(veri)
    os.replace(gecici, cikti)


def aktar(doc, cikti, bicim="docx", yontem="metin", sayfalar=None):
    """Tek giriş noktası. bicim: docx | doc | rtf | odt | html | txt; yontem: metin | gorsel"""
    if bicim not in BICIMLER:
        raise ValueError("Bilinmeyen biçim: %s" % bicim)
    # Eklenen nesneler (metin kutuları, şekiller) sayfa içeriğine gömülmüş bir kopyadan aktarılır;
    # böylece metin kutularındaki yazılar da dışa aktarılan belgeye geçer.
    kopya = pymupdf.open("pdf", doc.tobytes())
    try:
        kopya.bake(annots=True, widgets=True)
    except Exception:  # noqa: BLE001
        pass
    doc = kopya
    try:
        if bicim == "docx":
            if yontem == "gorsel":
                docx_gorsel(doc, cikti, sayfalar)
            else:
                docx_metin(doc, cikti, sayfalar)
        elif bicim == "odt":
            odt_yaz(doc, cikti, sayfalar, yontem)
        elif bicim == "html":
            _bayt_yaz(cikti, html_uret(doc, sayfalar, yontem))
        elif bicim == "txt":
            _bayt_yaz(cikti, txt_uret(doc, sayfalar))
        else:
            _bayt_yaz(cikti, rtf_uret(doc, sayfalar, yontem))
    finally:
        kopya.close()
    return cikti
