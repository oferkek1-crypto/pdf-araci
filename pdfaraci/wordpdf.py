"""Word belgelerini PDF'ye çevirme.

Desteklenen girdiler: .docx, .doc, .rtf, .odt, .txt

Yöntemler (yontem="otomatik" iken bu sırayla denenir):
  word        : Windows'ta Microsoft Word kuruluysa PowerShell + COM ile (ek paket yok).
                Görünüm Word'deki ile birebir aynıdır.
  libreoffice : LibreOffice kuruluysa `soffice --headless --convert-to pdf`.
  dahili      : Her yerde çalışır. .docx python-docx ile okunup HTML'e çevrilir ve
                pymupdf.Story ile dizilir; .rtf ve .txt düz metin olarak dizilir.
                .doc ve .odt için Word ya da LibreOffice gerekir.
"""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pymupdf

GIRDILER = (".docx", ".doc", ".rtf", ".odt", ".txt")
ZAMAN_ASIMI = 180  # sn
EMU_PT = 12700     # 1 pt = 12700 EMU

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WP_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
V_NS = "urn:schemas-microsoft-com:vml"


def _w(ad):
    return "{%s}%s" % (W_NS, ad)


class WordPdfHatasi(Exception):
    """Dönüştürme hatası (mesajı kullanıcıya gösterilebilir, Türkçe)."""


# --------------------------------------------------------------------------
# Ortak yardımcılar
# --------------------------------------------------------------------------

def _pencere_yok():
    """Windows'ta alt sürecin konsol penceresi açmaması için bayraklar."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)}
    return {}


def _pdf_gecerli_mi(yol):
    try:
        if not os.path.isfile(yol) or os.path.getsize(yol) == 0:
            return False
        with pymupdf.open(yol) as d:
            return d.is_pdf and d.page_count > 0
    except Exception:  # noqa: BLE001
        return False


def _yerine_koy(kaynak, cikti):
    """Geçici dosyayı hedefe taşır (klasörler arası da çalışır)."""
    hedef_klasor = os.path.dirname(os.path.abspath(cikti))
    os.makedirs(hedef_klasor, exist_ok=True)
    gecici = os.path.join(hedef_klasor, "." + os.path.basename(cikti) + ".tmp")
    shutil.copyfile(kaynak, gecici)
    os.replace(gecici, cikti)


# --------------------------------------------------------------------------
# a) Microsoft Word (PowerShell + COM)
# --------------------------------------------------------------------------

def word_var_mi():
    """Windows'ta Microsoft Word (COM: Word.Application) kayıtlı mı?"""
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r"Word.Application\CLSID"):
            return True
    except Exception:  # noqa: BLE001
        return False


def _ps_tirnak(s):
    """PowerShell tek tırnaklı dize: içteki ' karakteri '' olur."""
    return "'" + str(s).replace("'", "''") + "'"


def _word_ile(girdi, cikti):
    gecici = tempfile.mkdtemp(prefix="pdfaraci_word_")
    ara = os.path.join(gecici, "cikti.pdf")
    betik = (
        "$ErrorActionPreference = 'Stop'\n"
        "$w = $null\n"
        "try {\n"
        "  $w = New-Object -ComObject Word.Application\n"
        "  $w.Visible = $false\n"
        "  $w.DisplayAlerts = 0\n"
        "  $d = $w.Documents.Open(%s, $false, $true)\n"
        "  try { $d.ExportAsFixedFormat(%s, 17) }\n"
        "  catch { $d.SaveAs2(%s, 17) }\n"
        "  finally { $d.Close(0) }\n"
        "} finally {\n"
        "  if ($w -ne $null) { $w.Quit(); "
        "[void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($w) }\n"
        "}\n" % (_ps_tirnak(os.path.abspath(girdi)), _ps_tirnak(ara), _ps_tirnak(ara)))
    try:
        sonuc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-Command", betik],
            capture_output=True, timeout=ZAMAN_ASIMI, **_pencere_yok())
        if sonuc.returncode != 0 or not _pdf_gecerli_mi(ara):
            hata = (sonuc.stderr or b"").decode("utf-8", "replace").strip()
            raise WordPdfHatasi("Microsoft Word dönüştüremedi." + (" " + hata[:300] if hata else ""))
        _yerine_koy(ara, cikti)
    except subprocess.TimeoutExpired as e:
        raise WordPdfHatasi("Microsoft Word zaman aşımına uğradı (180 sn).") from e
    except OSError as e:
        raise WordPdfHatasi("PowerShell çalıştırılamadı: %s" % e) from e
    finally:
        shutil.rmtree(gecici, ignore_errors=True)


# --------------------------------------------------------------------------
# b) LibreOffice
# --------------------------------------------------------------------------

def libreoffice_yolu():
    """soffice çalıştırılabilir dosyasının yolu; yoksa None."""
    if os.name == "nt":
        adaylar = []
        for ortam in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
            kok = os.environ.get(ortam)
            if kok:
                adaylar.append(os.path.join(kok, "LibreOffice", "program", "soffice.exe"))
        adaylar += [r"C:\Program Files\LibreOffice\program\soffice.exe",
                    r"C:\Program Files (x86)\LibreOffice\program\soffice.exe"]
        for y in adaylar:
            if os.path.isfile(y):
                return y
        return shutil.which("soffice") or shutil.which("soffice.exe")
    for ad in ("soffice", "libreoffice"):
        y = shutil.which(ad)
        if y:
            return y
    if sys.platform == "darwin":
        y = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
        if os.path.isfile(y):
            return y
    return None


def _libreoffice_ile(girdi, cikti, soffice=None):
    soffice = soffice or libreoffice_yolu()
    if not soffice:
        raise WordPdfHatasi("LibreOffice bulunamadı.")
    gecici = tempfile.mkdtemp(prefix="pdfaraci_lo_")
    try:
        # Açık bir LibreOffice penceresiyle çakışmaması için ayrı kullanıcı profili
        profil = Path(gecici, "profil").as_uri()
        klasor = os.path.join(gecici, "cikti")
        os.makedirs(klasor)
        komut = [soffice, "-env:UserInstallation=" + profil, "--headless", "--norestore",
                 "--nologo", "--convert-to", "pdf", "--outdir", klasor, os.path.abspath(girdi)]
        try:
            sonuc = subprocess.run(komut, capture_output=True, timeout=ZAMAN_ASIMI,
                                   **_pencere_yok())
        except subprocess.TimeoutExpired as e:
            raise WordPdfHatasi("LibreOffice zaman aşımına uğradı (180 sn).") from e
        except OSError as e:
            raise WordPdfHatasi("LibreOffice çalıştırılamadı: %s" % e) from e
        uretilen = os.path.join(klasor, os.path.splitext(os.path.basename(girdi))[0] + ".pdf")
        if not _pdf_gecerli_mi(uretilen):
            pdfler = [f for f in os.listdir(klasor) if f.lower().endswith(".pdf")]
            uretilen = os.path.join(klasor, pdfler[0]) if pdfler else uretilen
        if not _pdf_gecerli_mi(uretilen):
            hata = (sonuc.stderr or b"").decode("utf-8", "replace").strip()
            raise WordPdfHatasi("LibreOffice dönüştüremedi." + (" " + hata[:300] if hata else ""))
        _yerine_koy(uretilen, cikti)
    finally:
        shutil.rmtree(gecici, ignore_errors=True)


# --------------------------------------------------------------------------
# c) Dahili: HTML + pymupdf.Story
# --------------------------------------------------------------------------

def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


SERIF_IPUCLARI = ("times", "serif", "roman", "georgia", "cambria", "garamond", "book",
                  "palatino", "constantia", "crimson", "minion", "baskerville", "bodoni",
                  "century schoolbook", "didot")
MONO_IPUCLARI = ("courier", "mono", "consolas", "lucida console")


def yazi_tipi_esle(ad):
    """Belgedeki yazı tipi adını kayıtlı (Türkçe destekli) bir aileye eşler."""
    from . import yazitipleri
    k = yazitipleri.kayit()
    if ad:
        if ad in k.aileler:
            return ad
        kucuk = ad.lower()
        for mevcut in k.aileler:
            if mevcut.lower() == kucuk:
                return mevcut
        if any(i in kucuk for i in MONO_IPUCLARI):
            for aday in ("Courier New", "Consolas", "Liberation Mono", "DejaVu Sans Mono"):
                if aday in k.aileler:
                    return aday
        if any(i in kucuk for i in SERIF_IPUCLARI) and "sans" not in kucuk:
            for aday in ("Times New Roman", "Crimson Text", "Liberation Serif"):
                if aday in k.aileler:
                    return aday
    return k.varsayilan()


def _story_pdf(html, cikti, sayfa=None, kenar=None, satir=1.15, ek_css="", resimler=None):
    """HTML'i çok sayfalı PDF'ye dizer. sayfa: (gen, yük) pt; kenar: (sol, üst, sağ, alt) pt."""
    from . import nesneler
    gen, yuk = sayfa or tuple(pymupdf.paper_size("a4"))
    sol, ust, sag, alt = kenar or (56.7, 56.7, 56.7, 56.7)
    if gen - sol - sag < 72:
        sol = sag = 36
    if yuk - ust - alt < 72:
        ust = alt = 36
    css, arc = nesneler._css_ve_arsiv(html, satir)
    for ad, veri in (resimler or {}).items():
        arc.add((veri, ad))
    css += "\n" + _TEMEL_CSS + ek_css
    story = pymupdf.Story(html, user_css=css, archive=arc)
    sayfa_r = pymupdf.Rect(0, 0, gen, yuk)
    alan = pymupdf.Rect(sol, ust, gen - sag, yuk - alt)
    buf = io.BytesIO()
    yazici = pymupdf.DocumentWriter(buf)
    devam, n = 1, 0
    while devam:
        dev = yazici.begin_page(sayfa_r)
        devam, _ = story.place(alan)
        story.draw(dev)
        yazici.end_page()
        n += 1
        if n > 5000:  # sonsuz döngü güvencesi
            break
    yazici.close()
    from . import ligatur
    belge = pymupdf.open("pdf", buf.getvalue())
    ligatur.duzelt(belge)  # birleşik harfler (ti, fi…) doğru kopyalansın
    try:
        belge.subset_fonts()
    except Exception:  # noqa: BLE001
        pass
    veri = belge.tobytes(garbage=3, deflate=True)
    hedef_klasor = os.path.dirname(os.path.abspath(cikti))
    os.makedirs(hedef_klasor, exist_ok=True)
    gecici = os.path.join(hedef_klasor, "." + os.path.basename(cikti) + ".tmp")
    with open(gecici, "wb") as f:
        f.write(veri)
    os.replace(gecici, cikti)


_TEMEL_CSS = (
    "p{margin:0 0 4pt 0;}"
    "table{border-collapse:collapse;margin:2pt 0 6pt 0;}"
    "td,th{border:0.75pt solid #000000;padding:2pt 4pt;vertical-align:top;}"
    "td p,th p{margin:0;}"
    "img{vertical-align:baseline;}"
)


# ---------------------------- Düz metin / RTF -----------------------------

def _paragraflardan_html(paragraflar, aile=None, boyut=11):
    """Paragraf listesini HTML'e çevirir; None öğesi sayfa sonudur."""
    aile = aile or yazi_tipi_esle(None)
    parca = []
    sonraki_yeni_sayfa = False
    for p in paragraflar:
        if p is None:
            sonraki_yeni_sayfa = True
            continue
        stil = "font-family:'%s';font-size:%gpt" % (aile, boyut)
        if sonraki_yeni_sayfa:
            stil += ";page-break-before:always"
            sonraki_yeni_sayfa = False
        ic = _esc(p).replace("\t", "    ").replace("\n", "<br/>") if p else "&#160;"
        parca.append('<p style="%s">%s</p>' % (stil, ic))
    return "".join(parca) or "<p>&#160;</p>"


def _txt_oku(yol):
    with open(yol, "rb") as f:
        veri = f.read()
    for kod in ("utf-16",) if veri[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            metin = veri.decode(kod)
            break
        except UnicodeDecodeError:
            continue
    else:
        metin = veri.decode("cp1254", errors="replace")
    metin = metin.replace("\r\n", "\n").replace("\r", "\n")
    paragraflar = []
    for i, sayfa in enumerate(metin.split("\f")):
        if i:
            paragraflar.append(None)
        paragraflar.extend(sayfa.split("\n"))
    while paragraflar and paragraflar[-1] == "":
        paragraflar.pop()
    return paragraflar


# Metin olarak gösterilmeyen RTF hedefleri
_RTF_ATLA = {
    "fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "headerl",
    "headerr", "headerf", "footerl", "footerr", "footerf", "listtable", "listoverridetable",
    "revtbl", "rsidtbl", "generator", "xmlnstbl", "themedata", "colorschememapping",
    "latentstyles", "datastore", "object", "objdata", "fldinst", "bkmkstart", "bkmkend",
    "footnote", "annotation", "atnid", "atnauthor", "filetbl", "pgdsctbl", "mmathPr",
    "listtext", "pntext", "pntxta", "pntxtb", "shppict", "nonshppict", "do", "blipuid",
    "template", "operator", "author", "title", "subject", "keywords", "comment",
}
_RTF_SIMGE = re.compile(r"\\([a-zA-Z]+)(-?\d+)? ?|\\'([0-9a-fA-F]{2})|\\(.)|([{}])|([^\\{}\r\n]+)|[\r\n]+",
                        re.S)


def rtf_metni(veri):
    """Basit RTF metin çıkarıcı. Paragraf listesi döner (None = sayfa sonu)."""
    if isinstance(veri, bytes):
        veri = veri.decode("latin-1")
    kod = "cp1254"
    m = re.search(r"\\ansicpg(\d+)", veri)
    if m:
        kod = "cp" + m.group(1)
        try:
            "a".encode(kod)
        except LookupError:
            kod = "cp1254"
    yigin = []
    atla, uc, atlanacak = False, 1, 0
    paragraflar, cari = [], []
    bekleyen_bayt = bytearray()

    def bayt_bosalt():
        if bekleyen_bayt:
            cari.append(bytes(bekleyen_bayt).decode(kod, errors="replace"))
            bekleyen_bayt.clear()

    def ekle(s):
        bayt_bosalt()
        cari.append(s)

    yildiz = False
    for m in _RTF_SIMGE.finditer(veri):
        sozcuk, sayi, hexb, sembol, parantez, duz = m.groups()
        if parantez == "{":
            yigin.append((atla, uc))
            yildiz = True  # grubun ilk simgesi \* mi diye bakılır
            continue
        if parantez == "}":
            bayt_bosalt()
            if yigin:
                atla, uc = yigin.pop()
            yildiz = False
            continue
        ilk = yildiz
        yildiz = False
        if sozcuk:
            if sozcuk in _RTF_ATLA:
                atla = True
                continue
            if atla:
                continue
            if sozcuk == "uc":
                uc = int(sayi or 1)
            elif sozcuk == "u":
                n = int(sayi or 0)
                if n < 0:
                    n += 65536
                ekle(chr(n))
                atlanacak = uc
            elif sozcuk in ("par", "sect"):
                bayt_bosalt()
                paragraflar.append("".join(cari))
                cari = []
            elif sozcuk == "page":
                bayt_bosalt()
                paragraflar.append("".join(cari))
                cari = []
                paragraflar.append(None)
            elif sozcuk == "line":
                ekle("\n")
            elif sozcuk == "tab":
                ekle("\t")
            elif sozcuk == "cell":
                ekle("\t")
            elif sozcuk == "row":
                bayt_bosalt()
                paragraflar.append("".join(cari).rstrip("\t"))
                cari = []
            elif sozcuk in ("emdash", "endash"):
                ekle("—" if sozcuk == "emdash" else "–")
            elif sozcuk in ("lquote", "rquote"):
                ekle("‘" if sozcuk == "lquote" else "’")
            elif sozcuk in ("ldblquote", "rdblquote"):
                ekle("“" if sozcuk == "ldblquote" else "”")
            elif sozcuk == "bullet":
                ekle("•")
            continue
        if sembol:
            if sembol == "*":
                if ilk:
                    atla = True
                continue
            if atla:
                continue
            if atlanacak:
                atlanacak -= 1
                continue
            if sembol in "\\{}":
                ekle(sembol)
            elif sembol == "~":
                ekle("\u00a0")
            elif sembol == "_":
                ekle("-")
            elif sembol in "\n\r":
                bayt_bosalt()
                paragraflar.append("".join(cari))
                cari = []
            continue
        if hexb:
            if atla:
                continue
            if atlanacak:
                atlanacak -= 1
                continue
            bekleyen_bayt.append(int(hexb, 16))
            continue
        if duz:
            if atla:
                continue
            if atlanacak:
                n = min(atlanacak, len(duz))
                duz = duz[n:]
                atlanacak -= n
            if duz:
                ekle(duz)
    bayt_bosalt()
    if "".join(cari).strip():
        paragraflar.append("".join(cari))
    while paragraflar and (paragraflar[-1] is None or paragraflar[-1] == ""):
        paragraflar.pop()
    return paragraflar


# --------------------------------- DOCX -----------------------------------

_VURGU = {  # WD_COLOR_INDEX adı -> renk
    "YELLOW": "#ffff00", "BRIGHT_GREEN": "#00ff00", "TURQUOISE": "#00ffff", "PINK": "#ff00ff",
    "BLUE": "#0000ff", "RED": "#ff0000", "DARK_BLUE": "#000080", "TEAL": "#008080",
    "GREEN": "#008000", "VIOLET": "#800080", "DARK_RED": "#800000", "DARK_YELLOW": "#808000",
    "GRAY_50": "#808080", "GRAY_25": "#c0c0c0", "BLACK": "#000000", "WHITE": "#ffffff",
}
_VURGU_XML = {  # w:highlight w:val -> renk
    "yellow": "#ffff00", "green": "#00ff00", "cyan": "#00ffff", "magenta": "#ff00ff",
    "blue": "#0000ff", "red": "#ff0000", "darkBlue": "#000080", "darkCyan": "#008080",
    "darkGreen": "#008000", "darkMagenta": "#800080", "darkRed": "#800000",
    "darkYellow": "#808000", "darkGray": "#808080", "lightGray": "#c0c0c0",
    "black": "#000000", "white": "#ffffff",
}
_BASLIK = {1: (1.6, True), 2: (1.35, True), 3: (1.17, True), 4: (1.05, True)}
_RESIM_UZ = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"GIF8": ".gif", b"BM": ".bmp"}


class _DocxHtml:
    """python-docx belgesini sade HTML'e çevirir."""

    def __init__(self, belge):
        self.belge = belge
        self.resimler = {}        # arşiv adı -> bayt
        self.sayaclar = {}        # (numId, ilvl) -> sayı
        self.yeni_sayfa = False
        self._bicim_onbellek = {}
        self.varsayilan_aile, self.varsayilan_boyut = self._varsayilanlar()
        self.numara_bicimi = self._numaralandirma()

    # --- belge geneli ---
    def _varsayilanlar(self):
        ad, boyut = None, 11.0
        try:
            normal = self.belge.styles["Normal"]
            if normal.font.name:
                ad = normal.font.name
            if normal.font.size:
                boyut = normal.font.size.pt
        except Exception:  # noqa: BLE001
            pass
        try:
            kok = self.belge.styles.element
            rpr = kok.find("%s/%s/%s" % (_w("docDefaults"), _w("rPrDefault"), _w("rPr")))
            if rpr is not None:
                if ad is None:
                    rf = rpr.find(_w("rFonts"))
                    if rf is not None:
                        ad = rf.get(_w("ascii")) or rf.get(_w("hAnsi"))
                        if not ad and rf.get(_w("asciiTheme")):
                            ad = "Calibri" if "minor" in rf.get(_w("asciiTheme")) else "Calibri Light"
                if boyut == 11.0:
                    sz = rpr.find(_w("sz"))
                    if sz is not None and sz.get(_w("val")):
                        boyut = int(sz.get(_w("val"))) / 2
        except Exception:  # noqa: BLE001
            pass
        return yazi_tipi_esle(ad), boyut

    def _numaralandirma(self):
        """(numId, ilvl) -> (numFmt, lvlText) eşlemesi."""
        sonuc = {}
        try:
            num_kok = self.belge.part.numbering_part.element
        except Exception:  # noqa: BLE001
            return sonuc
        soyutlar = {}
        for an in num_kok.findall(_w("abstractNum")):
            seviyeler = {}
            for lvl in an.findall(_w("lvl")):
                fmt = lvl.find(_w("numFmt"))
                txt = lvl.find(_w("lvlText"))
                ind = lvl.find("%s/%s" % (_w("pPr"), _w("ind")))
                sol = None
                if ind is not None:
                    deger = ind.get(_w("left")) or ind.get(_w("start"))
                    if deger and deger.lstrip("-").isdigit():
                        sol = int(deger) / 20.0
                seviyeler[int(lvl.get(_w("ilvl"), "0"))] = (
                    fmt.get(_w("val")) if fmt is not None else "decimal",
                    txt.get(_w("val")) if txt is not None else "%1.", sol)
            soyutlar[an.get(_w("abstractNumId"))] = seviyeler
        for num in num_kok.findall(_w("num")):
            a = num.find(_w("abstractNumId"))
            if a is None:
                continue
            for ilvl, deger in soyutlar.get(a.get(_w("val")), {}).items():
                sonuc[(num.get(_w("numId")), ilvl)] = deger
        return sonuc

    def bolum_olcusu(self):
        """(sayfa (gen, yük), kenar (sol, üst, sağ, alt)) pt cinsinden."""
        try:
            b = self.belge.sections[0]
            gen = b.page_width.pt if b.page_width else 595.3
            yuk = b.page_height.pt if b.page_height else 841.9

            def k(v, vars_):
                return v.pt if v is not None else vars_
            kenar = (k(b.left_margin, 56.7), k(b.top_margin, 56.7),
                     k(b.right_margin, 56.7), k(b.bottom_margin, 56.7))
            return (gen, yuk), kenar
        except Exception:  # noqa: BLE001
            return tuple(pymupdf.paper_size("a4")), (56.7,) * 4

    # --- ana dönüşüm ---
    def html(self):
        govde = self._ogeler(self.belge.element.body)
        return govde or "<p>&#160;</p>"

    def _ogeler(self, kok, hucre_ici=False):
        from docx.table import Table
        from docx.text.paragraph import Paragraph
        parca = []
        for el in kok.iterchildren():
            if el.tag == _w("p"):
                parca.append(self._paragraf(Paragraph(el, self.belge.part), hucre_ici))
                # Bölüm sonu (sürekli değilse) sonraki içeriği yeni sayfaya taşır
                ppr = el.find(_w("pPr"))
                bolum = ppr.find(_w("sectPr")) if ppr is not None else None
                if bolum is not None and not hucre_ici:
                    tur = bolum.find(_w("type"))
                    if tur is None or tur.get(_w("val")) != "continuous":
                        self.yeni_sayfa = True
            elif el.tag == _w("tbl"):
                parca.append(self._tablo(Table(el, self.belge.part)))
            elif el.tag == _w("sdt"):
                ic = el.find(_w("sdtContent"))
                if ic is not None:
                    parca.append(self._ogeler(ic, hucre_ici))
        return "".join(parca)

    # --- paragraf ---
    def _stil_zinciri(self, stil):
        while stil is not None:
            yield stil
            stil = getattr(stil, "base_style", None)

    def _baslik_duzeyi(self, par):
        try:
            for st in self._stil_zinciri(par.style):
                ad = (st.name or "").lower()
                m = re.match(r"(heading|başlık|baslik)\s*(\d)", ad)
                if m:
                    return int(m.group(2))
                if ad == "title":
                    return 0
        except Exception:  # noqa: BLE001
            pass
        ppr = par._p.pPr
        if ppr is not None:
            ol = ppr.find(_w("outlineLvl"))
            if ol is not None and ol.get(_w("val")) is not None:
                v = int(ol.get(_w("val")))
                if v < 9:
                    return v + 1
        return None

    def _hiza(self, par):
        hiza = None
        try:
            hiza = par.alignment
            if hiza is None:
                for st in self._stil_zinciri(par.style):
                    if st.paragraph_format.alignment is not None:
                        hiza = st.paragraph_format.alignment
                        break
        except Exception:  # noqa: BLE001
            pass
        ad = getattr(hiza, "name", "") or ""
        if ad.startswith("CENTER"):
            return "center"
        if ad.startswith("RIGHT") or ad == "END":
            return "right"
        if ad.startswith("JUSTIFY") or ad.startswith("DISTRIBUTE") or ad == "THAI_JUSTIFY":
            return "justify"
        return "left"

    def _numara(self, par):
        """Liste öneki ('• ', '1. ') ve düzey; liste değilse (None, 0)."""
        num_id = ilvl = None
        ppr = par._p.pPr
        kaynaklar = [ppr] if ppr is not None else []
        try:
            for st in self._stil_zinciri(par.style):
                kaynaklar.append(st.element.pPr)
        except Exception:  # noqa: BLE001
            pass
        for p in kaynaklar:
            if p is None:
                continue
            npr = p.find(_w("numPr"))
            if npr is None:
                continue
            ni = npr.find(_w("numId"))
            il = npr.find(_w("ilvl"))
            if num_id is None and ni is not None:
                num_id = ni.get(_w("val"))
            if ilvl is None and il is not None:
                ilvl = int(il.get(_w("val")))
        if not num_id or num_id == "0":
            return None, 0
        ilvl = ilvl or 0
        fmt, metin, girinti = self.numara_bicimi.get((num_id, ilvl), ("bullet", "•", None))
        self._liste_girinti = girinti
        anahtar = (num_id, ilvl)
        if fmt == "bullet" or fmt == "none":
            return ("• " if fmt == "bullet" else ""), ilvl
        self.sayaclar[anahtar] = self.sayaclar.get(anahtar, 0) + 1
        for k in list(self.sayaclar):  # alt düzeyler yeniden başlar
            if k[0] == num_id and k[1] > ilvl:
                del self.sayaclar[k]
        n = self.sayaclar[anahtar]

        def bicimle(v, f):
            if f == "lowerLetter":
                return chr(ord("a") + (v - 1) % 26)
            if f == "upperLetter":
                return chr(ord("A") + (v - 1) % 26)
            if f in ("lowerRoman", "upperRoman"):
                r = _roma(v)
                return r.lower() if f == "lowerRoman" else r
            return str(v)

        def yer(m):
            d = int(m.group(1)) - 1
            if d == ilvl:
                return bicimle(n, fmt)
            f2 = self.numara_bicimi.get((num_id, d), ("decimal", "", None))[0]
            return bicimle(max(1, self.sayaclar.get((num_id, d), 1)), f2)
        onek = re.sub(r"%(\d)", yer, metin or "%1.")
        return onek + " ", ilvl

    def _bosluk(self, par, ad):
        try:
            v = getattr(par.paragraph_format, ad)
            if v is None:
                for st in self._stil_zinciri(par.style):
                    v = getattr(st.paragraph_format, ad)
                    if v is not None:
                        break
            return v.pt if v is not None else None
        except Exception:  # noqa: BLE001
            return None

    def _paragraf(self, par, hucre_ici=False):
        duzey = self._baslik_duzeyi(par)
        onek, liste_duzey = self._numara(par)
        stil = ["text-align:%s" % self._hiza(par)]
        if self.yeni_sayfa:
            stil.append("page-break-before:always")
            self.yeni_sayfa = False
        try:
            if par.paragraph_format.page_break_before:
                stil.append("page-break-before:always")
        except Exception:  # noqa: BLE001
            pass
        once = self._bosluk(par, "space_before")
        sonra = self._bosluk(par, "space_after")
        if duzey is not None:
            once = 10 if once is None else once
            sonra = 4 if sonra is None else sonra
        if not hucre_ici:
            stil.append("margin-top:%gpt" % (once or 0))
            stil.append("margin-bottom:%gpt" % (4 if sonra is None else min(sonra, 36)))
        sol = self._bosluk(par, "left_indent") or 0
        ilk = self._bosluk(par, "first_line_indent") or 0
        if onek is not None:
            liste_sol = getattr(self, "_liste_girinti", None) or 18 * (liste_duzey + 1)
            sol = max(sol, liste_sol)
            ilk = -min(14, sol)
        if sol:
            stil.append("margin-left:%gpt" % max(0, sol))
        if ilk:
            stil.append("text-indent:%gpt" % ilk)
        # Paragrafa ait taban biçim (başlık ölçeği)
        olcek, kalin = (1.0, False)
        if duzey is not None:
            olcek, kalin = _BASLIK.get(duzey, (1.0, True)) if duzey else (2.0, False)
        icerik = self._paragraf_ici(par, olcek, kalin)
        if onek:
            ilk_bicim = self._ilk_span_stili(par, olcek, kalin)
            icerik = '<span style="%s">%s</span>' % (ilk_bicim, _esc(onek)) + icerik
        if not icerik.strip() or icerik.endswith("<br/>"):
            icerik += '<span style="%s">&#160;</span>' % self._ilk_span_stili(par, olcek, kalin)
        return '<p style="%s">%s</p>' % (";".join(stil), icerik)

    def _ilk_span_stili(self, par, olcek, kalin):
        runs = par.runs
        if runs:
            return self._run_stili(runs[0], par, olcek, kalin)
        return "font-family:'%s';font-size:%gpt%s" % (
            self._par_aile(par), self._par_boyut(par) * olcek, ";font-weight:bold" if kalin else "")

    def _par_aile(self, par):
        try:
            for st in self._stil_zinciri(par.style):
                if st.font.name:
                    return yazi_tipi_esle(st.font.name)
        except Exception:  # noqa: BLE001
            pass
        return self.varsayilan_aile

    def _par_boyut(self, par):
        try:
            for st in self._stil_zinciri(par.style):
                if st.font.size:
                    return st.font.size.pt
        except Exception:  # noqa: BLE001
            pass
        return self.varsayilan_boyut

    def _par_ozellik(self, par, ad):
        try:
            for st in self._stil_zinciri(par.style):
                v = getattr(st.font, ad)
                if v is not None:
                    return v
        except Exception:  # noqa: BLE001
            pass
        return None

    def _paragraf_ici(self, par, olcek, kalin):
        from docx.text.run import Run
        parca = []

        def gez(kok):
            for el in kok.iterchildren():
                if el.tag == _w("r"):
                    parca.append(self._run(Run(el, par), par, olcek, kalin))
                elif el.tag in (_w("hyperlink"), _w("smartTag"), _w("ins"), _w("fldSimple")):
                    gez(el)
                elif el.tag == _w("sdt"):
                    ic = el.find(_w("sdtContent"))
                    if ic is not None:
                        gez(ic)
        gez(par._p)
        return "".join(parca)

    def _run_stili(self, run, par, olcek, kalin_taban):
        f = run.font

        def oz(ad):
            v = getattr(f, ad)
            if v is None:
                try:
                    if run.style is not None and getattr(run.style.font, ad) is not None:
                        return getattr(run.style.font, ad)
                except Exception:  # noqa: BLE001
                    pass
                v = self._par_ozellik(par, ad)
            return v
        aile = yazi_tipi_esle(f.name) if f.name else None
        if aile is None:
            try:
                if run.style is not None and run.style.font.name:
                    aile = yazi_tipi_esle(run.style.font.name)
            except Exception:  # noqa: BLE001
                pass
        aile = aile or self._par_aile(par)
        boyut = f.size.pt if f.size else None
        if boyut is None:
            try:
                if run.style is not None and run.style.font.size:
                    boyut = run.style.font.size.pt
            except Exception:  # noqa: BLE001
                pass
        if boyut is None:
            boyut = self._par_boyut(par) * olcek
        stil = ["font-family:'%s'" % aile, "font-size:%gpt" % boyut]
        kalin = oz("bold")
        if kalin or (kalin is None and kalin_taban):
            stil.append("font-weight:bold")
        if oz("italic"):
            stil.append("font-style:italic")
        dek = []
        alti = oz("underline")
        if alti and alti is not False and getattr(alti, "name", "") != "NONE":
            dek.append("underline")
        if oz("strike") or oz("double_strike"):
            dek.append("line-through")
        if dek:
            stil.append("text-decoration:" + " ".join(dek))
        renk = None
        try:
            if f.color is not None and f.color.type is not None and f.color.rgb is not None:
                renk = "#" + str(f.color.rgb)
        except Exception:  # noqa: BLE001
            pass
        if renk is None:
            try:
                for st in ([run.style] if run.style is not None else []) + list(
                        self._stil_zinciri(par.style)):
                    if st.font.color is not None and st.font.color.rgb is not None:
                        renk = "#" + str(st.font.color.rgb)
                        break
            except Exception:  # noqa: BLE001
                pass
        if renk:
            stil.append("color:%s" % renk.lower())
        arka = None
        rpr = run._r.rPr
        if rpr is not None:
            hl = rpr.find(_w("highlight"))
            if hl is not None:
                arka = _VURGU_XML.get(hl.get(_w("val")))
            shd = rpr.find(_w("shd"))
            if arka is None and shd is not None:
                dolgu = shd.get(_w("fill"))
                if dolgu and re.fullmatch(r"[0-9A-Fa-f]{6}", dolgu) and dolgu.upper() != "FFFFFF":
                    arka = "#" + dolgu.lower()
            va = rpr.find(_w("vertAlign"))
            if va is not None and va.get(_w("val")) in ("superscript", "subscript"):
                stil.append("vertical-align:%s" % ("super" if va.get(_w("val")) == "superscript"
                                                   else "sub"))
                stil[1] = "font-size:%gpt" % (boyut * 0.65)
            if rpr.find(_w("caps")) is not None and rpr.find(_w("caps")).get(_w("val"), "1") not in ("0", "false"):
                stil.append("text-transform:uppercase")
        if arka is None:
            try:
                hc = f.highlight_color
                if hc is not None:
                    arka = _VURGU.get(getattr(hc, "name", ""))
            except Exception:  # noqa: BLE001
                pass
        if arka:
            stil.append("background-color:%s" % arka)
        return ";".join(stil)

    def _run(self, run, par, olcek, kalin):
        stil = self._run_stili(run, par, olcek, kalin)
        parca, metin = [], []
        rpr = run._r.rPr
        buyuk = (rpr is not None and rpr.find(_w("caps")) is not None)

        def metni_bosalt():
            if metin:
                s = "".join(metin)
                if buyuk:
                    s = s.replace("i", "İ").upper()
                parca.append('<span style="%s">%s</span>' % (stil, _esc(s)))
                metin.clear()

        for el in run._r.iterchildren():
            t = el.tag
            if t == _w("t"):
                metin.append(el.text or "")
            elif t == _w("tab"):
                metin.append("\u00a0" * 4)
            elif t in (_w("noBreakHyphen"), _w("softHyphen")):
                metin.append("-" if t == _w("noBreakHyphen") else "")
            elif t == _w("sym"):
                kodu = el.get(_w("char"))
                try:
                    metin.append(chr(int(kodu, 16)) if kodu else "")
                except ValueError:
                    pass
            elif t in (_w("br"), _w("cr")):
                metni_bosalt()
                if el.get(_w("type")) == "page":
                    parca.append("\x00SAYFA\x00")
                else:
                    parca.append("<br/>")
            elif t == _w("lastRenderedPageBreak"):
                continue
            elif t in (_w("drawing"), _w("pict"), "{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"):
                metni_bosalt()
                parca.append(self._resim(el))
        metni_bosalt()
        return "".join(parca)

    def _resim(self, el):
        """drawing/pict içindeki resim(ler)i <img> olarak döndürür."""
        parca = []
        bliplar = el.iter("{%s}blip" % A_NS)
        for blip in bliplar:
            rid = blip.get("{%s}embed" % R_NS) or blip.get("{%s}link" % R_NS)
            gen = yuk = None
            ust = blip
            while ust is not None and ust.tag not in ("{%s}inline" % WP_NS, "{%s}anchor" % WP_NS):
                ust = ust.getparent()
            if ust is not None:
                ext = ust.find("{%s}extent" % WP_NS)
                if ext is not None:
                    gen = int(ext.get("cx", "0")) / EMU_PT
                    yuk = int(ext.get("cy", "0")) / EMU_PT
            parca.append(self._img(rid, gen, yuk))
            break  # AlternateContent'te aynı resim iki kez olabilir
        if not parca:
            for im in el.iter("{%s}imagedata" % V_NS):
                rid = im.get("{%s}id" % R_NS)
                parca.append(self._img(rid, None, None))
                break
        return "".join(parca)

    def _img(self, rid, gen, yuk):
        if not rid:
            return ""
        try:
            parca = self.belge.part.related_parts[rid]
            veri = parca.blob
        except Exception:  # noqa: BLE001
            return ""
        uz = next((u for b, u in _RESIM_UZ.items() if veri.startswith(b)), None)
        if uz is None or uz in (".gif", ".bmp"):
            try:  # MuPDF'nin okuyabildiği her biçimi PNG'ye çevir (emf/wmf desteklenmez)
                veri = pymupdf.Pixmap(veri).tobytes("png")
                uz = ".png"
            except Exception:  # noqa: BLE001
                return ""
        ad = "resim%d%s" % (len(self.resimler) + 1, uz)
        self.resimler[ad] = veri
        if not gen or not yuk:
            try:
                pm = pymupdf.Pixmap(veri)
                gen, yuk = pm.width * 0.75, pm.height * 0.75
            except Exception:  # noqa: BLE001
                gen, yuk = 200, 150
        return '<img src="%s" style="width:%.2fpt;height:%.2fpt"/>' % (ad, gen, yuk)

    # --- tablo ---
    def _tablo(self, tablo):
        tbl = tablo._tbl
        izgara = [int(g.get(_w("w"), "0") or 0) for g in tbl.iter(_w("gridCol"))]
        toplam = sum(izgara) or 1
        satirlar = []
        ilk_sayfa_kesmesi = self.yeni_sayfa
        self.yeni_sayfa = False
        for tr in tbl.findall(_w("tr")):
            hucreler = []
            sutun = 0
            for tc in tr.findall(_w("tc")):
                tcpr = tc.find(_w("tcPr"))
                yayilma = 1
                birlesik_devam = False
                arka = None
                if tcpr is not None:
                    gs = tcpr.find(_w("gridSpan"))
                    if gs is not None:
                        yayilma = int(gs.get(_w("val"), "1"))
                    vm = tcpr.find(_w("vMerge"))
                    if vm is not None and vm.get(_w("val"), "continue") == "continue":
                        birlesik_devam = True
                    shd = tcpr.find(_w("shd"))
                    if shd is not None:
                        dolgu = shd.get(_w("fill"))
                        if dolgu and re.fullmatch(r"[0-9A-Fa-f]{6}", dolgu):
                            arka = "#" + dolgu.lower()
                gen_tw = sum(izgara[sutun:sutun + yayilma]) if izgara else 0
                sutun += yayilma
                stil = []
                if gen_tw:
                    stil.append("width:%.1f%%" % (100.0 * gen_tw / toplam))
                if arka and arka != "#ffffff":
                    stil.append("background-color:%s" % arka)
                if birlesik_devam:
                    stil.append("border-top:0")
                    ic = "<p>&#160;</p>"
                else:
                    ic = self._ogeler(tc, hucre_ici=True) or "<p>&#160;</p>"
                hucreler.append('<td%s%s>%s</td>' % (
                    ' colspan="%d"' % yayilma if yayilma > 1 else "",
                    ' style="%s"' % ";".join(stil) if stil else "", ic))
            satirlar.append("<tr>%s</tr>" % "".join(hucreler))
        stil = "width:100%"
        if ilk_sayfa_kesmesi:
            stil += ";page-break-before:always"
        return '<table style="%s">%s</table>' % (stil, "".join(satirlar))


def _roma(n):
    sonuc = ""
    for deger, harf in ((1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                        (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"),
                        (4, "IV"), (1, "I")):
        while n >= deger:
            sonuc += harf
            n -= deger
    return sonuc


def _sayfa_sonlarini_isle(html):
    """Paragraf içindeki sayfa sonu işaretlerini paragrafı bölerek uygular."""
    if "\x00SAYFA\x00" not in html:
        return html

    def bol(m):
        acilis, ic = m.group(1), m.group(2)
        parcalar = ic.split("\x00SAYFA\x00")
        stil_m = re.search(r'style="([^"]*)"', acilis)
        stil = stil_m.group(1) if stil_m else ""
        stil_yeni = ";".join(s for s in stil.split(";") if s and not s.startswith("page-break-before")
                             and not s.startswith("margin-top"))
        sonuc = []
        for i, p in enumerate(parcalar):
            if i == 0:
                if p.strip():
                    sonuc.append("%s%s</p>" % (acilis, p))
                continue
            s = stil_yeni + ";page-break-before:always;margin-top:0"
            if p.strip():
                sonuc.append('<p style="%s">%s</p>' % (s, p))
            else:
                # Sayfa sonundan sonra boş kalan kısım: yeni sayfa sonraki paragrafa geçer
                sonuc.append("\x00SONRAKI\x00")
        return "".join(sonuc)
    html = re.sub(r'(<p[^>]*>)(.*?)</p>', lambda m: bol(m) if "\x00SAYFA\x00" in m.group(2)
                  else m.group(0), html, flags=re.S)
    # Boş kalan sayfa sonu: sonraki <p> ya da <table> yeni sayfada başlar
    while "\x00SONRAKI\x00" in html:
        i = html.index("\x00SONRAKI\x00")
        once, sonra = html[:i], html[i + len("\x00SONRAKI\x00"):]
        m = re.search(r'<(p|table)( style="([^"]*)")?', sonra)
        if not m:
            html = once + '<p style="page-break-before:always">&#160;</p>' + sonra
            continue
        stil = m.group(3) or ""
        if "page-break-before" not in stil:
            stil = (stil + ";" if stil else "") + "page-break-before:always"
        sonra = sonra[:m.start()] + '<%s style="%s"' % (m.group(1), stil) + sonra[m.end():]
        html = once + sonra
    return html


def _docx_dahili(girdi, cikti):
    try:
        import docx
    except ImportError as e:
        raise WordPdfHatasi("python-docx paketi bulunamadı.") from e
    try:
        belge = docx.Document(girdi)
    except Exception as e:  # noqa: BLE001
        raise WordPdfHatasi("Word belgesi okunamadı: %s" % e) from e
    cevirici = _DocxHtml(belge)
    html = _sayfa_sonlarini_isle(cevirici.html())
    sayfa, kenar = cevirici.bolum_olcusu()
    _story_pdf(html, cikti, sayfa, kenar, resimler=cevirici.resimler)


def _dahili(girdi, cikti):
    uz = os.path.splitext(girdi)[1].lower()
    if uz == ".docx":
        _docx_dahili(girdi, cikti)
    elif uz == ".txt":
        _story_pdf(_paragraflardan_html(_txt_oku(girdi)), cikti)
    elif uz == ".rtf" or (uz == ".doc" and _rtf_mi(girdi)):
        with open(girdi, "rb") as f:
            paragraflar = rtf_metni(f.read())
        _story_pdf(_paragraflardan_html(paragraflar), cikti)
    else:
        raise WordPdfHatasi("Bu dosya türü için Microsoft Word ya da LibreOffice gerekli.")


def _rtf_mi(yol):
    try:
        with open(yol, "rb") as f:
            return f.read(5) == b"{\\rtf"
    except OSError:
        return False


def dahili_destekler_mi(yol):
    uz = os.path.splitext(yol)[1].lower()
    return uz in (".docx", ".txt", ".rtf") or (uz == ".doc" and _rtf_mi(yol))


# --------------------------------------------------------------------------
# Giriş noktası
# --------------------------------------------------------------------------

def donustur(girdi_yolu, cikti_yolu, yontem="otomatik"):
    """Word belgesini PDF'ye çevirir; kullanılan yöntemin adını döndürür.

    yontem: "otomatik" | "word" | "libreoffice" | "dahili"
    Dönüş: "word", "libreoffice" ya da "dahili".
    """
    if not os.path.isfile(girdi_yolu):
        raise WordPdfHatasi("Dosya bulunamadı: %s" % girdi_yolu)
    uz = os.path.splitext(girdi_yolu)[1].lower()
    if uz not in GIRDILER:
        raise WordPdfHatasi("Desteklenmeyen dosya türü: %s (desteklenenler: %s)"
                            % (uz or "uzantısız", ", ".join(GIRDILER)))
    if yontem == "word":
        if not word_var_mi():
            raise WordPdfHatasi("Microsoft Word bulunamadı.")
        _word_ile(girdi_yolu, cikti_yolu)
        return "word"
    if yontem == "libreoffice":
        _libreoffice_ile(girdi_yolu, cikti_yolu)
        return "libreoffice"
    if yontem == "dahili":
        _dahili(girdi_yolu, cikti_yolu)
        return "dahili"
    if yontem != "otomatik":
        raise WordPdfHatasi("Bilinmeyen yöntem: %s" % yontem)

    hatalar = []
    if word_var_mi():
        try:
            _word_ile(girdi_yolu, cikti_yolu)
            return "word"
        except WordPdfHatasi as e:
            hatalar.append(str(e))
    soffice = libreoffice_yolu()
    if soffice:
        try:
            _libreoffice_ile(girdi_yolu, cikti_yolu, soffice)
            return "libreoffice"
        except WordPdfHatasi as e:
            hatalar.append(str(e))
    if not dahili_destekler_mi(girdi_yolu):
        mesaj = "Bu dosya türü için Microsoft Word ya da LibreOffice gerekli."
        if hatalar:
            mesaj += "\n" + "\n".join(hatalar)
        raise WordPdfHatasi(mesaj)
    _dahili(girdi_yolu, cikti_yolu)
    return "dahili"
