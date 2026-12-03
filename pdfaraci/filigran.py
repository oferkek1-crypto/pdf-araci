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
     Form XObject/resimler; sayfayı kaplayan ya da saydam maskeli tekrar eden
     resimler (düşük güven: logo olabilir),
  f) İŞARETSİZ metin filigranları: içerik akışındaki (ve Form XObject'lerdeki)
     BT…ET nesneleri dönüşüm matrisi, ExtGState alfası ve renk açıklığıyla
     çözülür; eğik (90'ın katı olmayan) büyük yazı, saydam büyük yazı ya da her
     sayfada aynı yerde tekrar eden açık renkli büyük yazı aday olur (``metin:…``),
  g) büyük ve eğik/saydam FreeText/Stamp açıklamaları (``damga:…``).

``ayni_ogeleri_sil`` / ``ornek_benzer_sayfalar``: elle seçilen bir yazı, resim ya da
çizimin tüm sayfalardaki eşlerini siler/bulur (otomatik tanıma başarısız olunca yedek yol).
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


def _alfa_degeri(self, ad):
    """ExtGState /ca değeri (yoksa None)."""
    try:
        t, v = _kaynak(self.doc, self.xref, self.sayfa_mi, f"ExtGState/{ad}/ca")
        if t in ("float", "int"):
            return float(v)
    except Exception:  # noqa: BLE001
        pass
    return None


_Sahip.alfa_degeri = _alfa_degeri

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
        self.sayfa_alani = {}   # pno -> alan (pt²)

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
                    sayfa_alan = max(self.sayfa_alani.get(pno, 0) or 1, 1)
                    oran = abs(ctm.a * ctm.d - ctm.b * ctm.c) / sayfa_alan \
                        if self.xo_tur.get(x) == "/Image" else 0.0
                    smask = self.xo_tur.get(x) == "/Image" and \
                        self.doc.xref_get_key(x, "SMask")[0] != "null"
                    self.xo_kullanim.setdefault(ozet, {}).setdefault(pno, []).append(
                        (x, egik, s_alfa, oran, smask))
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
            self.sayfa_alani[pno] = abs(sayfa.mediabox.width * sayfa.mediabox.height)
            sahip = _Sahip(doc, sayfa.xref, True, pno)
            self.sayfa_sahip[pno] = sahip
            self.sahip_tara(sahip, pno, set())
        return self


# ---------------------------------------------------------------------------
# İşaretsiz metin filigranı tanıma (içerik akışındaki BT…ET nesneleri)
# ---------------------------------------------------------------------------

_Q_GUVENLI = frozenset({b"cm", b"gs", b"rg", b"RG", b"g", b"G", b"k", b"K", b"sc", b"scn", b"SC",
                        b"SCN", b"cs", b"CS", b"w", b"J", b"j", b"M", b"d", b"ri", b"i", b"Tf",
                        b"Tr", b"Tc", b"Tw", b"Tz", b"TL", b"Ts"})
_GOSTER = frozenset({b"Tj", b"TJ", b"'", b'"'})


def _dizgi_bayt(raw):
    """(…) ya da <…> belirtecini bayt dizisine çevirir."""
    if raw[:1] == b"<":
        h = re.sub(rb"[^0-9A-Fa-f]", b"", raw)
        if len(h) % 2:
            h += b"0"
        return bytes.fromhex(h.decode())
    ic = raw[1:-1] if raw.endswith(b")") else raw[1:]
    cikis, i, n = bytearray(), 0, len(ic)
    kacis = {ord("n"): 10, ord("r"): 13, ord("t"): 9, ord("b"): 8, ord("f"): 12}
    while i < n:
        c = ic[i]
        if c == 0x5C and i + 1 < n:
            d = ic[i + 1]
            if 0x30 <= d <= 0x37:
                j, v, k = i + 1, 0, 0
                while j < n and k < 3 and 0x30 <= ic[j] <= 0x37:
                    v = v * 8 + ic[j] - 0x30
                    j += 1
                    k += 1
                cikis.append(v & 255)
                i = j
                continue
            if d in kacis:
                cikis.append(kacis[d])
            elif d in (10, 13):
                if d == 13 and ic[i + 2:i + 3] == b"\n":
                    i += 1
            else:
                cikis.append(d)
            i += 2
            continue
        cikis.append(c)
        i += 1
    return bytes(cikis)


def _goster_parcalari(op):
    """Gösterme işleminin dizgileri: [bayt | sayı(ayar)]."""
    parcalar = []
    for tur, deger in op.args:
        if tur in ("dizgi", "hex"):
            parcalar.append(_dizgi_bayt(deger))
        elif tur == "dizi" and op.op == b"TJ":
            k = 1
            while True:
                tok = _sonraki(deger, k)
                if tok is None or tok[0] == "dizi_kapa":
                    break
                k = tok[3]
                if tok[0] in ("dizgi", "hex"):
                    parcalar.append(_dizgi_bayt(tok[1]))
                elif tok[0] == "sayi":
                    try:
                        parcalar.append(float(tok[1]))
                    except ValueError:
                        pass
    return parcalar


def _hex_utf16(h):
    try:
        b = bytes.fromhex(re.sub(r"\s", "", h))
        return b.decode("utf-16-be", "ignore")
    except ValueError:
        return ""


class _FontCozucu:
    """Yazı tipinin kodlarını metne çevirir (ToUnicode; yoksa tek baytlı fontlarda cp1252)."""

    def __init__(self, doc, xref):
        self.iki = False
        self.harita = {}
        self.bilinen = False
        if not xref:
            return
        try:
            self.iki = doc.xref_get_key(xref, "Subtype")[1] == "/Type0"
            t, v = doc.xref_get_key(xref, "ToUnicode")
            if t == "xref":
                self._cmap(doc.xref_stream(_refler(v)[0]) or b"")
        except Exception:  # noqa: BLE001
            pass
        self.bilinen = bool(self.harita) or not self.iki

    def _cmap(self, veri):
        s = veri.decode("latin-1")
        for blok in re.findall(r"beginbfchar(.*?)endbfchar", s, re.S):
            for a, b in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>", blok):
                self.harita[int(a, 16)] = _hex_utf16(b)
        for blok in re.findall(r"beginbfrange(.*?)endbfrange", s, re.S):
            for m in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(\[[^\]]*\]|<[0-9A-Fa-f]*>)", blok):
                lo, hi, hedef = int(m.group(1), 16), int(m.group(2), 16), m.group(3)
                if hedef.startswith("["):
                    for k, h in enumerate(re.findall(r"<([0-9A-Fa-f]*)>", hedef)):
                        if lo + k <= hi:
                            self.harita[lo + k] = _hex_utf16(h)
                else:
                    taban = _hex_utf16(hedef[1:-1])
                    if taban:
                        for k in range(min(hi - lo, 0xFFFF) + 1):
                            self.harita[lo + k] = taban[:-1] + chr(ord(taban[-1]) + k)

    def coz(self, b):
        if self.iki:
            kodlar = [(b[i] << 8) | b[i + 1] for i in range(0, len(b) - 1, 2)]
        else:
            kodlar = list(b)
        sonuc = []
        for k in kodlar:
            if k in self.harita:
                sonuc.append(self.harita[k])
            elif not self.iki:
                sonuc.append(bytes([k]).decode("cp1252", "replace") if k >= 32 else " ")
        return "".join(sonuc)


def _aciklik(op, args):
    """Doldurma rengi açıklığı 0 (siyah) … 1 (beyaz); anlaşılamazsa None."""
    try:
        v = [float(a[1]) for a in args if a[0] == "sayi"]
    except ValueError:
        return None
    if op in (b"g",) or (op in (b"sc", b"scn") and len(v) == 1):
        return v[0]
    if op == b"rg" or (op in (b"sc", b"scn") and len(v) == 3):
        return sum(v[:3]) / 3.0
    if op == b"k" or (op in (b"sc", b"scn") and len(v) == 4):
        return (1 - min(1.0, v[3])) * (1 - sum(v[:3]) / 3.0)
    return None


def _norm(s):
    return re.sub(r"[\W_]+", "", _sadelestir(s))


def _aci_kat_degil(aci, tol=3.0):
    k = aci % 90.0
    return min(k, 90.0 - k) > tol


def _aci_farki_derece(a, b):
    f = abs(a - b) % 360.0
    return min(f, 360.0 - f)


class _Kayit:
    """Bir BT…ET metin nesnesinin (bir kullanımdaki) özeti."""
    __slots__ = ("sahip", "pno", "bt", "et", "shows", "metin", "norm", "boyut", "aci", "alfa",
                 "acik", "x", "y", "genislik", "kural", "gizli_kimlik")

    @property
    def id(self):
        return "metin:" + hashlib.md5(self.norm.encode("utf-8")).hexdigest()[:10]


def _q_ciftleri(sahip):
    if not hasattr(sahip, "_qc"):
        yigin, cift = [], []
        for i, op in enumerate(sahip.ops):
            if op.op == b"q":
                yigin.append(i)
            elif op.op == b"Q" and yigin:
                cift.append((yigin.pop(), i))
        sahip._qc = cift
    return sahip._qc


class _MetinTarama:
    """Sayfa ve Form XObject içeriklerindeki görünür metin nesnelerini toplar."""

    def __init__(self, doc, tr, sayfalar=None, formlar=True, atla_formlar=frozenset()):
        self.doc, self.tr = doc, tr
        self.sayfalar = _sayfa_listesi(doc, sayfalar)
        self.formlar = formlar
        self.atla = set(atla_formlar)
        self.kayitlar = []
        self._fontlar = {}

    def sahip(self, pno):
        s = self.tr.sayfa_sahip.get(pno)
        if s is None:
            s = _Sahip(self.doc, self.doc[pno].xref, True, pno)
            self.tr.sayfa_sahip[pno] = s
        return s

    def font(self, sahip, ad):
        x = _kaynak_xref(self.doc, sahip.xref, sahip.sayfa_mi, "Font", ad) if ad else 0
        if x not in self._fontlar:
            self._fontlar[x] = _FontCozucu(self.doc, x)
        return self._fontlar[x]

    def form_matrisi(self, x):
        t, v = self.doc.xref_get_key(x, "Matrix")
        if t == "array":
            try:
                return pymupdf.Matrix(*[float(s) for s in v.strip("[]").split()][:6])
            except (ValueError, TypeError):
                pass
        return pymupdf.Matrix(1, 1)

    def forma_girilir(self, x):
        d = self.doc
        if not _form_mu(d, x) or x in self.atla:
            return False
        if d.xref_get_key(x, SAYFA_ANAHTARI)[0] != "null" or _acrobat_form_mu(d, x):
            return False
        return not (_xobject_oc(d, x) & self.tr.filigran_ocg)

    def calistir(self):
        for pno in self.sayfalar:
            self.tara(self.sahip(pno), pno, self.doc[pno].transformation_matrix, set())
        return self

    def tara(self, sahip, pno, M0, ziyaret, alfa0=1.0, acik0=0.0):
        tr = self.tr
        bloklar = [(ac.bas, kapa.son) for ac, kapa, _ in _bloklar(sahip.ops) if tr.blok_turu(sahip, ac)]
        ctm, alfa, acik, font, boyut, trmod = M0, alfa0, acik0, None, 0.0, 0
        yigin = []
        bt = None
        for i, op in enumerate(sahip.ops):
            o = op.op
            if o == b"q":
                yigin.append((ctm, alfa, acik, font, boyut, trmod))
            elif o == b"Q":
                if yigin:
                    ctm, alfa, acik, font, boyut, trmod = yigin.pop()
            elif o == b"cm" and len(op.args) == 6:
                try:
                    ctm = pymupdf.Matrix(*[float(a[1]) for a in op.args]) * ctm
                except (ValueError, TypeError):
                    pass
            elif o == b"gs" and op.args:
                ad = _ad(op.args[0])
                v = sahip.alfa_degeri(ad) if ad else None
                if v is not None:
                    alfa = v
            elif o in (b"rg", b"g", b"k", b"sc", b"scn"):
                a = _aciklik(o, op.args)
                if a is not None:
                    acik = a
            elif o == b"Tf" and len(op.args) >= 2:
                font = _ad(op.args[0])
                try:
                    boyut = float(op.args[1][1])
                except (ValueError, TypeError):
                    pass
            elif o == b"Tr" and op.args:
                try:
                    trmod = int(float(op.args[0][1]))
                except (ValueError, TypeError):
                    pass
            elif o == b"BT":
                bt = {"i": i, "tm": pymupdf.Matrix(1, 1), "shows": [], "ilk": None}
            elif o == b"Do" and op.args:
                if not self.formlar and not sahip.sayfa_mi:
                    continue
                ad = _ad(op.args[0])
                x = sahip.xobject(ad) if ad else 0
                if not x or x in ziyaret or not self.forma_girilir(x):
                    continue
                if any(b <= op.bas and op.son <= s for b, s in bloklar):
                    continue
                ziyaret.add(x)
                f = tr.form(x)
                if f is not None:
                    self.tara(f, pno, self.form_matrisi(x) * ctm, ziyaret, alfa, acik)
            elif bt is not None:
                if o == b"Tm" and len(op.args) == 6:
                    try:
                        bt["tm"] = pymupdf.Matrix(*[float(a[1]) for a in op.args])
                    except (ValueError, TypeError):
                        pass
                elif o in (b"Td", b"TD") and len(op.args) == 2:
                    try:
                        bt["tm"] = pymupdf.Matrix(1, 0, 0, 1, float(op.args[0][1]),
                                                  float(op.args[1][1])) * bt["tm"]
                    except (ValueError, TypeError):
                        pass
                elif o in _GOSTER:
                    parcalar = _goster_parcalari(op)
                    cozucu = self.font(sahip, font)
                    metin, ham = [], b""
                    for p in parcalar:
                        if isinstance(p, float):
                            if p <= -200 and metin:
                                metin.append(" ")
                        else:
                            ham += p
                            metin.append(cozucu.coz(p))
                    if bt["ilk"] is None:
                        bt["ilk"] = (bt["tm"] * ctm, boyut, alfa, acik, trmod)
                    bt["shows"].append((i, "".join(metin), ham))
                elif o == b"ET":
                    self._bitir(sahip, pno, bt, i, bloklar)
                    bt = None

    def _bitir(self, sahip, pno, bt, et_i, bloklar):
        if not bt["shows"] or bt["ilk"] is None:
            return
        M, boyut, alfa, acik, trmod = bt["ilk"]
        if trmod in (3, 7) or boyut <= 0:
            return
        op_bt = sahip.ops[bt["i"]]
        if any(b <= op_bt.bas and sahip.ops[et_i].son <= s for b, s in bloklar):
            return
        r = _Kayit()
        r.sahip, r.pno, r.bt, r.et = sahip, pno, bt["i"], et_i
        r.shows = [(i, m) for i, m, _ in bt["shows"]]
        r.metin = " ".join(m.strip() for _, m, _ in bt["shows"] if m.strip()).strip()
        r.norm = _norm(r.metin)
        if not r.norm:
            ham = b"".join(h for _, _, h in bt["shows"])
            r.norm = "x" + hashlib.md5(ham).hexdigest()[:8]
            r.metin = r.metin or "?"
        det = abs(M.a * M.d - M.b * M.c)
        r.boyut = boyut * math.sqrt(det)
        r.aci = math.degrees(math.atan2(-M.b, M.a))
        r.alfa, r.acik = alfa, acik
        r.x, r.y = M.e, M.f
        r.genislik = 0.5 * r.boyut * len(r.metin)
        r.kural, r.gizli_kimlik = None, None
        self.kayitlar.append(r)

    # --- filigran işaretleme ---
    def isaretle(self):
        N = self.doc.page_count
        genislik = {p: self.doc[p].rect.width for p in self.sayfalar}
        for r in self.kayitlar:
            if len(r.norm) < 2:
                continue
            saydam = r.alfa < 0.999
            buyuk = r.boyut >= 24 or r.genislik >= 0.25 * genislik.get(r.pno, 595)
            if _aci_kat_degil(r.aci) and buyuk:
                r.kural = "egik"
            elif saydam and r.boyut >= 24:
                r.kural = "saydam"
        # her sayfada aynı yerde tekrar eden büyük açık renkli metin
        gruplar = {}
        for r in self.kayitlar:
            if r.kural is None and len(r.norm) >= 2 and r.boyut >= 20 and r.acik >= 0.6:
                gruplar.setdefault(r.norm, []).append(r)
        esik = max(2, int(math.ceil(0.6 * N)))
        for kayitlar in gruplar.values():
            for r in kayitlar:
                sayfalar = {s.pno for s in kayitlar
                            if abs(s.x - r.x) <= 3 and abs(s.y - r.y) <= 3}
                if len(sayfalar) >= esik:
                    r.kural = "tekrar"
        return self

    def adaylar(self):
        gruplar = {}
        for r in self.kayitlar:
            if r.kural:
                gruplar.setdefault(r.id, []).append(r)
        sonuc = []
        for kimlik, kayitlar in sorted(gruplar.items()):
            sayfalar = sorted({r.pno for r in kayitlar})
            say = {}
            for r in kayitlar:
                say[r.kural] = say.get(r.kural, 0) + 1
            kural = max(say, key=lambda k: say[k])
            ilk = next(r for r in kayitlar if r.kural == kural)
            metin = ilk.metin if len(ilk.metin) <= 40 else ilk.metin[:39] + "…"
            saydamlik = round((1 - ilk.alfa) * 100) if ilk.alfa < 0.999 else 0
            aci = round(ilk.aci % 180) if _aci_kat_degil(ilk.aci) else 0
            ek = []
            if kural == "egik":
                ek.append(f"{aci}°")
            if saydamlik:
                ek.append(f"%{saydamlik} saydam")
            if kural == "egik":
                ad = "Eğik yazı filigranı"
                guven = "yuksek" if saydamlik else "orta"
            elif kural == "saydam":
                ad = "Saydam yazı filigranı"
                ek.append(f"{round(ilk.boyut)} punto")
                guven = "orta"
            else:
                ad = "Her sayfada aynı yerde tekrar eden açık renkli büyük yazı"
                ek.append(f"{round(ilk.boyut)} punto")
                guven = "orta"
            sonuc.append({
                "id": kimlik, "tur": "metin", "guven": guven, "sayfalar": sayfalar,
                "aciklama": f"{ad}: “{metin}” ({', '.join(ek)}) — {_sayfa_metni(sayfalar)}",
                "metin": ilk.metin, "kural": kural,
                "aci": float(aci) if kural == "egik" else None,
                "saydamlik": saydamlik / 100.0, "boyut": round(ilk.boyut, 1)})
        return sonuc


def _blok_araliklari(sahip, secilenler):
    """Seçilen metin nesnelerini (kayıtlar) içerik akışından silmek için bayt aralıkları.

    Nesne tek başına bir q…Q içindeyse tüm q…Q silinir (gs/cm dahil). Değilse yalnız
    gösterme işleçleri silinir; böylece renk/yazı tipi durumu sonraki içeriği bozmaz.
    """
    ops = sahip.ops
    secili_aralik = [(r.bt, r.et) for r in secilenler]
    sonuc = []
    cift = _q_ciftleri(sahip)
    for r in secilenler:
        ic = [(q, Q) for q, Q in cift if q < r.bt and Q > r.et]
        sarmal = max(ic, key=lambda t: t[0]) if ic else None
        if sarmal:
            temiz = True
            for j in range(sarmal[0] + 1, sarmal[1]):
                if r.bt <= j <= r.et:
                    continue
                if any(b <= j <= e for b, e in secili_aralik):
                    continue
                if ops[j].op not in _Q_GUVENLI:
                    temiz = False
                    break
            if temiz:
                sonuc.append((ops[sarmal[0]].bas, ops[sarmal[1]].son))
                continue
        for i, _ in r.shows:
            sonuc.append((ops[i].bas, ops[i].son))
    return sonuc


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


# ---------------------------------------------------------------------------
# FreeText / Stamp açıklaması filigranları
# ---------------------------------------------------------------------------

def _damga_bilgi(doc, pno, ax, tr_metin):
    """Büyük ve eğik (ya da saydam) FreeText/Stamp açıklaması ise özet sözlüğü, değilse None."""
    t, alt = doc.xref_get_key(ax, "Subtype")
    if alt not in ("/FreeText", "/Stamp"):
        return None
    if doc.xref_get_key(ax, "PDFAraci")[0] != "null":      # Pedefe nesnesi
        return None
    sayfa = doc[pno]
    t, v = doc.xref_get_key(ax, "Rect")
    try:
        k = [float(s) for s in v.strip("[]").split()]
        rect = pymupdf.Rect(*k)
    except (ValueError, TypeError):
        return None
    W, H = sayfa.rect.width, sayfa.rect.height
    if max(rect.width, rect.height) < 0.3 * min(W, H):
        return None
    aci, metin = 0.0, ""
    t, ap = doc.xref_get_key(ax, "AP/N")
    apx = _refler(ap)[0] if t == "xref" else 0
    if apx:
        t, mv = doc.xref_get_key(apx, "Matrix")
        if t == "array":
            try:
                a, b, *_ = [float(s) for s in mv.strip("[]").split()]
                aci += math.degrees(math.atan2(b, a))
            except (ValueError, TypeError):
                pass
        try:
            sh = _Sahip(doc, apx, False)
            tm = _MetinTarama(doc, tr_metin.tr, sayfalar=[], formlar=False)
            tm.tara(sh, pno, pymupdf.Matrix(1, 0, 0, -1, 0, 0), set())
            if tm.kayitlar:
                r = max(tm.kayitlar, key=lambda q: q.boyut)
                metin = " ".join(q.metin for q in tm.kayitlar)
                if _aci_kat_degil(r.aci):
                    aci += r.aci
        except Exception:  # noqa: BLE001
            pass
    t, c = doc.xref_get_key(ax, "Contents")
    if not metin and t == "string":
        metin = c
    t, rv = doc.xref_get_key(ax, "Rotate")
    if t == "int":
        aci += float(rv)
    t, ca = doc.xref_get_key(ax, "CA")
    alfa = float(ca) if t in ("float", "int") else 1.0
    egik = _aci_kat_degil(aci, 4.0)
    if not egik and alfa >= 0.999:
        return None
    return {"alt": alt.lstrip("/"), "aci": aci % 180 if egik else 0.0, "alfa": alfa,
            "metin": metin.strip(), "egik": egik}


def _damgalar(doc, tm):
    """{id: {"sayfalar": {pno: [xref]}, ...}}"""
    sonuc = {}
    for pno in range(doc.page_count):
        for ax, _, _ in doc[pno].annot_xrefs():
            try:
                b = _damga_bilgi(doc, pno, ax, tm)
            except Exception:  # noqa: BLE001
                b = None
            if not b:
                continue
            kimlik = "damga:" + hashlib.md5((b["alt"] + _norm(b["metin"])).encode("utf-8")).hexdigest()[:10]
            s = sonuc.setdefault(kimlik, {"bilgi": b, "sayfalar": {}})
            s["sayfalar"].setdefault(pno, []).append(ax)
    return sonuc


# ---------------------------------------------------------------------------
# Elle seçilen öğeyi tüm sayfalardan silme
# ---------------------------------------------------------------------------

def _paylasim_say(doc):
    p = {}
    for pno in range(doc.page_count):
        for x in doc[pno].get_contents():
            p[x] = p.get(x, 0) + 1
    return p


def _yazi_olcut(doc, ornek):
    """Örnek yazının (boyut, açı) değerleri; bulunamazsa (None, None)."""
    hedef = _norm(ornek.get("metin", ""))
    boyut, aci = ornek.get("boyut"), ornek.get("aci")
    if boyut is not None and aci is not None:
        return boyut, aci
    u = pymupdf.Rect(ornek["u"]) if ornek.get("u") is not None else None
    sayfalar = [ornek["sayfa"]] if ornek.get("sayfa") is not None else range(doc.page_count)
    ilk = None
    for pno in sayfalar:
        try:
            d = doc[pno].get_text("dict")
        except Exception:  # noqa: BLE001
            continue
        for blok in d.get("blocks", []):
            for satir in blok.get("lines", []) if blok.get("type") == 0 else []:
                m = "".join(sp["text"] for sp in satir["spans"])
                if _norm(m) != hedef or not satir["spans"]:
                    continue
                b = max(sp["size"] for sp in satir["spans"])
                dx, dy = satir["dir"]
                a = math.degrees(math.atan2(-dy, dx))
                if u is not None and (pymupdf.Rect(satir["bbox"]) + (-2, -2, 2, 2)).contains(u):
                    return b, a
                if ilk is None:
                    ilk = (b, a)
    return ilk if ilk else (None, None)


def _xo_ozet(doc, x):
    try:
        ham = doc.xref_stream_raw(x) or b""
    except Exception:  # noqa: BLE001
        ham = b""
    en = doc.xref_get_key(x, "Width")[1] + "x" + doc.xref_get_key(x, "Height")[1]
    return en + ":" + hashlib.md5(ham).hexdigest()[:16]


def _resim_hedefi(doc, ornek):
    x = ornek.get("xref") or (ornek.get("bilgi") or {}).get("xref") or 0
    return x, (_xo_ozet(doc, x) if x else None)


def _form_gez(tm, sahip, ziyaret, cikti):
    """sahip ve ona bağlı formlar (Do ile erişilen) -> cikti listesi."""
    cikti.append(sahip)
    for op in sahip.ops:
        if op.op == b"Do" and op.args:
            ad = _ad(op.args[0])
            x = sahip.xobject(ad) if ad else 0
            if x and x not in ziyaret and _form_mu(tm.doc, x) and \
                    tm.doc.xref_get_key(x, SAYFA_ANAHTARI)[0] == "null":
                ziyaret.add(x)
                f = tm.tr.form(x)
                if f is not None:
                    _form_gez(tm, f, ziyaret, cikti)


def _cizim_esle(a, b):
    ra, rb = pymupdf.Rect(a["u"]), pymupdf.Rect(b["u"])
    if max(abs(ra.x0 - rb.x0), abs(ra.y0 - rb.y0), abs(ra.x1 - rb.x1), abs(ra.y1 - rb.y1)) > 1.0:
        return False
    da, db = a["cizim"], b["cizim"]
    if (da.get("type") or "") != (db.get("type") or ""):
        return False
    for k in ("color", "fill"):
        ca, cb = da.get(k), db.get(k)
        if (ca is None) != (cb is None):
            return False
        if ca is not None and (len(ca) != len(cb) or max(abs(p - q) for p, q in zip(ca, cb)) > 0.02):
            return False
    return [it[0] for it in da["items"]] == [it[0] for it in db["items"]]


def _ayni_ogeler(doc, ornek, sayfalar, uygula):
    """Ortak yol: eşleşen öğeleri sayfa başına sayar, ``uygula`` ise siler.

    Döner: (silinen_sayi, {pno: adet})
    """
    from . import icerik
    sayfalar_l = _sayfa_listesi(doc, sayfalar)
    tur = ornek.get("tur")
    bulunan = {}
    if not doc.is_pdf:
        return 0, bulunan

    if tur == "cizim":
        hedef = {"u": ornek["u"], "cizim": ornek["cizim"]}
        toplam = 0
        for pno in sayfalar_l:
            sayfa = doc[pno]
            oge = icerik.ogeler(sayfa)
            ciz = [o for o in oge if o["tur"] == "cizim"]
            esler = [o for o in ciz if _cizim_esle(o, hedef)]
            if not esler:
                continue
            if not uygula:
                bulunan[pno] = len(esler)
                continue
            silinecek, n = [], 0
            for e in esler:
                r = pymupdf.Rect(e["u"]) + (-0.5, -0.5, 0.5, 0.5)
                baskasi = [o for o in ciz if o not in esler and r.contains(pymupdf.Rect(o["u"]))]
                if baskasi:
                    continue        # başka çizimleri de silerdi: atla
                silinecek.append(r)
                n += 1
            if not silinecek:
                continue
            for r in silinecek:
                sayfa.add_redact_annot(r, fill=False)
            sayfa.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                   graphics=pymupdf.PDF_REDACT_LINE_ART_REMOVE_IF_COVERED,
                                   text=pymupdf.PDF_REDACT_TEXT_NONE)
            bulunan[pno] = n
            toplam += n
        return toplam, bulunan

    tr = _Tarama(doc)
    tm = _MetinTarama(doc, tr, sayfalar=sayfalar_l, formlar=sayfalar is None)
    paylasim = _paylasim_say(doc) if uygula else {}
    silme = {}          # id(sahip) -> (sahip, [aralık])
    gorulen = set()

    def ekle(sahip, aralik, pno):
        silme.setdefault(id(sahip), (sahip, []))[1].extend(aralik)
        bulunan[pno] = bulunan.get(pno, 0) + 1

    if tur == "resim":
        hx, hozet = _resim_hedefi(doc, ornek)
        if not hx:
            return 0, bulunan
        toplam = 0
        for pno in sayfalar_l:
            sahipler = []
            ziyaret = set()
            _form_gez(tm, tm.sahip(pno), ziyaret, sahipler) if sayfalar is None else \
                sahipler.append(tm.sahip(pno))
            for sahip in sahipler:
                for op in sahip.ops:
                    if op.op != b"Do" or not op.args:
                        continue
                    ad = _ad(op.args[0])
                    x = sahip.xobject(ad) if ad else 0
                    if not x or doc.xref_get_key(x, "Subtype")[1] != "/Image":
                        continue
                    if x == hx or _xo_ozet(doc, x) == hozet:
                        anahtar = (id(sahip), op.bas)
                        if anahtar in gorulen:
                            continue
                        gorulen.add(anahtar)
                        ekle(sahip, [(op.bas, op.son)], pno)
                        toplam += 1
    elif tur == "yazi":
        hedef = _norm(ornek.get("metin", ""))
        if not hedef:
            return 0, bulunan
        boyut, aci = _yazi_olcut(doc, ornek)
        tm.calistir()
        toplam = 0
        secilen = {}
        for r in tm.kayitlar:
            if boyut and abs(r.boyut - boyut) > 0.1 * boyut:
                continue
            if aci is not None and _aci_farki_derece(r.aci, aci) > 4.0:
                continue
            birimler = []
            if r.norm == hedef:
                birimler.append(None)
            elif len(r.shows) > 1:
                parcalar = [_norm(m) for _, m in r.shows]
                for a in range(len(parcalar)):
                    s = ""
                    for b in range(a, len(parcalar)):
                        s += parcalar[b]
                        if s == hedef:
                            birimler.append((a, b))
                            break
                        if len(s) >= len(hedef):
                            break
            for u in birimler:
                anahtar = (id(r.sahip), r.bt, u)
                if anahtar in gorulen:
                    continue
                gorulen.add(anahtar)
                bulunan[r.pno] = bulunan.get(r.pno, 0) + 1
                toplam += 1
                if u is None:
                    secilen.setdefault(id(r.sahip), (r.sahip, []))[1].append(r)
                else:
                    ops = r.sahip.ops
                    silme.setdefault(id(r.sahip), (r.sahip, []))[1].extend(
                        (ops[r.shows[k][0]].bas, ops[r.shows[k][0]].son) for k in range(u[0], u[1] + 1))
        for sid, (sahip, rs) in secilen.items():
            silme.setdefault(sid, (sahip, []))[1].extend(_blok_araliklari(sahip, rs))
    else:
        return 0, bulunan

    if uygula:
        for sahip, aralik in silme.values():
            if aralik:
                _icerik_yaz(doc, sahip, _sil(sahip.veri, aralik), paylasim)
    return toplam, bulunan


def ornek_benzer_sayfalar(doc, ornek):
    """Örnek öğenin (yazı/resim/çizim) bulunduğu sayfa numaraları (0 tabanlı, sıralı)."""
    _, bulunan = _ayni_ogeler(doc, ornek, None, False)
    return sorted(bulunan)


def ayni_ogeleri_sil(doc, ornek, sayfalar=None):
    """Elle seçilen bir PDF öğesini (``icerik.ogeler`` sözlüğü) tüm sayfalardan siler.

    Yazı: aynı metni (boşluk/büyük-küçük harf, noktalama toleranslı), aynı punto (±%10)
    ve dönüklükte olan metin nesnelerinin gösterme işleçleri içerik akışından silinir.
    Resim: aynı görüntüye ``Do`` çağrıları silinir. Çizim: aynı dikdörtgen/renk/dolgu
    (diğer çizimleri de kapsamayanlar) redaksiyonla silinir.
    ``sayfalar`` verilirse yalnız o sayfalarda çalışır (Form XObject içindekilere dokunulmaz).
    Döner: silinen öğe sayısı.
    """
    sayi, _ = _ayni_ogeler(doc, ornek, sayfalar, True)
    return sayi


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
    tekrar_formlar = set()
    for ozet, kul in sorted(tr.xo_kullanim.items()):
        if len(kul) < esik:
            continue
        hepsi = [k for v in kul.values() for k in v]
        resim_mi = ozet.startswith("/Image")
        egik = sum(1 for k in hepsi if k[1])
        saydam = sum(1 for k in hepsi if k[2])
        buyuk = sum(1 for k in hepsi if resim_mi and k[3] >= 0.35)
        maskeli = sum(1 for k in hepsi if resim_mi and (k[4] or k[2]) and k[3] >= 0.08)
        if max(egik, saydam, buyuk, maskeli) * 2 < len(hepsi):
            continue
        ozellik = []
        if buyuk * 2 >= len(hepsi):
            ozellik.append("sayfayı kaplayan")
        if egik * 2 >= len(hepsi):
            ozellik.append("döndürülmüş")
        if saydam * 2 >= len(hepsi):
            ozellik.append("yarı saydam")
        elif maskeli * 2 >= len(hepsi):
            ozellik.append("saydam maskeli")
        tur = "resim" if resim_mi else "çizim (Form)"
        s = sorted(kul)
        guclu = (egik * 2 >= len(hepsi)) + (saydam * 2 >= len(hepsi) or maskeli * 2 >= len(hepsi)) \
            + (buyuk * 2 >= len(hepsi))
        for k in hepsi:
            tekrar_formlar.add(k[0])
        adaylar.append({
            "id": f"xobj:{ozet.split(':', 1)[1]}", "tur": "tekrar",
            "guven": "orta" if guclu >= 2 else "dusuk", "sayfalar": s,
            "aciklama": (f"Sayfaların çoğunda tekrar eden {' ve '.join(ozellik)} {tur} "
                         f"({_sayfa_metni(s)}) — logo olabilir, dikkat")})
    # işaretsiz metin filigranları (içerik akışından)
    tm = _MetinTarama(doc, tr, atla_formlar=tekrar_formlar)
    try:
        adaylar += tm.calistir().isaretle().adaylar()
    except Exception:  # noqa: BLE001 - bozuk içerik akışı diğer adayları engellemesin
        pass
    # büyük ve eğik FreeText/Stamp açıklamaları
    try:
        damgalar = _damgalar(doc, tm)
    except Exception:  # noqa: BLE001
        damgalar = {}
    for kimlik, d in sorted(damgalar.items()):
        b = d["bilgi"]
        s = sorted(d["sayfalar"])
        ek = []
        if b["egik"]:
            ek.append(f"{round(b['aci'])}°")
        if b["alfa"] < 0.999:
            ek.append(f"%{round((1 - b['alfa']) * 100)} saydam")
        metin = b["metin"] if len(b["metin"]) <= 40 else b["metin"][:39] + "…"
        adaylar.append({
            "id": kimlik, "tur": "damga", "guven": "orta" if b["egik"] else "dusuk", "sayfalar": s,
            "aciklama": (f"Büyük {'eğik ' if b['egik'] else ''}{b['alt']} açıklaması"
                         + (f": “{metin}”" if metin else "")
                         + (f" ({', '.join(ek)})" if ek else "") + f" — {_sayfa_metni(s)}"),
            "metin": b["metin"], "aci": b["aci"] if b["egik"] else None,
            "saydamlik": round(1 - b["alfa"], 2) if b["alfa"] < 0.999 else 0.0})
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
    sec_metin = {s for s in secili if s.startswith("metin:")}
    sec_damga = {s for s in secili if s.startswith("damga:")}
    sayi = 0
    metin_kayit = {}
    if sec_metin:
        tm = _MetinTarama(doc, tr).calistir().isaretle()
        for r in tm.kayitlar:
            if r.kural and r.id in sec_metin:
                metin_kayit.setdefault(id(r.sahip), []).append(r)
    if sec_damga:
        for kimlik, d in _damgalar(doc, _MetinTarama(doc, tr, sayfalar=[])).items():
            if kimlik in sec_damga:
                for pno, xler in d["sayfalar"].items():
                    sayi += _aciklama_sil(doc, doc[pno], xler)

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
        metin_ar, metin_say = [], 0
        if id(sahip) in metin_kayit:
            tekil = {}
            for r in metin_kayit[id(sahip)]:
                tekil[r.bt] = r
            metin_say = len(tekil)
            metin_ar = _blok_araliklari(sahip, list(tekil.values()))
        if not araliklar and not metin_ar:
            continue
        # iç içe aralıkları tek say
        araliklar.sort()
        dis = []
        for b, s in araliklar:
            if dis and b >= dis[-1][0] and s <= dis[-1][1]:
                continue
            dis.append((b, s))
        sayi += len(dis) + metin_say
        _icerik_yaz(doc, sahip, _sil(sahip.veri, dis + metin_ar), paylasim)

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
