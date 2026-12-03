"""Ligatür (birleşik harf) düzeltmesi.

Calibri gibi Windows yazı tiplerinde "ti", "tı", "fi", "ff" gibi harf çiftleri tek bir
birleşik glifle çizilir. MuPDF bu glifleri PDF'nin metin eşleme tablosuna (ToUnicode)
yanlış harflerle yazar; kopyalanan ya da aranan metin "metin" yerine "meࢢn" olur.

Burada PDF'ye gömülü yazı tipinin kendi ligatür tablosu (GSUB) okunur ve her birleşik
glif için doğru harf dizisi ToUnicode tablosuna yazılır. Görünüm değişmez.
"""
import io
import re

try:
    from fontTools.ttLib import TTFont
except Exception:  # noqa: BLE001
    TTFont = None

_ONBELLEK = {}


def _ligaturler(font_bayt):
    """{glif no: "harfler"} — yazı tipindeki tüm ligatür glifleri."""
    anahtar = hash(font_bayt)
    if anahtar in _ONBELLEK:
        return _ONBELLEK[anahtar]
    sonuc = {}
    try:
        f = TTFont(io.BytesIO(font_bayt), lazy=True)
        if "GSUB" not in f:
            _ONBELLEK[anahtar] = sonuc
            return sonuc
        ters = {}
        cmap = f.getBestCmap() or {}
        for kod, ad in cmap.items():
            if ad not in ters or kod < ters[ad]:  # aynı glife birden çok kod varsa küçüğü
                ters[ad] = kod
        gsub = f["GSUB"].table
        if gsub.LookupList is None:
            _ONBELLEK[anahtar] = sonuc
            return sonuc
        for lookup in gsub.LookupList.Lookup:
            alt_tablolar = lookup.SubTable
            for st in alt_tablolar:
                if lookup.LookupType == 7:  # uzantı
                    st = st.ExtSubTable
                if getattr(st, "LookupType", lookup.LookupType) != 4 or not hasattr(st, "ligatures"):
                    continue
                for ilk, ligler in st.ligatures.items():
                    for lig in ligler:
                        adlar = [ilk] + list(lig.Component)
                        if all(a in ters for a in adlar):
                            metin = "".join(chr(ters[a]) for a in adlar)
                            try:
                                gid = f.getGlyphID(lig.LigGlyph)
                            except Exception:  # noqa: BLE001
                                continue
                            # aynı glif birden çok dizinin sonucuysa en kısa olanı tut
                            if gid not in sonuc or len(metin) < len(sonuc[gid]):
                                sonuc[gid] = metin
    except Exception:  # noqa: BLE001
        sonuc = {}
    _ONBELLEK[anahtar] = sonuc
    return sonuc


def _utf16(metin):
    return metin.encode("utf-16-be").hex().upper()


def _tounicode_yamala(cmap_metni, eslemeler):
    """bfchar / bfrange girdilerinde verilen glifleri doğru metinle değiştirir."""
    degisti = False
    var = set()

    def bfchar(m):
        nonlocal degisti
        satirlar = []
        for s in m.group(1).splitlines():
            mm = re.match(r"\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*$", s)
            if mm:
                gid = int(mm.group(1), 16)
                if gid in eslemeler:
                    var.add(gid)
                    s = f"<{mm.group(1)}> <{_utf16(eslemeler[gid])}>"
                    degisti = True
            satirlar.append(s)
        return "beginbfchar" + "\n".join(satirlar) + "endbfchar"

    yeni = re.sub(r"beginbfchar(.*?)endbfchar", bfchar, cmap_metni, flags=re.S)
    # bfrange içinde kalan ligatür glifleri: sonda ayrı bfchar bloğuyla üzerine yaz
    eksik = [g for g in eslemeler if g not in var]
    araliklar = []
    for m in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*[<\[]", yeni):
        araliklar.append((int(m.group(1), 16), int(m.group(2), 16)))
    ekle = [g for g in eksik if any(a <= g <= b for a, b in araliklar)]
    if ekle:
        blok = f"\n{len(ekle)} beginbfchar\n" + "\n".join(
            f"<{g:04X}> <{_utf16(eslemeler[g])}>" for g in ekle) + "\nendbfchar\n"
        yeni = yeni.replace("endcmap", blok + "endcmap", 1)
        degisti = True
    return yeni, degisti


def duzelt(doc):
    """Belgedeki tüm Type0 (CID) yazı tiplerinde ligatür eşlemesini düzeltir.
    Döner: düzeltilen yazı tipi sayısı."""
    if TTFont is None:
        return 0
    sayi = 0
    for xref in range(1, doc.xref_length()):
        try:
            if doc.xref_get_key(xref, "Subtype")[1] != "/Type0":
                continue
            tu = doc.xref_get_key(xref, "ToUnicode")
            if tu[0] != "xref":
                continue
            tu_xref = int(tu[1].split()[0])
            tur, alt = doc.xref_get_key(xref, "DescendantFonts")
            m = re.search(r"(\d+) 0 R", alt)
            if not m:
                continue
            cid = int(m.group(1))
            fd = doc.xref_get_key(cid, "FontDescriptor")
            if fd[0] != "xref":
                continue
            fd_xref = int(fd[1].split()[0])
            ff = None
            for k in ("FontFile2", "FontFile3"):
                t, v = doc.xref_get_key(fd_xref, k)
                if t == "xref":
                    ff = int(v.split()[0])
                    break
            if ff is None:
                continue
            g2g = doc.xref_get_key(cid, "CIDToGIDMap")
            if g2g[0] not in ("null", "name") or (g2g[0] == "name" and g2g[1] != "/Identity"):
                continue  # yalnız CID = glif no olan yazı tipleri
            eslemeler = _ligaturler(doc.xref_stream(ff))
            if not eslemeler:
                continue
            eski = doc.xref_stream(tu_xref).decode("latin-1")
            yeni, degisti = _tounicode_yamala(eski, eslemeler)
            if degisti:
                doc.update_stream(tu_xref, yeni.encode("latin-1"))
                sayi += 1
        except Exception:  # noqa: BLE001
            continue
    return sayi
