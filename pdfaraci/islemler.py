"""Arayüzden bağımsız PDF işlemleri (test edilebilir)."""
import os
import re
import sys

import pymupdf

RESIM_UZANTILARI = (".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp")


class AralikHatasi(ValueError):
    pass


def aralik_coz(metin, sayfa_sayisi):
    """'1-3, 5, 8-' gibi bir ifadeyi 0 tabanlı sayfa listelerine çevirir.

    Her virgüllü parça ayrı bir grup döner: [[0,1,2],[4],[7,8,9]].
    Boş metin tüm sayfalar demektir (tek grup).
    """
    metin = (metin or "").strip()
    if not metin:
        return [list(range(sayfa_sayisi))]
    gruplar = []
    for parca in metin.replace(";", ",").split(","):
        parca = parca.strip()
        if not parca:
            continue
        m = re.fullmatch(r"(\d*)\s*[-–]\s*(\d*)", parca)
        if m:
            bas = int(m.group(1)) if m.group(1) else 1
            son = int(m.group(2)) if m.group(2) else sayfa_sayisi
        elif parca.isdigit():
            bas = son = int(parca)
        else:
            raise AralikHatasi(f"Anlaşılamayan aralık: '{parca}'")
        if bas < 1 or son > sayfa_sayisi or bas > son:
            raise AralikHatasi(
                f"Geçersiz aralık: '{parca}' (belge {sayfa_sayisi} sayfa)")
        gruplar.append(list(range(bas - 1, son)))
    if not gruplar:
        raise AralikHatasi("Aralık boş.")
    return gruplar


def duz_liste(gruplar):
    return [s for g in gruplar for s in g]


def ac(yol_ya_da_bayt, sifre=None):
    """PDF'yi belleğe okuyarak açar (dosya kilitlenmez, aynı yere kaydedilebilir)."""
    if isinstance(yol_ya_da_bayt, (bytes, bytearray)):
        veri = bytes(yol_ya_da_bayt)
    else:
        with open(yol_ya_da_bayt, "rb") as f:
            veri = f.read()
    doc = pymupdf.open(stream=veri, filetype="pdf")
    if doc.needs_pass and sifre is not None:
        if not doc.authenticate(sifre):
            raise PermissionError("Şifre yanlış.")
    return doc


def kaydet(doc, yol, sifre=None):
    """Belgeyi güvenli biçimde (önce geçici dosya) kaydeder."""
    ayar = dict(garbage=3, deflate=True)
    if sifre:
        ayar.update(encryption=pymupdf.PDF_ENCRYPT_AES_256,
                    user_pw=sifre, owner_pw=sifre,
                    permissions=-1)
    # garbage=3 nesne numaralarını yeniden dizer; açık belge (seçimler, geri al) etkilenmesin diye kopyadan
    kopya = pymupdf.open("pdf", doc.tobytes())
    veri = kopya.tobytes(**ayar)
    kopya.close()
    gecici = yol + ".tmp_kayit"
    with open(gecici, "wb") as f:
        f.write(veri)
    os.replace(gecici, yol)


def kucult(doc, yol, dpi=150, kalite=75):
    """Resimleri yeniden sıkıştırıp en sıkı biçimde kaydeder."""
    if hasattr(doc, "rewrite_images"):
        doc.rewrite_images(dpi_threshold=dpi + 30, dpi_target=dpi, quality=kalite)
    veri = doc.tobytes(garbage=4, deflate=True, deflate_images=True,
                       deflate_fonts=True, clean=True)
    gecici = yol + ".tmp_kayit"
    with open(gecici, "wb") as f:
        f.write(veri)
    os.replace(gecici, yol)


def birlestir(dosyalar, cikti):
    """PDF ve resim dosyalarını sırayla tek PDF'de birleştirir."""
    sonuc = pymupdf.open()
    for yol in dosyalar:
        if yol.lower().endswith(RESIM_UZANTILARI):
            with pymupdf.open(yol) as img:
                pdf = pymupdf.open("pdf", img.convert_to_pdf())
        else:
            pdf = ac(yol)
            if pdf.needs_pass:
                raise PermissionError(f"Şifreli dosya: {os.path.basename(yol)}")
        sonuc.insert_pdf(pdf)
        pdf.close()
    kaydet(sonuc, cikti)
    n = sonuc.page_count
    sonuc.close()
    return n


def sayfalari_ayikla(doc, sayfalar, cikti):
    """Seçilen sayfaları (verilen sırayla) yeni PDF olarak kaydeder."""
    yeni = pymupdf.open()
    for s in sayfalar:
        yeni.insert_pdf(doc, from_page=s, to_page=s)
    kaydet(yeni, cikti)
    yeni.close()


def bol(doc, klasor, ad, gruplar):
    """Her grubu ayrı dosyaya yazar, dosya yollarını döndürür."""
    yollar = []
    for i, grup in enumerate(gruplar, 1):
        yol = os.path.join(klasor, f"{ad}_bolum{i}.pdf")
        sayfalari_ayikla(doc, grup, yol)
        yollar.append(yol)
    return yollar


def her_n_sayfa(sayfa_sayisi, n):
    return [list(range(i, min(i + n, sayfa_sayisi)))
            for i in range(0, sayfa_sayisi, n)]


def pdf_to_resim(doc, sayfalar, klasor, ad, dpi=150, bicim="png"):
    yollar = []
    for s in sayfalar:
        pix = doc[s].get_pixmap(dpi=dpi, alpha=False)
        yol = os.path.join(klasor, f"{ad}_sayfa{s + 1}.{bicim}")
        if bicim == "jpg":
            pix.save(yol, jpg_quality=90)
        else:
            pix.save(yol)
        yollar.append(yol)
    return yollar


def resim_to_pdf(resimler, cikti, a4=False):
    sonuc = pymupdf.open()
    for yol in resimler:
        with pymupdf.open(yol) as img:
            if a4:
                r = img[0].rect
                genis = r.width > r.height
                sayfa = sonuc.new_page(width=842 if genis else 595,
                                       height=595 if genis else 842)
                sayfa.insert_image(sayfa.rect + (20, 20, -20, -20),
                                   filename=yol, keep_proportion=True)
            else:
                sonuc.insert_pdf(pymupdf.open("pdf", img.convert_to_pdf()))
    kaydet(sonuc, cikti)
    sonuc.close()


def metni_disa_aktar(doc, cikti, sayfalar=None):
    sayfalar = range(doc.page_count) if sayfalar is None else sayfalar
    kopya = pymupdf.open("pdf", doc.tobytes())  # eklenen metin kutuları da dahil olsun
    try:
        kopya.bake(annots=True, widgets=True)
        doc = kopya
    except Exception:  # noqa: BLE001
        pass
    with open(cikti, "w", encoding="utf-8-sig") as f:
        for s in sayfalar:
            f.write(f"===== Sayfa {s + 1} =====\n")
            f.write(doc[s].get_text("text", sort=True))
            f.write("\n")


def sayfa_ekle_pdf(doc, kaynak_yol, konum):
    """Başka PDF'nin tüm sayfalarını 'konum' sırasına ekler."""
    kaynak = ac(kaynak_yol)
    n = kaynak.page_count
    doc.insert_pdf(kaynak, start_at=konum)
    kaynak.close()
    return n


def bos_sayfa_ekle(doc, konum, ornek=None):
    if ornek is not None and 0 <= ornek < doc.page_count:
        r = doc[ornek].rect
        doc.new_page(pno=konum, width=r.width, height=r.height)
    else:
        doc.new_page(pno=konum, width=595, height=842)


def dondur(doc, sayfalar, aci):
    for s in sayfalar:
        p = doc[s]
        p.set_rotation((p.rotation + aci) % 360)


def sil(doc, sayfalar):
    doc.delete_pages(sorted(set(sayfalar)))


def yeniden_sirala(doc, sira):
    doc.select(list(sira))


# ---- yazı tipi (Türkçe karakterler için) ----

_FONT_ADAYLARI = [
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "arial.ttf"),
    os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", "segoeui.ttf"),
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/Library/Fonts/Arial.ttf",
]


def yazi_tipi_yolu():
    gomulu = os.path.join(getattr(sys, "_MEIPASS", ""), "fonts", "font.ttf")
    for yol in [gomulu] + _FONT_ADAYLARI:
        if yol and os.path.isfile(yol):
            return yol
    return None


def metin_yaz(page, gorsel_nokta, metin, boyut=12, renk=(0, 0, 0)):
    """Sayfaya kalıcı metin yazar. gorsel_nokta: ekranda görünen (döndürülmüş)
    sayfa koordinatı. Türkçe karakterler için TTF yazı tipi gömülür."""
    font = yazi_tipi_yolu()
    fontname = "helv"
    if font:
        fontname = "trfont"
        page.insert_font(fontname=fontname, fontfile=font)
        olcer = pymupdf.Font(fontfile=font)
    else:
        olcer = pymupdf.Font("helv")
    satirlar = metin.splitlines() or [""]
    genislik = max(olcer.text_length(s, fontsize=boyut) for s in satirlar) + 4
    yukseklik = boyut * 1.25 * len(satirlar) + boyut * 0.5
    gr = page.rect  # döndürülmüş (görünen) sayfa ölçüsü
    x0, y0 = gorsel_nokta.x, gorsel_nokta.y
    x1 = min(x0 + genislik, gr.width + 2000)
    y1 = y0 + yukseklik
    gorsel = pymupdf.Rect(x0, y0, x1, y1)
    gercek = gorsel * page.derotation_matrix
    gercek.normalize()
    sonuc = page.insert_textbox(gercek, metin, fontsize=boyut, fontname=fontname,
                                color=renk, rotate=page.rotation, lineheight=1.25)
    if sonuc < 0:  # sığmadı: kutuyu büyüt
        gorsel = pymupdf.Rect(x0, y0, x0 + genislik * 1.2 + 20, y0 + yukseklik * 2)
        gercek = gorsel * page.derotation_matrix
        gercek.normalize()
        page.insert_textbox(gercek, metin, fontsize=boyut, fontname=fontname,
                            color=renk, rotate=page.rotation, lineheight=1.25)
    return gercek


def gercek_dikdortgen(page, gorsel_rect):
    r = pymupdf.Rect(gorsel_rect) * page.derotation_matrix
    r.normalize()
    return r


def vurgula(page, gorsel_rect, renk=(1, 0.92, 0.2)):
    """Dikdörtgen içindeki sözcükleri vurgular; sözcük yoksa alanı vurgular."""
    r = gercek_dikdortgen(page, gorsel_rect)
    kelimeler = [pymupdf.Rect(w[:4]) for w in page.get_text("words")
                 if pymupdf.Rect(w[:4]).intersects(r)]
    hedef = kelimeler or [r]
    a = page.add_highlight_annot(hedef)
    a.set_colors(stroke=renk)
    a.update()
    return a


def beyazlat(page, gorsel_rect):
    """Alanın altındaki metni gerçekten siler ve beyazla örter."""
    r = gercek_dikdortgen(page, gorsel_rect)
    page.add_redact_annot(r, fill=(1, 1, 1))
    page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE)


def kutu(page, gorsel_rect, renk=(0.85, 0.1, 0.1)):
    a = page.add_rect_annot(gercek_dikdortgen(page, gorsel_rect))
    a.set_colors(stroke=renk)
    a.set_border(width=2)
    a.update()
    return a


def kalem(page, gorsel_noktalar, renk=(0.1, 0.2, 0.85), kalinlik=2):
    m = page.derotation_matrix
    pts = [tuple(pymupdf.Point(p) * m) for p in gorsel_noktalar]
    a = page.add_ink_annot([pts])
    a.set_colors(stroke=renk)
    a.set_border(width=kalinlik)
    a.update()
    return a


def not_ekle(page, gorsel_nokta, metin):
    p = pymupdf.Point(gorsel_nokta) * page.derotation_matrix
    a = page.add_text_annot(p, metin, icon="Note")
    a.update()
    return a


def resim_ekle(page, gorsel_rect, resim_yolu):
    page.insert_image(gercek_dikdortgen(page, gorsel_rect), filename=resim_yolu,
                      keep_proportion=True, rotate=(-page.rotation) % 360)


def nokta_altindaki_not(page, gorsel_nokta):
    p = pymupdf.Point(gorsel_nokta) * page.derotation_matrix
    for a in page.annots() or []:
        if p in a.rect:
            return a
    return None


def alan_metni(page, gorsel_rect):
    return page.get_textbox(gercek_dikdortgen(page, gorsel_rect))
