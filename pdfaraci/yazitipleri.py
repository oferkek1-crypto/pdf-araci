"""Yazı tipi kaydı: programla gelen, Windows'ta yüklü ve kullanıcının eklediği
yazı tipleri. Hepsi Türkçe karakter (ğ ş ı İ ç ö ü) destekler ya da denetlenir.
"""
import os
import shutil
import sys

import pymupdf

STILLER = ("r", "b", "i", "bi")  # normal, kalın, italik, kalın italik
TR_HARFLER = "ğĞşŞıİçÇöÖüÜ"


def _paket_klasoru():
    taban = getattr(sys, "_MEIPASS", None)
    if taban:
        return os.path.join(taban, "pdfaraci", "fonts")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


def kullanici_klasoru():
    """Kullanıcının eklediği yazı tiplerinin klasörü."""
    if os.name == "nt":
        kok = os.environ.get("APPDATA") or os.path.expanduser("~")
    else:
        kok = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(kok, "Pedefe", "fonts")


# Programla gelen (açık lisanslı) yazı tipleri
GOMULU = {
    "Andika": ("Andika-Regular", "Andika-Bold", "Andika-Italic", "Andika-BoldItalic"),
    "Lato": ("Lato-Regular", "Lato-Bold", "Lato-Italic", "Lato-BoldItalic"),
    "PT Sans": ("PT_Sans-Web-Regular", "PT_Sans-Web-Bold", "PT_Sans-Web-Italic",
                "PT_Sans-Web-BoldItalic"),
    "Crimson Text": ("CrimsonText-Regular", "CrimsonText-Bold", "CrimsonText-Italic",
                     "CrimsonText-BoldItalic"),
    "Ubuntu": ("Ubuntu-Regular", "Ubuntu-Bold", "Ubuntu-Italic", "Ubuntu-BoldItalic"),
    "Kalam": ("Kalam-Regular", "Kalam-Bold", None, None),
    "Patrick Hand": ("PatrickHand-Regular", None, None, None),
    "Courgette": ("Courgette-Regular", None, None, None),
    "Pacifico": ("Pacifico-Regular", None, None, None),
    "Lobster": ("Lobster-Regular", None, None, None),
    "Amatic SC": ("AmaticSC-Regular", "AmaticSC-Bold", None, None),
    "Special Elite": ("SpecialElite-Regular", None, None, None),
    "Sriracha": ("Sriracha-Regular", None, None, None),
}

# Windows'ta yaygın yazı tipleri (dosya varsa listeye girer)
WINDOWS = {
    "Arial": ("arial", "arialbd", "ariali", "arialbi"),
    "Calibri": ("calibri", "calibrib", "calibrii", "calibriz"),
    "Times New Roman": ("times", "timesbd", "timesi", "timesbi"),
    "Verdana": ("verdana", "verdanab", "verdanai", "verdanaz"),
    "Tahoma": ("tahoma", "tahomabd", None, None),
    "Georgia": ("georgia", "georgiab", "georgiai", "georgiaz"),
    "Trebuchet MS": ("trebuc", "trebucbd", "trebucit", "trebucbi"),
    "Segoe UI": ("segoeui", "segoeuib", "segoeuii", "segoeuiz"),
    "Comic Sans MS": ("comic", "comicbd", "comici", "comicz"),
    "Courier New": ("cour", "courbd", "couri", "courbi"),
    "Consolas": ("consola", "consolab", "consolai", "consolaz"),
    "Candara": ("candara", "candarab", "candarai", "candaraz"),
    "Corbel": ("corbel", "corbelb", "corbeli", "corbelz"),
    "Constantia": ("constan", "constanb", "constani", "constanz"),
    "Palatino Linotype": ("pala", "palab", "palai", "palabi"),
    "Segoe Print": ("segoepr", "segoeprb", None, None),
    "Segoe Script": ("segoesc", "segoescb", None, None),
    "Century Gothic": ("gothic", "gothicb", "gothici", "gothicbi"),
    "Garamond": ("gara", "garabd", "garait", None),
    "Book Antiqua": ("bkant", "antquab", "antquai", "antquabi"),
    "Bookman Old Style": ("bookos", "bookosb", "bookosi", "bookosbi"),
    "Franklin Gothic Medium": ("framd", None, "framdit", None),
    "Lucida Sans Unicode": ("l_10646", None, None, None),
    "Sylfaen": ("sylfaen", None, None, None),
}

# Linux/macOS geliştirme ortamı için
DIGER = {
    "DejaVu Sans": ("/usr/share/fonts/truetype/dejavu/DejaVuSans",
                    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold", None, None),
    "Liberation Sans": tuple(f"/usr/share/fonts/truetype/liberation/LiberationSans-{s}"
                             for s in ("Regular", "Bold", "Italic", "BoldItalic")),
    "Liberation Serif": tuple(f"/usr/share/fonts/truetype/liberation/LiberationSerif-{s}"
                              for s in ("Regular", "Bold", "Italic", "BoldItalic")),
}

VARSAYILAN_SIRA = ("Calibri", "Arial", "PT Sans", "Lato")


class Aile:
    def __init__(self, ad, dosyalar, kaynak):
        self.ad = ad
        self.dosyalar = dosyalar  # {"r": yol, ...}
        self.kaynak = kaynak      # "Program", "Windows", "Eklenen"

    def dosya(self, kalin=False, italik=False):
        anahtar = ("b" if kalin else "") + ("i" if italik else "") or "r"
        for a in (anahtar, "b" if kalin else "r", "i" if italik else "r", "r"):
            if self.dosyalar.get(a):
                return self.dosyalar[a]
        return next(iter(self.dosyalar.values()))

    def var_mi(self, stil):
        return bool(self.dosyalar.get(stil))

    def __repr__(self):
        return f"Aile({self.ad!r}, {self.kaynak}, {sorted(self.dosyalar)})"


def _bul(yol_govde):
    for uz in (".ttf", ".TTF", ".otf", ".OTF"):
        if os.path.isfile(yol_govde + uz):
            return yol_govde + uz
    return None


def turkce_mi(yol):
    try:
        f = pymupdf.Font(fontfile=yol)
        return all(f.has_glyph(ord(c)) for c in TR_HARFLER)
    except Exception:  # noqa: BLE001
        return False


def _dosyadan_aile(yol):
    """Kullanıcı yazı tipi dosyasından (aile adı, stil) çıkarır."""
    f = pymupdf.Font(fontfile=yol)
    ad = f.name or os.path.splitext(os.path.basename(yol))[0]
    kalin = bool(getattr(f, "is_bold", False))
    italik = bool(getattr(f, "is_italic", False))
    for kelime in ("Bold Italic", "BoldItalic", "Bold Oblique", "Italic", "Oblique",
                   "Bold", "Regular", "Normal", "Book"):
        if ad.endswith(" " + kelime):
            ad = ad[: -len(kelime) - 1]
            kalin = kalin or "Bold" in kelime
            italik = italik or ("Italic" in kelime or "Oblique" in kelime)
            break
    stil = ("b" if kalin else "") + ("i" if italik else "") or "r"
    return ad.strip(), stil


class Kayit:
    def __init__(self):
        self.aileler = {}
        self.yenile()

    def yenile(self):
        self.aileler = {}
        paket = _paket_klasoru()
        for ad, govdeler in GOMULU.items():
            d = {s: _bul(os.path.join(paket, g)) for s, g in zip(STILLER, govdeler) if g}
            d = {k: v for k, v in d.items() if v}
            if d.get("r"):
                self.aileler[ad] = Aile(ad, d, "Program")
        win = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")
        yerel = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")
        for ad, govdeler in WINDOWS.items():
            d = {}
            for s, g in zip(STILLER, govdeler):
                if g:
                    y = _bul(os.path.join(win, g)) or (_bul(os.path.join(yerel, g)) if yerel else None)
                    if y:
                        d[s] = y
            if d.get("r"):
                self.aileler[ad] = Aile(ad, d, "Windows")
        if os.name != "nt":
            for ad, govdeler in DIGER.items():
                d = {s: _bul(g) for s, g in zip(STILLER, govdeler) if g}
                d = {k: v for k, v in d.items() if v}
                if d.get("r"):
                    self.aileler[ad] = Aile(ad, d, "Sistem")
        eski = os.path.join(os.path.dirname(os.path.dirname(kullanici_klasoru())), "PDFAraci", "fonts")
        for k in (eski, kullanici_klasoru()):  # eski "PDF Aracı" klasörü de taranır
            if not os.path.isdir(k):
                continue
            for dosya in sorted(os.listdir(k)):
                if not dosya.lower().endswith((".ttf", ".otf")):
                    continue
                yol = os.path.join(k, dosya)
                try:
                    ad, stil = _dosyadan_aile(yol)
                except Exception:  # noqa: BLE001
                    continue
                a = self.aileler.get(ad)
                if a is None or a.kaynak != "Eklenen":
                    a = Aile(ad, {}, "Eklenen")
                    self.aileler[ad] = a
                a.dosyalar[stil] = yol
                if "r" not in a.dosyalar:
                    a.dosyalar["r"] = yol

    def adlar(self):
        return sorted(self.aileler, key=lambda s: s.lower())

    def varsayilan(self):
        for ad in VARSAYILAN_SIRA:
            if ad in self.aileler:
                return ad
        return self.adlar()[0]

    def aile(self, ad):
        return self.aileler.get(ad) or self.aileler[self.varsayilan()]

    def ekle(self, yol):
        """Kullanıcının seçtiği .ttf/.otf dosyasını kopyalar; (aile adı, Türkçe mi) döner."""
        ad, _ = _dosyadan_aile(yol)
        tr = turkce_mi(yol)
        k = kullanici_klasoru()
        os.makedirs(k, exist_ok=True)
        hedef = os.path.join(k, os.path.basename(yol))
        if os.path.abspath(hedef) != os.path.abspath(yol):
            shutil.copyfile(yol, hedef)
        self.yenile()
        return ad, tr

    def tum_dosyalar(self):
        for a in self.aileler.values():
            for yol in a.dosyalar.values():
                yield a.ad, yol


_KAYIT = None


def kayit():
    global _KAYIT
    if _KAYIT is None:
        _KAYIT = Kayit()
    return _KAYIT
