"""Pedefe ana penceresi."""
import json
import os
import sys

import pymupdf

from . import __version__
from . import bilesenler as B
from . import diyaloglar as D
from . import disaaktar
from . import icerik as C
from . import islemler as I
from . import nesneler as N
from . import olustur as O
from .qt import (QAction, QActionGroup, QShortcut, QtCore, QtGui, QtPrintSupport,
                 QtWidgets, Qt, Signal, exec_, olay_konumu)

UYGULAMA = "Pedefe"
GERI_AL_SINIRI = 30
KUCUK_RESIM_OLCEK = 0.18
TUTAMAC = 5  # px

ARACLAR = {
    "sec": ("Seç / Taşı", "Nesneyi ya da PDF'nin kendi şeklini/resmini/yazısını seç, sürükleyerek taşı, "
                          "köşesinden boyutlandır. Çift tık: düzenle. Del: sil. Ctrl+Shift+L: kilitle"),
    "metinsec": ("Metin kopyala", "Alan seç: içindeki metin panoya kopyalanır"),
    "metin": ("Metin kutusu", "Tıkla ya da alan çiz: biçimli, taşınabilir metin kutusu"),
    "duzenle": ("Metni düzenle", "PDF'deki bir yazının üstünden alan çiz: taşınabilir, düzenlenebilir olur"),
    "fosforlu": ("Fosforlu kalem", "Sözcüklerin üstünden sürükle"),
    "kalem": ("Kalem", "Serbest çizim"),
    "sekil": ("Şekiller", "Çizgi, ok, dikdörtgen, daire… Shift: düz / kare"),
    "beyaz": ("Beyazlat", "Alandaki metni gerçekten siler ve beyazla örter"),
    "resim": ("Resim", "Alan çiz ya da tıkla: resim ekle"),
    "imza": ("İmza", "İmzanı çiz, sonra yerini seç"),
    "not": ("Not", "Tıkla: yapışkan not"),
    "silgi": ("Silgi", "Tıkladığın nesneyi siler"),
}
FOSFORLU_ALT = {"vurgu": "Metni vurgula", "alt": "Altını çiz", "ustu": "Üstünü çiz",
                "dalga": "Dalgalı altını çiz", "serbest": "Serbest fosforlu", "alan": "Alanı boya"}
SEKIL_ALT = {"cizgi": "Düz çizgi", "kesikcizgi": "Kesikli çizgi", "ok": "Ok", "ciftok": "Çift yönlü ok",
             "dikdortgen": "Dikdörtgen", "elips": "Daire / elips", "yuvarlak": "Yuvarlak köşeli dikdörtgen",
             "ucgen": "Üçgen", "dik_ucgen": "Dik üçgen", "elmas": "Eşkenar dörtgen", "besgen": "Beşgen",
             "altigen": "Altıgen", "ok_sag": "Blok ok", "bulut": "Konuşma balonu",
             "tik": "Doğru işareti ✓", "carpi": "Yanlış işareti ✗", "yildiz": "Yıldız ★"}
OZEL_SEKILLER = ("yuvarlak", "ucgen", "dik_ucgen", "elmas", "besgen", "altigen", "ok_sag", "bulut")
SURUKLEMELI = {"metinsec", "metin", "duzenle", "fosforlu", "kalem", "sekil", "beyaz", "resim", "imza"}
CIZGI_ALT = ("cizgi", "kesikcizgi", "ok", "ciftok")
WORD_UZANTILARI = (".docx", ".doc", ".rtf", ".odt", ".txt")

# Araçların fare üstüne gelince çıkan açıklamaları (balon)
ARAC_BALON = {
    "sec": "Sayfadaki bir nesneye ya da PDF'nin kendi yazı, şekil ve resmine tıkla. Sürükleyerek taşı, köşe "
           "noktalarından boyutlandır, çift tıklayıp düzenle. Silmek için Del, kilitlemek için Ctrl+Shift+L.",
    "metinsec": "Sayfada bir alan çiz: içindeki yazı panoya kopyalanır. Sonra Ctrl+V ile istediğin yere "
                "yapıştırabilirsin.",
    "metin": "Sayfaya tıkla ya da bir alan çizerek yeni yazı ekle. Yazı tipi, boyut, renk, hizalama ve opaklık "
             "ayarlanır. Eklenen kutuyu sonra sürükleyerek taşıyabilir, çift tıklayarak düzenleyebilirsin.",
    "duzenle": "PDF'deki hazır bir yazıya tıkla (ya da çevresine alan çiz): düzenleme penceresi açılır. "
               "Değiştirip Tamam dersen yazı yeni haliyle yerine yazılır ve taşınabilir hale gelir.",
    "fosforlu": "Yazıların üstünden sürükle: sözcükler fosforlu renkle işaretlenir. Yanındaki ok ile altını çizme, "
                "üstünü çizme, dalgalı çizgi ya da serbest fosforlu seçebilirsin. Renk ve kalınlık alt çubukta.",
    "kalem": "Fareyle serbest çizim yap. Renk, kalınlık ve opaklık alt çubukta ayarlanır.",
    "sekil": "Çizgi, ok, dikdörtgen, daire, üçgen, yıldız gibi şekiller çiz. Yanındaki ok ile türünü seç. "
             "Shift tuşu çizgiyi düzleştirir, şekli kare ya da daire yapar.",
    "beyaz": "Bir alan çiz: altındaki yazı sayfadan gerçekten silinir ve alan beyazla örtülür. Gizli bilgileri "
             "kapatmak için kullanılır.",
    "resim": "Sayfaya resim ekle: bir alan çiz ya da tıkla, sonra dosyayı seç. Resim taşınır ve boyutlandırılır. "
             "Ctrl+V ile panodaki resmi de yapıştırabilirsin.",
    "imza": "Fareyle imzanı çiz, sonra sayfada yerini seç. Bu görünür bir imza resmidir. Kriptografik dijital "
            "imza (e-imza) için Dosya → Dijital imzala'yı kullan.",
    "not": "Sayfaya tıkla ve yapışkan not yaz. Notun simgesinin üstüne gelince yazı okunur.",
    "silgi": "Eklediğin bir nesneye (metin kutusu, şekil, resim, not) tıkla: silinir. PDF'nin kendi içeriğini "
             "silmek için Seç / Taşı ile seçip Del'e bas.",
}

VARSAYILAN_STIL = {
    "kalem": {"renk": [0.05, 0.28, 0.63], "kalinlik": 2.0, "saydam": 1.0},
    "sekil": {"renk": [0.78, 0.16, 0.16], "dolgu": None, "kalinlik": 2.0, "kesik": "duz",
              "uc1": "yok", "uc2": "kapali", "saydam": 1.0, "doku": "duz"},
    "fosforlu": {"renk": [1, 1, 0], "kalinlik": 14.0, "saydam": 0.45},
    "nesne": {"saydam": 1.0},
}


def ayar_nesnesi():
    """Taşınabilir sürümde ayarlar exe yanındaki ayarlar.ini'de, kurulu sürümde kayıt defterinde."""
    if getattr(sys, "frozen", False):
        kok = os.path.dirname(sys.executable)
        if os.path.isfile(os.path.join(kok, "TASINABILIR")):
            return QtCore.QSettings(os.path.join(kok, "ayarlar.ini"), QtCore.QSettings.IniFormat)
    return QtCore.QSettings("Pedefe", "Pedefe")


def pixmap_to_qimage(pix):
    veri = bytes(pix.samples)  # PySide2 memoryview ile çöküyor; bytes güvenli
    img = QtGui.QImage(veri, pix.width, pix.height, pix.stride, QtGui.QImage.Format_RGB888)
    return img.copy()


def ikon_olustur():
    pm = QtGui.QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.setBrush(QtGui.QColor("#ffffff"))
    p.setPen(QtGui.QPen(QtGui.QColor("#9a1b1b"), 3))
    p.drawRoundedRect(10, 4, 44, 56, 5, 5)
    p.setBrush(QtGui.QColor("#d32f2f"))
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(4, 30, 56, 22, 4, 4)
    p.setPen(QtGui.QColor("white"))
    f = QtGui.QFont("Arial", 13)
    f.setBold(True)
    p.setFont(f)
    p.drawText(QtCore.QRect(4, 30, 56, 22), Qt.AlignCenter, "PDF")
    p.end()
    return QtGui.QIcon(pm)


def _qr(r, z):
    return QtCore.QRectF(r.x0 * z, r.y0 * z, r.width * z, r.height * z)


# --------------------------------------------------------------------------
# Sayfa görünümü
# --------------------------------------------------------------------------

class SayfaWidget(QtWidgets.QWidget):
    def __init__(self, pencere, no):
        super().__init__()
        self.pencere = pencere
        self.no = no
        self.resim = None
        self.s = None  # sürükleme durumu
        self.icerik_listesi = None  # sayfanın kendi nesneleri (önbellek)
        self.uzerindeki = None  # fare altındaki PDF nesnesi
        self.setMouseTracking(True)
        self.boyut_ayarla()

    def icerik(self):
        if self.icerik_listesi is None:
            try:
                self.icerik_listesi = C.ogeler(self.pencere.doc[self.no])
            except Exception:  # noqa: BLE001
                self.icerik_listesi = []
        return self.icerik_listesi

    def icerik_noktada(self, qp):
        page = self.pencere.doc[self.no]
        p = N.gorselden(page, self.pt(qp))
        tol = self._tol()
        adaylar = []
        alan_sinir = 0.6 * page.rect.get_area()
        for o in self.icerik():
            r = o["u"] + (-tol, -tol, tol, tol)
            if p in r:
                alan = max(o["u"].width, 1) * max(o["u"].height, 1)
                oncelik = {"yazi": 0, "cizim": 1, "resim": 2}[o["tur"]]
                if o["tur"] == "cizim" and alan > alan_sinir:
                    oncelik = 3
                adaylar.append((oncelik, alan, o))
        if not adaylar:
            return None
        adaylar.sort(key=lambda t: (t[0], t[1]))
        return adaylar[0][2]

    def boyut_ayarla(self):
        r = self.pencere.doc[self.no].rect
        z = self.pencere.zoom
        self.setFixedSize(int(r.width * z), int(r.height * z))
        self.resim = None

    def ciz(self):
        if self.resim is not None:
            return
        z = self.pencere.zoom
        dpr = self.devicePixelRatioF() if hasattr(self, "devicePixelRatioF") else 1.0
        pix = self.pencere.doc[self.no].get_pixmap(matrix=pymupdf.Matrix(z * dpr, z * dpr), alpha=False)
        img = pixmap_to_qimage(pix)
        img.setDevicePixelRatio(dpr)
        self.resim = img

    def pt(self, qp):
        z = self.pencere.zoom
        return pymupdf.Point(qp.x() / z, qp.y() / z)

    def _tol(self):
        return 4 / self.pencere.zoom + 2

    def _secim(self):
        s = self.pencere.secim
        return s if s and s[0] == self.no else None

    def _secim_kutusu(self):
        s = self._secim()
        if not s:
            return None
        return N.gorsel_sinir(self.pencere.doc, self.no, s[1])

    def _icerik_secim(self):
        s = self.pencere.icerik_secim
        return s[1] if s and s[0] == self.no else None

    def _tutamaclar(self):
        """[(ad, QRectF)] seçili nesnenin tutamakları."""
        s = self._secim()
        if not s or self.pencere.arac != "sec" or N.kilitli_mi(self.pencere.doc, self.no, s[1]):
            return []
        z = self.pencere.zoom
        uc = N.cizgi_uclari(self.pencere.doc, self.no, s[1])
        if uc:
            return [(f"u{i}", QtCore.QRectF(p.x * z - TUTAMAC, p.y * z - TUTAMAC, 2 * TUTAMAC, 2 * TUTAMAC))
                    for i, p in enumerate(uc)]
        spec = N.spec_oku(self.pencere.doc, s[1])
        if spec and spec["tur"] in ("isaretleme", "not"):
            return []
        r = self._secim_kutusu()
        if r is None:
            return []
        q = _qr(r, z)
        noktalar = {"sol_ust": q.topLeft(), "ust": QtCore.QPointF(q.center().x(), q.top()),
                    "sag_ust": q.topRight(), "sag": QtCore.QPointF(q.right(), q.center().y()),
                    "sag_alt": q.bottomRight(), "alt": QtCore.QPointF(q.center().x(), q.bottom()),
                    "sol_alt": q.bottomLeft(), "sol": QtCore.QPointF(q.left(), q.center().y())}
        return [(ad, QtCore.QRectF(p.x() - TUTAMAC, p.y() - TUTAMAC, 2 * TUTAMAC, 2 * TUTAMAC))
                for ad, p in noktalar.items()]

    # --- çizim
    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("white"))
        if self.resim is not None:
            p.drawImage(0, 0, self.resim)
        z = self.pencere.zoom
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        n = self.pencere.kilavuz
        if n:
            r = self.pencere.doc[self.no].rect
            p.setPen(QtGui.QPen(QtGui.QColor(0, 150, 220, 150), 1, Qt.DashLine))
            p.setBrush(QtGui.QColor(0, 150, 220, 14))
            for c in O.sutun_kutulari(r.width, r.height, 20, n, 8):
                p.drawRect(_qr(c, z))
        for no, r in self.pencere.arama_sonuclari:
            if no != self.no:
                continue
            renk = QtGui.QColor(255, 140, 0, 110)
            if (no, r) == self.pencere.aktif_sonuc():
                renk = QtGui.QColor(255, 60, 0, 150)
            p.fillRect(_qr(r, z), renk)
        page = self.pencere.doc[self.no]
        turuncu = QtGui.QColor("#ef6c00")
        if self.pencere.nesneleri_goster and self.pencere.arac == "sec":
            renkler = {"yazi": QtGui.QColor(46, 125, 50, 150), "cizim": QtGui.QColor(239, 108, 0, 150),
                       "resim": QtGui.QColor(106, 27, 154, 150)}
            for o in self.icerik():
                p.setPen(QtGui.QPen(renkler[o["tur"]], 1, Qt.DotLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(_qr(C.gorsel_kutu(page, o), z))
        for o, kalin in ((self.uzerindeki, 1.0), (self._icerik_secim(), 1.8)):
            if o is None or self.pencere.arac not in ("sec", "duzenle") or (self.s and self.s["mod"] == "tasi"):
                continue
            q = _qr(C.gorsel_kutu(page, o), z).adjusted(-2, -2, 2, 2)
            p.setPen(QtGui.QPen(turuncu, kalin, Qt.DashLine))
            p.setBrush(QtGui.QColor(239, 108, 0, 18 if kalin < 1.5 else 30))
            p.drawRect(q)
            if kalin > 1.5:
                etiket = C.oge_adi(o) + "  — sürükle: taşı · çift tık: düzenle"
                f = p.font()
                f.setPointSizeF(8)
                p.setFont(f)
                gen = p.fontMetrics().horizontalAdvance(etiket) if hasattr(p.fontMetrics(), "horizontalAdvance") \
                    else p.fontMetrics().width(etiket)
                kutu = QtCore.QRectF(q.left(), max(0, q.top() - 16), gen + 10, 15)
                p.fillRect(kutu, turuncu)
                p.setPen(QtGui.QColor("white"))
                p.drawText(kutu, Qt.AlignCenter, etiket)
        r = self._secim_kutusu()
        if r is not None and not (self.s and self.s["mod"] in ("tasi", "boyut")):
            if N.kilitli_mi(self.pencere.doc, self.no, self._secim()[1]):
                q = _qr(r, z)
                p.setPen(QtGui.QPen(QtGui.QColor("#757575"), 1.2, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(q.adjusted(-2, -2, 2, 2))
                p.drawPixmap(int(q.right() - 6), int(q.top() - 10), B.ikon("kilit").pixmap(16, 16))
                r = None
        if r is not None and not (self.s and self.s["mod"] in ("tasi", "boyut")):
            p.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 1.2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(_qr(r, z).adjusted(-2, -2, 2, 2))
            p.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 1))
            p.setBrush(QtGui.QColor("white"))
            for _, t in self._tutamaclar():
                p.drawRect(t)
        if self.s:
            self._onizleme_ciz(p)
        p.setPen(QtGui.QPen(QtGui.QColor("#9e9e9e"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()

    def _onizleme_ciz(self, p):
        s = self.s
        pc = self.pencere
        a, b = s["bas"], s["son"]
        mavi = QtGui.QColor("#1565c0")
        if s["mod"] == "tasi":
            d = b - a
            if s.get("hayalet") is not None:
                p.setOpacity(0.75)
                p.drawImage(s["kutu"].topLeft() + d, s["hayalet"])
                p.setOpacity(1)
            p.setPen(QtGui.QPen(mavi, 1.2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(s["kutu"].translated(d))
            return
        if s["mod"] == "boyut":
            p.setPen(QtGui.QPen(mavi, 1.5, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            if s["tutamac"].startswith("u"):
                u = list(s["uclar"])
                u[int(s["tutamac"][1])] = b
                p.drawLine(u[0], u[1])
            else:
                p.drawRect(self._yeni_kutu(s["kutu"], s["tutamac"], b))
            return
        arac, alt = pc.arac, pc.alt_arac()
        aile = pc.stil_ailesi()
        st = pc.stil[aile] if aile else {}
        renk = B.rgb_qcolor(st.get("renk")) or QtGui.QColor("#1565c0")
        k = max(1.0, float(st.get("kalinlik", 2)) * pc.zoom)
        if arac == "kalem" or (arac == "fosforlu" and alt == "serbest"):
            c = QtGui.QColor(renk)
            c.setAlphaF(float(st.get("saydam", 1)))
            p.setPen(QtGui.QPen(c, k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(QtGui.QPolygonF(s["noktalar"]))
            return
        b = self._kisitla(a, b)
        if arac == "sekil" and alt in CIZGI_ALT:
            pen = QtGui.QPen(renk, k, Qt.SolidLine, Qt.RoundCap)
            if alt == "kesikcizgi" or st.get("kesik") not in (None, "duz"):
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            p.drawLine(a, b)
            return
        q = QtCore.QRectF(a, b).normalized()
        if arac == "sekil":
            pen = QtGui.QPen(renk, k)
            if st.get("kesik") not in (None, "duz"):
                pen.setStyle(Qt.DashLine)
            p.setPen(pen)
            dolgu = B.rgb_qcolor(st.get("dolgu"))
            p.setBrush(dolgu if dolgu is not None else Qt.NoBrush)
            p.drawEllipse(q) if alt == "elips" else p.drawRect(q)
            return
        if arac == "fosforlu":
            c = QtGui.QColor(renk)
            c.setAlpha(110)
            p.fillRect(q, c)
            return
        p.setPen(QtGui.QPen(mavi, 1, Qt.DashLine))
        p.setBrush(QtGui.QColor(21, 101, 192, 35))
        p.drawRect(q)

    @staticmethod
    def _yeni_kutu(q, tutamac, b):
        q = QtCore.QRectF(q)
        if "sol" in tutamac:
            q.setLeft(b.x())
        if "sag" in tutamac:
            q.setRight(b.x())
        if "ust" in tutamac:
            q.setTop(b.y())
        if "alt" in tutamac:
            q.setBottom(b.y())
        return q.normalized()

    def _kisitla(self, a, b):
        if not (QtWidgets.QApplication.keyboardModifiers() & Qt.ShiftModifier):
            return b
        pc = self.pencere
        d = b - a
        if pc.arac == "sekil" and pc.alt_arac() in CIZGI_ALT:
            import math
            aci = round(math.atan2(d.y(), d.x()) / (math.pi / 4)) * (math.pi / 4)
            uz = math.hypot(d.x(), d.y())
            return QtCore.QPointF(a.x() + uz * math.cos(aci), a.y() + uz * math.sin(aci))
        m = max(abs(d.x()), abs(d.y()))
        return QtCore.QPointF(a.x() + (m if d.x() >= 0 else -m), a.y() + (m if d.y() >= 0 else -m))

    # --- fare
    def mousePressEvent(self, ev):
        pos = olay_konumu(ev)
        pc = self.pencere
        pc.gecerli_sayfa_ayarla(self.no)
        if ev.button() == Qt.RightButton:
            self._sag_tik(pos, ev)
            return
        if ev.button() != Qt.LeftButton:
            return
        arac = pc.arac
        if pc.eimza_ayar:  # e-imza alanı çiziliyor
            self.s = {"mod": "olustur", "bas": pos, "son": pos, "noktalar": [pos]}
            return
        if arac == "sec":
            for ad, t in self._tutamaclar():
                if t.contains(pos):
                    kutu = _qr(self._secim_kutusu(), pc.zoom)
                    uc = N.cizgi_uclari(pc.doc, self.no, self._secim()[1])
                    self.s = {"mod": "boyut", "bas": pos, "son": pos, "tutamac": ad, "kutu": kutu,
                              "uclar": [QtCore.QPointF(u.x * pc.zoom, u.y * pc.zoom) for u in uc] if uc else None}
                    return
            xr = N.noktadaki(pc.doc, self.no, self.pt(pos), tolerans=self._tol())
            pc.sec(self.no, xr)
            if xr is None:
                o = self.icerik_noktada(pos)
                pc.icerik_sec(self.no, o)
                if o is not None:
                    kutu = _qr(C.gorsel_kutu(pc.doc[self.no], o), pc.zoom)
                    self.s = {"mod": "tasi", "bas": pos, "son": pos, "kutu": kutu,
                              "hayalet": self._hayalet(kutu), "icerik": o}
                return
            if N.kilitli_mi(pc.doc, self.no, xr):
                pc.durum.showMessage("Bu nesne kilitli. Taşımak için sağ tık → Kilidi aç (Ctrl+Shift+L).", 5000)
                return
            if xr is not None:
                kutu = _qr(N.gorsel_sinir(pc.doc, self.no, xr), pc.zoom)
                self.s = {"mod": "tasi", "bas": pos, "son": pos, "kutu": kutu, "hayalet": self._hayalet(kutu)}
            return
        if arac == "silgi":
            xr = N.noktadaki(pc.doc, self.no, self.pt(pos), tolerans=self._tol())
            if xr is not None:
                pc.nesne_sil(self.no, xr)
            return
        if arac == "not":
            pc.not_ekle(self.no, self.pt(pos))
            return
        if arac in SURUKLEMELI:
            self.s = {"mod": "olustur", "bas": pos, "son": pos, "noktalar": [pos]}

    def _hayalet(self, kutu):
        if self.resim is None:
            return None
        dpr = self.resim.devicePixelRatio()
        hay = self.resim.copy(QtCore.QRect(int(kutu.x() * dpr), int(kutu.y() * dpr),
                                           int(kutu.width() * dpr) + 1, int(kutu.height() * dpr) + 1))
        hay.setDevicePixelRatio(dpr)
        return hay

    def leaveEvent(self, ev):
        if self.uzerindeki is not None:
            self.uzerindeki = None
            self.update()

    def mouseMoveEvent(self, ev):
        pos = olay_konumu(ev)
        if self.s is None:
            if self.pencere.arac == "duzenle":
                o = self.icerik_noktada(pos)
                yeni = o if (o is not None and o["tur"] == "yazi") else None
                if N.noktadaki(self.pencere.doc, self.no, self.pt(pos), tolerans=self._tol()) is not None:
                    yeni = None
                if (yeni is None) != (self.uzerindeki is None) or (yeni is not None and self.uzerindeki is not None
                                                                     and yeni["u"] != self.uzerindeki["u"]):
                    self.uzerindeki = yeni
                    self.update()
                self.setCursor(Qt.IBeamCursor if yeni is not None else Qt.ArrowCursor)
            if self.pencere.arac == "sec":
                xr = N.noktadaki(self.pencere.doc, self.no, self.pt(pos), tolerans=self._tol())
                yeni = None if xr is not None else self.icerik_noktada(pos)
                if (yeni is None) != (self.uzerindeki is None) or (yeni is not None and self.uzerindeki is not None
                                                                     and yeni["u"] != self.uzerindeki["u"]):
                    self.uzerindeki = yeni
                    self.update()
                imlec = Qt.ArrowCursor
                for ad, t in self._tutamaclar():
                    if t.contains(pos):
                        imlec = {"sol_ust": Qt.SizeFDiagCursor, "sag_alt": Qt.SizeFDiagCursor,
                                 "sag_ust": Qt.SizeBDiagCursor, "sol_alt": Qt.SizeBDiagCursor,
                                 "ust": Qt.SizeVerCursor, "alt": Qt.SizeVerCursor,
                                 "sol": Qt.SizeHorCursor, "sag": Qt.SizeHorCursor}.get(ad, Qt.CrossCursor)
                        break
                else:
                    r = self._secim_kutusu()
                    if r is not None and _qr(r, self.pencere.zoom).contains(pos):
                        imlec = Qt.SizeAllCursor
                self.setCursor(imlec)
            return
        self.s["son"] = pos
        if self.s["mod"] == "olustur":
            self.s["noktalar"].append(pos)
        self.update()

    def mouseReleaseEvent(self, ev):
        if self.s is None or ev.button() != Qt.LeftButton:
            return
        s, self.s = self.s, None
        pos = olay_konumu(ev)
        pc = self.pencere
        z = pc.zoom
        self.update()
        if s["mod"] == "tasi":
            d = pos - s["bas"]
            if abs(d.x()) + abs(d.y()) >= 2:
                if s.get("icerik") is not None:
                    pc.icerik_tasi(self.no, s["icerik"], d.x() / z, d.y() / z)
                elif pc.secim:
                    pc.nesne_tasi(self.no, pc.secim[1], d.x() / z, d.y() / z)
            return
        if s["mod"] == "boyut":
            if not pc.secim:
                return
            if s["tutamac"].startswith("u"):
                u = list(s["uclar"])
                u[int(s["tutamac"][1])] = pos
                pc.nesne_boyutlandir(self.no, pc.secim[1], uclar=[self.pt(q) for q in u])
            else:
                q = self._yeni_kutu(s["kutu"], s["tutamac"], pos)
                if q.width() > 3 and q.height() > 3:
                    pc.nesne_boyutlandir(self.no, pc.secim[1], rect=pymupdf.Rect(
                        q.left() / z, q.top() / z, q.right() / z, q.bottom() / z))
            return
        a = s["bas"]
        b = self._kisitla(a, pos)
        r = pymupdf.Rect(self.pt(a), self.pt(b))
        r.normalize()
        if pc.eimza_ayar:
            pc.eimza_alan_secildi(self.no, r, self.pt(a))
            return
        pc.olustur(self.no, r, self.pt(a), self.pt(b), [self.pt(q) for q in s["noktalar"]])

    def mouseDoubleClickEvent(self, ev):
        pc = self.pencere
        if pc.arac not in ("sec", "metin"):
            return
        xr = N.noktadaki(pc.doc, self.no, self.pt(olay_konumu(ev)), tolerans=self._tol())
        self.s = None
        if xr is not None:
            pc.sec(self.no, xr)
            pc.nesne_duzenle(self.no, xr)
        elif pc.arac == "sec":
            o = self.icerik_noktada(olay_konumu(ev))
            if o is not None:
                pc.icerik_duzenle(self.no, o)

    def _sag_tik(self, pos, ev):
        pc = self.pencere
        menu = QtWidgets.QMenu(self)
        xr = N.noktadaki(pc.doc, self.no, self.pt(pos), tolerans=self._tol())
        if xr is not None:
            pc.sec(self.no, xr)
            baslik = menu.addAction(N.tur_adi(pc.doc, self.no, xr))
            baslik.setEnabled(False)
            spec = N.spec_oku(pc.doc, xr)
            if spec and spec["tur"] in ("metin", "not"):
                menu.addAction("Düzenle…", lambda: pc.nesne_duzenle(self.no, xr))
            if spec:
                menu.addAction("Çoğalt (Ctrl+D)", lambda: pc.nesne_cogalt(self.no, xr))
                menu.addAction("Öne getir", lambda: pc.nesne_one(self.no, xr))
                if spec["tur"] not in ("metin", "resim", "not"):
                    menu.addAction("Geçerli stili uygula", lambda: pc.stili_uygula(self.no, xr))
            if N.kilitli_mi(pc.doc, self.no, xr):
                menu.addAction(B.ikon("kilit_acik"), "Kilidi aç (Ctrl+Shift+L)", lambda: pc.nesne_kilitle(self.no, xr, False))
            else:
                menu.addAction(B.ikon("kilit"), "Konumunu kilitle (Ctrl+Shift+L)",
                               lambda: pc.nesne_kilitle(self.no, xr, True))
            if spec and spec["tur"] in ("vektor", "dikdortgen", "elips", "cokgen"):
                sm = menu.addMenu("Şeklini değiştir")
                for k, ad in N.SEKIL_TURLERI.items():
                    sm.addAction(ad, lambda k=k: pc.nesne_sekil(self.no, xr, k))
            menu.addAction("Sil (Del)", lambda: pc.nesne_sil(self.no, xr))
            menu.addSeparator()
        elif pc.arac == "sec":
            o = self.icerik_noktada(pos)
            if o is not None:
                pc.icerik_sec(self.no, o)
                baslik = menu.addAction(C.oge_adi(o))
                baslik.setEnabled(False)
                if o["tur"] == "yazi":
                    menu.addAction("Yazıyı düzenle…", lambda: pc.icerik_duzenle(self.no, o))
                menu.addAction("Düzenlenebilir nesneye çevir", lambda: pc.icerik_cevir(self.no, o))
                menu.addAction(B.ikon("kilit"), "Düzenlenebilir yap ve konumunu kilitle",
                               lambda: pc.icerik_kilitle(self.no, o))
                menu.addAction("Sil", lambda: pc.icerik_sil(self.no, o))
                menu.addAction("Bunu tüm sayfalardan sil (filigran / tekrar eden öğe)",
                               lambda: pc.icerik_tum_sayfalardan_sil(self.no, o))
                menu.addSeparator()
        page = pc.doc[self.no]
        nokta = self.pt(pos)
        menu.addAction("Buraya metin kutusu ekle…",
                       lambda: pc.olustur_metin(self.no, pymupdf.Rect(nokta, nokta)))
        menu.addAction("Bu sayfanın metnini kopyala", lambda: pc.panoya(page.get_text("text", sort=True)))
        menu.addSeparator()
        menu.addAction("Sayfayı sağa döndür", lambda: pc.sayfa_dondur([self.no], 90))
        menu.addAction("Sayfayı sola döndür", lambda: pc.sayfa_dondur([self.no], -90))
        menu.addAction("Sayfayı sil", lambda: pc.sayfa_sil([self.no]))
        gp = ev.globalPos() if hasattr(ev, "globalPos") else ev.globalPosition().toPoint()
        exec_(menu, gp)


class KucukResimListesi(QtWidgets.QListWidget):
    siralandi = Signal()

    def __init__(self):
        super().__init__()
        self.setViewMode(QtWidgets.QListView.IconMode)
        self.setFlow(QtWidgets.QListView.TopToBottom)
        self.setWrapping(False)
        self.setResizeMode(QtWidgets.QListView.Adjust)
        self.setIconSize(QtCore.QSize(120, 160))
        self.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        self.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setMovement(QtWidgets.QListView.Snap)
        self.setSpacing(4)

    def dropEvent(self, ev):
        super().dropEvent(ev)
        self.siralandi.emit()


# --------------------------------------------------------------------------
# Ana pencere
# --------------------------------------------------------------------------

class AnaPencere(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.doc = None
        self.yol = None
        self.sifre = None
        self.degisti = False
        self.zoom = 1.0
        self.gecerli = 0
        self.geri, self.ileri = [], []
        self.sayfalar = []
        self.arac = "sec"
        self.alt = {"fosforlu": "vurgu", "sekil": "ok"}
        self.secim = None
        self.icerik_secim = None  # (sayfa, PDF'nin kendi nesnesi)
        self.nesneleri_goster = False
        self.kilavuz = 0
        self.imza_veri = None
        self.eimza_ayar = None  # e-imza alanı seçilmeyi bekliyor
        self.imzali_belge = False
        self.arama_sonuclari, self.arama_indeks, self.arama_metni = [], -1, ""
        self.onerilen_ad = None
        self._kucuk_sira = []
        self.stil = json.loads(json.dumps(VARSAYILAN_STIL))
        try:
            kayitli = json.loads(self._ayarlar().value("stil") or "{}")
            for k, v in kayitli.items():
                if k in self.stil:
                    self.stil[k].update(v)
        except (ValueError, TypeError):
            pass

        self.setWindowTitle(UYGULAMA)
        self.setWindowIcon(ikon_olustur())
        self.resize(1280, 860)
        self.setAcceptDrops(True)
        self._arayuz_kur()
        self._durum_guncelle()

        self.cizim_zamanlayici = QtCore.QTimer(self)
        self.cizim_zamanlayici.setSingleShot(True)
        self.cizim_zamanlayici.setInterval(30)
        self.cizim_zamanlayici.timeout.connect(self.gorunenleri_ciz)
        self.kucuk_zamanlayici = QtCore.QTimer(self)
        self.kucuk_zamanlayici.setInterval(0)
        self.kucuk_zamanlayici.timeout.connect(self._kucuk_resim_parti)

    # ---------- arayüz ----------
    def _eylem(self, metin, fn, kisayol=None, ipucu=None, ikon=None):
        a = QAction(metin, self)
        a.triggered.connect(lambda *_: fn())
        if kisayol:
            a.setShortcut(QtGui.QKeySequence(kisayol))
        if ipucu:
            a.setToolTip(ipucu)
            a.setStatusTip(ipucu)
        if ikon:
            a.setIcon(B.ikon(ikon) if isinstance(ikon, str) else ikon)
        return a

    @staticmethod
    def _menu_doldur(m, eylemler):
        for a in eylemler:
            m.addSeparator() if a is None else m.addAction(a)

    def _arayuz_kur(self):
        st = QtWidgets.QStyle

        def ik(s):
            return self.style().standardIcon(s)

        E = self._eylem
        self.a_yeni = E("Yeni PDF oluştur…", self.yeni_pdf, "Ctrl+N", ikon="yeni")
        self.a_yeni.setIconText("Yeni")
        self.a_ac = E("Aç…", self.ac_diyalog, "Ctrl+O", ikon=ik(st.SP_DialogOpenButton))
        self.a_kaydet = E("Kaydet", self.kaydet, "Ctrl+S", ikon=ik(st.SP_DialogSaveButton))
        self.a_farkli = E("Farklı kaydet…", self.farkli_kaydet, "Ctrl+Shift+S")
        self.a_duz = E("Düzleştirilmiş kopya kaydet…", self.duzlestir,
                       ipucu="Eklenen nesneler sayfaya gömülür; her programda aynı görünür, artık taşınamaz")
        self.a_sifreli = E("Şifreli kaydet…", self.sifreli_kaydet)
        self.a_kucult = E("Boyutunu küçülterek kaydet…", self.kucult)
        self.a_word = E("Word belgesi olarak dışa aktar…", self.word_aktar, "Ctrl+Shift+W", ikon="word")
        self.a_word.setIconText("Word'e aktar")
        self.a_yazdir = E("Yazdır…", self.yazdir, "Ctrl+P")
        self.a_kapat = E("Belgeyi kapat", self.belge_kapat, "Ctrl+W")
        self.a_cikis = E("Çıkış", self.close, "Alt+F4")

        self.a_geri = E("Geri al", self.geri_al, "Ctrl+Z", ikon=ik(st.SP_ArrowBack))
        self.a_ileri = E("Yinele", self.yinele, "Ctrl+Y", ikon=ik(st.SP_ArrowForward))
        self.a_sil = E("Sil", self.akilli_sil, "Del", ipucu="Seçili nesneyi ya da seçili sayfaları siler")
        self.a_cogalt = E("Seçili nesneyi çoğalt", lambda: self.secim and self.nesne_cogalt(*self.secim),
                          "Ctrl+D")
        self.a_bul = E("Bul…", lambda: (self.arama.setFocus(), self.arama.selectAll()), "Ctrl+F")
        self.a_kopyala = E("Sayfa metnini kopyala", self.sayfa_metni_kopyala)
        self.a_yazitipi = E("Yazı tipi ekle…", self.yazi_tipi_ekle)
        self.a_kilit = E("Seçili nesneyi kilitle / kilidi aç", self.kilit_degistir, "Ctrl+Shift+L", ikon="kilit")
        self.a_hepsini_kilitle = E("Sayfadaki tüm nesneleri kilitle", lambda: self.sayfa_kilitle(True))
        self.a_hepsini_ac = E("Sayfadaki tüm kilitleri aç", lambda: self.sayfa_kilitle(False))
        self.a_goster = E("PDF nesnelerini göster", self.nesneleri_goster_degistir, "Ctrl+Shift+G",
                          ipucu="Sayfadaki yazıları (yeşil), şekilleri (turuncu) ve resimleri (mor) çerçeveler")
        self.a_goster.setCheckable(True)
        self.a_ayristir = E("Bu sayfayı nesnelere ayır…", self.sayfayi_ayristir,
                            ipucu="Sayfadaki tüm şekil ve resimleri taşınabilir, düzenlenebilir nesnelere çevirir")
        self.a_wordpdf = E("Word belgesini PDF'ye çevir…", self.word_pdf_cevir, "Ctrl+Shift+D", ikon="word")
        self.a_eimza = E("Dijital imzala (e-imza)…", self.e_imza, "Ctrl+Shift+I", ikon="eimza")
        self.a_eimza.setIconText("E-imza")
        self.a_dogrula = E("İmzaları doğrula…", self.imzalari_dogrula)
        self.a_filigran = E("Filigran ekle…", self.filigran_ekle, ikon="filigran")
        self.a_filigran_kaldir = E("Filigranı kaldır…", self.filigran_kaldir)

        self.a_yak = E("Yakınlaştır", lambda: self.zoom_ayarla(self.zoom * 1.25), "Ctrl++")
        self.a_uzak = E("Uzaklaştır", lambda: self.zoom_ayarla(self.zoom / 1.25), "Ctrl+-")
        self.a_genislik = E("Genişliğe sığdır", self.genislige_sigdir, "Ctrl+2")
        self.a_sayfa = E("Sayfaya sığdır", self.sayfaya_sigdir, "Ctrl+1")
        self.a_gercek = E("Gerçek boyut", lambda: self.zoom_ayarla(1.0), "Ctrl+0")
        self.a_tam = E("Tam ekran", self.tam_ekran, "F11")

        self.a_sag = E("Sağa döndür", lambda: self.sayfa_dondur(self.secili_sayfalar(), 90), "Ctrl+R")
        self.a_sol = E("Sola döndür", lambda: self.sayfa_dondur(self.secili_sayfalar(), -90), "Ctrl+L")
        self.a_sayfa_sil = E("Seçili sayfaları sil", lambda: self.sayfa_sil(self.secili_sayfalar()))
        self.a_ayikla = E("Seçili sayfaları yeni PDF olarak kaydet…", self.sayfa_ayikla, "Ctrl+E", ikon="ayikla")
        self.a_ayikla.setIconText("Sayfa ayıkla")
        self.a_aralik_ayikla = E("Sayfa aralığı ayıkla…", self.aralik_ayikla)
        self.a_bos = E("Boş sayfa ekle", self.bos_sayfa)
        self.a_pdf_ekle = E("Başka PDF'den sayfa ekle…", self.pdf_ekle)
        self.a_resim_sayfa = E("Resimden sayfa ekle…", self.resim_sayfa_ekle)
        self.a_resim_ekle = E("Resim / görsel ekle…", self.resim_ekle_menu, "Ctrl+Shift+I", ikon="resim")
        self.a_yapistir = E("Yapıştır (resim ya da metin)", self.yapistir, "Ctrl+V",
                            ipucu="Panodaki resmi ya da yazıyı sayfaya ekler")
        self.a_tumunu_sec = E("Tüm sayfaları seç", lambda: self.kucukler.selectAll(), "Ctrl+A")

        self.a_birlestir = E("PDF birleştir…", self.birlestir, "Ctrl+M", ikon="birlestir")
        self.a_birlestir.setIconText("Birleştir")
        self.a_bol = E("PDF böl…", self.bol, ikon="bol")
        self.a_bol.setIconText("Böl")
        self.a_resme = E("PDF'yi resme çevir…", self.resme_cevir)
        self.a_resimden = E("Resimlerden PDF yap…", self.resimden_pdf)
        self.a_metin_aktar = E("Metni .txt olarak dışa aktar…", self.metin_aktar)
        self.a_bilgi = E("Belge bilgileri…", self.belge_bilgisi)
        self.a_hakkinda = E("Hakkında", self.hakkinda)
        self.a_kisayol = E("Kısayollar", self.kisayollar, "F1")

        mb = self.menuBar()
        m = mb.addMenu("&Dosya")
        self._menu_doldur(m, (self.a_yeni, self.a_ac, self.a_wordpdf))
        self.son_menu = m.addMenu("Son açılanlar")
        self.son_menu.aboutToShow.connect(self._son_menu_doldur)
        self._menu_doldur(m, (None, self.a_kaydet, self.a_farkli, self.a_duz, self.a_sifreli, self.a_kucult,
                              None, self.a_eimza, self.a_dogrula,
                              None, self.a_word, self.a_metin_aktar, self.a_resme, None, self.a_yazdir,
                              None, self.a_bilgi, self.a_kapat, self.a_cikis))
        m = mb.addMenu("Dü&zen")
        self._menu_doldur(m, (self.a_geri, self.a_ileri, None, self.a_yapistir, self.a_sil, self.a_cogalt, None,
                              self.a_kilit, self.a_hepsini_kilitle, self.a_hepsini_ac, None,
                              self.a_bul, self.a_kopyala, None, self.a_yazitipi))
        m = mb.addMenu("&Görünüm")
        self._menu_doldur(m, (self.a_yak, self.a_uzak, None, self.a_genislik, self.a_sayfa,
                              self.a_gercek, None, self.a_tam, None, self.a_goster))
        km = m.addMenu("Sütun kılavuzu")
        self.kilavuz_grup = QActionGroup(self)
        for n, ad in ((0, "Yok"), (1, "Kenar boşlukları"), (2, "2 sütun"), (3, "3 sütun"), (4, "4 sütun")):
            a = km.addAction(ad)
            a.setCheckable(True)
            a.setChecked(n == 0)
            self.kilavuz_grup.addAction(a)
            a.triggered.connect(lambda _=False, n=n: self.kilavuz_ayarla(n))
        m = mb.addMenu("&Ekle")
        self._menu_doldur(m, (self.a_resim_ekle, self.a_yapistir))
        for anahtar in ("imza", "metin", "not"):
            m.addAction(B.ikon(anahtar), ARACLAR[anahtar][0],
                        lambda k=anahtar: self.doc is not None and self.arac_sec(k))
        sm = m.addMenu(B.ikon("sekiller"), "Şekil")
        for alt_k, alt_ad in SEKIL_ALT.items():
            sm.addAction(B.ikon(alt_k), alt_ad,
                         lambda ak=alt_k: self.doc is not None and self.alt_sec("sekil", ak))
        m.addSeparator()
        self._menu_doldur(m, (self.a_bos, self.a_pdf_ekle, self.a_resim_sayfa))
        m = mb.addMenu("&Sayfa")
        self._menu_doldur(m, (self.a_tumunu_sec, None, self.a_sag, self.a_sol, self.a_sayfa_sil, None,
                              self.a_ayikla, self.a_aralik_ayikla, None, self.a_bos, self.a_pdf_ekle,
                              self.a_resim_sayfa, None, self.a_ayristir))
        m = mb.addMenu("&Araçlar")
        self._menu_doldur(m, (self.a_birlestir, self.a_bol, None, self.a_filigran, self.a_filigran_kaldir, None,
                              self.a_wordpdf, self.a_word, self.a_resme, self.a_resimden, self.a_metin_aktar))
        m = mb.addMenu("&Yardım")
        self._menu_doldur(m, (self.a_kisayol, self.a_hakkinda))

        # --- araç çubuğu 1
        tb = self.addToolBar("Dosya")
        tb.setMovable(False)
        tb.setIconSize(QtCore.QSize(20, 20))
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        for a in (self.a_yeni, self.a_ac, self.a_kaydet, None, self.a_geri, self.a_ileri, None):
            tb.addSeparator() if a is None else tb.addAction(a)
        b = QtWidgets.QToolButton()
        b.setText("−")
        b.setToolTip("Uzaklaştır")
        b.clicked.connect(self.a_uzak.trigger)
        tb.addWidget(b)
        self.zoom_kutu = QtWidgets.QComboBox()
        self.zoom_kutu.setEditable(True)
        self.zoom_kutu.addItems(["%50", "%75", "%100", "%125", "%150", "%200", "%300", "Genişlik", "Sayfa"])
        self.zoom_kutu.setMinimumWidth(90)
        self.zoom_kutu.activated.connect(self._zoom_kutudan)
        self.zoom_kutu.lineEdit().returnPressed.connect(self._zoom_kutudan)
        tb.addWidget(self.zoom_kutu)
        b = QtWidgets.QToolButton()
        b.setText("+")
        b.setToolTip("Yakınlaştır")
        b.clicked.connect(self.a_yak.trigger)
        tb.addWidget(b)
        tb.addSeparator()
        self.sayfa_kutu = QtWidgets.QSpinBox()
        self.sayfa_kutu.setMinimum(1)
        self.sayfa_kutu.setKeyboardTracking(False)
        self.sayfa_kutu.valueChanged.connect(lambda v: self.sayfaya_git(v - 1))
        tb.addWidget(QtWidgets.QLabel(" Sayfa "))
        tb.addWidget(self.sayfa_kutu)
        self.sayfa_toplam = QtWidgets.QLabel(" / 0 ")
        tb.addWidget(self.sayfa_toplam)
        tb.addSeparator()
        self.a_filigran.setIconText("Filigran")
        for a in (self.a_birlestir, self.a_bol, self.a_ayikla, self.a_word, self.a_filigran, self.a_eimza):
            tb.addAction(a)
        bosluk = QtWidgets.QWidget()
        bosluk.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        tb.addWidget(bosluk)
        self.arama = QtWidgets.QLineEdit()
        self.arama.setPlaceholderText("Belgede ara (Enter)")
        self.arama.setClearButtonEnabled(True)
        self.arama.setMaximumWidth(220)
        self.arama.returnPressed.connect(lambda: self.ara(1))
        tb.addWidget(self.arama)
        for metin, ipucu, yon in (("▲", "Önceki (Shift+F3)", -1), ("▼", "Sonraki (F3)", 1)):
            b = QtWidgets.QToolButton()
            b.setText(metin)
            b.setToolTip(ipucu)
            b.clicked.connect(lambda _=False, yon=yon: self.ara(yon))
            tb.addWidget(b)
        QShortcut(QtGui.QKeySequence("F3"), self, activated=lambda: self.ara(1))
        QShortcut(QtGui.QKeySequence("Shift+F3"), self, activated=lambda: self.ara(-1))

        # --- araç çubuğu 2: düzenleme araçları
        self.addToolBarBreak()
        tb2 = self.addToolBar("Araçlar")
        tb2.setMovable(False)
        tb2.setIconSize(QtCore.QSize(22, 22))
        tb2.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.arac_grubu = QActionGroup(self)
        self.arac_eylem = {}
        ikonlar = {"sec": "sec", "metinsec": "metinsec", "metin": "metin", "duzenle": "duzenle",
                   "fosforlu": "fosforlu", "kalem": "kalem", "sekil": "ok", "beyaz": "beyaz",
                   "resim": "resim", "imza": "imza", "not": "not", "silgi": "silgi"}
        kisayollar = {"sec": "V", "metin": "T", "fosforlu": "H", "kalem": "P", "sekil": "S", "silgi": "E"}
        for anahtar, (etiket, ipucu) in ARACLAR.items():
            a = QAction(B.ikon(ikonlar[anahtar]), etiket, self)
            a.setCheckable(True)
            k = kisayollar.get(anahtar)
            self._balon(a, etiket, ARAC_BALON[anahtar] + (" Tekrar basınca araç kapanır." if anahtar != "sec" else ""),
                        k, durum=ipucu)
            a.triggered.connect(lambda _=False, k=anahtar: self._arac_degistir(k))
            self.arac_grubu.addAction(a)
            self.arac_eylem[anahtar] = a
            if k:
                QShortcut(QtGui.QKeySequence(k), self, activated=lambda k=anahtar: self._arac_degistir(k))
            if anahtar in ("fosforlu", "sekil"):
                altlar = FOSFORLU_ALT if anahtar == "fosforlu" else SEKIL_ALT
                dugme = QtWidgets.QToolButton()
                dugme.setDefaultAction(a)
                dugme.setPopupMode(QtWidgets.QToolButton.MenuButtonPopup)
                dugme.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
                dugme.setIconSize(QtCore.QSize(22, 22))
                menu = QtWidgets.QMenu(dugme)
                for alt_k, alt_ad in altlar.items():
                    if anahtar == "sekil" and alt_k == "tik":
                        menu.addSeparator()
                    ma = menu.addAction(B.ikon(alt_k if anahtar == "sekil" else "fosforlu"), alt_ad)
                    ma.triggered.connect(lambda _=False, k=anahtar, ak=alt_k: self.alt_sec(k, ak))
                dugme.setMenu(menu)
                tb2.addWidget(dugme)
                self.alt_sec(anahtar, self.alt[anahtar], etkinlestir=False)
            else:
                tb2.addAction(a)
        self.arac_eylem["sec"].setChecked(True)
        tb2.addSeparator()
        self.a_kilit.setText("Kilitle")
        self.a_kilit.setToolTip("")
        tb2.addAction(self.a_kilit)
        for a in (self.a_sol, self.a_sag):
            tb2.addAction(a)

        # --- araç çubuğu 3: stil
        self.addToolBarBreak()
        tb3 = self.addToolBar("Stil")
        tb3.setMovable(False)
        self.stil_etiket = QtWidgets.QLabel()
        self.stil_etiket.setStyleSheet("font-weight:bold; padding:0 6px;")
        tb3.addWidget(self.stil_etiket)
        self.w_renk = B.RenkDugmesi("Renk", [0, 0, 0], ipucu="Çizgi / kalem rengi (20 renk, 6 palet)")
        self.w_dolgu = B.RenkDugmesi("Dolgu", None, izin_yok=True, palet="Pastel", ipucu="Şeklin dolgu rengi")
        self.w_kalin = B.KalinlikKutusu(2)
        self.w_kesik = B.KesikKutusu()
        self.w_uc1 = B.UcKutusu(bas=True)
        self.w_uc2 = B.UcKutusu(bas=False, deger="kapali")
        self.w_saydam = QtWidgets.QSpinBox()
        self.w_saydam.setRange(10, 100)
        self.w_saydam.setSuffix(" %")
        self.w_saydam.setToolTip("Opaklık (100 = tamamen görünür, düşürdükçe silikleşir)")
        self.w_doku = B.DokuKutusu()
        self.w_sekil = QtWidgets.QComboBox()
        self.w_sekil.setToolTip("Seçili şeklin biçimini değiştir")
        self.w_sekil.addItem("Şekli değiştir…", None)
        for k, ad in N.SEKIL_TURLERI.items():
            self.w_sekil.addItem(B.ikon(k), ad, k)
        self.w_sekil.activated.connect(self._sekil_secildi)
        self.stil_eylem = {}
        for ad, w, et in (("renk", self.w_renk, None), ("dolgu", self.w_dolgu, None),
                          ("kalinlik", self.w_kalin, "Fırça:"), ("kesik", self.w_kesik, "Çizgi:"),
                          ("uc1", self.w_uc1, "Uçlar:"), ("uc2", self.w_uc2, None),
                          ("saydam", self.w_saydam, "Opaklık:"), ("doku", self.w_doku, "Doku:"),
                          ("sekil", self.w_sekil, None)):
            eylemler = []
            if et:
                eylemler.append(tb3.addWidget(QtWidgets.QLabel(" " + et)))
            eylemler.append(tb3.addWidget(w))
            self.stil_eylem[ad] = eylemler
        self.hizli_eylem = [tb3.addSeparator()]
        for h in B.FOSFORLU_HIZLI:
            b = QtWidgets.QToolButton()
            b.setFixedSize(22, 22)
            b.setStyleSheet(f"QToolButton{{background:{h};border:1px solid #777;}}"
                            f"QToolButton:hover{{border:2px solid #000;}}")
            b.setToolTip("<p><b>Hızlı fosforlu renk</b><br>Tek tıkla fosforlu kalemin rengini bu renge çevirir.</p>")
            b.clicked.connect(lambda _=False, h=h: self._stil_degisti("renk", B.hex_rgb(h)))
            self.hizli_eylem.append(tb3.addWidget(b))
        self.w_renk.degisti.connect(lambda v: self._stil_degisti("renk", v))
        self.w_dolgu.degisti.connect(lambda v: self._stil_degisti("dolgu", v))
        self.w_kalin.degisti.connect(lambda v: self._stil_degisti("kalinlik", v))
        self.w_kesik.degisti.connect(lambda v: self._stil_degisti("kesik", v))
        self.w_uc1.degisti.connect(lambda v: self._stil_degisti("uc1", v))
        self.w_uc2.degisti.connect(lambda v: self._stil_degisti("uc2", v))
        self.w_saydam.valueChanged.connect(lambda v: self._stil_degisti("saydam", v / 100))
        self.w_doku.degisti.connect(lambda v: self._stil_degisti("doku", v))
        bosluk = QtWidgets.QWidget()
        bosluk.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        tb3.addWidget(bosluk)
        self.secim_etiket = QtWidgets.QLabel()
        self.secim_etiket.setStyleSheet("color:#1565c0; padding-right:8px;")
        tb3.addWidget(self.secim_etiket)

        # --- orta alan
        self.kucukler = KucukResimListesi()
        self.kucukler.setMinimumWidth(170)
        self.kucukler.currentRowChanged.connect(self._kucuk_secildi)
        self.kucukler.siralandi.connect(self._kucuk_siralandi)
        self.kucukler.setContextMenuPolicy(Qt.CustomContextMenu)
        self.kucukler.customContextMenuRequested.connect(self._kucuk_menu)
        self.kaydirma = QtWidgets.QScrollArea()
        self.kaydirma.setWidgetResizable(True)
        self.kaydirma.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.kaydirma.setStyleSheet("QScrollArea { background: #5f6368; }")
        self.icerik = QtWidgets.QWidget()
        self.icerik.setStyleSheet("background: #5f6368;")
        self.dikey = QtWidgets.QVBoxLayout(self.icerik)
        self.dikey.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.dikey.setSpacing(12)
        self.dikey.setContentsMargins(12, 12, 12, 12)
        self.kaydirma.setWidget(self.icerik)
        self.kaydirma.verticalScrollBar().valueChanged.connect(self._kaydirildi)
        self.bos_ekran = QtWidgets.QLabel(
            "<div style='color:#e8eaed; font-size:18px;'>"
            "<p style='font-size:28px;'><b>Pedefe</b></p>"
            "<p>PDF açmak için <b>Ctrl+O</b>'ya bas ya da dosyayı buraya sürükle.</p>"
            "<p>Yeni PDF için <b>Ctrl+N</b>, birleştirmek için <b>Ctrl+M</b>.</p>"
            "<p>Tüm kısayollar: <b>F1</b></p></div>")
        self.bos_ekran.setAlignment(Qt.AlignCenter)
        self.dikey.addWidget(self.bos_ekran)
        bolucu = QtWidgets.QSplitter()
        bolucu.addWidget(self.kucukler)
        bolucu.addWidget(self.kaydirma)
        bolucu.setStretchFactor(1, 1)
        bolucu.setSizes([190, 1000])
        self.setCentralWidget(bolucu)
        self.kaydirma.viewport().installEventFilter(self)
        self.durum = self.statusBar()
        self.durum_etiket = QtWidgets.QLabel()
        self.durum.addPermanentWidget(self.durum_etiket)
        self._balonlari_kur()
        self._stil_cubugu_guncelle()

    def _balonlari_kur(self):
        """Araç çubuklarındaki her düğme ve kutu için 'ne işe yarar' balonu."""
        B_ = self._balon
        B_(self.a_yeni, "Yeni PDF", "Boş ya da çizgili/kareli sayfalardan, istediğin boyut ve sütun düzeniyle yeni "
           "bir PDF oluşturur. Metin yapıştırırsan sayfalara kendiliğinden akar.", "Ctrl+N")
        B_(self.a_ac, "PDF aç", "Bilgisayarından bir PDF dosyası açar. Dosyayı pencereye sürükleyip bırakarak da "
           "açabilirsin.", "Ctrl+O")
        B_(self.a_kaydet, "Kaydet", "Yaptığın değişiklikleri dosyaya kaydeder. Eklediğin metin kutuları, şekiller "
           "ve resimler dosyayı sonra açınca da taşınabilir kalır.", "Ctrl+S")
        B_(self.a_geri, "Geri al", "Son yaptığın işlemi geri alır (30 adıma kadar).", "Ctrl+Z")
        B_(self.a_ileri, "Yinele", "Geri aldığın işlemi yeniden uygular.", "Ctrl+Y")
        B_(self.a_birlestir, "PDF birleştir", "Birkaç PDF'yi ve resmi sırayla tek bir PDF'de birleştirir. "
           "Dosyaları sürükleyerek sıralayabilirsin.", "Ctrl+M")
        B_(self.a_bol, "PDF böl", "Açık PDF'yi her sayfa ayrı, her N sayfada bir ya da belirlediğin sayfa "
           "aralıklarına göre ayrı dosyalara böler.")
        B_(self.a_ayikla, "Sayfa ayıkla", "Soldaki küçük resimlerden seçtiğin sayfaları yeni bir PDF olarak "
           "kaydeder. Birden çok sayfa seçmek için Ctrl ya da Shift ile tıkla.", "Ctrl+E")
        B_(self.a_word, "Word'e aktar", "PDF'yi Word belgesi olarak kaydeder (.docx, .doc, .rtf, .odt…). "
           "Düzenlenebilir metin ya da sayfanın birebir görüntüsü olarak aktarabilirsin.", "Ctrl+Shift+W")
        B_(self.a_filigran, "Filigran", "Sayfalara \"GİZLİ\", \"TASLAK\" gibi bir yazı ya da resim filigranı "
           "ekler. Önizlemeyi görerek açı, konum ve opaklık ayarlanır. Kaldırmak için Araçlar menüsünü kullan.")
        B_(self.a_eimza, "E-imza", "Belgeyi sertifikanla dijital olarak imzalar (kriptografik imza). Belgenin "
           "sonradan değişip değişmediğini ve kimin imzaladığını gösterir; Adobe Acrobat gibi okuyucular doğrular. "
           "Sertifikan yoksa burada oluşturabilirsin.", "Ctrl+Shift+I")
        B_(self.a_sol, "Sola döndür", "Seçili sayfaları 90° sola çevirir. Sayfa seçmek için soldaki küçük "
           "resimlere tıkla.", "Ctrl+L")
        B_(self.a_sag, "Sağa döndür", "Seçili sayfaları 90° sağa çevirir.", "Ctrl+R")
        B_(self.a_kilit, "Kilitle / kilidi aç", "Seçili nesnenin konumunu kilitler: kilitliyken taşınamaz, "
           "boyutlanamaz ve silinemez. PDF'nin kendi yazı ya da şeklini seçtiysen önce düzenlenebilir yapılır, "
           "sonra kilitlenir. Kilitliyken tekrar basarsan kilit açılır.", "Ctrl+Shift+L")
        B_(self.zoom_kutu, "Yakınlaştırma", "Sayfanın ne kadar büyük görüneceğini seç ya da yaz (örn. %125). "
           "\"Genişlik\" sayfayı pencereye sığdırır. Ctrl + fare tekerleği de yakınlaştırır.")
        B_(self.sayfa_kutu, "Sayfa numarası", "Gitmek istediğin sayfanın numarasını yaz ve Enter'a bas.")
        B_(self.arama, "Belgede ara", "Aranacak sözcüğü yaz ve Enter'a bas. Bulunanlar turuncu işaretlenir. "
           "Sonraki sonuç için F3, önceki için Shift+F3.", "Ctrl+F")
        for b in self.findChildren(QtWidgets.QToolButton):
            if b.text() == "−":
                B_(b, "Uzaklaştır", "Sayfayı küçültür.", "Ctrl+-")
            elif b.text() == "+":
                B_(b, "Yakınlaştır", "Sayfayı büyütür.", "Ctrl++")
            elif b.text() == "▲":
                B_(b, "Önceki sonuç", "Aramada bir önceki bulunan yere gider.", "Shift+F3")
            elif b.text() == "▼":
                B_(b, "Sonraki sonuç", "Aramada bir sonraki bulunan yere gider.", "F3")
        B_(self.w_renk, "Renk", "Çizgi, kalem ya da fosforlu kalemin rengi. 6 paletten 20 renk seçebilir ya da "
           "\"Diğer renk\" ile kendi rengini belirleyebilirsin. Nesne seçiliyse onun rengi değişir.")
        B_(self.w_dolgu, "Dolgu rengi", "Şeklin içini boyayan renk. \"Renk yok\" dersen içi boş kalır.")
        B_(self.w_kalin, "Fırça kalınlığı", "Çizginin ya da fırçanın kalınlığı (nokta cinsinden). "
           "Listeden seçebilir ya da kendi değerini yazabilirsin.")
        B_(self.w_kesik, "Çizgi tipi", "Düz, kesikli, uzun kesikli, noktalı ya da kesik-nokta çizgi seç.")
        B_(self.w_uc1, "Başlangıç ucu", "Çizginin başlangıcına ok ucu, daire, kare gibi bir uç ekler.")
        B_(self.w_uc2, "Bitiş ucu", "Çizginin bitişine ok ucu, daire, kare gibi bir uç ekler.")
        B_(self.w_saydam, "Opaklık", "100 tamamen görünür demektir. Düşürdükçe nesne silikleşir ve altındaki "
           "yazı ya da resim görünür. Metin kutusu, resim, şekil ve çizimler için çalışır.")
        B_(self.w_doku, "Doku", "Şeklin içini çizgili, kareli, çapraz ya da noktalı bir desenle doldurur.")
        B_(self.w_sekil, "Şekli değiştir", "Seçili şeklin biçimini (dikdörtgen, elips, üçgen, yıldız, balon…) "
           "değiştirir; renk ve kontur korunur.")

    # ---------- olaylar ----------
    def eventFilter(self, nesne, ev):
        if nesne is self.kaydirma.viewport():
            if ev.type() == QtCore.QEvent.Wheel and ev.modifiers() & Qt.ControlModifier:
                d = ev.angleDelta().y()
                self.zoom_ayarla(self.zoom * (1.1 if d > 0 else 1 / 1.1))
                return True
            if ev.type() == QtCore.QEvent.Resize:
                self.cizim_zamanlayici.start()
        return super().eventFilter(nesne, ev)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        yollar = [u.toLocalFile() for u in ev.mimeData().urls() if u.isLocalFile()]
        pdfler = [y for y in yollar if y.lower().endswith(".pdf")]
        resimler = [y for y in yollar if y.lower().endswith(I.RESIM_UZANTILARI)]
        wordler = [y for y in yollar if y.lower().endswith(WORD_UZANTILARI)]
        if wordler and len(wordler) == len(yollar):
            self.word_pdf_cevir(wordler[0])
            return
        if self.doc is not None and resimler and len(resimler) == len(yollar):
            konum = ev.position().toPoint() if hasattr(ev, "position") else ev.pos()
            hedef = self._sayfa_noktasi(self.mapToGlobal(konum))
            pno, nokta = hedef if hedef else (self.gecerli, None)
            for i, y in enumerate(resimler):
                with open(y, "rb") as f:
                    self.gorsel_ekle(pno, f.read(), nokta + (i * 15, i * 15) if nokta else None)
            return
        if len(yollar) > 1:
            d = D.BirlestirDiyalog(self, yollar)
            if exec_(d):
                self._birlestir_calistir(d)
        elif pdfler:
            self.ac(pdfler[0])
        elif yollar and yollar[0].lower().endswith(I.RESIM_UZANTILARI):
            self.resimden_pdf(yollar)

    def closeEvent(self, ev):
        if self.kaydedilsin_mi():
            s = self._ayarlar()
            s.setValue("pencere", self.saveGeometry())
            s.setValue("stil", json.dumps(self.stil))
            ev.accept()
        else:
            ev.ignore()

    def keyPressEvent(self, ev):
        if self.doc is not None:
            k, mod = ev.key(), ev.modifiers()
            if self.secim and k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down):
                adim = 10 if mod & Qt.ShiftModifier else 1
                dx = {Qt.Key_Left: -adim, Qt.Key_Right: adim}.get(k, 0)
                dy = {Qt.Key_Up: -adim, Qt.Key_Down: adim}.get(k, 0)
                self.nesne_tasi(self.secim[0], self.secim[1], dx, dy)
                return
            if k == Qt.Key_Escape:
                if self.eimza_ayar:
                    self.eimza_ayar = None
                    self.durum.showMessage("E-imza iptal edildi.", 4000)
                self.sec(None, None)
                self.arac_sec("sec")
                return
            if mod & Qt.ControlModifier:
                hedef = {Qt.Key_PageDown: self.gecerli + 1, Qt.Key_PageUp: self.gecerli - 1,
                         Qt.Key_Home: 0, Qt.Key_End: self.doc.page_count - 1}.get(k)
                if hedef is not None:
                    self.sayfaya_git(hedef)
                    return
        super().keyPressEvent(ev)

    # ---------- ayarlar ----------
    def _ayarlar(self):
        return ayar_nesnesi()

    def _son_liste(self):
        liste = self._ayarlar().value("son") or []
        return [liste] if isinstance(liste, str) else list(liste)

    def _son_ekle(self, yol):
        liste = [y for y in self._son_liste() if y != yol]
        liste.insert(0, yol)
        self._ayarlar().setValue("son", liste[:10])

    def _son_menu_doldur(self):
        self.son_menu.clear()
        liste = [y for y in self._son_liste() if os.path.isfile(y)]
        if not liste:
            self.son_menu.addAction("(boş)").setEnabled(False)
        for y in liste:
            self.son_menu.addAction(y).triggered.connect(lambda _=False, y=y: self.ac(y))

    def _son_klasor(self):
        if self.yol:
            return os.path.dirname(self.yol)
        return self._ayarlar().value("klasor") or ""

    # ---------- stil ----------
    def alt_arac(self):
        return self.alt.get(self.arac)

    def stil_ailesi(self):
        return self.arac if self.arac in ("kalem", "sekil", "fosforlu") else None

    def _secim_ailesi(self):
        if not self.secim:
            return None, None
        spec = N.spec_oku(self.doc, self.secim[1])
        if not spec:
            return None, None
        tur = spec["tur"]
        if spec.get("fosforlu") or tur == "isaretleme":
            return "fosforlu", spec
        if tur == "kalem" and not spec.get("alt"):
            return "kalem", spec
        if tur in ("cizgi", "dikdortgen", "elips", "cokgen", "kalem", "vektor"):
            return "sekil", spec
        if tur in ("metin", "resim"):
            return "nesne", spec
        return None, spec

    @staticmethod
    def _spec_stili(spec):
        """Stil çubuğunda gösterilecek değerler (vektör nesnede ilk parçadan)."""
        if spec["tur"] == "vektor":
            pc = spec["parcalar"][0] if spec["parcalar"] else {}
            st = {k: pc.get(k) for k in ("renk", "dolgu", "kalinlik", "kesik", "saydam")}
            st["kesik"] = st["kesik"] if st["kesik"] in N.KESIKLER else "duz"
            st["kalinlik"] = st["kalinlik"] or 0
            st["saydam"] = st["saydam"] if st["saydam"] is not None else 1
            st["doku"] = spec.get("doku", "duz")
            return st
        return spec

    def _stil_cubugu_guncelle(self):
        aile, spec = self._secim_ailesi()
        kaynak, baslik = None, ""
        if spec is not None and aile:
            st = self._spec_stili(spec)
            kaynak = dict(self.stil[aile], **{k: v for k, v in st.items() if k in self.stil[aile]})
            baslik = "Seçili nesne:" + (" 🔒" if spec.get("kilitli") else "")
            self.a_kilit.setText("Kilidi aç" if spec.get("kilitli") else "Kilitle")
        else:
            spec = None
            aile = self.stil_ailesi()
            if aile:
                kaynak = self.stil[aile]
                baslik = {"kalem": "Kalem:", "sekil": "Şekil:", "fosforlu": "Fosforlu:"}[aile]
        gorunur = set()
        if kaynak is not None:
            gorunur = {"renk", "saydam"} if aile != "nesne" else {"saydam"}
            alt = self.alt_arac() if spec is None else None
            if aile in ("kalem", "sekil") or (aile == "fosforlu" and (alt == "serbest" or
                                                                    (spec and spec["tur"] == "kalem"))):
                gorunur.add("kalinlik")
            if aile == "sekil":
                gorunur |= {"dolgu", "kesik"}
                if (spec and spec["tur"] == "cizgi") or alt in CIZGI_ALT:
                    gorunur |= {"uc1", "uc2"}
                    gorunur.discard("dolgu")
                elif (spec and spec["tur"] in ("vektor", "dikdortgen", "elips", "cokgen")) or \
                        alt in ("dikdortgen", "elips") + OZEL_SEKILLER:
                    gorunur.add("doku")
                if spec and spec["tur"] in ("vektor", "dikdortgen", "elips", "cokgen"):
                    gorunur.add("sekil")
            self.stil_etiket.setText(baslik)
            self.w_renk.renk_ayarla(kaynak.get("renk"))
            self.w_dolgu.renk_ayarla(kaynak.get("dolgu"))
            self.w_kalin.deger_ayarla(kaynak.get("kalinlik", 2))
            self.w_kesik.deger_ayarla(kaynak.get("kesik", "duz"))
            self.w_uc1.deger_ayarla(kaynak.get("uc1", "yok"))
            self.w_uc2.deger_ayarla(kaynak.get("uc2", "yok"))
            self.w_doku.deger_ayarla(kaynak.get("doku", "duz"))
            self.w_sekil.setCurrentIndex(0)
            self.w_saydam.blockSignals(True)
            self.w_saydam.setValue(int(round(float(kaynak.get("saydam", 1)) * 100)))
            self.w_saydam.blockSignals(False)
        else:
            self.stil_etiket.setText(ARACLAR.get(self.arac, ("", ""))[1])
            if not (self.icerik_secim and self.doc is not None):
                self.a_kilit.setText("Kilitle")
        for ad, eylemler in self.stil_eylem.items():
            for e in eylemler:
                e.setVisible(ad in gorunur)
        for e in self.hizli_eylem:
            e.setVisible(aile == "fosforlu")
        if self.secim and self.doc is not None:
            kilit = N.kilitli_mi(self.doc, *self.secim)
            self.secim_etiket.setText("Seçili: " + N.tur_adi(self.doc, *self.secim) +
                                      ("   ·   🔒 kilitli (Ctrl+Shift+L: aç)" if kilit else
                                       "   ·   Del: sil · Ctrl+D: çoğalt · oklar: kaydır · Ctrl+Shift+L: kilitle"))
        elif self.icerik_secim and self.doc is not None:
            self.secim_etiket.setText(C.oge_adi(self.icerik_secim[1]) +
                                      "   ·   sürükle: taşı · çift tık: düzenle · renk/kalınlık değiştirince nesneye çevrilir")
        else:
            self.secim_etiket.setText("")

    def _sekil_secildi(self, i):
        k = self.w_sekil.itemData(i)
        self.w_sekil.setCurrentIndex(0)
        if k and self.secim:
            self.nesne_sekil(self.secim[0], self.secim[1], k)

    def _stil_degisti(self, ad, deger):
        if self.icerik_secim and not self.secim and self.icerik_secim[1]["tur"] in ("cizim", "resim"):
            pno, o = self.icerik_secim
            if self.icerik_cevir(pno, o) is None:
                return
        aile, spec = self._secim_ailesi()
        if spec is not None and aile and ad in self.stil[aile]:
            if spec["tur"] == "isaretleme" and ad not in ("renk", "saydam"):
                return
            pno, xr = self.secim
            self._nesne_islemi(lambda: N.guncelle(self.doc, pno, xr, **{ad: deger}), pno)
            self.stil[aile][ad] = deger
            return
        aile = self.stil_ailesi()
        if aile:
            self.stil[aile][ad] = deger
            if ad == "renk":
                self.w_renk.renk_ayarla(deger)

    # ---------- belge ----------
    def ac_diyalog(self):
        yol, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "PDF aç", self._son_klasor(), "PDF dosyaları (*.pdf);;Tüm dosyalar (*)")
        if yol:
            self.ac(yol)

    def ac(self, yol):
        if not self.kaydedilsin_mi():
            return
        try:
            doc = I.ac(yol)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Dosya açılamadı:\n{yol}\n\n{e}")
            return
        sifre = None
        while doc.needs_pass:
            sifre, ok = QtWidgets.QInputDialog.getText(
                self, "Şifreli PDF", f"{os.path.basename(yol)} için şifre:", QtWidgets.QLineEdit.Password)
            if not ok:
                return
            if not doc.authenticate(sifre):
                self.hata("Şifre yanlış.")
        self._belge_yukle(doc, yol, sifre)
        try:
            from . import eimza
            self.imzali_belge = eimza.imzali_mi(yol)
        except Exception:  # noqa: BLE001
            self.imzali_belge = False
        if self.imzali_belge:
            self.durum.showMessage("Bu belge dijital imzalı. Düzenleyip kaydedersen imza geçersiz olur.", 10000)

    def _belge_yukle(self, doc, yol, sifre=None, degisti=False, onerilen=None):
        self.doc, self.yol, self.sifre, self.degisti = doc, yol, sifre, degisti
        self.onerilen_ad = onerilen
        self.imzali_belge = False
        self.eimza_ayar = None
        self.geri.clear()
        self.ileri.clear()
        self.arama_sonuclari = []
        self.arama_metni = ""
        self.secim = None
        self.gecerli = 0
        if yol:
            self._ayarlar().setValue("klasor", os.path.dirname(yol))
            self._son_ekle(yol)
        self.yeniden_kur()
        QtCore.QTimer.singleShot(0, self.genislige_sigdir)

    def yeni_pdf(self):
        if not self.kaydedilsin_mi():
            return
        d = D.YeniPdfDiyalog(self)
        if not exec_(d):
            return
        try:
            with self._bekle():
                doc = I.ac(d.belge().tobytes())
        except Exception as e:  # noqa: BLE001
            self.hata(f"PDF oluşturulamadı:\n{e}")
            return
        self._belge_yukle(doc, None, degisti=True)
        self.durum.showMessage("Yeni PDF hazır. Metin kutusu, şekil, resim ekleyebilirsin. Kaydetmek için Ctrl+S.",
                               10000)

    def belge_kapat(self):
        if not self.kaydedilsin_mi():
            return
        self.doc, self.yol, self.degisti, self.secim = None, None, False, None
        self.geri.clear()
        self.ileri.clear()
        self.yeniden_kur()

    def kaydedilsin_mi(self):
        if self.doc is None or not self.degisti:
            return True
        k = QtWidgets.QMessageBox(self)
        k.setWindowTitle(UYGULAMA)
        k.setText("Değişiklikler kaydedilsin mi?")
        k.setIcon(QtWidgets.QMessageBox.Question)
        kaydet = k.addButton("Kaydet", QtWidgets.QMessageBox.AcceptRole)
        atma = k.addButton("Kaydetme", QtWidgets.QMessageBox.DestructiveRole)
        k.addButton("Vazgeç", QtWidgets.QMessageBox.RejectRole)
        exec_(k)
        if k.clickedButton() is kaydet:
            return self.kaydet()
        return k.clickedButton() is atma

    def kaydet(self):
        if self.doc is None:
            return False
        if not self.yol:
            return self.farkli_kaydet()
        return self._kaydet_yol(self.yol, self.sifre)

    def _kaydet_yol(self, yol, sifre=None):
        if self.imzali_belge and self.degisti and yol == self.yol:
            if not self.evet_mi("Bu belge dijital imzalı. Değişikliklerle kaydedersen imza geçersiz olur.\n\n"
                                "Yine de kaydedilsin mi? (Farklı bir dosya adıyla kaydetmek imzalı özgün "
                                "dosyayı korur.)"):
                return False
        try:
            I.kaydet(self.doc, yol, sifre)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Kaydedilemedi:\n{e}\n\nDosya başka bir programda açık olabilir.")
            return False
        self.yol = yol
        self.degisti = False
        self.imzali_belge = False
        self._son_ekle(yol)
        self._durum_guncelle()
        self.durum.showMessage(f"Kaydedildi: {yol}", 5000)
        return True

    def _kaydet_yolu_sor(self, baslik, onek="", uzanti="pdf", filtre="PDF dosyaları (*.pdf)"):
        ad = os.path.splitext(os.path.basename(self.yol or self.onerilen_ad or "belge.pdf"))[0]
        varsayilan = os.path.join(self._son_klasor(), f"{ad}{onek}.{uzanti}")
        yol, _ = QtWidgets.QFileDialog.getSaveFileName(self, baslik, varsayilan, filtre)
        if yol and not yol.lower().endswith("." + uzanti):
            yol += "." + uzanti
        return yol

    def farkli_kaydet(self):
        if self.doc is None:
            return False
        yol = self._kaydet_yolu_sor("Farklı kaydet")
        return bool(yol) and self._kaydet_yol(yol, self.sifre)

    def duzlestir(self):
        if self.doc is None:
            return
        yol = self._kaydet_yolu_sor("Düzleştirilmiş kopya kaydet", "_duz")
        if not yol:
            return
        try:
            kopya = I.ac(self.doc.tobytes())
            kopya.bake(annots=True, widgets=False)
            I.kaydet(kopya, yol)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Kaydedilemedi:\n{e}")
            return
        self.bilgi(f"Düzleştirilmiş kopya kaydedildi:\n{yol}\n\nAçık belgen değişmedi; nesneler "
                   "onda taşınabilir kalır.", dosya=yol)

    def sifreli_kaydet(self):
        if self.doc is None:
            return
        s1, ok = QtWidgets.QInputDialog.getText(self, "Şifreli kaydet", "Yeni şifre:", QtWidgets.QLineEdit.Password)
        if not ok or not s1:
            return
        s2, ok = QtWidgets.QInputDialog.getText(self, "Şifreli kaydet", "Şifre (tekrar):",
                                                QtWidgets.QLineEdit.Password)
        if not ok:
            return
        if s1 != s2:
            self.hata("Şifreler aynı değil.")
            return
        yol = self._kaydet_yolu_sor("Şifreli kaydet", "_sifreli")
        if yol and self._kaydet_yol(yol, s1):
            self.sifre = s1

    def kucult(self):
        if self.doc is None:
            return
        yol = self._kaydet_yolu_sor("Küçültülmüş kaydet", "_kucuk")
        if not yol:
            return
        once = len(self.doc.tobytes())
        kopya = I.ac(self.doc.tobytes())
        with self._bekle():
            try:
                I.kucult(kopya, yol)
            except Exception as e:  # noqa: BLE001
                self.hata(f"Küçültülemedi:\n{e}")
                return
        sonra = os.path.getsize(yol)
        self.bilgi(f"Kaydedildi: {yol}\n\n{once / 1048576:.2f} MB → {sonra / 1048576:.2f} MB", dosya=yol)

    def word_aktar(self):
        if self.doc is None:
            return
        d = D.WordDiyalog(self, self.doc.page_count)
        if not exec_(d):
            return
        try:
            sayfalar = d.sayfalar()
        except I.AralikHatasi as e:
            self.hata(str(e))
            return
        bicim = d.bicim()
        uz = d.uzanti().lstrip(".")
        yol = self._kaydet_yolu_sor("Word belgesi olarak kaydet", "", uz, f"{d.bicim_adi()} (*.{uz})")
        if not yol:
            return
        with self._bekle():
            try:
                disaaktar.aktar(self.doc, yol, bicim, d.yontem(), sayfalar)
            except Exception as e:  # noqa: BLE001
                self.hata(f"Dışa aktarılamadı:\n{e}")
                return
        self.bilgi(f"Kaydedildi:\n{yol}", dosya=yol)

    def yazdir(self):
        if self.doc is None:
            return
        yazici = QtPrintSupport.QPrinter(QtPrintSupport.QPrinter.HighResolution)
        yazici.setDocName(os.path.basename(self.yol or "belge.pdf"))
        d = QtPrintSupport.QPrintDialog(yazici, self)
        d.setMinMax(1, self.doc.page_count)
        if not exec_(d):
            return
        if d.printRange() == QtPrintSupport.QAbstractPrintDialog.PageRange:
            sayfalar = range(d.fromPage() - 1, d.toPage())
        else:
            sayfalar = range(self.doc.page_count)
        with self._bekle():
            p = QtGui.QPainter()
            if not p.begin(yazici):
                self.hata("Yazıcı başlatılamadı.")
                return
            dpi = min(300, yazici.resolution())
            for i, s in enumerate(sayfalar):
                if i:
                    yazici.newPage()
                img = pixmap_to_qimage(self.doc[s].get_pixmap(dpi=dpi, alpha=False))
                hedef = p.viewport()
                olcek = img.size().scaled(hedef.size(), Qt.KeepAspectRatio)
                x = (hedef.width() - olcek.width()) // 2
                p.drawImage(QtCore.QRect(x, 0, olcek.width(), olcek.height()), img)
                QtWidgets.QApplication.processEvents()
            p.end()

    # ---------- geri al ----------
    def anlik_kaydet(self):
        self.geri.append((self.doc.tobytes(), self.gecerli))
        if len(self.geri) > GERI_AL_SINIRI:
            self.geri.pop(0)
        self.ileri.clear()

    def _yukle(self, veri, sayfa):
        self.doc = I.ac(veri, self.sifre)
        self.gecerli = min(sayfa, self.doc.page_count - 1)
        self.degisti = True
        self.secim = None
        self.yeniden_kur(koru=True)

    def geri_al(self):
        if not self.geri:
            return
        self.ileri.append((self.doc.tobytes(), self.gecerli))
        self._yukle(*self.geri.pop())

    def yinele(self):
        if not self.ileri:
            return
        self.geri.append((self.doc.tobytes(), self.gecerli))
        self._yukle(*self.ileri.pop())

    def duzenle(self, fn, sayfa_no):
        """Tek sayfayı değiştiren işlem (geri alınabilir)."""
        self.anlik_kaydet()
        try:
            fn(self.doc[sayfa_no])
        except Exception as e:  # noqa: BLE001
            veri, _ = self.geri.pop()
            self.doc = I.ac(veri, self.sifre)
            self.hata(f"İşlem yapılamadı:\n{e}")
        else:
            self.degisti = True
        self.sayfa_yenile(sayfa_no)

    def _nesne_islemi(self, fn, pno, sec=True):
        """Nesne değiştiren işlem: geri alınabilir; dönen xref seçilir."""
        if self.doc is None:
            return None
        self.anlik_kaydet()
        try:
            xr = fn()
        except Exception as e:  # noqa: BLE001
            veri, _ = self.geri.pop()
            self.doc = I.ac(veri, self.sifre)
            self.secim = None
            self.hata(f"İşlem yapılamadı:\n{e}")
            self.sayfa_yenile(pno)
            self._stil_cubugu_guncelle()
            return None
        self.degisti = True
        self.secim = (pno, xr) if (sec and isinstance(xr, int)) else None
        self.sayfa_yenile(pno)
        self._stil_cubugu_guncelle()
        return xr

    def belge_duzenle(self, fn, sayfa=None):
        self.anlik_kaydet()
        try:
            fn(self.doc)
        except Exception as e:  # noqa: BLE001
            veri, _ = self.geri.pop()
            self.doc = I.ac(veri, self.sifre)
            self.hata(f"İşlem yapılamadı:\n{e}")
            self.yeniden_kur(koru=True)
            return False
        self.degisti = True
        self.secim = None
        if sayfa is not None:
            self.gecerli = sayfa
        self.gecerli = max(0, min(self.gecerli, self.doc.page_count - 1))
        self.yeniden_kur(koru=True)
        return True

    # ---------- nesneler ----------
    def sec(self, pno, xref):
        eski = self.secim
        if xref is not None and self.icerik_secim:
            self.icerik_secim = None
            self._tum_sayfalar_guncelle()
        self.secim = (pno, xref) if xref is not None else None
        for p in {eski[0] if eski else None, pno}:
            if p is not None and 0 <= p < len(self.sayfalar):
                self.sayfalar[p].update()
        self._stil_cubugu_guncelle()

    def nesne_tasi(self, pno, xref, dx, dy):
        self._nesne_islemi(lambda: N.tasi(self.doc, pno, xref, dx, dy), pno)

    def nesne_boyutlandir(self, pno, xref, rect=None, uclar=None):
        self._nesne_islemi(lambda: N.boyutlandir(self.doc, pno, xref, gorsel_rect=rect, gorsel_uclar=uclar), pno)

    def nesne_sil(self, pno, xref):
        if N.kilitli_mi(self.doc, pno, xref):
            self.hata("Bu nesne kilitli. Silmek için önce kilidini aç (sağ tık → Kilidi aç).")
            return
        self._nesne_islemi(lambda: N.sil(self.doc, pno, xref), pno, sec=False)

    def nesne_kilitle(self, pno, xref, durum):
        self._nesne_islemi(lambda: N.kilitle(self.doc, pno, xref, durum), pno)
        self.durum.showMessage("Nesnenin konumu kilitlendi." if durum else "Kilit açıldı.", 4000)

    def kilit_degistir(self):
        if self.secim:
            pno, xr = self.secim
            self.nesne_kilitle(pno, xr, not N.kilitli_mi(self.doc, pno, xr))
        elif self.icerik_secim:
            self.icerik_kilitle(*self.icerik_secim)
        else:
            self.durum.showMessage("Önce Seç / Taşı aracıyla bir nesneye (şekil, yazı, resim) tıkla.", 5000)

    def sayfa_kilitle(self, durum):
        if self.doc is None:
            return
        pno = self.gecerli

        def fn():
            page = self.doc[pno]
            xrefler = [a.xref for a in page.annots() or []]
            for xr in xrefler:
                N.kilitle(self.doc, pno, xr, durum)
            return len(xrefler)
        n = self._nesne_islemi(fn, pno, sec=False)
        if n is not None:
            self.durum.showMessage(f"{n} nesne {'kilitlendi' if durum else 'kilidi açıldı'}.", 5000)

    def nesne_sekil(self, pno, xref, tur):
        self._nesne_islemi(lambda: N.sekil_degistir(self.doc, pno, xref, tur), pno)

    # --- Word → PDF ve filigran
    def word_pdf_cevir(self, yol=None):
        if not yol:
            yol, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Word belgesini PDF'ye çevir", self._son_klasor(),
                "Belgeler (*.docx *.doc *.rtf *.odt *.txt);;Tüm dosyalar (*)")
        if not yol or not self.kaydedilsin_mi():
            return
        from . import wordpdf
        import tempfile
        gecici = os.path.join(tempfile.mkdtemp(), "donusum.pdf")
        try:
            with self._bekle():
                self.durum.showMessage("Dönüştürülüyor…")
                yontem = wordpdf.donustur(yol, gecici)
                doc = I.ac(gecici)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Dönüştürülemedi:\n{yol}\n\n{e}")
            return
        hedef = os.path.splitext(yol)[0] + ".pdf"
        self._belge_yukle(doc, None, degisti=True, onerilen=hedef)
        ad = {"word": "Microsoft Word", "libreoffice": "LibreOffice"}.get(yontem, "Pedefe'nin kendi dönüştürücüsü")
        self.durum.showMessage(f"Dönüştürüldü ({ad} ile). Kaydetmek için Ctrl+S.", 10000)

    def e_imza(self):
        if self.doc is None:
            return
        if self.sifre:
            self.hata("Parola korumalı PDF imzalanamaz. Önce belgenin parolasını kaldırıp kaydet.")
            return
        d = D.EImzaDiyalog(self, imza_resmi_var=bool(self.imza_veri))
        if not exec_(d):
            return
        ayar = d.sonuc()
        if ayar["gorunur"]:
            self.eimza_ayar = ayar
            self.arac_sec("sec")
            for w in self.sayfalar:
                w.setCursor(Qt.CrossCursor)
            self.durum.showMessage("İmzanın görüneceği alanı sayfada sürükleyerek çiz (ya da imza yerine tıkla). "
                                   "Vazgeçmek için Esc.", 0)
        else:
            self._eimza_calistir(ayar, None)

    def eimza_alan_secildi(self, pno, r, tik_noktasi):
        ayar, self.eimza_ayar = self.eimza_ayar, None
        for w in self.sayfalar:
            w.setCursor(Qt.ArrowCursor)
        self.durum.clearMessage()
        if r.width < 30 or r.height < 18:  # yalnız tıklandı: varsayılan boyut
            r = pymupdf.Rect(tik_noktasi.x, tik_noktasi.y, tik_noktasi.x + 220, tik_noktasi.y + 70)
        sayfa = self.doc[pno].rect
        r = r & pymupdf.Rect(0, 0, sayfa.width, sayfa.height)
        self._eimza_calistir(ayar, (pno, r))

    def _eimza_calistir(self, ayar, yer):
        from . import eimza
        gorunur = None
        if yer is not None:
            gorunur = {"sayfa": yer[0], "rect": tuple(yer[1]),
                       "resim": self.imza_veri if ayar["resimli"] else None}
        try:
            with self._bekle():
                veri = self.doc.tobytes()
                sonuc = eimza.imzala(veri, None, ayar["pfx"], ayar["sifre"], gorunur=gorunur,
                                     neden=ayar["neden"], yer=ayar["yer"], iletisim=ayar["iletisim"])
        except Exception as e:  # noqa: BLE001
            self.hata(f"İmzalanamadı:\n{e}")
            return
        yol = self._kaydet_yolu_sor("İmzalı PDF'yi kaydet", "_imzali")
        if not yol:
            return
        try:
            gecici = yol + ".tmp_kayit"
            with open(gecici, "wb") as f:
                f.write(sonuc["bayt"])
            os.replace(gecici, yol)
        except OSError as e:
            self.hata(f"Kaydedilemedi:\n{e}")
            return
        self.degisti = False
        self.ac(yol)
        self.bilgi(f"Belge dijital olarak imzalandı ve kaydedildi:\n{yol}\n\nİmzalayan: {sonuc['imzalayan']}\n"
                   "İmzadan sonra belgeyi düzenlersen imza geçersiz olur.", dosya=yol)

    def imzalari_dogrula(self):
        if self.doc is None:
            return
        from . import eimza
        if self.yol and not self.degisti and os.path.isfile(self.yol):
            kaynak = self.yol
        else:
            kaynak = self.doc.tobytes()
        try:
            with self._bekle():
                liste = eimza.dogrula(kaynak)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Doğrulanamadı:\n{e}")
            return
        if not liste:
            self.bilgi("Bu belgede dijital imza yok.", baslik="İmza doğrulama")
            return
        satir = []
        for i in liste:
            ok = i["butunluk"] and i["imza_gecerli"]
            tarih = i["tarih"].strftime("%d.%m.%Y %H:%M") if i.get("tarih") else "-"
            satir.append(
                f"<p><b>{'✔' if ok else '✘'} {i['imzalayan']}</b> — {tarih}<br>"
                f"Belge imzadan sonra değişmedi: <b>{'evet' if i['butunluk'] else 'HAYIR (değişmiş)'}</b><br>"
                f"İmza geçerli: <b>{'evet' if i['imza_gecerli'] else 'HAYIR'}</b> · "
                f"Sertifika güvenilir: <b>{'evet' if i['guvenilir'] else 'doğrulanamadı'}</b><br>"
                f"<small>{i.get('aciklama', '')}</small></p>")
        self.bilgi("".join(satir), baslik="İmza doğrulama")

    def filigran_ekle(self):
        if self.doc is None:
            return
        d = D.FiligranDiyalog(self, self.doc, self.gecerli)
        if not exec_(d):
            return
        try:
            sayfalar = d.sayfalar()
        except I.AralikHatasi as e:
            self.hata(str(e))
            return
        with self._bekle():
            ok = self.belge_duzenle(lambda doc: d.uygula(doc, sayfalar))
        if ok:
            self.durum.showMessage(f"Filigran {len(sayfalar)} sayfaya eklendi. Kaldırmak için Araçlar → "
                                   "Filigranı kaldır.", 8000)

    def filigran_kaldir(self):
        if self.doc is None:
            return
        from . import filigran
        with self._bekle():
            adaylar = filigran.filigran_bul(self.doc)
        if not adaylar:
            self.bilgi("Bu belgede ayrı nesne olarak tanınan bir filigran bulunamadı.\n\n"
                       "Filigran sayfaya düz yazı ya da şekil olarak gömülmüşse, \"Seç / Taşı\" aracıyla "
                       "üstüne tıklayıp Sil diyebilirsin.")
            return
        d = D.FiligranKaldirDiyalog(self, adaylar)
        if not exec_(d):
            return
        secilen = d.secilenler()
        if not secilen:
            return
        sonuc = {}
        with self._bekle():
            self.belge_duzenle(lambda doc: sonuc.setdefault("n", filigran.filigran_kaldir(doc, secilen)))
        self.durum.showMessage(f"{sonuc.get('n', 0)} filigran öğesi kaldırıldı. Geri almak için Ctrl+Z.", 8000)

    # --- PDF'nin kendi nesneleri
    def icerik_sec(self, pno, oge):
        eski = self.icerik_secim
        self.icerik_secim = (pno, oge) if oge is not None else None
        for p in {eski[0] if eski else None, pno}:
            if p is not None and 0 <= p < len(self.sayfalar):
                self.sayfalar[p].update()
        self._stil_cubugu_guncelle()

    def icerik_cevir(self, pno, oge):
        """PDF nesnesini düzenlenebilir Pedefe nesnesine çevirir ve seçer."""
        self.icerik_secim = None
        xr = self._nesne_islemi(lambda: C.cevir(self.doc, pno, oge), pno)
        if xr is not None:
            self.arac_sec("sec")
            self.durum.showMessage("Artık düzenlenebilir: renk, kontur, doku, şekil değiştirilebilir; "
                                   "taşınabilir ve kilitlenebilir.", 8000)
        return xr

    def icerik_tasi(self, pno, oge, dx, dy):
        self.icerik_secim = None

        def fn():
            xr = C.cevir(self.doc, pno, oge)
            return N.tasi(self.doc, pno, xr, dx, dy)
        self._nesne_islemi(fn, pno)

    def icerik_kilitle(self, pno, oge):
        """PDF nesnesini düzenlenebilir yapar ve konumunu kilitler."""
        self.icerik_secim = None

        def fn():
            xr = C.cevir(self.doc, pno, oge)
            return N.kilitle(self.doc, pno, xr, True)
        xr = self._nesne_islemi(fn, pno)
        if xr is not None:
            self.durum.showMessage("Nesne düzenlenebilir yapıldı ve konumu kilitlendi. Kilidi açmak için sağ tık "
                                   "ya da Ctrl+Shift+L.", 8000)

    def icerik_tum_sayfalardan_sil(self, pno, oge):
        """Aynı öğeyi (filigran, tekrar eden logo ya da yazı) tüm sayfalardan siler."""
        from . import filigran
        try:
            oge = dict(oge, sayfa=pno)
            sayfalar = filigran.ornek_benzer_sayfalar(self.doc, oge)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Benzer öğeler aranamadı:\n{e}")
            return
        if not sayfalar:
            sayfalar = [pno]
        liste = ", ".join(str(n + 1) for n in sayfalar[:12]) + ("…" if len(sayfalar) > 12 else "")
        if not self.evet_mi(f"Bu öğe {len(sayfalar)} sayfada bulundu (sayfa {liste}).\n\nHepsinden silinsin mi? "
                            "(Geri al: Ctrl+Z)"):
            return
        self.icerik_secim = None
        sonuc = {}
        with self._bekle():
            self.belge_duzenle(lambda doc: sonuc.setdefault("n", filigran.ayni_ogeleri_sil(doc, oge)))
        self.durum.showMessage(f"{sonuc.get('n', 0)} öğe silindi.", 6000)

    def icerik_sil(self, pno, oge):
        self.icerik_secim = None
        self._nesne_islemi(lambda: C.sil(self.doc, pno, oge), pno, sec=False)

    def icerik_duzenle(self, pno, oge):
        if oge["tur"] == "yazi":
            self.icerik_secim = None
            self.mevcut_metni_duzenle(pno, C.gorsel_kutu(self.doc[pno], dict(oge, u=oge["blok"])))
        else:
            self.icerik_cevir(pno, oge)

    def nesneleri_goster_degistir(self):
        self.nesneleri_goster = self.a_goster.isChecked()
        if self.nesneleri_goster and self.arac != "sec":
            self.arac_sec("sec")
        self._tum_sayfalar_guncelle()

    def sayfayi_ayristir(self):
        if self.doc is None:
            return
        pno = self.gecerli
        k = QtWidgets.QMessageBox(self)
        k.setWindowTitle("Bu sayfayı nesnelere ayır")
        k.setIcon(QtWidgets.QMessageBox.Question)
        k.setText(f"Sayfa {pno + 1}'deki tüm şekiller ve resimler taşınabilir, düzenlenebilir nesnelere "
                  "çevrilecek. Yazılar da kutulara çevrilsin mi?\n\n(Geri almak için Ctrl+Z)")
        yazili = k.addButton("Şekil, resim ve yazılar", QtWidgets.QMessageBox.AcceptRole)
        yazisiz = k.addButton("Yalnız şekil ve resimler", QtWidgets.QMessageBox.AcceptRole)
        k.addButton("Vazgeç", QtWidgets.QMessageBox.RejectRole)
        exec_(k)
        if k.clickedButton() not in (yazili, yazisiz):
            return
        with self._bekle():
            n = self._nesne_islemi(lambda: C.sayfayi_ayristir(self.doc, pno, yazilar=k.clickedButton() is yazili),
                                   pno, sec=False)
        if n is not None:
            self.durum.showMessage(f"{n} nesne oluşturuldu. Seç / Taşı aracıyla düzenleyebilirsin.", 8000)

    def nesne_cogalt(self, pno, xref):
        self._nesne_islemi(lambda: N.cogalt(self.doc, pno, xref), pno)

    def nesne_one(self, pno, xref):
        self._nesne_islemi(lambda: N.one_getir(self.doc, pno, xref), pno)

    def stili_uygula(self, pno, xref):
        self.sec(pno, xref)
        aile, spec = self._secim_ailesi()
        if not aile:
            return
        st = {k: v for k, v in self.stil[aile].items() if k in spec or k in ("renk", "kalinlik", "saydam")}
        self._nesne_islemi(lambda: N.guncelle(self.doc, pno, xref, **st), pno)

    def akilli_sil(self):
        if self.secim:
            self.nesne_sil(*self.secim)
        elif self.doc is not None:
            self.sayfa_sil(self.secili_sayfalar())

    def nesne_duzenle(self, pno, xref):
        spec = N.spec_oku(self.doc, xref)
        if spec is None:
            sayfa = self.doc[pno]
            a = N.annot_bul(sayfa, xref)
            if a is not None and a.type[0] == pymupdf.PDF_ANNOT_TEXT:
                metin, ok = QtWidgets.QInputDialog.getMultiLineText(self, "Not", "Not:", a.info.get("content", ""))
                if ok:
                    def fn(pg):
                        x = N.annot_bul(pg, xref)
                        x.set_info(content=metin)
                        x.update()
                    self.duzenle(fn, pno)
            return
        if spec["tur"] == "not":
            metin, ok = QtWidgets.QInputDialog.getMultiLineText(self, "Not", "Not:", spec.get("metin", ""))
            if ok:
                self._nesne_islemi(lambda: N.guncelle(self.doc, pno, xref, metin=metin), pno)
            return
        if spec["tur"] != "metin":
            return
        G = N.gorsel_sinir(self.doc, pno, xref)
        kutu = {k: spec[k] for k in D.VARSAYILAN_KUTU if k in spec}
        d = D.MetinKutusuDiyalog(self, spec["html"], kutu, G.width, None if spec.get("oto_yukseklik") else G.height)
        if not exec_(d):
            return
        yeni, g, h = d.spec()
        html = yeni.pop("html")
        yeni.pop("tur")

        def fn():
            N.sil(self.doc, pno, xref)
            return N.metin_kutusu_ekle(self.doc, pno, pymupdf.Rect(G.x0, G.y0, G.x0 + g, G.y0 + h), html, **yeni)
        self._nesne_islemi(fn, pno)

    # --- oluşturma
    def olustur(self, pno, r, a, b, noktalar):
        arac, alt = self.arac, self.alt_arac()
        tik = r.width < 3 and r.height < 3
        if arac == "metinsec":
            if not tik:
                self.panoya(I.alan_metni(self.doc[pno], r))
            return
        if arac == "metin":
            self.olustur_metin(pno, r)
            return
        if arac == "duzenle":
            if not tik:
                self.mevcut_metni_duzenle(pno, r)
                return
            xr = N.noktadaki(self.doc, pno, a, tolerans=4)
            if xr is not None and (N.spec_oku(self.doc, xr) or {}).get("tur") == "metin":
                self.sec(pno, xr)
                self.nesne_duzenle(pno, xr)  # Pedefe'nin kendi metin kutusu
                return
            for o in C.ogeler(self.doc[pno]):
                if o["tur"] == "yazi" and N.gorselden(self.doc[pno], a) in o["u"] + (-3, -3, 3, 3):
                    self.mevcut_metni_duzenle(pno, C.gorsel_kutu(self.doc[pno], dict(o, u=o["blok"])))
                    return
            self.durum.showMessage("Burada düzenlenecek yazı yok. Yazının tam üstüne tıkla ya da çevresine alan çiz.",
                                   6000)
            return
        if arac == "beyaz":
            if not tik:
                self.duzenle(lambda pg: I.beyazlat(pg, r), pno)
            return
        if arac == "resim":
            yol, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Resim seç", self._son_klasor(), "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
            if yol:
                with open(yol, "rb") as f:
                    self._resim_yerlestir(pno, r, a, f.read(), 220)
            return
        if arac == "imza":
            if self.imza_veri:
                self._resim_yerlestir(pno, r, a, self.imza_veri, 160)
            return
        st = self.stil.get(self.stil_ailesi(), {})
        if arac == "kalem":
            pts = [(p.x, p.y) for p in noktalar]
            if len(pts) > 1:
                self._nesne_islemi(lambda: N.kalem_ekle(self.doc, pno, [pts], renk=st["renk"],
                                                        kalinlik=st["kalinlik"], saydam=st["saydam"]), pno, sec=False)
            return
        if arac == "fosforlu":
            if alt == "serbest":
                pts = [(p.x, p.y) for p in noktalar]
                if len(pts) > 1:
                    self._nesne_islemi(lambda: N.kalem_ekle(self.doc, pno, [pts], renk=st["renk"],
                                                            kalinlik=st["kalinlik"], saydam=st["saydam"],
                                                            fosforlu=True), pno, sec=False)
            elif alt == "alan":
                if not tik:
                    self._nesne_islemi(lambda: N.sekil_ekle(self.doc, pno, "dikdortgen", r, renk=st["renk"],
                                                            dolgu=st["renk"], kalinlik=0, saydam=st["saydam"],
                                                            fosforlu=True), pno, sec=False)
            elif not tik:
                saydam = st["saydam"] if alt == "vurgu" else 1.0
                self._nesne_islemi(lambda: N.isaretle(self.doc, pno, alt, r, st["renk"], saydam), pno, sec=False)
            return
        if arac == "sekil":
            ortak = dict(renk=st["renk"], kalinlik=st["kalinlik"], saydam=st["saydam"])
            if alt in CIZGI_ALT:
                if tik:
                    return
                kesik = "kesikli" if alt == "kesikcizgi" and st["kesik"] == "duz" else st["kesik"]
                uc1 = uc2 = "yok"
                if alt == "ok":
                    uc1, uc2 = st["uc1"], (st["uc2"] if st["uc2"] != "yok" else "kapali")
                elif alt == "ciftok":
                    uc1 = uc2 = st["uc2"] if st["uc2"] != "yok" else "kapali"
                self._nesne_islemi(lambda: N.cizgi_ekle(self.doc, pno, a, b, kesik=kesik, uc1=uc1, uc2=uc2,
                                                        **ortak), pno)
            elif alt in ("dikdortgen", "elips") + OZEL_SEKILLER:
                if tik:
                    return
                doku = st.get("doku", "duz")
                if alt in OZEL_SEKILLER or doku != "duz":
                    self._nesne_islemi(lambda: N.sekil_ekle_ozel(
                        self.doc, pno, alt, r, renk=st["renk"], dolgu=st["dolgu"], kalinlik=st["kalinlik"],
                        kesik=st["kesik"], saydam=st["saydam"], doku=doku), pno)
                else:
                    self._nesne_islemi(lambda: N.sekil_ekle(self.doc, pno, alt, r, dolgu=st["dolgu"],
                                                            kesik=st["kesik"], **ortak), pno)
            else:
                if r.width < 8 or r.height < 8:
                    r = pymupdf.Rect(a.x - 14, a.y - 14, a.x + 14, a.y + 14)
                renk = st["renk"]
                if renk == VARSAYILAN_STIL["sekil"]["renk"]:
                    renk = {"tik": [0.18, 0.49, 0.2], "carpi": [0.78, 0.16, 0.16]}.get(alt, renk)
                ek = {"dolgu": st["dolgu"] or [1, 0.76, 0.03]} if alt == "yildiz" else {}
                k = max(st["kalinlik"], 1 if alt == "yildiz" else 3)
                self._nesne_islemi(lambda: N.isaret_ekle(self.doc, pno, alt, r, renk=renk, kalinlik=k,
                                                         saydam=st["saydam"], **ek), pno)

    def _sayfa_noktasi(self, global_konum):
        """Ekrandaki bir noktanın altındaki sayfa ve sayfa koordinatı."""
        for w in self.sayfalar:
            yerel = w.mapFromGlobal(global_konum)
            if w.isVisible() and w.rect().contains(yerel):
                return w.no, w.pt(QtCore.QPointF(yerel))
        return None

    def _gorunen_orta(self, pno):
        """Sayfanın ekranda görünen kısmının ortası (sayfa koordinatında)."""
        w = self.sayfalar[pno]
        vp = self.kaydirma.viewport()
        orta = vp.mapToGlobal(vp.rect().center())
        yerel = w.mapFromGlobal(orta)
        r = self.doc[pno].rect
        x = min(max(yerel.x() / self.zoom, 40), r.width - 40)
        y = min(max(yerel.y() / self.zoom, 40), r.height - 40)
        return pymupdf.Point(x, y)

    def gorsel_ekle(self, pno, veri, nokta=None, genislik=220):
        """Resim baytlarını sayfaya taşınabilir nesne olarak ekler (nokta: sol üst ya da orta)."""
        try:
            pix = pymupdf.Pixmap(veri)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Resim okunamadı:\n{e}")
            return None
        r = self.doc[pno].rect
        g = min(genislik, r.width * 0.8)
        h = g * pix.height / max(1, pix.width)
        if h > r.height * 0.8:
            h = r.height * 0.8
            g = h * pix.width / max(1, pix.height)
        if nokta is None:
            o = self._gorunen_orta(pno)
            nokta = pymupdf.Point(o.x - g / 2, o.y - h / 2)
        x0 = min(max(nokta.x, 0), r.width - g)
        y0 = min(max(nokta.y, 0), r.height - h)
        xr = self._nesne_islemi(lambda: N.resim_ekle(self.doc, pno, pymupdf.Rect(x0, y0, x0 + g, y0 + h), veri),
                                pno)
        if xr is not None:
            self.arac_sec("sec")
            self.durum.showMessage("Resim eklendi. Sürükleyerek taşı, köşesinden boyutlandır.", 6000)
        return xr

    def resim_ekle_menu(self):
        if self.doc is None:
            return
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Resim / görsel ekle", self._son_klasor(),
            "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp)")
        for i, y in enumerate(yollar):
            with open(y, "rb") as f:
                veri = f.read()
            nokta = None
            if i:
                o = self._gorunen_orta(self.gecerli)
                nokta = pymupdf.Point(o.x - 110 + i * 18, o.y - 80 + i * 18)
            self.gorsel_ekle(self.gecerli, veri, nokta)

    def yapistir(self):
        """Panodaki resmi ya da yazıyı geçerli sayfaya ekler."""
        if self.doc is None:
            return
        if isinstance(QtWidgets.QApplication.focusWidget(), (QtWidgets.QLineEdit, QtWidgets.QAbstractSpinBox)):
            QtWidgets.QApplication.focusWidget().paste() if hasattr(
                QtWidgets.QApplication.focusWidget(), "paste") else None
            return
        pano = QtWidgets.QApplication.clipboard()  # PySide2: QMimeData'yı bekletme, silinebiliyor
        pno = self.gecerli
        img = pano.image()
        if not img.isNull():
            tampon = QtCore.QBuffer()
            tampon.open(QtCore.QIODevice.WriteOnly)
            img.save(tampon, "PNG")
            self.gorsel_ekle(pno, bytes(tampon.data()))
            return
        urller = list(pano.mimeData().urls()) if pano.mimeData() is not None else []
        resimler = [u.toLocalFile() for u in urller
                    if u.isLocalFile() and u.toLocalFile().lower().endswith(I.RESIM_UZANTILARI)]
        if resimler:
            for y in resimler:
                with open(y, "rb") as f:
                    self.gorsel_ekle(pno, f.read())
            return
        metin = pano.text()
        if metin.strip():
            o = self._gorunen_orta(pno)
            html = N.duz_metinden_html(metin.strip())
            self._nesne_islemi(lambda: N.metin_kutusu_ekle(
                self.doc, pno, pymupdf.Rect(o.x - 130, o.y, o.x + 130, o.y + 20), html,
                oto_yukseklik=True), pno)
            self.arac_sec("sec")
            self.durum.showMessage("Yazı metin kutusu olarak eklendi. Çift tıklayarak biçimlendir.", 6000)
            return
        self.durum.showMessage("Panoda eklenecek resim ya da yazı yok.", 4000)

    def _resim_yerlestir(self, pno, r, a, veri, varsayilan_w):
        if r.width < 8 or r.height < 8:
            pix = pymupdf.Pixmap(veri)
            h = varsayilan_w * pix.height / max(1, pix.width)
            r = pymupdf.Rect(a.x, a.y, a.x + varsayilan_w, a.y + h)
        self._nesne_islemi(lambda: N.resim_ekle(self.doc, pno, r, veri), pno)
        self.arac_sec("sec")

    def olustur_metin(self, pno, r):
        sayfa_r = self.doc[pno].rect
        if r.width < 8:  # tıklama: genişlik kılavuzdan ya da varsayılan
            g = 260.0
            if self.kilavuz:
                for c in O.sutun_kutulari(sayfa_r.width, sayfa_r.height, 20, self.kilavuz, 8):
                    if c.x0 - 4 <= r.x0 <= c.x1 + 4:
                        r = pymupdf.Rect(c.x0, r.y0, c.x1, r.y0)
                        g = c.width
                        break
            g = min(g, max(40.0, sayfa_r.width - r.x0 - 10))
            r = pymupdf.Rect(r.x0, r.y0, r.x0 + g, r.y0)
            yuk = None
        else:
            yuk = r.height if r.height > 16 else None
        d = D.MetinKutusuDiyalog(self, None, None, r.width, yuk)
        if not exec_(d):
            return
        spec, g, h = d.spec()
        html = spec.pop("html")
        spec.pop("tur")
        self._nesne_islemi(lambda: N.metin_kutusu_ekle(self.doc, pno, pymupdf.Rect(r.x0, r.y0, r.x0 + g, r.y0 + h),
                                                       html, **spec), pno)
        self.arac_sec("sec")

    def mevcut_metni_duzenle(self, pno, r):
        html, sinir = N.alan_metnini_html(self.doc[pno], r)
        if html is None:
            self.hata("Bu alanda seçilebilir metin yok.\nBelge taranmış (resim) olabilir.")
            return
        d = D.MetinKutusuDiyalog(self, html, {"ic_bosluk": 1, "dolgu": None, "kenar": None, "sutun": 1},
                                 sinir.width + 24, None)
        if not exec_(d):
            return
        spec, g, h = d.spec()
        html = spec.pop("html")
        spec.pop("tur")

        def fn():
            pg = self.doc[pno]
            pg.add_redact_annot(N.gorselden(pg, sinir), fill=False)
            pg.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE,
                                graphics=getattr(pymupdf, "PDF_REDACT_LINE_ART_NONE", 0))
            if pg.rotation:  # döndürülmüş sayfada yazı özgün yönünde kalsın
                U = N.gorselden(pg, sinir)
                return N.metin_kutusu_ekle_u(self.doc, pno, pymupdf.Rect(U.x0 - 1, U.y0 - 1, U.x0 - 1 + g,
                                                                         U.y0 - 1 + h), html, rot=0, **spec)
            return N.metin_kutusu_ekle(self.doc, pno, pymupdf.Rect(sinir.x0 - 1, sinir.y0 - 1, sinir.x0 - 1 + g,
                                                                   sinir.y0 - 1 + h), html, **spec)
        self._nesne_islemi(fn, pno)
        self.arac_sec("sec")
        self.durum.showMessage("Metin artık taşınabilir bir kutu. Sürükleyerek taşı, çift tıklayarak düzenle.", 8000)

    def not_ekle(self, pno, nokta):
        metin, ok = QtWidgets.QInputDialog.getMultiLineText(self, "Not ekle", "Not:")
        if ok and metin.strip():
            self._nesne_islemi(lambda: N.not_ekle(self.doc, pno, nokta, metin), pno, sec=False)

    def panoya(self, metin):
        QtWidgets.QApplication.clipboard().setText(metin or "")
        self.durum.showMessage(f"Panoya kopyalandı ({len(metin or '')} karakter).", 4000)

    def sayfa_metni_kopyala(self):
        if self.doc is not None:
            self.panoya(self.doc[self.gecerli].get_text("text", sort=True))

    def yazi_tipi_ekle(self):
        from . import yazitipleri as Y
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Yazı tipi ekle", "", "Yazı tipleri (*.ttf *.otf)")
        eklenen = []
        for y in yollar:
            try:
                ad, tr = Y.kayit().ekle(y)
                QtGui.QFontDatabase.addApplicationFont(os.path.join(Y.kullanici_klasoru(), os.path.basename(y)))
                eklenen.append(ad + ("" if tr else " (bazı Türkçe harfler eksik!)"))
            except Exception as e:  # noqa: BLE001
                self.hata(f"Eklenemedi:\n{y}\n\n{e}")
        if eklenen:
            self.bilgi("Eklenen yazı tipleri:\n" + "\n".join(eklenen))

    # ---------- araç seçimi ----------
    def arac_sec(self, anahtar):
        if anahtar == "imza":
            d = D.ImzaDiyalog(self)
            if exec_(d) and d.veri:
                self.imza_veri = d.veri
                self.durum.showMessage("İmzanın yerini seç: tıkla ya da alan çiz.", 8000)
            else:
                anahtar = "sec"
        self.arac = anahtar
        for k, a in self.arac_eylem.items():
            a.setChecked(k == anahtar)
        imlec = {"sec": Qt.ArrowCursor, "metin": Qt.IBeamCursor, "not": Qt.PointingHandCursor,
                 "silgi": Qt.PointingHandCursor}.get(anahtar, Qt.CrossCursor)
        for w in self.sayfalar:
            w.setCursor(imlec)
            w.update()
        if anahtar not in ("sec", "kalem", "sekil", "fosforlu") and self.secim:
            self.sec(None, None)
        alt = self.alt.get(anahtar)
        ipucu = ARACLAR[anahtar][1]
        if alt:
            ipucu = (FOSFORLU_ALT if anahtar == "fosforlu" else SEKIL_ALT)[alt] + " — " + ipucu
        if anahtar != "imza":
            self.durum.showMessage(ipucu, 8000)
        self._stil_cubugu_guncelle()

    def _arac_degistir(self, k):
        """Araç düğmesine basınca açar; açıkken tekrar basınca kapatır (Seç / Taşı'ya döner)."""
        if k == self.arac and k != "sec":
            self.arac_sec("sec")
        else:
            self.arac_sec(k)

    @staticmethod
    def _balon(nesne, baslik, aciklama, kisayol=None, durum=None):
        """Fare üstüne gelince çıkan açıklama balonu (ne işe yarar, nasıl kullanılır)."""
        metin = f"<p><b>{baslik}</b><br>{aciklama}"
        if kisayol:
            metin += f"<br><i>Kısayol: {kisayol}</i>"
        metin += "</p>"
        nesne.setToolTip(metin)
        try:
            nesne.setStatusTip(durum or aciklama)
        except AttributeError:
            pass

    def alt_sec(self, arac, alt, etkinlestir=True):
        self.alt[arac] = alt
        a = self.arac_eylem[arac]
        a.setText((FOSFORLU_ALT if arac == "fosforlu" else SEKIL_ALT)[alt])
        a.setIcon(B.ikon(alt if arac == "sekil" else "fosforlu"))
        if etkinlestir:
            if self.secim:
                self.sec(None, None)
            self.arac_sec(arac)

    def kilavuz_ayarla(self, n):
        self.kilavuz = n
        for w in self.sayfalar:
            w.update()

    # ---------- görünüm ----------
    def yeniden_kur(self, koru=False):
        self.icerik_secim = None
        kay = self.kaydirma.verticalScrollBar().value() if koru else 0
        for w in self.sayfalar:
            self.dikey.removeWidget(w)
            w.hide()
            w.setParent(None)
            w.deleteLater()
        self.sayfalar = []
        self.kucukler.clear()
        self.kucuk_zamanlayici.stop()
        if self.doc is None or self.doc.page_count == 0:
            self.bos_ekran.show()
            self._durum_guncelle()
            self._stil_cubugu_guncelle()
            return
        self.bos_ekran.hide()
        for i in range(self.doc.page_count):
            w = SayfaWidget(self, i)
            self.dikey.addWidget(w, 0, Qt.AlignHCenter)
            self.sayfalar.append(w)
            it = QtWidgets.QListWidgetItem(f"{i + 1}")
            it.setData(Qt.UserRole, i)
            it.setTextAlignment(Qt.AlignHCenter)
            r = self.doc[i].rect
            bos = QtGui.QPixmap(QtCore.QSize(120, int(120 * r.height / max(r.width, 1))))
            bos.fill(QtGui.QColor("#eeeeee"))
            it.setIcon(QtGui.QIcon(bos))
            self.kucukler.addItem(it)
        self._kucuk_sira = list(range(self.doc.page_count))
        self.kucuk_zamanlayici.start()
        self.sayfa_kutu.blockSignals(True)
        self.sayfa_kutu.setMaximum(self.doc.page_count)
        self.sayfa_kutu.blockSignals(False)
        if self.arac == "imza":
            self.arac = "sec"
        self.arac_sec(self.arac)
        self._durum_guncelle()
        QtCore.QTimer.singleShot(0, lambda: self._kaydirma_ayarla(koru, kay))

    def _kaydirma_ayarla(self, koru, kay):
        if koru:
            self.kaydirma.verticalScrollBar().setValue(kay)
            if not self._gorunur_mu(self.gecerli):
                self.sayfaya_git(self.gecerli)
        self.gorunenleri_ciz()
        self._kucuk_vurgula()

    def _gorunur_mu(self, no):
        if not (0 <= no < len(self.sayfalar)):
            return False
        w = self.sayfalar[no]
        ust = self.kaydirma.verticalScrollBar().value()
        return w.y() + w.height() > ust and w.y() < ust + self.kaydirma.viewport().height()

    def _kucuk_resim_parti(self):
        if self.doc is None or not self._kucuk_sira:
            self.kucuk_zamanlayici.stop()
            return
        for _ in range(6):
            if not self._kucuk_sira:
                break
            i = self._kucuk_sira.pop(0)
            if i >= self.kucukler.count() or i >= self.doc.page_count:
                continue
            m = pymupdf.Matrix(KUCUK_RESIM_OLCEK * 1.2, KUCUK_RESIM_OLCEK * 1.2)
            pix = self.doc[i].get_pixmap(matrix=m, alpha=False)
            self.kucukler.item(i).setIcon(QtGui.QIcon(QtGui.QPixmap.fromImage(pixmap_to_qimage(pix))))

    def sayfa_yenile(self, no):
        if 0 <= no < len(self.sayfalar):
            self.sayfalar[no].icerik_listesi = None
            self.sayfalar[no].uzerindeki = None
            self.sayfalar[no].resim = None
            self.sayfalar[no].ciz()
            self.sayfalar[no].update()
            if no not in self._kucuk_sira:
                self._kucuk_sira.insert(0, no)
                self.kucuk_zamanlayici.start()
        self._durum_guncelle()

    def _kaydirildi(self):
        self.cizim_zamanlayici.start()
        if not self.sayfalar:
            return
        orta = self.kaydirma.verticalScrollBar().value() + self.kaydirma.viewport().height() // 3
        for w in self.sayfalar:
            if w.y() + w.height() + 6 >= orta:
                if w.no != self.gecerli:
                    self.gecerli = w.no
                    self._durum_guncelle()
                    self._kucuk_vurgula()
                break

    def gorunenleri_ciz(self):
        if not self.sayfalar:
            return
        ust = self.kaydirma.verticalScrollBar().value() - 300
        alt = ust + self.kaydirma.viewport().height() + 600
        for w in self.sayfalar:
            if w.y() + w.height() >= ust and w.y() <= alt:
                if w.resim is None:
                    w.ciz()
                    w.update()
            elif w.resim is not None and abs(w.no - self.gecerli) > 8:
                w.resim = None

    def zoom_ayarla(self, z):
        if self.doc is None:
            return
        z = max(0.1, min(8.0, z))
        sb = self.kaydirma.verticalScrollBar()
        oran = sb.value() / max(1, sb.maximum()) if sb.maximum() else 0
        self.zoom = z
        for w in self.sayfalar:
            w.boyut_ayarla()
        self.icerik.adjustSize()
        QtCore.QTimer.singleShot(0, lambda: (sb.setValue(int(oran * sb.maximum())), self.gorunenleri_ciz()))
        self._durum_guncelle()

    def genislige_sigdir(self):
        if self.doc is None:
            return
        g = self.kaydirma.viewport().width() - 40
        w = max(self.doc[i].rect.width for i in range(min(self.doc.page_count, 20)))
        self.zoom_ayarla(g / w)

    def sayfaya_sigdir(self):
        if self.doc is None:
            return
        r = self.doc[self.gecerli].rect
        vp = self.kaydirma.viewport()
        self.zoom_ayarla(min((vp.width() - 40) / r.width, (vp.height() - 30) / r.height))
        QtCore.QTimer.singleShot(10, lambda: self.sayfaya_git(self.gecerli))

    def _zoom_kutudan(self, *_):
        t = self.zoom_kutu.currentText().strip().lower()
        if t.startswith("gen"):
            self.genislige_sigdir()
        elif t.startswith("say"):
            self.sayfaya_sigdir()
        else:
            try:
                self.zoom_ayarla(float(t.replace("%", "").replace(",", ".")) / 100)
            except ValueError:
                pass

    def tam_ekran(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def sayfaya_git(self, no, y=None):
        if self.doc is None or not self.sayfalar:
            return
        no = max(0, min(no, len(self.sayfalar) - 1))
        w = self.sayfalar[no]
        hedef = w.y() - 8 if y is None else w.y() + int(y * self.zoom) - 120
        self.kaydirma.verticalScrollBar().setValue(max(0, hedef))
        self.gecerli = no
        self._durum_guncelle()
        self._kucuk_vurgula()

    def gecerli_sayfa_ayarla(self, no):
        self.gecerli = no
        self._durum_guncelle()
        self._kucuk_vurgula()

    def _kucuk_vurgula(self):
        if 0 <= self.gecerli < self.kucukler.count():
            self.kucukler.blockSignals(True)
            if len(self.kucukler.selectedItems()) <= 1:
                self.kucukler.setCurrentRow(self.gecerli)
            self.kucukler.scrollToItem(self.kucukler.item(self.gecerli))
            self.kucukler.blockSignals(False)

    def _kucuk_secildi(self, satir):
        if satir >= 0 and len(self.kucukler.selectedItems()) <= 1:
            self.sayfaya_git(satir)

    def _kucuk_siralandi(self):
        sira = [self.kucukler.item(i).data(Qt.UserRole) for i in range(self.kucukler.count())]
        if sira == list(range(len(sira))):
            return
        self.belge_duzenle(lambda d: I.yeniden_sirala(d, sira))

    def _kucuk_menu(self, pos):
        if self.doc is None:
            return
        menu = QtWidgets.QMenu(self)
        self._menu_doldur(menu, (self.a_sag, self.a_sol, self.a_sayfa_sil, None, self.a_ayikla, None,
                                 self.a_bos, self.a_pdf_ekle, self.a_resim_sayfa))
        exec_(menu, self.kucukler.mapToGlobal(pos))

    def secili_sayfalar(self):
        if self.doc is None:
            return []
        s = sorted(self.kucukler.row(it) for it in self.kucukler.selectedItems())
        return s or [self.gecerli]

    def _durum_guncelle(self):
        var = self.doc is not None
        for a in (self.a_kaydet, self.a_farkli, self.a_duz, self.a_sifreli, self.a_kucult, self.a_yazdir,
                  self.a_kapat, self.a_sag, self.a_sol, self.a_sayfa_sil, self.a_ayikla, self.a_word,
                  self.a_aralik_ayikla, self.a_bos, self.a_pdf_ekle, self.a_resim_sayfa, self.a_sil,
                  self.a_bol, self.a_resme, self.a_metin_aktar, self.a_bilgi, self.a_kopyala,
                  self.a_resim_ekle, self.a_yapistir, self.a_eimza, self.a_dogrula, self.a_yak, self.a_uzak, self.a_genislik, self.a_sayfa, self.a_gercek):
            a.setEnabled(var)
        self.a_geri.setEnabled(bool(self.geri))
        self.a_ileri.setEnabled(bool(self.ileri))
        ad = os.path.basename(self.yol) if self.yol else ("Adsız" if var else "")
        yildiz = " *" if self.degisti else ""
        self.setWindowTitle(f"{ad}{yildiz} — {UYGULAMA}" if var else UYGULAMA)
        if var:
            n = self.doc.page_count
            self.sayfa_kutu.blockSignals(True)
            self.sayfa_kutu.setValue(self.gecerli + 1)
            self.sayfa_kutu.blockSignals(False)
            self.sayfa_toplam.setText(f" / {n} ")
            self.zoom_kutu.setEditText(f"%{round(self.zoom * 100)}")
            r = self.doc[min(self.gecerli, n - 1)].rect if n else pymupdf.Rect()
            self.durum_etiket.setText(f"Sayfa {self.gecerli + 1}/{n}  ·  {r.width * 25.4 / 72:.0f}×"
                                      f"{r.height * 25.4 / 72:.0f} mm  ·  %{round(self.zoom * 100)}")
        else:
            self.sayfa_toplam.setText(" / 0 ")
            self.durum_etiket.setText("")

    # ---------- arama ----------
    def aktif_sonuc(self):
        if 0 <= self.arama_indeks < len(self.arama_sonuclari):
            return self.arama_sonuclari[self.arama_indeks]
        return None

    def ara(self, yon):
        if self.doc is None:
            return
        metin = self.arama.text().strip()
        if not metin:
            self.arama_sonuclari = []
            self._tum_sayfalar_guncelle()
            return
        if metin != self.arama_metni:
            self.arama_metni = metin
            with self._bekle():
                self.arama_sonuclari = []
                for i in range(self.doc.page_count):
                    page = self.doc[i]
                    m = page.rotation_matrix
                    for r in page.search_for(metin):
                        self.arama_sonuclari.append((i, (r * m).normalize()))
            self.arama_indeks = -1
            for k, (i, _) in enumerate(self.arama_sonuclari):
                if i >= self.gecerli:
                    self.arama_indeks = k - 1 if yon > 0 else k
                    break
        if not self.arama_sonuclari:
            self.durum.showMessage(f"'{metin}' bulunamadı.", 5000)
            self._tum_sayfalar_guncelle()
            return
        self.arama_indeks = (self.arama_indeks + yon) % len(self.arama_sonuclari)
        no, r = self.arama_sonuclari[self.arama_indeks]
        self.sayfaya_git(no, r.y0)
        self.durum.showMessage(f"'{metin}': {self.arama_indeks + 1} / {len(self.arama_sonuclari)} sonuç", 8000)
        self._tum_sayfalar_guncelle()

    def _tum_sayfalar_guncelle(self):
        for w in self.sayfalar:
            w.update()

    # ---------- sayfa işlemleri ----------
    def sayfa_dondur(self, sayfalar, aci):
        if self.doc is None or not sayfalar:
            return
        self.belge_duzenle(lambda d: I.dondur(d, sayfalar, aci))
        for s in sayfalar:
            if 0 <= s < self.kucukler.count():
                self.kucukler.item(s).setSelected(True)

    def sayfa_sil(self, sayfalar):
        if self.doc is None or not sayfalar:
            return
        if len(sayfalar) >= self.doc.page_count:
            self.hata("Tüm sayfalar silinemez; en az bir sayfa kalmalı.")
            return
        if not self.evet_mi(f"{len(sayfalar)} sayfa silinsin mi? (Geri al: Ctrl+Z)"):
            return
        self.belge_duzenle(lambda d: I.sil(d, sayfalar), sayfa=min(sayfalar))

    def sayfa_ayikla(self):
        if self.doc is None:
            return
        sayfalar = self.secili_sayfalar()
        yol = self._kaydet_yolu_sor("Seçili sayfaları kaydet",
                                    f"_sayfa{sayfalar[0] + 1}" if len(sayfalar) == 1 else "_secim")
        if not yol:
            return
        try:
            I.sayfalari_ayikla(self.doc, sayfalar, yol)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Kaydedilemedi:\n{e}")
            return
        self.bilgi(f"{len(sayfalar)} sayfa kaydedildi:\n{yol}", ac=yol)

    def aralik_ayikla(self):
        if self.doc is None:
            return
        t, ok = QtWidgets.QInputDialog.getText(
            self, "Sayfa aralığı ayıkla",
            f"Sayfalar (örnek: 1-3, 7, 10-). Belge {self.doc.page_count} sayfa.\nHepsi tek PDF'de birleşir:")
        if not ok or not t.strip():
            return
        try:
            sayfalar = I.duz_liste(I.aralik_coz(t, self.doc.page_count))
        except I.AralikHatasi as e:
            self.hata(str(e))
            return
        yol = self._kaydet_yolu_sor("Ayıklanan sayfaları kaydet", "_ayiklanan")
        if yol:
            I.sayfalari_ayikla(self.doc, sayfalar, yol)
            self.bilgi(f"{len(sayfalar)} sayfa kaydedildi:\n{yol}", ac=yol)

    def bos_sayfa(self):
        if self.doc is None:
            return
        k = self.gecerli + 1
        self.belge_duzenle(lambda d: I.bos_sayfa_ekle(d, k, self.gecerli), sayfa=k)

    def pdf_ekle(self):
        if self.doc is None:
            return
        yol, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Eklenecek PDF", self._son_klasor(),
                                                       "PDF dosyaları (*.pdf)")
        if yol:
            k = self.gecerli + 1
            self.belge_duzenle(lambda d: I.sayfa_ekle_pdf(d, yol, k), sayfa=k)

    def resim_sayfa_ekle(self):
        if self.doc is None:
            return
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Resimler", self._son_klasor(), "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not yollar:
            return
        k = self.gecerli + 1

        def ekle(d):
            for i, y in enumerate(yollar):
                with pymupdf.open(y) as img:
                    d.insert_pdf(pymupdf.open("pdf", img.convert_to_pdf()), start_at=k + i)
        self.belge_duzenle(ekle, sayfa=k)

    # ---------- araçlar menüsü ----------
    def birlestir(self):
        d = D.BirlestirDiyalog(self, [self.yol] if self.yol and not self.degisti else None)
        if exec_(d):
            self._birlestir_calistir(d)

    def _birlestir_calistir(self, d):
        yollar = d.yollar()
        if len(yollar) < 2:
            self.hata("Birleştirmek için en az iki dosya ekle.")
            return
        cikti, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Birleşik PDF'yi kaydet", os.path.join(os.path.dirname(yollar[0]), "birlesik.pdf"),
            "PDF dosyaları (*.pdf)")
        if not cikti:
            return
        if not cikti.lower().endswith(".pdf"):
            cikti += ".pdf"
        with self._bekle():
            try:
                n = I.birlestir(yollar, cikti)
            except Exception as e:  # noqa: BLE001
                self.hata(f"Birleştirilemedi:\n{e}")
                return
        if d.ac_kutu.isChecked():
            self.ac(cikti)
        self.durum.showMessage(f"{len(yollar)} dosya birleşti, {n} sayfa: {cikti}", 8000)

    def bol(self):
        if self.doc is None:
            return
        d = D.BolDiyalog(self, self.doc.page_count)
        if not exec_(d):
            return
        try:
            gruplar = d.gruplar()
        except I.AralikHatasi as e:
            self.hata(str(e))
            return
        klasor = QtWidgets.QFileDialog.getExistingDirectory(self, "Klasör seç", self._son_klasor())
        if not klasor:
            return
        ad = os.path.splitext(os.path.basename(self.yol or "belge"))[0]
        with self._bekle():
            yollar = I.bol(self.doc, klasor, ad, gruplar)
        self.bilgi(f"{len(yollar)} dosya oluşturuldu:\n{klasor}", klasor=klasor)

    def resme_cevir(self):
        if self.doc is None:
            return
        d = D.ResimeDiyalog(self, self.doc.page_count)
        if not exec_(d):
            return
        try:
            sayfalar = I.duz_liste(I.aralik_coz(d.aralik.text(), self.doc.page_count))
        except I.AralikHatasi as e:
            self.hata(str(e))
            return
        klasor = QtWidgets.QFileDialog.getExistingDirectory(self, "Klasör seç", self._son_klasor())
        if not klasor:
            return
        ad = os.path.splitext(os.path.basename(self.yol or "belge"))[0]
        with self._bekle():
            yollar = I.pdf_to_resim(self.doc, sayfalar, klasor, ad, d.dpi.value(), d.bicim.currentText())
        self.bilgi(f"{len(yollar)} resim kaydedildi:\n{klasor}", klasor=klasor)

    def resimden_pdf(self, yollar=None):
        if not yollar:
            yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
                self, "Resimleri seç (sırayla)", self._son_klasor(),
                "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not yollar:
            return
        a4 = self.evet_mi("Sayfalar A4 boyutunda olsun mu?\n(Hayır: her sayfa resim boyutunda olur)")
        cikti, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "PDF'yi kaydet", os.path.join(os.path.dirname(yollar[0]), "resimler.pdf"), "PDF dosyaları (*.pdf)")
        if not cikti:
            return
        if not cikti.lower().endswith(".pdf"):
            cikti += ".pdf"
        with self._bekle():
            try:
                I.resim_to_pdf(yollar, cikti, a4)
            except Exception as e:  # noqa: BLE001
                self.hata(f"PDF yapılamadı:\n{e}")
                return
        self.ac(cikti)

    def metin_aktar(self):
        if self.doc is None:
            return
        yol = self._kaydet_yolu_sor("Metni kaydet", "", "txt", "Metin dosyası (*.txt)")
        if not yol:
            return
        I.metni_disa_aktar(self.doc, yol)
        bos = all(not self.doc[i].get_text().strip() for i in range(min(5, self.doc.page_count)))
        ek = "\n\nNot: Sayfalarda metin bulunamadı; belge taranmış (resim) olabilir." if bos else ""
        self.bilgi(f"Metin kaydedildi:\n{yol}{ek}", dosya=yol)

    def belge_bilgisi(self):
        if self.doc is None:
            return
        md = self.doc.metadata or {}
        boyut = len(self.doc.tobytes()) / 1048576
        nesne = sum(1 for p in self.doc for a in (p.annots() or []) if N.spec_oku(self.doc, a.xref))
        satirlar = [
            f"<b>Dosya:</b> {self.yol or 'Adsız'}", f"<b>Sayfa:</b> {self.doc.page_count}",
            f"<b>Boyut (yaklaşık):</b> {boyut:.2f} MB", f"<b>Eklenen nesne:</b> {nesne}",
            f"<b>Başlık:</b> {md.get('title') or '-'}", f"<b>Yazar:</b> {md.get('author') or '-'}",
            f"<b>Oluşturan:</b> {md.get('creator') or '-'}", f"<b>Üretici:</b> {md.get('producer') or '-'}",
            f"<b>Biçim:</b> {md.get('format') or '-'}",
            f"<b>Şifreli:</b> {'Evet' if md.get('encryption') else 'Hayır'}"]
        self.bilgi("<br>".join(satirlar), baslik="Belge bilgileri")

    def kisayollar(self):
        satirlar = [("Ctrl+N", "Yeni PDF", "Ctrl+O", "Aç"), ("Ctrl+S", "Kaydet", "Ctrl+P", "Yazdır"),
                    ("Ctrl+Z / Y", "Geri al / yinele", "Ctrl+F, F3", "Ara"),
                    ("V", "Seç / taşı", "T", "Metin kutusu"), ("H", "Fosforlu kalem", "P", "Kalem"),
                    ("S", "Şekiller", "E", "Silgi"), ("Del", "Seçili nesneyi sil", "Ctrl+D", "Çoğalt"),
                    ("Oklar", "Nesneyi kaydır (Shift: 10 pt)", "Esc", "Seçimi bırak"),
                    ("Shift", "Düz çizgi / kare / daire", "Çift tık", "Metni düzenle"),
                    ("Ctrl+M", "Birleştir", "Ctrl+E", "Sayfa ayıkla"),
                    ("Ctrl+R / L", "Sayfayı döndür", "Ctrl+tekerlek", "Yakınlaştır"),
                    ("Ctrl+Shift+W", "Word'e aktar", "F11", "Tam ekran")]
        html = "<table cellpadding=3>" + "".join(
            f"<tr><td><b>{a}</b></td><td>{b}</td><td>&nbsp;&nbsp;<b>{c}</b></td><td>{d}</td></tr>"
            for a, b, c, d in satirlar) + "</table>"
        self.bilgi(html, baslik="Kısayollar")

    def hakkinda(self):
        self.bilgi(f"<b>{UYGULAMA}</b> {__version__}<br><br>"
                   "PDF okuma, düzenleme, oluşturma, birleştirme, bölme, ayıklama ve Word'e aktarma aracı.<br>"
                   f"PyMuPDF {pymupdf.VersionBind} · Qt {QtCore.qVersion()}<br><br>"
                   "Programla gelen yazı tipleri SIL Open Font License, Apache ve Ubuntu Font License "
                   "ile dağıtılır.", baslik="Hakkında")

    # ---------- yardımcılar ----------
    def hata(self, metin):
        if getattr(self, "_oztest", False):  # derleme öz testi: pencere açma, yaz
            _yaz("HATA PENCERESI:", metin)
            self._oztest_hatalari.append(metin)
            return
        k = QtWidgets.QMessageBox(self)
        k.setIcon(QtWidgets.QMessageBox.Warning)
        k.setWindowTitle(UYGULAMA)
        k.setText(metin)
        k.addButton("Tamam", QtWidgets.QMessageBox.AcceptRole)
        exec_(k)

    def evet_mi(self, metin):
        k = QtWidgets.QMessageBox(self)
        k.setIcon(QtWidgets.QMessageBox.Question)
        k.setWindowTitle(UYGULAMA)
        k.setText(metin)
        evet = k.addButton("Evet", QtWidgets.QMessageBox.YesRole)
        k.addButton("Hayır", QtWidgets.QMessageBox.NoRole)
        exec_(k)
        return k.clickedButton() is evet

    def bilgi(self, metin, ac=None, klasor=None, dosya=None, baslik=UYGULAMA):
        if getattr(self, "_oztest", False):
            _yaz("BILGI:", metin)
            return
        k = QtWidgets.QMessageBox(self)
        k.setWindowTitle(baslik)
        k.setText(metin)
        k.setIcon(QtWidgets.QMessageBox.Information)
        ac_btn = k.addButton("Aç", QtWidgets.QMessageBox.ActionRole) if (ac or dosya) else None
        kl_btn = k.addButton("Klasörü aç", QtWidgets.QMessageBox.ActionRole) if (klasor or ac or dosya) else None
        k.addButton("Tamam", QtWidgets.QMessageBox.AcceptRole)
        exec_(k)
        if ac_btn is not None and k.clickedButton() is ac_btn:
            if ac:
                self.ac(ac)
            else:
                QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(dosya))
        elif kl_btn is not None and k.clickedButton() is kl_btn:
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(klasor or os.path.dirname(ac or dosya)))

    class _Bekleme:
        def __enter__(self):
            QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
            QtWidgets.QApplication.processEvents()

        def __exit__(self, *a):
            QtWidgets.QApplication.restoreOverrideCursor()

    def _bekle(self):
        return self._Bekleme()


def _turkce_ceviri(app):
    """Qt'nin kendi düğme ve menülerini (Tamam, İptal, Kes, Kopyala…) Türkçeleştirir."""
    QtCore.QLocale.setDefault(QtCore.QLocale(QtCore.QLocale.Turkish, QtCore.QLocale.Turkey))
    if getattr(app, "_ceviriler", None):
        return True
    yollar = []
    taban = getattr(sys, "_MEIPASS", None)
    if taban:
        for alt in ("PySide2/translations", "PySide2/Qt/translations", "PySide6/translations",
                    "PySide6/Qt/translations", "translations"):
            yollar.append(os.path.join(taban, alt))
    try:
        yollar.append(QtCore.QLibraryInfo.location(QtCore.QLibraryInfo.TranslationsPath))
    except (AttributeError, TypeError):
        try:
            yollar.append(QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.TranslationsPath))
        except Exception:  # noqa: BLE001
            pass
    app._ceviriler = []
    for ad in ("qtbase_tr", "qt_tr"):
        for y in yollar:
            t = QtCore.QTranslator(app)
            if y and os.path.isdir(y) and t.load(ad, y):
                app.installTranslator(t)
                app._ceviriler.append(t)
                break
    return bool(app._ceviriler)


def _yaz(*parcalar):
    """Konsola güvenle yazar: kodlama hatası ya da kapalı çıktı programı asla düşürmez."""
    metin = " ".join(str(x) for x in parcalar)
    try:
        print(metin, flush=True)
    except Exception:  # noqa: BLE001
        try:
            print(metin.encode("ascii", "backslashreplace").decode("ascii"), flush=True)
        except Exception:  # noqa: BLE001
            pass


def _hata_kanca_kur(app):
    """Yakalanmamış her hata bir iletişim kutusunda gösterilir ve günlüğe yazılır
    (pencereli programda hatalar aksi halde sessizce kaybolur)."""
    import traceback
    import time
    ayar_klasoru = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Pedefe")
    gosterilen = {"son": 0.0}

    def kanca(tip, deger, tb):
        metin = "".join(traceback.format_exception(tip, deger, tb))
        try:
            os.makedirs(ayar_klasoru, exist_ok=True)
            with open(os.path.join(ayar_klasoru, "hata_gunlugu.txt"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S") + "\n" + metin + "\n")
        except OSError:
            pass
        _yaz(metin)
        if time.time() - gosterilen["son"] < 3:  # arka arkaya aynı hata yağmuru olmasın
            return
        gosterilen["son"] = time.time()
        try:
            k = QtWidgets.QMessageBox()
            k.setIcon(QtWidgets.QMessageBox.Warning)
            k.setWindowTitle(UYGULAMA)
            k.setText("Beklenmeyen bir hata oluştu. İşlem yapılamadı; çalışman bozulmadı.")
            k.setInformativeText(f"{tip.__name__}: {deger}\n\nAyrıntı: {os.path.join(ayar_klasoru, 'hata_gunlugu.txt')}")
            k.setDetailedText(metin)
            k.addButton("Tamam", QtWidgets.QMessageBox.AcceptRole)
            exec_(k)
        except Exception:  # noqa: BLE001
            pass
    sys.excepthook = kanca


def _adim_yaz(ad):
    f = getattr(calistir, "_izleme", None)
    if f:
        f.write(f"ADIM: {ad}\n")
        f.flush()


def calistir(argv=None):
    argv = list(sys.argv if argv is None else argv)
    izleme = os.environ.get("OZTEST_IZLEME")
    for akis in (sys.stdout, sys.stderr):  # yönlendirilmiş çıktıda Türkçe harfler için
        try:
            akis.reconfigure(encoding="utf-8", errors="backslashreplace")
        except Exception:  # noqa: BLE001
            pass
    if "--oztest" in argv:  # yakalanmamış hata pencere açmasın (derleme makinesinde sonsuza dek bekler)
        import traceback

        def _kanca(tip, deger, tb):
            metin = "".join(traceback.format_exception(tip, deger, tb))
            try:
                _yaz("OZTEST HATA (yakalanmamış):\n" + metin)
                _adim_yaz("YAKALANMAMIŞ HATA\n" + metin)
            finally:
                os._exit(1)
        sys.excepthook = _kanca
    if "--oztest" in argv and izleme:  # takılırsa 100 sn sonra nerede olduğunu yaz ve çık
        import faulthandler
        calistir._izleme = open(izleme, "w", buffering=1, encoding="utf-8")
        calistir._izleme.write("ADIM: başlatıldı\n")
        faulthandler.enable(file=calistir._izleme)  # yerel çökme (access violation) dökümü
        faulthandler.dump_traceback_later(100, exit=True, file=calistir._izleme)
    if hasattr(Qt, "AA_EnableHighDpiScaling"):
        try:
            QtWidgets.QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
            QtWidgets.QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
        except Exception:  # noqa: BLE001
            pass
    app = QtWidgets.QApplication(argv)
    app.setApplicationName(UYGULAMA)
    app.setStyle("Fusion")
    app.setWindowIcon(ikon_olustur())
    if "--oztest" not in argv:
        _hata_kanca_kur(app)
    _adim_yaz("uygulama oluştu")
    _turkce_ceviri(app)
    _adim_yaz("çeviri yüklendi")
    D.qt_yazitiplerini_yukle()
    _adim_yaz("yazı tipleri yüklendi")
    p = AnaPencere()
    _adim_yaz("pencere oluştu")
    geo = p._ayarlar().value("pencere")
    if geo is not None:
        p.restoreGeometry(geo)
    if "--oztest" in argv:
        _adim_yaz("öz test başlıyor")
        sonuc = _oztest(app, p)
        _adim_yaz(f"öz test bitti (kod {sonuc})")
        return sonuc
    p.show()
    dosyalar = [a for a in argv[1:] if not a.startswith("-") and os.path.isfile(a)]
    if dosyalar:
        QtCore.QTimer.singleShot(0, lambda: p.ac(dosyalar[0]))
    return exec_(app)


def _oztest(app, p):
    """Paketlenmiş exe'nin eksiksiz olduğunu denetler (derleme sırasında)."""
    import traceback
    try:
        return _oztest_calistir(app, p)
    except BaseException:  # noqa: BLE001
        metin = traceback.format_exc()
        _yaz("OZTEST HATA: beklenmeyen istisna\n" + metin)
        _adim_yaz("İSTİSNA\n" + metin)
        return 1


def _oztest_calistir(app, p):
    import tempfile
    from . import yazitipleri as Y
    klasor = tempfile.mkdtemp()
    hatalar = []
    p._oztest = True
    p._oztest_hatalari = hatalar

    def adim(ad):
        _yaz("ADIM:", ad)
        _adim_yaz(ad)

    def dene(ad, kosul):
        adim(ad)
        if not kosul:
            hatalar.append(ad)

    adim("başlangıç")
    d = pymupdf.open()
    for i in range(3):
        d.new_page().insert_text((72, 100), f"Sayfa {i + 1} merhaba dunya")
    yol = os.path.join(klasor, "deneme.pdf")
    d.save(yol)
    p.show()
    p.ac(yol)
    app.processEvents()
    p.gorunenleri_ciz()
    dene("çizim", p.sayfalar[0].resim is not None)
    dene("Türkçe Qt çevirisi", _turkce_ceviri(app))
    dene("yazı tipleri", len(Y.kayit().aileler) >= 10)
    html = N.duz_metinden_html("Türkçe ğüşıöç İĞ", "Andika", 14, (0.8, 0, 0), italik=True, alti=True)
    xr = p._nesne_islemi(lambda: N.metin_kutusu_ekle(p.doc, 0, pymupdf.Rect(72, 200, 300, 220), html,
                                                     oto_yukseklik=True, dolgu=[1, 1, 0.7]), 0)
    dene("metin kutusu", xr is not None)
    if xr is not None:
        p.nesne_tasi(0, xr, 30, 40)
        dene("taşıma", p.secim and N.gorsel_sinir(p.doc, 0, p.secim[1]).x0 > 100)
    p._nesne_islemi(lambda: N.cizgi_ekle(p.doc, 0, (50, 400), (300, 450), uc2="kapali", kesik="kesikli",
                                         renk=[0, 0, 1], kalinlik=3), 0)
    p._nesne_islemi(lambda: N.isaretle(p.doc, 0, "vurgu", pymupdf.Rect(60, 80, 300, 110), [1, 1, 0]), 0)
    p.sayfa_dondur([1], 90)
    dene("döndürme", p.doc[1].rotation == 90)
    for bicim, yontem in (("docx", "metin"), ("doc", "metin"), ("docx", "gorsel")):
        cikti = os.path.join(klasor, f"w_{yontem}.{bicim}")
        try:
            disaaktar.aktar(p.doc, cikti, bicim, yontem)
            dene(f"word {bicim} {yontem}", os.path.getsize(cikti) > 300)
        except Exception as e:  # noqa: BLE001
            hatalar.append(f"word {bicim} {yontem}: {e}")
    yeni = O.yeni_pdf("A4", False, 1, 20, 2, 8, "kesikli", "cizgili", 8, ["Ad Soyad", "Sınıf"],
                      N.duz_metinden_html("Sütun metni " * 200, "Lato", 11))
    dene("yeni pdf", yeni.page_count >= 1)
    # PDF'nin kendi nesneleri: tanı, çevir, taşı, doku, şekil, kilit
    adim("PDF'nin kendi nesn")

    d2 = pymupdf.open()
    sy = d2.new_page()
    sy.draw_rect((50, 50, 250, 150), color=(1, 0, 0), fill=(1, 1, 0), width=3)
    sy.draw_circle((400, 100), 40, color=(0, 0, 1), width=2)
    p.doc.insert_pdf(d2)
    son = p.doc.page_count - 1
    p.yeniden_kur()
    app.processEvents()
    o = C.noktadaki(p.doc[son], (420, 62))
    dene("nesne tanıma", o is not None and o["tur"] == "cizim")
    if o is not None:
        xr = p.icerik_cevir(son, o)
        dene("nesneye çevirme", xr is not None)
        if xr is not None:
            p.nesne_tasi(son, xr, 0, 100)
            p._stil_degisti("doku", "capraz")
            p.nesne_sekil(son, p.secim[1], "yildiz")
            p.nesne_kilitle(son, p.secim[1], True)
            dene("kilit", N.kilitli_mi(p.doc, son, p.secim[1]))
    # filigran
    adim('filigran')
    from . import filigran, wordpdf
    try:
        filigran.metin_filigrani_ekle(p.doc, "GİZLİ ÖĞRETMEN", aci=45)
        dene("filigran ekle", any(a["id"] == "pedefe" for a in filigran.filigran_bul(p.doc)))
        dene("filigran kaldır", filigran.pedefe_filigranlari_kaldir(p.doc) > 0)
    except Exception as e:  # noqa: BLE001
        hatalar.append(f"filigran: {e}")
    # Word → PDF (dahili) ve ODT çıktısı
    adim('Word → PDF (dahili')

    try:
        import docx
        wd = docx.Document()
        wd.add_heading("Başlık ğüşıöç", 1)
        wd.add_paragraph("Paragraf İĞŞ").runs[0].bold = True
        wyol = os.path.join(klasor, "w.docx")
        wd.save(wyol)
        wpdf = os.path.join(klasor, "w.pdf")
        wordpdf.donustur(wyol, wpdf, yontem="dahili")
        dene("word→pdf", "Paragraf İĞŞ" in pymupdf.open(wpdf)[0].get_text().replace("\xa0", " "))
        disaaktar.aktar(p.doc, os.path.join(klasor, "c.odt"), "odt", "metin")
        dene("odt", os.path.getsize(os.path.join(klasor, "c.odt")) > 500)
    except Exception as e:  # noqa: BLE001
        hatalar.append(f"word: {e}")
    # E-imza: sertifika üret, imzala, doğrula
    try:
        from . import eimza
        pfx = eimza.sertifika_olustur("Çağrı Öğretmen", "Okul", sifre="1234")
        imzali = eimza.imzala(p.doc.tobytes(), None, pfx, "1234",
                              gorunur={"sayfa": 0, "rect": (50, 700, 300, 770)}, neden="Onay")
        sonuc = eimza.dogrula(imzali["bayt"])
        dene("e-imza", len(sonuc) == 1 and sonuc[0]["butunluk"] and sonuc[0]["imza_gecerli"])
    except Exception as e:  # noqa: BLE001
        hatalar.append(f"e-imza: {e}")
    dene("kaydet", p._kaydet_yol(os.path.join(klasor, "kayit.pdf")))
    e = pymupdf.open(os.path.join(klasor, "kayit.pdf"))
    dene("nesneler kalıcı", sum(1 for a in e[0].annots() if N.spec_oku(e, a.xref)) >= 3)
    p.degisti = False
    _yaz("OZTEST", "TAMAM" if not hatalar else "HATA: " + " | ".join(hatalar))
    return 0 if not hatalar else 1
