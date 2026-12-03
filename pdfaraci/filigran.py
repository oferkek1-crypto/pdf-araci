"""Filigran (watermark) ekleme, bulma ve kaldırma.

Pedefe filigranları sayfa İÇERİĞİNE eklenir (açıklama/annotation değildir):
filigran geçici bir PDF sayfasında yatay olarak çizilir, sonra hedef sayfaya
``show_pdf_page`` ile Form XObject olarak (istenen açıyla) yerleştirilir.
Tüm Pedefe filigranları "Pedefe Filigran" adlı ortak bir isteğe bağlı içerik
grubuna (OCG) bağlanır; sayfa sözlüğündeki ``/PedefeFiligran`` dizisi de
eklenen XObject'lerin xref'lerini tutar (kaldırma için sağlam işaret).

Bulma/kaldırma şunları tanır:
  a) Pedefe filigranları,
  b) /Subtype /Watermark açıklamaları,
  c) ``/Artifact <</Subtype /Watermark ...>> BDC ... EMC`` bölümleri (Acrobat),
  d) adı filigran/watermark/taslak/gizli... olan OCG'lere bağlı içerik,
  e) sayfaların çoğunda tekrar eden, döndürülmüş ya da yarı saydam
     Form XObject/resimler (düşük güven: logo olabilir).
"""
import hashlib
import math
import re
import unicodedata

import pymupdf

from . import yazitipleri

PEDEFE_OCG_ADI = "Pedefe Filigran"
SAYFA_ANAHTARI = "PedefeFiligran"
_GS_ADI = "PedefeFiligranGS"
_YAZI_ADI = "PedefeF"

KONUMLAR = {
    "orta": ("orta", "orta"),
    "ust": ("orta", "ust"),
    "alt": ("orta", "alt"),
    "sol": ("sol", "orta"),
    "sag": ("sag", "orta"),
    "sol_ust": ("sol", "ust"),
    "sag_ust": ("sag", "ust"),
    "sol_alt": ("sol", "alt"),
    "sag_alt": ("sag", "alt"),
}

_FILIGRAN_ADLARI = re.compile(
    r"filigran|watermark|draft|taslak|gizli|confidential|secret|stamp|damga|"
    r"sample|ornek|wasserzeichen|filigrane|entwurf|marca de agua|copy|kopya",
    re.IGNORECASE)


# ---------------------------------------------------------------------------
# Küçük yardımcılar
# ---------------------------------------------------------------------------

def _sadelestir(s):
    """Türkçe harfleri ASCII'ye indirger (karşılaştırma için)."""
    s = (s or "").replace("ı", "i").replace("İ", "i")
    s = unicodedata.normalize("NFKD", s)
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def _sayfa_listesi(doc, sayfalar):
    if sayfalar is None:
        return list(range(doc.page_count))
    sonuc = []
    for s in sayfalar:
        s = int(s)
        if s < 0:
            s += doc.page_count
        if not 0 <= s < doc.page_count:
            raise ValueError(f"Geçersiz sayfa numarası: {s}")
        if s not in sonuc:
            sonuc.append(s)
    return sonuc


def _refler(deger):
    return [int(m.group(1)) for m in re.finditer(r"(\d+)\s+0\s+R", deger or "")]


def _anahtar_ayarla(doc, xref, yol, deger):
    """xref_set_key, yol üzerindeki dolaylı (indirect) nesneleri izleyerek."""
    parcalar = [p for p in yol.split("/") if p]
    simdiki = xref
    degisti = True
    while degisti and len(parcalar) > 1:
        degisti = False
        for j in range(1, len(parcalar)):
            t, v = doc.xref_get_key(simdiki, "/".join(parcalar[:j]))
            if t == "xref":
                simdiki = _refler(v)[0]
                parcalar = parcalar[j:]
                degisti = True
                break
            if t not in ("dict",):
                break
    doc.xref_set_key(simdiki, "/".join(parcalar), deger)


def _kaynak(doc, xref, sayfa_mi, yol):
    """Resources/<yol> değerini döndürür; sayfada miras alınan kaynakları da izler."""
    x = xref
    for _ in range(64):
        try:
            t, v = doc.xref_get_key(x, "Resources/" + yol)
        except Exception:  # noqa: BLE001
            return "null", "null"
        if t != "null" or not sayfa_mi:
            return t, v
        if doc.xref_get_key(x, "Resources")[0] != "null":
            return t, v
        pt, pv = doc.xref_get_key(x, "Parent")
        if pt != "xref":
            return t, v
        x = _refler(pv)[0]
    return "null", "null"


def _kaynak_xref(doc, xref, sayfa_mi, kategori, ad):
    t, v = _kaynak(doc, xref, sayfa_mi, f"{kategori}/{ad}")
    if t == "xref":
        return _refler(v)[0]
    return 0


def _nesne_metni(doc, xref):
    try:
        return doc.xref_object(xref, compressed=True)
    except Exception:  # noqa: BLE001
        return ""


# ---------------------------------------------------------------------------
# İçerik akışı ayrıştırıcı (tokenizer)
# ---------------------------------------------------------------------------

_BOSLUK = frozenset(b" \t\r\n\x0c\x00")
_AYRAC = frozenset(b"()<>[]{}/%")
_SAYI_RE = re.compile(rb"[+-]?(?:\d+\.?\d*|\.\d+)\Z")
_EI_RE = re.compile(rb"[ \t\r\n\x0c\x00]EI(?=[ \t\r\n\x0c\x00]|\Z)")


def _sonraki(data, i):
    """i konumundan sonraki belirteci döndürür: (tür, değer, baş, son) ya da None."""
    n = len(data)
    while i < n:
        c = data[i]
        if c in _BOSLUK:
            i += 1
            continue
        if c == 0x25:  # % yorum
            while i < n and data[i] not in (0x0A, 0x0D):
                i += 1
            continue
        break
    if i >= n:
        return None
    c = data[i]
    if c == 0x28:  # ( dizgi
        derin, j = 1, i + 1
        while j < n and derin:
            ch = data[j]
            if ch == 0x5C:
                j += 2
                continue
            if ch == 0x28:
                derin += 1
            elif ch == 0x29:
                derin -= 1
            j += 1
        return ("dizgi", data[i:j], i, min(j, n))
    if c == 0x3C:  # <
        if data[i + 1:i + 2] == b"<":
            return ("dict_ac", b"<<", i, i + 2)
        j = data.find(b">", i + 1)
        j = n - 1 if j < 0 else j
        return ("hex", data[i:j + 1], i, j + 1)
    if c == 0x3E:  # >
        if data[i + 1:i + 2] == b">":
            return ("dict_kapa", b">>", i, i + 2)
        return ("bos", b">", i, i + 1)
    if c in (0x5B, 0x7B):
        return ("dizi_ac", data[i:i + 1], i, i + 1)
    if c in (0x5D, 0x7D):
        return ("dizi_kapa", data[i:i + 1], i, i + 1)
    if c == 0x29:
        return ("bos", b")", i, i + 1)
    if c == 0x2F:  # /ad
        j = i + 1
        while j < n and data[j] not in _BOSLUK and data[j] not in _AYRAC:
            j += 1
        return ("ad", data[i:j], i, j)
    j = i
    while j < n and data[j] not in _BOSLUK and data[j] not in _AYRAC:
        j += 1
    tok = data[i:j]
    if _SAYI_RE.match(tok):
        return ("sayi", tok, i, j)
    return ("anahtar", tok, i, j)


def _satir_ici_resim_sonu(data, bi_bas, k):
    """BI ... ID <ikili> EI yapısının sonunu bulur. k: BI'dan sonraki konum."""
    n = len(data)
    uzunluk = None
    onceki = None
    while True:
        tok = _sonraki(data, k)
        if tok is None:
            return n
        k = tok[3]
        if tok[0] == "anahtar" and tok[1] == b"ID":
            break
        if onceki in (b"/L", b"/Length") and tok[0] == "sayi":
            try:
                uzunluk = int(float(tok[1]))
            except ValueError:
                uzunluk = None
        onceki = tok[1] if tok[0] == "ad" else None
    ikili = k + 1  # ID'den sonra tek boşluk
    if uzunluk is not None:
        m = _EI_RE.search(data, max(ikili, ikili + uzunluk - 1))
        if m and m.start() <= ikili + uzunluk + 2:
            return m.end()
    bas = ikili
    while True:
        m = _EI_RE.search(data, bas)
        if not m:
            return n
        son = m.end()
        # EI'dan sonra makul içerik gelmeli (ASCII belirteç ya da son)
        devam = data[son:son + 32]
        if all(b in _BOSLUK or 0x20 < b < 0x7F for b in devam):
            return son
        bas = m.start() + 1


def _tokenler(data):
    i = 0
    while True:
        tok = _sonraki(data, i)
        if tok is None:
            return
        if tok[0] == "anahtar" and tok[1] == b"BI":
            son = _satir_ici_resim_sonu(data, tok[2], tok[3])
            yield ("resim", data[tok[2]:son], tok[2], son)
            i = son
            continue
        yield tok
        i = tok[3]


class _Islem:
    __slots__ = ("op", "args", "bas", "son")

    def __init__(self, op, args, bas, son):
        self.op, self.args, self.bas, self.son = op, args, bas, son

    def __repr__(self):
        return f"_Islem({self.op!r}, {self.args!r}, {self.bas}, {self.son})"


_ISLENEN_DEGIL = (b"true", b"false", b"null")


def _islemler(data):
    """İçerik akışını işlemlere (operandlar + işleç, bayt aralığı) ayırır."""
    ops, args = [], []
    ilk = None
    yigin = []
    bilesik_bas = None
    for tur, deger, bas, son in _tokenler(data):
        if ilk is None:
            ilk = bas
        if tur in ("dict_ac", "dizi_ac"):
            if not yigin:
                bilesik_bas = bas
            yigin.append(tur)
            continue
        if tur in ("dict_kapa", "dizi_kapa"):
            if yigin:
                acan = yigin.pop()
                if not yigin:
                    args.append(("dict" if acan == "dict_ac" else "dizi", data[bilesik_bas:son]))
            continue
        if yigin or tur == "bos":
            continue
        if tur == "resim":
            ops.append(_Islem(b"BI", args, ilk, son))
            args, ilk = [], None
        elif tur == "anahtar" and deger not in _ISLENEN_DEGIL:
            ops.append(_Islem(deger, args, ilk, son))
            args, ilk = [], None
        else:
            args.append((tur, deger))
    return ops


def _bloklar(ops):
    """BDC/BMC ... EMC çiftleri: [(açan işlem, kapanan işlem, derinlik)] (iç içe doğru sayılır)."""
    yigin, sonuc = [], []
    for op in ops:
        if op.op in (b"BDC", b"BMC"):
            yigin.append(op)
        elif op.op == b"EMC" and yigin:
            ac = yigin.pop()
            sonuc.append((ac, op, len(yigin)))
    return sonuc


def _sil(data, araliklar):
    """Bayt aralıklarını siler (çakışanları birleştirir)."""
    if not araliklar:
        return data
    araliklar = sorted(araliklar)
    birles = [list(araliklar[0])]
    for b, s in araliklar[1:]:
        if b <= birles[-1][1]:
            birles[-1][1] = max(birles[-1][1], s)
        else:
            birles.append([b, s])
    parca, onceki = [], 0
    for b, s in birles:
        parca.append(data[onceki:b])
        parca.append(b"\n")
        onceki = s
    parca.append(data[onceki:])
    return b"".join(parca)


def _ad(arg):
    if arg and arg[0] == "ad":
        return arg[1][1:].decode("latin-1")
    return None


def _dizgi_coz(raw):
    """(…) dizgisini kabaca çözer (önizleme için)."""
    ic = raw[1:-1]
    ic = re.sub(rb"\\([nrtbf()\\])", lambda m: {b"n": b" ", b"r": b" ", b"t": b" ", b"b": b"",
                                                 b"f": b""}.get(m.group(1), m.group(1)), ic)
    ic = re.sub(rb"\\[0-7]{1,3}", b"", ic)
    try:
        s = ic.decode("latin-1")
    except Exception:  # noqa: BLE001
        return ""
    return "".join(ch for ch in s if ch.isprintable())


# ---------------------------------------------------------------------------
# Ekleme
# ---------------------------------------------------------------------------

def _ocg_xref(doc, olustur=True):
    for x, bilgi in doc.get_ocgs().items():
        if bilgi.get("name") == PEDEFE_OCG_ADI:
            return x
    if not olustur:
        return 0
    return doc.add_ocg(PEDEFE_OCG_ADI, on=True, intent="View", usage="Artwork")


def _saydamlik_uygula(tdoc, sayfa, saydam):
    saydam = max(0.0, min(1.0, float(saydam)))
    icerik = sayfa.get_contents()
    veri = b"\n".join(tdoc.xref_stream(x) or b"" for x in icerik)
    if tdoc.xref_get_key(sayfa.xref, "Resources")[0] == "null":
        tdoc.xref_set_key(sayfa.xref, "Resources", "<<>>")
    _anahtar_ayarla(tdoc, sayfa.xref, f"Resources/ExtGState/{_GS_ADI}",
                    f"<</Type/ExtGState/ca {saydam:g}/CA {saydam:g}>>")
    yeni = b"q /" + _GS_ADI.encode() + b" gs\n" + veri + b"\nQ\n"
    tdoc.update_stream(icerik[0], yeni)
    tdoc.xref_set_key(sayfa.xref, "Contents", f"{icerik[0]} 0 R")


def _metin_kaynagi(metin, aile, boyut, renk, saydam, kalin, italik):
    satirlar = [s.rstrip("\r") for s in str(metin).split("\n")]
    if not any(s.strip() for s in satirlar):
        raise ValueError("Filigran metni boş olamaz.")
    kayit = yazitipleri.kayit()
    yol = kayit.aile(aile or kayit.varsayilan()).dosya(kalin=kalin, italik=italik)
    font = pymupdf.Font(fontfile=yol)
    boyut = float(boyut)
    genislikler = [font.text_length(s, fontsize=boyut) for s in satirlar]
    yuk = max(font.ascender - font.descender, 1.0) * boyut
    ust = font.ascender * boyut
    pay = boyut * 0.1
    w = max(max(genislikler), boyut * 0.5) + 2 * pay
    h = yuk * len(satirlar) + 2 * pay
    tdoc = pymupdf.open()
    sayfa = tdoc.new_page(width=w, height=h)
    sayfa.insert_font(fontname=_YAZI_ADI, fontfile=yol)
    for i, (s, g) in enumerate(zip(satirlar, genislikler)):
        if not s:
            continue
        x = pay + (w - 2 * pay - g) / 2
        y = pay + i * yuk + ust
        sayfa.insert_text((x, y), s, fontname=_YAZI_ADI, fontsize=boyut, color=renk)
    _saydamlik_uygula(tdoc, sayfa, saydam)
    try:
        tdoc.subset_fonts()
    except Exception:  # noqa: BLE001
        pass
    return tdoc, w, h


def _resim_kaynagi(resim_baytlari, saydam):
    try:
        pix = pymupdf.Pixmap(bytes(resim_baytlari))
        bilgi = {"width": pix.width, "height": pix.height}
    except Exception:  # noqa: BLE001
        bilgi = None
    if not bilgi or not bilgi.get("width") or not bilgi.get("height"):
        raise ValueError("Resim okunamadı (desteklenmeyen biçim).")
    iw, ih = float(bilgi["width"]), float(bilgi["height"])
    k = 1000.0 / max(iw, ih)
    w, h = iw * k, ih * k
    tdoc = pymupdf.open()
    sayfa = tdoc.new_page(width=w, height=h)
    sayfa.insert_image(sayfa.rect, stream=resim_baytlari)
    _saydamlik_uygula(tdoc, sayfa, saydam)
    return tdoc, w, h


def _konum_coz(konum):
    k = _sadelestir(konum or "orta").replace("-", "_").replace(" ", "_")
    if k not in KONUMLAR:
        raise ValueError(f"Geçersiz konum: {konum!r}. Geçerli: {', '.join(KONUMLAR)}")
    return KONUMLAR[k]


def _merkezler(W, H, iw, ih, aci, konum, dosen, aralik):
    """Görsel (döndürülmüş sayfa) koordinatlarında öğe merkezleri ve ölçek."""
    rad = math.radians(aci)
    ca, sa = abs(math.cos(rad)), abs(math.sin(rad))
    bw, bh = iw * ca + ih * sa, iw * sa + ih * ca
    if dosen:
        s = min(1.0, (W * 0.9) / bw, (H * 0.9) / bh)
        # Izgara metnin kendi yönüne hizalı: satır boyunca ve satırlar arası boşluk
        bosluk = min(ih, 0.3 * iw) * s * 0.6 * max(float(aralik), 0.1)
        boy = iw * s + bosluk
        en = ih * s + bosluk * 1.5
        u = (math.cos(rad), -math.sin(rad))
        nv = (math.sin(rad), math.cos(rad))
        R = math.hypot(W, H) / 2 + max(bw, bh)
        ni, nj = int(R / boy) + 2, int(R / en) + 2
        sonuc = []
        for j in range(-nj, nj + 1):
            kay = 0.5 * boy if j % 2 else 0.0
            for i in range(-ni, ni + 1):
                a, b = i * boy + kay, j * en
                cx = W / 2 + a * u[0] + b * nv[0]
                cy = H / 2 + a * u[1] + b * nv[1]
                if (cx + bw * s / 2 > 0 and cx - bw * s / 2 < W
                        and cy + bh * s / 2 > 0 and cy - bh * s / 2 < H):
                    sonuc.append((cx, cy))
        return sonuc, s
    yatay, dikey = _konum_coz(konum)
    m = 0.04 * min(W, H)
    s = min(1.0, (W - 2 * m) / bw, (H - 2 * m) / bh)
    cx = {"sol": m + bw * s / 2, "orta": W / 2, "sag": W - m - bw * s / 2}[yatay]
    cy = {"ust": m + bh * s / 2, "orta": H / 2, "alt": H - m - bh * s / 2}[dikey]
    return [(cx, cy)], s


def _yerlestir(doc, kaynak, kw, kh, boyut_fn, sayfalar, aci, konum, arkada, dosen, aralik):
    """Kaynak (tek sayfalık PDF) öğesini sayfalara filigran olarak yerleştirir."""
    sayfalar = _sayfa_listesi(doc, sayfalar)
    if not doc.is_pdf:
        raise ValueError("Belge PDF değil.")
    if not sayfalar:
        return 0
    _konum_coz(konum)  # erken doğrulama
    ocg = _ocg_xref(doc)
    aci = float(aci) % 360.0
    rad = math.radians(aci)
    ca, sa = abs(math.cos(rad)), abs(math.sin(rad))
    tabakalar = {}
    sayi = 0
    for pno in sayfalar:
        sayfa = doc[pno]
        W, H = sayfa.rect.width, sayfa.rect.height
        iw, ih = boyut_fn(W, H, kw, kh)
        bw, bh = iw * ca + ih * sa, iw * sa + ih * ca
        anahtar = (round(W, 2), round(H, 2), round(iw, 2), round(ih, 2))
        tabaka = tabakalar.get(anahtar)
        if tabaka is None:
            # Görsel boyutlu tabaka: öğeler görsel konumlarına, istenen açıyla
            tabaka = pymupdf.open()
            tp = tabaka.new_page(width=W, height=H)
            merkezler, s = _merkezler(W, H, iw, ih, aci, konum, dosen, aralik)
            for cx, cy in merkezler:
                r = pymupdf.Rect(cx - bw * s / 2, cy - bh * s / 2, cx + bw * s / 2, cy + bh * s / 2)
                tp.show_pdf_page(r, kaynak, 0, rotate=aci)
            tabakalar[anahtar] = tabaka
        onceki = {ad for _, ad, *_ in doc.get_page_xobjects(pno)}
        hedef = sayfa.rect * sayfa.derotation_matrix  # döndürülmemiş sayfa koordinatı
        sayfa.show_pdf_page(hedef, tabaka, 0, keep_proportion=False, overlay=not arkada,
                            oc=ocg, rotate=sayfa.rotation)
        yeni = [x for x, ad, *_ in doc.get_page_xobjects(pno) if ad not in onceki]
        for x in yeni:
            doc.xref_set_key(x, SAYFA_ANAHTARI, "true")
        t, v = doc.xref_get_key(sayfa.xref, SAYFA_ANAHTARI)
        refler = _refler(v) if t == "array" else []
        refler += [x for x in yeni if x not in refler]
        doc.xref_set_key(sayfa.xref, SAYFA_ANAHTARI, "[" + " ".join(f"{x} 0 R" for x in refler) + "]")
        sayi += 1
    return sayi


def metin_filigrani_ekle(doc, metin, sayfalar=None, aile=None, boyut=60, renk=(0.6, 0.6, 0.6),
                         saydam=0.3, aci=45, konum="orta", arkada=True, kalin=True,
                         italik=False, dosen=False, aralik=1.6):
    """Sayfalara metin filigranı ekler (yazı tipi gömülür, Türkçe harfler desteklenir).

    aci: derece, saat yönünün tersine (ekranda görüldüğü gibi). Döndürülmüş
    sayfalarda da filigran ekranda bu açıyla görünür. Döner: eklenen sayfa sayısı.
    """
    kaynak, kw, kh = _metin_kaynagi(metin, aile, boyut, renk, saydam, kalin, italik)

    def boyut_fn(W, H, kw, kh):
        return kw, kh

    return _yerlestir(doc, kaynak, kw, kh, boyut_fn, sayfalar, aci, konum, arkada, dosen, aralik)


def resim_filigrani_ekle(doc, resim_baytlari, sayfalar=None, olcek=0.5, saydam=0.3, aci=0,
                         konum="orta", arkada=True, dosen=False, aralik=1.3):
    """Sayfalara resim filigranı ekler. olcek: resim genişliğinin sayfa genişliğine oranı."""
    kaynak, kw, kh = _resim_kaynagi(resim_baytlari, saydam)
    olcek = max(0.01, float(olcek))

    def boyut_fn(W, H, kw, kh):
        g = W * olcek
        return g, g * kh / kw

    return _yerlestir(doc, kaynak, kw, kh, boyut_fn, sayfalar, aci, konum, arkada, dosen, aralik)


# ---------------------------------------------------------------------------
# Tarama
# ---------------------------------------------------------------------------

class _Sahip:
    """İçerik sahibi: sayfa ya da Form XObject."""

    def __init__(self, doc, xref, sayfa_mi, pno=None):
        self.doc, self.xref, self.sayfa_mi, self.pno = doc, xref, sayfa_mi, pno
        if sayfa_mi:
            self.akislar = doc[pno].get_contents()
            self.veri = b"\n".join(doc.xref_stream(x) or b"" for x in self.akislar)
        else:
            self.akislar = [xref]
            self.veri = doc.xref_stream(xref) or b""
        self.ops = _islemler(self.veri)
        self._xo = {}
        self._prop = {}

    def xobject(self, ad):
        if ad not in self._xo:
            self._xo[ad] = _kaynak_xref(self.doc, self.xref, self.sayfa_mi, "XObject", ad)
        return self._xo[ad]

    def ozellik(self, arg):
        """BDC özellik operandını (metin, xref) olarak çözer."""
        if arg[0] == "dict":
            return arg[1].decode("latin-1"), 0
        ad = _ad(arg)
        if ad is None:
            return "", 0
        if ad not in self._prop:
            t, v = _kaynak(self.doc, self.xref, self.sayfa_mi, f"Properties/{ad}")
            if t == "xref":
                x = _refler(v)[0]
                self._prop[ad] = (_nesne_metni(self.doc, x), x)
            elif t == "dict":
                self._prop[ad] = (v, 0)
            else:
                self._prop[ad] = ("", 0)
        return self._prop[ad]

    def alfa(self, ad):
        try:
            for k in ("ca", "CA"):
                t, v = _kaynak(self.doc, self.xref, self.sayfa_mi, f"ExtGState/{ad}/{k}")
                if t in ("float", "int") and float(v) < 0.999:
                    return True
        except Exception:  # noqa: BLE001
            pass
        return False


_WM_RE = re.compile(r"/Subtype\s*/Watermark\b")


def _oc_ocgleri(doc, metin, xref):
    """OCG ya da OCMD'den OCG xref kümesi."""
    if re.search(r"/Type\s*/OCMD\b", metin or ""):
        t, v = doc.xref_get_key(xref, "OCGs") if xref else ("null", "")
        if t == "xref":
            x = _refler(v)[0]
            return {x} if re.search(r"/Type\s*/OCG\b", _nesne_metni(doc, x)) else set(_refler(_nesne_metni(doc, x)))
        if t == "array":
            return set(_refler(v))
        m = re.search(r"/OCGs\s*(\[[^\]]*\]|\d+\s+0\s+R)", metin)
        return set(_refler(m.group(1))) if m else set()
    return {xref} if xref else set()


def _form_mu(doc, x):
    return doc.xref_get_key(x, "Subtype")[1] == "/Form"


def _xobject_oc(doc, x):
    t, v = doc.xref_get_key(x, "OC")
    if t != "xref":
        return set()
    oc = _refler(v)[0]
    return _oc_ocgleri(doc, _nesne_metni(doc, oc), oc)


def _acrobat_form_mu(doc, x):
    m = _nesne_metni(doc, x)
    return bool(re.search(r"/ADBE_CompoundType\s*<<[^>]*/Private\s*/Watermark", m))


class _Tarama:
    def __init__(self, doc):
        self.doc = doc
        self.ocgler = doc.get_ocgs() if doc.is_pdf else {}
        self.filigran_ocg = {x for x, b in self.ocgler.items()
                             if b.get("name") != PEDEFE_OCG_ADI
                             and _FILIGRAN_ADLARI.search(_sadelestir(b.get("name", "")))}
        self.pedefe = {}        # pno -> set(wrapper xref)
        self.acik = {}          # pno -> [annot xref]
        self.artifact = set()   # sayfalar
        self.artifact_ornek = []
        self.ocg_sayfa = {}     # ocg -> set(pno)
        self.xo_kullanim = {}   # özet -> {pno: [(xref, döndürülmüş, saydam)]}
        self.xo_tur = {}
        self.sahipler = {}      # xref -> _Sahip (formlar)
        self.sayfa_sahip = {}   # pno -> _Sahip

    # --- sahip analizi ---
    def blok_turu(self, sahip, ac):
        """Açan BDC işleminin filigran türü: ('artifact', None) | ('ocg', {xref}) | None."""
        if ac.op != b"BDC" or len(ac.args) < 2:
            return None
        etiket = _ad(ac.args[0])
        metin, x = sahip.ozellik(ac.args[1])
        if etiket == "Artifact" and _WM_RE.search(metin):
            return ("artifact", None)
        if etiket == "OC":
            ocgs = _oc_ocgleri(self.doc, metin, x) & self.filigran_ocg
            if ocgs:
                return ("ocg", ocgs)
        return None

    def blok_metni(self, sahip, ac, kapa):
        parca = []
        for op in sahip.ops:
            if ac.bas <= op.bas and op.son <= kapa.son and op.op in (b"Tj", b"'", b'"', b"TJ"):
                for a in op.args:
                    if a[0] == "dizgi":
                        parca.append(_dizgi_coz(a[1]))
                    elif a[0] == "dizi":
                        parca += [_dizgi_coz(m.group(0)) for m in
                                  re.finditer(rb"\((?:\\.|[^\\)])*\)", a[1])]
        return "".join(parca).strip()

    def form(self, x):
        if x not in self.sahipler:
            try:
                self.sahipler[x] = _Sahip(self.doc, x, False)
            except Exception:  # noqa: BLE001
                self.sahipler[x] = None
        return self.sahipler[x]

    def sahip_tara(self, sahip, pno, ziyaret, ust_saydam=False):
        bloklar = []
        for ac, kapa, _ in _bloklar(sahip.ops):
            tur = self.blok_turu(sahip, ac)
            if tur is None:
                continue
            bloklar.append((ac.bas, kapa.son))
            if tur[0] == "artifact":
                self.artifact.add(pno)
                ornek = self.blok_metni(sahip, ac, kapa)
                if ornek and ornek not in self.artifact_ornek:
                    self.artifact_ornek.append(ornek)
            else:
                for o in tur[1]:
                    self.ocg_sayfa.setdefault(o, set()).add(pno)

        def blokta(op):
            return any(b <= op.bas and op.son <= s for b, s in bloklar)

        # grafik durumu: (ctm, saydam)
        ctm, saydam = pymupdf.Matrix(1, 1), False
        yigin = []
        for op in sahip.ops:
            if op.op == b"q":
                yigin.append((ctm, saydam))
            elif op.op == b"Q":
                if yigin:
                    ctm, saydam = yigin.pop()
            elif op.op == b"cm" and len(op.args) == 6:
                try:
                    m = pymupdf.Matrix(*[float(a[1]) for a in op.args])
                    ctm = m * ctm
                except (ValueError, TypeError):
                    pass
            elif op.op == b"gs" and op.args:
                ad = _ad(op.args[0])
                if ad and sahip.alfa(ad):
                    saydam = True
            elif op.op == b"Do" and op.args:
                ad = _ad(op.args[0])
                x = sahip.xobject(ad) if ad else 0
                if not x:
                    continue
                if self.doc.xref_get_key(x, SAYFA_ANAHTARI)[0] != "null":
                    if sahip.sayfa_mi:
                        self.pedefe.setdefault(pno, set()).add(x)
                    continue
                ocs = _xobject_oc(self.doc, x) & self.filigran_ocg
                for o in ocs:
                    self.ocg_sayfa.setdefault(o, set()).add(pno)
                if _acrobat_form_mu(self.doc, x):
                    self.artifact.add(pno)
                if ocs or blokta(op):
                    continue
                if sahip.sayfa_mi:
                    egik = (abs(ctm.b) > 1e-3 and abs(ctm.a) > 1e-3) or \
                           (abs(ctm.c) > 1e-3 and abs(ctm.d) > 1e-3)
                    s_alfa = saydam or self.form_saydam_mi(x)
                    ozet = self.ozet(x)
                    self.xo_kullanim.setdefault(ozet, {}).setdefault(pno, []).append(
                        (x, egik, s_alfa))
                if _form_mu(self.doc, x) and x not in ziyaret:
                    ziyaret.add(x)
                    f = self.form(x)
                    if f is not None:
                        self.sahip_tara(f, pno, ziyaret)

    def form_saydam_mi(self, x):
        if not _form_mu(self.doc, x):
            return False
        f = self.form(x)
        if f is None:
            return False
        for op in f.ops[:12]:
            if op.op == b"gs" and op.args and _ad(op.args[0]) and f.alfa(_ad(op.args[0])):
                return True
        return False

    def ozet(self, x):
        try:
            ham = self.doc.xref_stream_raw(x) or b""
        except Exception:  # noqa: BLE001
            ham = b""
        tur = self.doc.xref_get_key(x, "Subtype")[1]
        self.xo_tur.setdefault(x, tur)
        return tur + ":" + hashlib.md5(ham).hexdigest()[:12]

    def calistir(self):
        doc = self.doc
        for pno in range(doc.page_count):
            sayfa = doc[pno]
            t, v = doc.xref_get_key(sayfa.xref, SAYFA_ANAHTARI)
            if t == "array" and _refler(v):
                self.pedefe.setdefault(pno, set()).update(_refler(v))
            for ax, _, _ in sayfa.annot_xrefs():
                if doc.xref_get_key(ax, "Subtype")[1] == "/Watermark":
                    self.acik.setdefault(pno, []).append(ax)
            sahip = _Sahip(doc, sayfa.xref, True, pno)
            self.sayfa_sahip[pno] = sahip
            self.sahip_tara(sahip, pno, set())
        return self


def _sayfa_metni(sayfalar):
    s = sorted(sayfalar)
    if not s:
        return ""
    araliklar, bas, onceki = [], s[0], s[0]
    for x in s[1:]:
        if x == onceki + 1:
            onceki = x
            continue
        araliklar.append((bas, onceki))
        bas = onceki = x
    araliklar.append((bas, onceki))
    parca = [f"{a + 1}" if a == b else f"{a + 1}–{b + 1}" for a, b in araliklar]
    return ("sayfa " if len(s) == 1 else "sayfalar ") + ", ".join(parca)


def filigran_bul(doc):
    """Kaldırılabilecek filigran adaylarını bulur.

    Döner: [{"id", "tur", "aciklama", "sayfalar", "guven"}, ...]
    """
    if not doc.is_pdf:
        return []
    tr = _Tarama(doc).calistir()
    adaylar = []
    if tr.pedefe:
        s = sorted(tr.pedefe)
        adaylar.append({"id": "pedefe", "tur": "pedefe", "guven": "yuksek", "sayfalar": s,
                        "aciklama": f"Pedefe ile eklenen filigran ({_sayfa_metni(s)})"})
    if tr.acik:
        s = sorted(tr.acik)
        n = sum(len(v) for v in tr.acik.values())
        adaylar.append({"id": "aciklama", "tur": "aciklama", "guven": "yuksek", "sayfalar": s,
                        "aciklama": f"Filigran açıklaması (/Watermark), {n} adet ({_sayfa_metni(s)})"})
    if tr.artifact:
        s = sorted(tr.artifact)
        ornek = ""
        if tr.artifact_ornek:
            ornek = " “" + " / ".join(tr.artifact_ornek)[:40] + "”"
        adaylar.append({"id": "artifact", "tur": "artifact", "guven": "yuksek", "sayfalar": s,
                        "aciklama": f"Acrobat tarzı filigran{ornek} ({_sayfa_metni(s)})"})
    for o in sorted(tr.ocg_sayfa):
        s = sorted(tr.ocg_sayfa[o])
        ad = tr.ocgler.get(o, {}).get("name", "?")
        adaylar.append({"id": f"ocg:{o}", "tur": "ocg", "guven": "orta", "sayfalar": s,
                        "aciklama": f"“{ad}” katmanındaki içerik ({_sayfa_metni(s)})"})
    N = doc.page_count
    esik = max(2, int(math.ceil(0.6 * N)))
    for ozet, kul in sorted(tr.xo_kullanim.items()):
        if len(kul) < esik:
            continue
        hepsi = [k for v in kul.values() for k in v]
        egik = sum(1 for k in hepsi if k[1])
        saydam = sum(1 for k in hepsi if k[2])
        if max(egik, saydam) * 2 < len(hepsi):
            continue
        ozellik = []
        if egik * 2 >= len(hepsi):
            ozellik.append("döndürülmüş")
        if saydam * 2 >= len(hepsi):
            ozellik.append("yarı saydam")
        tur = "resim" if ozet.startswith("/Image") else "çizim (Form)"
        s = sorted(kul)
        adaylar.append({
            "id": f"xobj:{ozet.split(':', 1)[1]}", "tur": "tekrar",
            "guven": "orta" if len(ozellik) == 2 else "dusuk", "sayfalar": s,
            "aciklama": (f"Sayfaların çoğunda tekrar eden {' ve '.join(ozellik)} {tur} "
                         f"({_sayfa_metni(s)}) — logo olabilir, dikkat")})
    return adaylar


# ---------------------------------------------------------------------------
# Kaldırma
# ---------------------------------------------------------------------------

def _icerik_yaz(doc, sahip, yeni, paylasim):
    if not sahip.sayfa_mi:
        doc.update_stream(sahip.xref, yeni)
        return
    if len(sahip.akislar) == 1 and paylasim.get(sahip.akislar[0], 0) <= 1:
        doc.update_stream(sahip.akislar[0], yeni)
        return
    nx = doc.get_new_xref()
    doc.update_object(nx, "<<>>")
    doc.update_stream(nx, yeni)
    doc.xref_set_key(sahip.xref, "Contents", f"{nx} 0 R")


def _ocg_temizle(doc, ocg):
    kat = doc.pdf_catalog()
    for yol in ("OCProperties/OCGs", "OCProperties/D/ON", "OCProperties/D/OFF",
                "OCProperties/D/Order", "OCProperties/D/Locked"):
        try:
            t, v = doc.xref_get_key(kat, yol)
        except Exception:  # noqa: BLE001
            continue
        if t == "array":
            yeni = re.sub(rf"(?<!\d){ocg}\s+0\s+R", "", v)
            if yeni != v:
                _anahtar_ayarla(doc, kat, yol, yeni)


def _aciklama_sil(doc, sayfa, xrefler):
    t, v = doc.xref_get_key(sayfa.xref, "Annots")
    sil = set(xrefler)
    if t == "xref":
        dx = _refler(v)[0]
        eski = _refler(_nesne_metni(doc, dx))
        doc.update_object(dx, "[" + " ".join(f"{x} 0 R" for x in eski if x not in sil) + "]")
    elif t == "array":
        eski = _refler(v)
        doc.xref_set_key(sayfa.xref, "Annots",
                         "[" + " ".join(f"{x} 0 R" for x in eski if x not in sil) + "]")
    return len(sil)


def filigran_kaldir(doc, adaylar):
    """Seçilen filigran adaylarını (filigran_bul çıktısı ya da id'leri) kaldırır.

    Döner: kaldırılan öğe sayısı.
    """
    secili = {a["id"] if isinstance(a, dict) else str(a) for a in (adaylar or [])}
    if not secili or not doc.is_pdf:
        return 0
    tr = _Tarama(doc).calistir()
    sec_pedefe = "pedefe" in secili
    sec_artifact = "artifact" in secili
    sec_ocg = {int(s.split(":", 1)[1]) for s in secili if s.startswith("ocg:")}
    sec_ozet = {s.split(":", 1)[1] for s in secili if s.startswith("xobj:")}
    sayi = 0

    # b) açıklamalar
    if "aciklama" in secili:
        for pno, xler in tr.acik.items():
            sayi += _aciklama_sil(doc, doc[pno], xler)

    paylasim = {}
    for pno in range(doc.page_count):
        for x in tr.sayfa_sahip[pno].akislar:
            paylasim[x] = paylasim.get(x, 0) + 1

    def do_silinsin_mi(sahip, pno, x):
        if sec_pedefe and sahip.sayfa_mi and (
                x in tr.pedefe.get(pno, ()) or doc.xref_get_key(x, SAYFA_ANAHTARI)[0] != "null"):
            return "pedefe"
        if sec_ocg and _xobject_oc(doc, x) & sec_ocg:
            return "ocg"
        if sec_artifact and _acrobat_form_mu(doc, x):
            return "artifact"
        if sec_ozet and sahip.sayfa_mi and tr.ozet(x).split(":", 1)[1] in sec_ozet:
            return "ozet"
        return None

    sahipler = [(tr.sayfa_sahip[p], p) for p in range(doc.page_count)]
    sahipler += [(f, None) for f in tr.sahipler.values() if f is not None]
    pedefe_adlar = {}
    for sahip, pno in sahipler:
        araliklar = []
        for ac, kapa, _ in _bloklar(sahip.ops):
            tur = tr.blok_turu(sahip, ac)
            if tur is None:
                continue
            if (tur[0] == "artifact" and sec_artifact) or (tur[0] == "ocg" and tur[1] & sec_ocg):
                araliklar.append((ac.bas, kapa.son))
        for op in sahip.ops:
            if op.op != b"Do" or not op.args:
                continue
            ad = _ad(op.args[0])
            x = sahip.xobject(ad) if ad else 0
            if not x:
                continue
            neden = do_silinsin_mi(sahip, pno, x)
            if neden:
                araliklar.append((op.bas, op.son))
                if neden == "pedefe":
                    pedefe_adlar.setdefault(pno, set()).add(ad)
        if not araliklar:
            continue
        # iç içe aralıkları tek say
        araliklar.sort()
        dis = []
        for b, s in araliklar:
            if dis and b >= dis[-1][0] and s <= dis[-1][1]:
                continue
            dis.append((b, s))
        sayi += len(dis)
        _icerik_yaz(doc, sahip, _sil(sahip.veri, dis), paylasim)

    if sec_pedefe:
        for pno in tr.pedefe:
            sayfa = doc[pno]
            for ad in pedefe_adlar.get(pno, ()):
                try:
                    _anahtar_ayarla(doc, sayfa.xref, f"Resources/XObject/{ad}", "null")
                except Exception:  # noqa: BLE001
                    pass
            doc.xref_set_key(sayfa.xref, SAYFA_ANAHTARI, "null")
        kalan = any(doc.xref_get_key(doc[p].xref, SAYFA_ANAHTARI)[0] != "null"
                    for p in range(doc.page_count))
        ocg = _ocg_xref(doc, olustur=False)
        if ocg and not kalan:
            _ocg_temizle(doc, ocg)
    return sayi


def pedefe_filigranlari_kaldir(doc):
    """Pedefe'nin eklediği tüm filigranları kaldırır. Döner: kaldırılan öğe sayısı."""
    return filigran_kaldir(doc, ["pedefe"])
