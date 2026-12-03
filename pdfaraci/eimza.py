"""Dijital imza (e-imza): PAdES / PKCS#7 imza ekleme ve doğrulama.

Kendinden imzalı sertifika üretir, PDF'yi gerçek kriptografik imzayla imzalar
(Adobe Reader ve diğer okuyucular doğrular) ve belgedeki imzaları denetler.

Ağır paketler (pyhanko, cryptography) yalnız ilgili işlev çağrılınca içe
aktarılır; böylece bu modülün yüklenmesi program açılışını yavaşlatmaz.
Pedefe yalnız bu dosyadan pyhanko'yu kullanır.

Sınırlar: akıllı kart / PKCS#11 (Türk "nitelikli e-imza") ve zaman damgası
sunucusu (HTTP) desteklenmez; yalnız .pfx/.p12 dosyası ile imzalanır.
"""
import datetime
import hashlib
import io
import os
import tempfile

HATA_ONEKI = "Dijital imza: "


class EImzaHatasi(Exception):
    """Kullanıcıya olduğu gibi gösterilebilecek Türkçe imza hatası."""


# --------------------------------------------------------------------------
# Yardımcılar
# --------------------------------------------------------------------------
def _baytlar(kaynak, ad="dosya"):
    """Yol (str/PathLike) ya da bayt dizisini bayt olarak döndürür."""
    if isinstance(kaynak, (bytes, bytearray, memoryview)):
        return bytes(kaynak)
    try:
        with open(os.fspath(kaynak), "rb") as f:
            return f.read()
    except FileNotFoundError:
        raise EImzaHatasi(f"{ad} bulunamadı: {os.fspath(kaynak)}") from None
    except OSError as e:
        raise EImzaHatasi(f"{ad} okunamadı: {e}") from e


def _sifre_baytlari(sifre):
    if sifre is None or sifre == "":
        return None
    return sifre.encode("utf-8") if isinstance(sifre, str) else bytes(sifre)


def _pfx_yukle(pfx, sifre):
    """(özel anahtar, sertifika, ek sertifikalar) — cryptography nesneleri."""
    from cryptography.hazmat.primitives.serialization import pkcs12

    veri = _baytlar(pfx, "Sertifika dosyası")
    try:
        anahtar, sert, ekler = pkcs12.load_key_and_certificates(
            veri, _sifre_baytlari(sifre))
    except ValueError as e:
        mesaj = str(e).lower()
        if "password" in mesaj or "mac" in mesaj or "decrypt" in mesaj:
            if sifre:
                raise EImzaHatasi("Sertifika parolası yanlış.") from None
            raise EImzaHatasi(
                "Sertifika parola ile korunuyor; parolayı girmelisiniz.") from None
        raise EImzaHatasi(
            "Sertifika dosyası okunamadı (geçerli bir .pfx/.p12 dosyası değil).") from None
    if anahtar is None or sert is None:
        raise EImzaHatasi("Sertifika dosyasında özel anahtar bulunamadı.")
    return anahtar, sert, list(ekler or [])


def _ad_alani(sert_ad, oid):
    for ozn in sert_ad:
        if ozn.oid == oid:
            return str(ozn.value)
    return ""


def _utc(dt):
    """Zaman dilimsiz (UTC) ya da bilinçli datetime → bilinçli UTC datetime."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(datetime.timezone.utc)


# --------------------------------------------------------------------------
# 1) Sertifika üretme / bilgi
# --------------------------------------------------------------------------
def sertifika_olustur(ad, kurum="", eposta="", ulke="TR", gecerlilik_gun=1095,
                      sifre=None):
    """Kendinden imzalı RSA-2048 sertifika + özel anahtar üretir.

    PKCS#12 (.pfx) bayt dizisi döndürür (`sifre` verilirse şifreli).
    """
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID

    ad = (ad or "").strip()
    if not ad:
        raise EImzaHatasi("Sertifika için bir ad girmelisiniz.")
    ulke = (ulke or "TR").strip().upper()
    if len(ulke) != 2:
        raise EImzaHatasi("Ülke kodu 2 harf olmalı (ör. TR).")

    anahtar = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nitelikler = [x509.NameAttribute(NameOID.COUNTRY_NAME, ulke)]
    if kurum.strip():
        nitelikler.append(x509.NameAttribute(NameOID.ORGANIZATION_NAME, kurum.strip()))
    nitelikler.append(x509.NameAttribute(NameOID.COMMON_NAME, ad))
    if eposta.strip():
        nitelikler.append(x509.NameAttribute(NameOID.EMAIL_ADDRESS, eposta.strip()))
    isim = x509.Name(nitelikler)  # metin nitelikleri UTF8String olarak kodlanır

    simdi = datetime.datetime.now(datetime.timezone.utc)
    yapi = (
        x509.CertificateBuilder()
        .subject_name(isim)
        .issuer_name(isim)
        .public_key(anahtar.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(simdi - datetime.timedelta(minutes=5))
        .not_valid_after(simdi + datetime.timedelta(days=int(gecerlilik_gun)))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(digital_signature=True, content_commitment=True,
                          key_encipherment=False, data_encipherment=False,
                          key_agreement=False, key_cert_sign=False, crl_sign=False,
                          encipher_only=False, decipher_only=False),
            critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(anahtar.public_key()),
                       critical=False)
    )
    if eposta.strip():
        try:
            yapi = yapi.add_extension(
                x509.SubjectAlternativeName([x509.RFC822Name(eposta.strip())]),
                critical=False)
        except Exception:  # noqa: BLE001  (ASCII olmayan e-posta vb.)
            pass
    sert = yapi.sign(anahtar, hashes.SHA256())

    pw = _sifre_baytlari(sifre)
    sifreleme = (serialization.BestAvailableEncryption(pw) if pw
                 else serialization.NoEncryption())
    return pkcs12.serialize_key_and_certificates(
        ad.encode("utf-8"), anahtar, sert, None, sifreleme)


def pfx_kaydet(pfx_baytlari, yol):
    """PKCS#12 baytlarını dosyaya yazar."""
    yol = os.fspath(yol)
    try:
        with open(yol, "wb") as f:
            f.write(bytes(pfx_baytlari))
    except OSError as e:
        raise EImzaHatasi(f"Sertifika dosyası kaydedilemedi: {e}") from e
    return yol


def sertifika_disa_aktar(pfx, sifre, yol):
    """Yalnız açık sertifikayı (.cer, PEM) yazar; başkalarına güvenilir kök
    olarak dağıtılabilir (özel anahtar içermez)."""
    from cryptography.hazmat.primitives.serialization import Encoding

    _, sert, _ = _pfx_yukle(pfx, sifre)
    with open(os.fspath(yol), "wb") as f:
        f.write(sert.public_bytes(Encoding.PEM))
    return os.fspath(yol)


def _sertifika_bilgi_dict(sert):
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import NameOID

    try:
        bas = sert.not_valid_before_utc
        bit = sert.not_valid_after_utc
    except AttributeError:  # eski cryptography
        bas, bit = _utc(sert.not_valid_before), _utc(sert.not_valid_after)
    return {
        "ad": _ad_alani(sert.subject, NameOID.COMMON_NAME),
        "kurum": _ad_alani(sert.subject, NameOID.ORGANIZATION_NAME),
        "eposta": _ad_alani(sert.subject, NameOID.EMAIL_ADDRESS),
        "gecerlilik_baslangic": bas,
        "gecerlilik_bitis": bit,
        "parmak_izi": sert.fingerprint(hashes.SHA256()).hex().upper(),
        "kendinden_imzali": sert.subject == sert.issuer,
    }


def sertifika_bilgisi(pfx, sifre=None):
    """Sertifika özeti: ad, kurum, e-posta, geçerlilik, SHA-256 parmak izi."""
    _, sert, _ = _pfx_yukle(pfx, sifre)
    return _sertifika_bilgi_dict(sert)


# --------------------------------------------------------------------------
# 2) İmzalama
# --------------------------------------------------------------------------
_VARSAYILAN_METIN = ("Dijital olarak imzalayan: {ad}\nTarih: {tarih}\n"
                     "Neden: {neden}\nYer: {yer}")


def _yazi_tipi_dosyasi(kalin=False):
    """Türkçe karakter destekli gömülü yazı tipi (Andika, yoksa Lato)."""
    from . import yazitipleri

    try:
        taban = yazitipleri._paket_klasoru()
        for ad in (("Andika-Bold" if kalin else "Andika-Regular"),
                   ("Lato-Bold" if kalin else "Lato-Regular")):
            yol = os.path.join(taban, ad + ".ttf")
            if os.path.isfile(yol):
                return yol
    except Exception:  # noqa: BLE001
        pass
    return yazitipleri.kayit().aile("Andika").dosya(kalin=kalin)


def _metin_olustur(sablon, ad, tarih, neden, yer):
    sablon = sablon or _VARSAYILAN_METIN
    deger = {"ad": ad, "tarih": tarih, "neden": neden, "yer": yer}
    try:
        metin = sablon.format(**deger)
    except (KeyError, IndexError, ValueError):
        metin = sablon
    # şablon varsayılansa boş alanlı satırları at
    if sablon is _VARSAYILAN_METIN or sablon == _VARSAYILAN_METIN:
        satirlar = []
        for s in metin.split("\n"):
            if s.endswith(": ") or s.endswith(":"):
                continue
            satirlar.append(s)
        metin = "\n".join(satirlar)
    return metin


def _gorunum_pdf(vw, vh, metin, resim, dondurme, ud, uh):
    """İmza görünümünü PyMuPDF ile çizer, sayfanın /Rotate değerine göre
    döndürülmüş tek sayfalık PDF baytı döndürür (boyut: ud x uh)."""
    import pymupdf

    reg = _yazi_tipi_dosyasi(False)

    def alan_ve_cerceve(sayfa):
        kutu = pymupdf.Rect(0, 0, vw, vh)
        sayfa.draw_rect(kutu, color=None, fill=(1, 1, 1), fill_opacity=0.85)
        sayfa.draw_rect(kutu + (0.75, 0.75, -0.75, -0.75), color=(0.1, 0.25, 0.5),
                        width=1.0)
        yan = max(3.0, min(vw, vh) * 0.06)
        alan = pymupdf.Rect(yan, yan, vw - yan, vh - yan)
        if resim:
            rw = min(alan.width * 0.42, alan.height * 1.6)
            sayfa.insert_image(pymupdf.Rect(alan.x0, alan.y0, alan.x0 + rw, alan.y1),
                               stream=resim, keep_proportion=True)
            alan = pymupdf.Rect(alan.x0 + rw + yan, alan.y0, alan.x1, alan.y1)
        sayfa.insert_font(fontname="TR", fontfile=reg)
        return alan

    renk = (0.05, 0.1, 0.25)
    # sığan en büyük yazı boyutunu boş bir sayfada bul
    t = pymupdf.open()
    ts = t.new_page(width=vw, height=vh)
    alan = alan_ve_cerceve(ts)
    boy = min(14.0, alan.height / max(len(metin.split("\n")), 1) / 1.25)
    while boy > 3.0 and ts.insert_textbox(alan, metin, fontname="TR", fontsize=boy,
                                          color=renk) < 0:
        boy -= 0.5
    t.close()

    a = pymupdf.open()
    sayfa = a.new_page(width=vw, height=vh)
    alan = alan_ve_cerceve(sayfa)
    sayfa.insert_textbox(alan, metin, fontname="TR", fontsize=boy, color=renk)

    b = pymupdf.open()
    sb = b.new_page(width=ud, height=uh)
    # Sayfa /Rotate R (saat yönü) ile gösterildiğinden görünüm içeriği
    # R kadar ters (saat yönünün tersine) döndürülerek yerleştirilir.
    sb.show_pdf_page(sb.rect, a, 0, rotate=dondurme % 360)
    veri = b.tobytes(garbage=3, deflate=True)
    a.close()
    b.close()
    return veri


def _sayfa_bilgisi(pdf_baytlari, sayfa_no):
    """(vizüel->PDF dönüşüm kutusu için gereken bilgiler)"""
    import pymupdf

    belge = pymupdf.open("pdf", pdf_baytlari)
    try:
        if belge.needs_pass:
            raise EImzaHatasi(
                "Belge parola ile korunuyor; imzalamak için önce parolayı kaldırın.")
        if not 0 <= sayfa_no < belge.page_count:
            raise EImzaHatasi(f"Geçersiz sayfa numarası: {sayfa_no + 1}")
        s = belge[sayfa_no]
        return {
            "dondurme": s.rotation,
            "derot": pymupdf.Matrix(s.derotation_matrix),
            "pdf_mat": ~pymupdf.Matrix(s.transformation_matrix),
            "sayfa_sayisi": belge.page_count,
        }
    finally:
        belge.close()


def _gorunur_kutu(pdf_baytlari, gorunur):
    """Görsel (PyMuPDF) dikdörtgeni → PDF kullanıcı alanı kutusu + boyutlar."""
    import pymupdf

    sayfa_no = int(gorunur.get("sayfa", 0))
    bilgi = _sayfa_bilgisi(pdf_baytlari, sayfa_no)
    r = pymupdf.Rect(*gorunur["rect"]).normalize()
    if r.is_empty or r.width < 20 or r.height < 12:
        raise EImzaHatasi("İmza kutusu çok küçük.")
    pdf_r = (r * bilgi["derot"] * bilgi["pdf_mat"]).normalize()
    return sayfa_no, bilgi["dondurme"], r, pdf_r


def _benzersiz_alan_adi(okuyucu, ad):
    from pyhanko.sign.fields import enumerate_sig_fields

    mevcut = {adi for adi, _, _ in enumerate_sig_fields(okuyucu)}
    aday, n = ad, 1
    while aday in mevcut:
        n += 1
        aday = f"{ad}_{n}"
    return aday


def imzala(girdi, cikti, pfx, sifre, gorunur=None, neden="", yer="", iletisim="",
           alan_adi="Imza1", sertifikasyon=False):
    """PDF'yi artımlı olarak imzalar.

    girdi/pfx: yol ya da bayt. cikti: yol (None ise bayt döner, sonucta
    "bayt" anahtarı olur). gorunur: None ya da
    {"sayfa", "rect" (görsel koordinat), "metin", "resim"}.
    """
    import pymupdf  # noqa: F401  (hata erken yakalansın)
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.pdf_utils.misc import PdfReadError
    from pyhanko.sign import fields, signers
    from pyhanko.stamp import StaticStampStyle

    pdf = _baytlar(girdi, "PDF dosyası")
    anahtar, sert, ekler = _pfx_yukle(pfx, sifre)

    import pymupdf as _pm
    try:
        t = _pm.open("pdf", pdf)
    except Exception:  # noqa: BLE001
        raise EImzaHatasi("PDF dosyası açılamadı ya da bozuk.") from None
    try:
        if t.needs_pass or t.is_encrypted:
            raise EImzaHatasi(
                "Belge parola ile korunuyor; imzalamak için önce parolayı kaldırın.")
    finally:
        t.close()

    bilgi = _sertifika_bilgi_dict(sert)
    imzalayan = bilgi["ad"] or "İmzalayan"
    simdi = datetime.datetime.now(datetime.timezone.utc)
    tarih_metni = simdi.astimezone().strftime("%d.%m.%Y %H:%M")

    # pyHanko imzalayıcısı (cryptography → asn1crypto)
    from asn1crypto import keys as a_keys
    from asn1crypto import x509 as a_x509
    from cryptography.hazmat.primitives.serialization import (
        Encoding, NoEncryption, PrivateFormat)
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    kayit = SimpleCertificateStore()
    kayit.register_multiple([a_x509.Certificate.load(e.public_bytes(Encoding.DER))
                             for e in ekler])
    imzalayici = signers.SimpleSigner(
        signing_cert=a_x509.Certificate.load(sert.public_bytes(Encoding.DER)),
        signing_key=a_keys.PrivateKeyInfo.load(
            anahtar.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())),
        cert_registry=kayit,
    )

    try:
        yazici = IncrementalPdfFileWriter(io.BytesIO(pdf), strict=False)
    except PdfReadError as e:
        raise EImzaHatasi(f"PDF imzalamak için okunamadı: {e}") from e
    except Exception as e:  # noqa: BLE001
        raise EImzaHatasi(f"PDF imzalamak için okunamadı: {e}") from e

    ad = _benzersiz_alan_adi(yazici, alan_adi or "Imza1")
    stil = None
    gecici = None
    if gorunur:
        sayfa_no, dondurme, vr, pr = _gorunur_kutu(pdf, gorunur)
        metin = _metin_olustur(gorunur.get("metin"), imzalayan, tarih_metni,
                               neden, yer)
        resim = gorunur.get("resim")
        stamp_pdf = _gorunum_pdf(vr.width, vr.height, metin, resim, dondurme,
                                 pr.width, pr.height)
        fd, gecici = tempfile.mkstemp(suffix=".pdf")
        with os.fdopen(fd, "wb") as f:
            f.write(stamp_pdf)
        from pyhanko.pdf_utils.layout import (
            AxisAlignment, InnerScaling, Margins, SimpleBoxLayoutRule)
        stil = StaticStampStyle.from_pdf_file(  # dosya imza bitince okunur
            gecici, border_width=0,
            background_layout=SimpleBoxLayoutRule(
                x_align=AxisAlignment.ALIGN_MID, y_align=AxisAlignment.ALIGN_MID,
                margins=Margins.uniform(0),
                inner_content_scaling=InnerScaling.STRETCH_FILL))
        alan = fields.SigFieldSpec(
            ad, on_page=sayfa_no, box=(pr.x0, pr.y0, pr.x1, pr.y1),
            visible_sig_settings=fields.VisibleSigSettings(
                rotate_with_page=True, scale_with_page_zoom=True,
                print_signature=True))
    else:
        alan = fields.SigFieldSpec(ad)

    from pyhanko.sign.fields import MDPPerm
    meta = signers.PdfSignatureMetadata(
        field_name=ad,
        reason=neden or None,
        location=yer or None,
        contact_info=iletisim or None,
        name=imzalayan,
        subfilter=fields.SigSeedSubFilter.PADES,
        md_algorithm="sha256",
        certify=bool(sertifikasyon),
        docmdp_permissions=MDPPerm.FILL_FORMS,
    )
    fields.append_signature_field(yazici, alan)
    imza = signers.PdfSigner(meta, signer=imzalayici, stamp_style=stil)
    cikis = io.BytesIO()
    try:
        imza.sign_pdf(yazici, existing_fields_only=True, output=cikis)
    except Exception as e:  # noqa: BLE001
        raise EImzaHatasi(f"İmzalama başarısız oldu: {e}") from e
    finally:
        if gecici:
            try:
                os.remove(gecici)
            except OSError:
                pass
    sonuc = cikis.getvalue()

    donus = {
        "alan": ad,
        "tarih": simdi.astimezone().isoformat(timespec="seconds"),
        "imzalayan": imzalayan,
        "ozet": hashlib.sha256(sonuc).hexdigest(),
    }
    if cikti is None:
        donus["bayt"] = sonuc
    else:
        yol = os.fspath(cikti)
        try:
            with open(yol, "wb") as f:
                f.write(sonuc)
        except OSError as e:
            raise EImzaHatasi(f"İmzalı belge kaydedilemedi: {e}") from e
    return donus


# --------------------------------------------------------------------------
# 3) Doğrulama
# --------------------------------------------------------------------------
_KENDINDEN_IMZALI = ("Sertifika kendinden imzalı; imzalayan kişiyi doğrulayamayız "
                     "ama belge imzadan sonra değişmemiştir.")


def _kok_yukle(yollar):
    from asn1crypto import pem as a_pem
    from asn1crypto import x509 as a_x509

    sonuc = []
    for y in yollar or []:
        veri = _baytlar(y, "Kök sertifika")
        try:
            if a_pem.detect(veri):
                for _, _, der in a_pem.unarmor(veri, multiple=True):
                    sonuc.append(a_x509.Certificate.load(der))
            else:
                sonuc.append(a_x509.Certificate.load(veri))
        except Exception:  # noqa: BLE001
            # .pfx/.p12 verilmişse açık sertifikayı al
            try:
                from cryptography.hazmat.primitives.serialization import Encoding
                _, sert, _ = _pfx_yukle(veri, None)
                sonuc.append(a_x509.Certificate.load(sert.public_bytes(Encoding.DER)))
            except Exception:  # noqa: BLE001
                raise EImzaHatasi(
                    "Kök sertifika dosyası okunamadı (.cer/.crt/.pem beklenir).") from None
    return sonuc


def _imza_nesneleri(okuyucu):
    return list(okuyucu.embedded_signatures)


def _okuyucu(girdi):
    from pyhanko.pdf_utils.reader import PdfFileReader

    veri = _baytlar(girdi, "PDF dosyası")
    try:
        return PdfFileReader(io.BytesIO(veri), strict=False), veri
    except Exception as e:  # noqa: BLE001
        raise EImzaHatasi(f"PDF imzalar için okunamadı: {e}") from e


def dogrula(girdi, guvenilir_koklar=None):
    """Belgedeki tüm imzaları doğrular; imza başına bir sözlük döner."""
    from pyhanko.sign.diff_analysis import ModificationLevel
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko.sign.validation.status import SignatureCoverageLevel
    from pyhanko_certvalidator import ValidationContext

    import logging

    # pyHanko güvenilmeyen kök için günlüğe uzun hata yığını yazar; sessizleştir
    for gun in ("pyhanko", "pyhanko_certvalidator"):
        logging.getLogger(gun).setLevel(logging.CRITICAL)
    okuyucu, _ = _okuyucu(girdi)
    kokler = _kok_yukle(guvenilir_koklar)
    sonuc = []
    for imza in _imza_nesneleri(okuyucu):
        kayit = {
            "alan": imza.field_name, "imzalayan": "", "tarih": None,
            "neden": "", "yer": "", "butunluk": False, "imza_gecerli": False,
            "guvenilir": False, "kapsam": "kısmen", "aciklama": "",
        }
        try:
            nesne = imza.sig_object
            kayit["neden"] = str(nesne.get("/Reason") or "")
            kayit["yer"] = str(nesne.get("/Location") or "")
            durum = validate_pdf_signature(
                imza, signer_validation_context=ValidationContext(
                    trust_roots=kokler, allow_fetching=False))
        except Exception as e:  # noqa: BLE001
            kayit["aciklama"] = f"İmza doğrulanamadı: {e}"
            sonuc.append(kayit)
            continue

        sert = durum.signing_cert
        try:
            kayit["imzalayan"] = sert.subject.native.get("common_name", "") or ""
            if isinstance(kayit["imzalayan"], list):
                kayit["imzalayan"] = ", ".join(kayit["imzalayan"])
        except Exception:  # noqa: BLE001
            pass
        zaman = getattr(durum, "signer_reported_dt", None)
        kayit["tarih"] = zaman.isoformat(timespec="seconds") if zaman else None

        kayit["imza_gecerli"] = bool(durum.intact and durum.valid)
        try:
            seviye = durum.modification_level
        except Exception:  # noqa: BLE001
            seviye = None
        sonradan_degisti = seviye is not None and seviye > ModificationLevel.FORM_FILLING
        kayit["butunluk"] = bool(durum.intact and durum.valid and not sonradan_degisti)
        kayit["guvenilir"] = bool(durum.trusted)
        kayit["kapsam"] = ("tüm belge" if durum.coverage in (
            SignatureCoverageLevel.ENTIRE_FILE, SignatureCoverageLevel.ENTIRE_REVISION)
            else "kısmen")

        kendinden = False
        try:
            kendinden = sert.self_signed in ("yes", "maybe")
        except Exception:  # noqa: BLE001
            pass

        if not (durum.intact and durum.valid):
            kayit["aciklama"] = ("İmza geçersiz: belge imzadan sonra değiştirilmiş "
                                 "ya da imza bozulmuş.")
        elif sonradan_degisti:
            kayit["aciklama"] = ("İmza geçerli ama imzadan sonra belgede değişiklik "
                                 "yapılmış; imzalanan içerik artık aynı değil.")
        elif kayit["kapsam"] == "kısmen":
            kayit["aciklama"] = "İmza belgenin yalnız bir bölümünü kapsıyor."
        elif not kayit["guvenilir"]:
            kayit["aciklama"] = (_KENDINDEN_IMZALI if kendinden else
                                 "Sertifika güvenilir bir kök sertifikaya bağlanamadı; "
                                 "belge imzadan sonra değişmemiştir.")
        else:
            kayit["aciklama"] = ("İmza geçerli, sertifika güvenilir ve belge "
                                 "imzadan sonra değişmemiştir.")
        sonuc.append(kayit)
    return sonuc


# --------------------------------------------------------------------------
# 4) Hızlı sorgular (arayüz uyarıları için)
# --------------------------------------------------------------------------
def imza_sayisi(girdi):
    """Belgedeki dijital imza sayısı (doldurulmuş imza alanları)."""
    veri = _baytlar(girdi, "PDF dosyası")
    if b"/ByteRange" not in veri:  # hızlı eleme; pyhanko'yu yüklemeden
        return 0
    try:
        okuyucu, _ = _okuyucu(veri)
        return len(_imza_nesneleri(okuyucu))
    except Exception:  # noqa: BLE001
        return veri.count(b"/ByteRange")


def imzali_mi(girdi):
    return imza_sayisi(girdi) > 0
