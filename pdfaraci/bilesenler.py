"""Yeniden kullanılan arayüz parçaları: renk paletleri, fırça boyutu, çizgi tipi,
ok ucu seçicileri ve çizilmiş araç simgeleri."""
from . import nesneler as N
from .qt import QtCore, QtGui, QtWidgets, Qt, Signal

# Her palet 20 renk
PALETLER = {
    "Standart": ["#000000", "#434343", "#808080", "#c0c0c0", "#ffffff",
                 "#c00000", "#ff0000", "#ff7f00", "#ffc000", "#ffff00",
                 "#92d050", "#00b050", "#00b0f0", "#0070c0", "#002060",
                 "#7030a0", "#ff66cc", "#8b4513", "#808000", "#008080"],
    "Pastel": ["#ffd1dc", "#ffb3ba", "#ffdfba", "#ffffba", "#baffc9",
               "#bae1ff", "#d7baff", "#f1cbff", "#ffe4e1", "#e0ffff",
               "#f0fff0", "#fff5e1", "#e6e6fa", "#fadadd", "#d5f5e3",
               "#d6eaf8", "#fcf3cf", "#ebdef0", "#f5cba7", "#d0ece7"],
    "Canlı": ["#ff1744", "#f50057", "#d500f9", "#651fff", "#3d5afe",
              "#2979ff", "#00b0ff", "#00e5ff", "#1de9b6", "#00e676",
              "#76ff03", "#c6ff00", "#ffea00", "#ffc400", "#ff9100",
              "#ff3d00", "#e91e63", "#9c27b0", "#3f51b5", "#009688"],
    "Koyu": ["#1b1b1b", "#3e2723", "#4e342e", "#5d4037", "#263238",
             "#37474f", "#1a237e", "#0d47a1", "#004d40", "#1b5e20",
             "#33691e", "#827717", "#f57f17", "#e65100", "#bf360c",
             "#b71c1c", "#880e4f", "#4a148c", "#311b92", "#01579b"],
    "Fosforlu": ["#ffff00", "#ffeb3b", "#ccff00", "#76ff03", "#00e5ff",
                 "#40c4ff", "#ff80ab", "#ff4081", "#ffab40", "#ff6e40",
                 "#e040fb", "#b388ff", "#fff59d", "#c5e1a5", "#80deea",
                 "#f8bbd0", "#ffcc80", "#ce93d8", "#a7ffeb", "#ffd180"],
    "Okul": ["#1565c0", "#c62828", "#2e7d32", "#ef6c00", "#6a1b9a",
             "#00838f", "#ad1457", "#4e342e", "#37474f", "#f9a825",
             "#90caf9", "#ef9a9a", "#a5d6a7", "#ffcc80", "#ce93d8",
             "#80deea", "#f48fb1", "#bcaaa4", "#b0bec5", "#fff59d"],
}
FOSFORLU_HIZLI = ["#ffff00", "#76ff03", "#ff80ab", "#40c4ff", "#ffab40", "#e040fb"]


def hex_rgb(h):
    c = QtGui.QColor(h)
    return [round(c.redF(), 4), round(c.greenF(), 4), round(c.blueF(), 4)]


def rgb_qcolor(r):
    if not r:
        return None
    return QtGui.QColor.fromRgbF(*[max(0.0, min(1.0, float(v))) for v in r[:3]])


def _renk_ikon(renk, boyut=16, cerceve=True):
    pm = QtGui.QPixmap(boyut, boyut)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    if renk is None:
        p.setBrush(QtGui.QColor("white"))
        p.setPen(QtGui.QPen(QtGui.QColor("#888"), 1))
        p.drawRect(0, 0, boyut - 1, boyut - 1)
        p.setPen(QtGui.QPen(QtGui.QColor("#d00"), 2))
        p.drawLine(2, boyut - 3, boyut - 3, 2)
    else:
        p.setBrush(renk)
        p.setPen(QtGui.QPen(QtGui.QColor("#666"), 1) if cerceve else Qt.NoPen)
        p.drawRect(0, 0, boyut - 1, boyut - 1)
    p.end()
    return QtGui.QIcon(pm)


class _PaletPaneli(QtWidgets.QWidget):
    secildi = Signal(object)

    def __init__(self, izin_yok, palet_adi="Standart"):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        self.secim = QtWidgets.QComboBox()
        self.secim.addItems(list(PALETLER))
        self.secim.setCurrentText(palet_adi if palet_adi in PALETLER else "Standart")
        self.secim.currentTextChanged.connect(self._doldur)
        ust = QtWidgets.QHBoxLayout()
        ust.addWidget(QtWidgets.QLabel("Palet:"))
        ust.addWidget(self.secim, 1)
        lay.addLayout(ust)
        self.izgara = QtWidgets.QGridLayout()
        self.izgara.setSpacing(3)
        lay.addLayout(self.izgara)
        alt = QtWidgets.QHBoxLayout()
        if izin_yok:
            b = QtWidgets.QPushButton("Renk yok")
            b.setIcon(_renk_ikon(None))
            b.clicked.connect(lambda: self.secildi.emit(None))
            alt.addWidget(b)
        b = QtWidgets.QPushButton("Diğer renk…")
        b.clicked.connect(self._diger)
        alt.addWidget(b)
        lay.addLayout(alt)
        self._doldur(self.secim.currentText())

    def _doldur(self, ad):
        while self.izgara.count():
            w = self.izgara.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, h in enumerate(PALETLER[ad]):
            b = QtWidgets.QToolButton()
            b.setFixedSize(24, 24)
            b.setStyleSheet(f"QToolButton {{ background:{h}; border:1px solid #777; }}"
                            f"QToolButton:hover {{ border:2px solid #000; }}")
            b.setToolTip(h.upper())
            b.clicked.connect(lambda _=False, h=h: self.secildi.emit(hex_rgb(h)))
            self.izgara.addWidget(b, i // 5, i % 5)

    def _diger(self):
        c = QtWidgets.QColorDialog.getColor(QtGui.QColor("black"), self, "Renk seç")
        if c.isValid():
            self.secildi.emit([round(c.redF(), 4), round(c.greenF(), 4), round(c.blueF(), 4)])


class RenkDugmesi(QtWidgets.QToolButton):
    """Tıklayınca 20 renklik palet açan düğme. renk: [r,g,b] (0–1) ya da None."""
    degisti = Signal(object)

    def __init__(self, etiket="", renk=(0, 0, 0), izin_yok=False, palet="Standart", ipucu=""):
        super().__init__()
        self.izin_yok = izin_yok
        self.palet = palet
        self._renk = list(renk) if renk else None
        self.setText(etiket)
        self.setToolTip(ipucu or etiket)
        self.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if etiket else Qt.ToolButtonIconOnly)
        self.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        self.menu_ = QtWidgets.QMenu(self)
        self.panel = _PaletPaneli(izin_yok, palet)
        self.panel.secildi.connect(self._secildi)
        wa = QtWidgets.QWidgetAction(self.menu_)
        wa.setDefaultWidget(self.panel)
        self.menu_.addAction(wa)
        self.setMenu(self.menu_)
        self._ikon()

    def _secildi(self, r):
        self.menu_.close()
        self.renk_ayarla(r)
        self.degisti.emit(self._renk)

    def renk(self):
        return self._renk

    def renk_ayarla(self, r):
        self._renk = list(r) if r else None
        self._ikon()

    def _ikon(self):
        self.setIcon(_renk_ikon(rgb_qcolor(self._renk), 18))


class KalinlikKutusu(QtWidgets.QComboBox):
    """Fırça / çizgi kalınlığı (pt)."""
    degisti = Signal(float)
    DEGERLER = [0.5, 1, 1.5, 2, 3, 4, 5, 6, 8, 10, 12, 16, 20, 24, 32, 40]

    def __init__(self, deger=2):
        super().__init__()
        self.setEditable(True)
        self.setToolTip("Fırça / çizgi kalınlığı (pt)")
        self.setIconSize(QtCore.QSize(30, 16))
        for v in self.DEGERLER:
            self.addItem(self._ikon(v), f"{v:g} pt", v)
        self.setMinimumWidth(95)
        self.deger_ayarla(deger)
        self.activated.connect(lambda _: self._yayinla())
        self.lineEdit().editingFinished.connect(self._yayinla)

    @staticmethod
    def _ikon(v):
        pm = QtGui.QPixmap(30, 16)
        pm.fill(Qt.transparent)
        p = QtGui.QPainter(pm)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtGui.QColor("#222"), min(14, max(0.6, v * 0.55)), Qt.SolidLine, Qt.RoundCap))
        p.drawLine(4, 8, 26, 8)
        p.end()
        return QtGui.QIcon(pm)

    def deger(self):
        t = self.currentText().replace("pt", "").replace(",", ".").strip()
        try:
            return max(0.25, min(72.0, float(t)))
        except ValueError:
            return 2.0

    def deger_ayarla(self, v):
        self.blockSignals(True)
        self.setEditText(f"{float(v):g} pt")
        self.blockSignals(False)

    def _yayinla(self):
        v = self.deger()
        self.deger_ayarla(v)
        self.degisti.emit(v)


def _cizgi_ikon(kesik, uc1="yok", uc2="yok", w=48, h=16):
    pm = QtGui.QPixmap(w, h)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    pen = QtGui.QPen(QtGui.QColor("#222"), 2)
    d = N.KESIKLER.get(kesik)
    if d:
        pen.setDashPattern([max(0.5, v / 1.4) for v in d])
    p.setPen(pen)
    x0, x1, y = 6, w - 6, h / 2
    p.drawLine(QtCore.QPointF(x0, y), QtCore.QPointF(x1, y))
    p.setPen(QtGui.QPen(QtGui.QColor("#222"), 1.6))
    for uc, x, yon in ((uc1, x0, -1), (uc2, x1, 1)):
        _uc_ciz(p, uc, x, y, yon)
    p.end()
    return QtGui.QIcon(pm)


def _uc_ciz(p, uc, x, y, yon):
    s = 5
    siyah = QtGui.QColor("#222")
    if uc in ("acik", "kapali"):
        poly = QtGui.QPolygonF([QtCore.QPointF(x - yon * s * 1.4, y - s), QtCore.QPointF(x, y),
                                QtCore.QPointF(x - yon * s * 1.4, y + s)])
        if uc == "kapali":
            p.setBrush(siyah)
            p.drawPolygon(poly)
            p.setBrush(Qt.NoBrush)
        else:
            p.drawPolyline(poly)
    elif uc in ("ters", "terskapali"):
        poly = QtGui.QPolygonF([QtCore.QPointF(x, y - s), QtCore.QPointF(x - yon * s * 1.4, y),
                                QtCore.QPointF(x, y + s)])
        if uc == "terskapali":
            p.setBrush(siyah)
            p.drawPolygon(poly)
            p.setBrush(Qt.NoBrush)
        else:
            p.drawPolyline(poly)
    elif uc == "daire":
        p.drawEllipse(QtCore.QPointF(x, y), 3.5, 3.5)
    elif uc == "kare":
        p.drawRect(QtCore.QRectF(x - 3.5, y - 3.5, 7, 7))
    elif uc == "elmas":
        p.drawPolygon(QtGui.QPolygonF([QtCore.QPointF(x, y - 4.5), QtCore.QPointF(x + 4.5, y),
                                       QtCore.QPointF(x, y + 4.5), QtCore.QPointF(x - 4.5, y)]))
    elif uc == "cizgi":
        p.drawLine(QtCore.QPointF(x, y - 5), QtCore.QPointF(x, y + 5))
    elif uc == "egik":
        p.drawLine(QtCore.QPointF(x - 3, y + 5), QtCore.QPointF(x + 3, y - 5))


class KesikKutusu(QtWidgets.QComboBox):
    degisti = Signal(str)

    def __init__(self, deger="duz"):
        super().__init__()
        self.setToolTip("Çizgi tipi")
        self.setIconSize(QtCore.QSize(48, 16))
        for k, ad in N.KESIK_ADLARI.items():
            self.addItem(_cizgi_ikon(k), ad, k)
        self.deger_ayarla(deger)
        self.currentIndexChanged.connect(lambda _: self.degisti.emit(self.deger()))

    def deger(self):
        return self.currentData()

    def deger_ayarla(self, k):
        i = self.findData(k)
        self.blockSignals(True)
        self.setCurrentIndex(max(0, i))
        self.blockSignals(False)


class UcKutusu(QtWidgets.QComboBox):
    degisti = Signal(str)

    def __init__(self, bas=False, deger="yok"):
        super().__init__()
        self.setToolTip("Başlangıç ucu" if bas else "Bitiş ucu")
        self.setIconSize(QtCore.QSize(48, 16))
        for k, ad in N.UC_ADLARI.items():
            ikon = _cizgi_ikon("duz", k, "yok") if bas else _cizgi_ikon("duz", "yok", k)
            self.addItem(ikon, ad, k)
        self.deger_ayarla(deger)
        self.currentIndexChanged.connect(lambda _: self.degisti.emit(self.deger()))

    def deger(self):
        return self.currentData()

    def deger_ayarla(self, k):
        i = self.findData(k)
        self.blockSignals(True)
        self.setCurrentIndex(max(0, i))
        self.blockSignals(False)


# --------------------------------------------------------------------------
# Simgeler (QPainter ile çizilir; dış dosya gerekmez)
# --------------------------------------------------------------------------

def ikon(ad, boyut=24):
    pm = QtGui.QPixmap(boyut, boyut)
    pm.fill(Qt.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    p.scale(boyut / 24, boyut / 24)
    koyu = QtGui.QColor("#263238")
    mavi = QtGui.QColor("#1565c0")
    kalem = QtGui.QPen(koyu, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(kalem)

    def P(*xy):
        return QtGui.QPolygonF([QtCore.QPointF(xy[i], xy[i + 1]) for i in range(0, len(xy), 2)])

    if ad == "sec":
        p.setBrush(QtGui.QColor("white"))
        p.drawPolygon(P(6, 3, 6, 19, 10, 15, 13, 21, 15.5, 20, 12.5, 14, 18, 14))
    elif ad == "metinsec":
        pen = QtGui.QPen(mavi, 1.2, Qt.DashLine)
        p.setPen(pen)
        p.drawRect(3, 4, 18, 16)
        p.setPen(kalem)
        p.drawLine(8, 8, 16, 8)
        p.drawLine(12, 8, 12, 17)
    elif ad == "metin":
        p.setPen(QtGui.QPen(koyu, 1.2))
        p.drawRect(2, 3, 20, 18)
        f = QtGui.QFont("Arial", 13)
        f.setBold(True)
        p.setFont(f)
        p.setPen(mavi)
        p.drawText(QtCore.QRectF(2, 2, 20, 20), Qt.AlignCenter, "T")
    elif ad == "duzenle":
        f = QtGui.QFont("Arial", 11)
        f.setBold(True)
        p.setFont(f)
        p.drawText(QtCore.QRectF(0, 2, 16, 16), Qt.AlignCenter, "Aa")
        p.setPen(QtGui.QPen(QtGui.QColor("#e65100"), 2.2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(12, 21, 21, 12)
        p.drawLine(18, 9, 22, 13)
    elif ad == "fosforlu":
        p.setBrush(QtGui.QColor(255, 235, 59, 200))
        p.setPen(Qt.NoPen)
        p.drawRect(2, 15, 20, 6)
        p.setPen(kalem)
        p.setBrush(QtGui.QColor("#ffeb3b"))
        p.drawPolygon(P(9, 14, 17, 3, 21, 6, 13, 17))
        p.drawPolygon(P(9, 14, 13, 17, 10, 18, 8, 16))
    elif ad == "kalem":
        p.setBrush(QtGui.QColor("#90caf9"))
        p.drawPolygon(P(4, 20, 5, 15, 16, 4, 20, 8, 9, 19))
        p.drawLine(14, 6, 18, 10)
    elif ad in ("cizgi", "ok", "ciftok"):
        p.setPen(QtGui.QPen(koyu, 2, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(4, 20, 20, 4)
        p.setBrush(koyu)
        if ad in ("ok", "ciftok"):
            p.drawPolygon(P(20, 4, 12, 6, 18, 12))
        if ad == "ciftok":
            p.drawPolygon(P(4, 20, 12, 18, 6, 12))
    elif ad == "kesikcizgi":
        pen = QtGui.QPen(koyu, 2)
        pen.setDashPattern([2, 1.5])
        p.setPen(pen)
        p.drawLine(3, 20, 21, 4)
    elif ad == "dikdortgen":
        p.drawRect(3, 6, 18, 13)
    elif ad == "elips":
        p.drawEllipse(3, 5, 18, 14)
    elif ad == "tik":
        p.setPen(QtGui.QPen(QtGui.QColor("#2e7d32"), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline(P(4, 13, 9, 19, 20, 5))
    elif ad == "carpi":
        p.setPen(QtGui.QPen(QtGui.QColor("#c62828"), 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(5, 5, 19, 19)
        p.drawLine(19, 5, 5, 19)
    elif ad == "yildiz":
        import math
        pts = []
        for i in range(10):
            a = -math.pi / 2 + i * math.pi / 5
            r = 10 if i % 2 == 0 else 4.2
            pts += [12 + r * math.cos(a), 12.5 + r * math.sin(a)]
        p.setBrush(QtGui.QColor("#ffc107"))
        p.drawPolygon(P(*pts))
    elif ad == "sekiller":
        p.drawRect(3, 9, 11, 11)
        p.setBrush(QtGui.QColor(255, 255, 255, 220))
        p.drawEllipse(9, 3, 12, 12)
    elif ad == "beyaz":
        p.setBrush(QtGui.QColor("white"))
        p.drawRect(3, 7, 18, 11)
        p.setPen(QtGui.QPen(QtGui.QColor("#9e9e9e"), 1.2))
        p.drawLine(6, 11, 18, 11)
        p.drawLine(6, 14, 14, 14)
    elif ad == "resim":
        p.drawRect(3, 5, 18, 14)
        p.setBrush(QtGui.QColor("#66bb6a"))
        p.setPen(Qt.NoPen)
        p.drawPolygon(P(4, 18, 10, 11, 14, 15, 16, 13, 20, 18))
        p.setBrush(QtGui.QColor("#ffb300"))
        p.drawEllipse(14, 7, 4, 4)
    elif ad == "imza":
        p.setPen(QtGui.QPen(mavi, 1.8, Qt.SolidLine, Qt.RoundCap))
        yol = QtGui.QPainterPath(QtCore.QPointF(3, 15))
        yol.cubicTo(6, 4, 9, 22, 12, 12)
        yol.cubicTo(14, 6, 16, 18, 21, 11)
        p.drawPath(yol)
        p.setPen(QtGui.QPen(koyu, 1))
        p.drawLine(3, 20, 21, 20)
    elif ad == "not":
        p.setBrush(QtGui.QColor("#ffe082"))
        p.drawPolygon(P(4, 4, 20, 4, 20, 15, 15, 20, 4, 20))
        p.drawLine(7, 9, 17, 9)
        p.drawLine(7, 13, 14, 13)
    elif ad in ("kilit", "kilit_acik"):
        p.setBrush(QtGui.QColor("#ffca28"))
        p.setPen(QtGui.QPen(koyu, 1.6))
        p.drawRoundedRect(QtCore.QRectF(5, 11, 14, 10), 2, 2)
        p.setBrush(Qt.NoBrush)
        yol = QtGui.QPainterPath(QtCore.QPointF(8, 11))
        if ad == "kilit":
            yol.lineTo(8, 7.5)
            yol.cubicTo(8, 2.5, 16, 2.5, 16, 7.5)
            yol.lineTo(16, 11)
        else:
            yol.lineTo(8, 7.5)
            yol.cubicTo(8, 2.5, 16, 2.5, 16, 7.5)
            yol.moveTo(16, 7.5)
        p.drawPath(yol)
        p.drawLine(12, 15, 12, 17)
    elif ad == "eimza":
        p.setBrush(QtGui.QColor("white"))
        p.drawPolygon(P(4, 3, 15, 3, 19, 7, 19, 21, 4, 21))
        p.setPen(QtGui.QPen(mavi, 1.6, Qt.SolidLine, Qt.RoundCap))
        yol = QtGui.QPainterPath(QtCore.QPointF(6, 15))
        yol.cubicTo(8, 9, 9, 19, 11, 13)
        yol.cubicTo(12, 10, 13, 16, 16, 12)
        p.drawPath(yol)
        p.setBrush(QtGui.QColor("#2e7d32"))
        p.setPen(QtGui.QPen(QtGui.QColor("#1b5e20"), 1))
        p.drawEllipse(QtCore.QPointF(17, 18.5), 3.6, 3.6)
        p.setPen(QtGui.QPen(QtGui.QColor("white"), 1.4, Qt.SolidLine, Qt.RoundCap))
        p.drawPolyline(P(15.4, 18.6, 16.8, 20, 19, 17))
    elif ad == "filigran":
        p.setBrush(QtGui.QColor("white"))
        p.drawPolygon(P(5, 3, 15, 3, 19, 7, 19, 21, 5, 21))
        p.save()
        p.translate(12, 12.5)
        p.rotate(-45)
        f = QtGui.QFont("Arial", 6)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor(21, 101, 192, 170))
        p.drawText(QtCore.QRectF(-11, -5, 22, 10), Qt.AlignCenter, "TASLAK")
        p.restore()
    elif ad in N.SEKIL_TURLERI and ad not in ("dikdortgen", "elips", "yildiz"):
        import pymupdf
        yol = QtGui.QPainterPath()
        ogeler = N.sekil_ogeleri(ad, pymupdf.Rect(3, 5, 21, 19) if ad not in ("besgen", "altigen")
                                 else pymupdf.Rect(3, 3, 21, 21))
        simdi = None
        for o in ogeler:
            if o[0] == "l":
                if simdi != o[1]:
                    yol.moveTo(*o[1])
                yol.lineTo(*o[2])
                simdi = o[2]
            elif o[0] == "c":
                if simdi != o[1]:
                    yol.moveTo(*o[1])
                yol.cubicTo(QtCore.QPointF(*o[2]), QtCore.QPointF(*o[3]), QtCore.QPointF(*o[4]))
                simdi = o[4]
        yol.closeSubpath()
        p.setBrush(QtGui.QColor("#e3f2fd"))
        p.drawPath(yol)
    elif ad in ("sola", "orta", "saga", "yasla"):
        p.setPen(QtGui.QPen(koyu, 2, Qt.SolidLine, Qt.FlatCap))
        for i, (uz) in enumerate((18, 12, 18, 9)):
            y = 5 + i * 4.5
            if ad == "yasla":
                uz = 18
            x = {"sola": 3, "orta": 3 + (18 - uz) / 2, "saga": 21 - uz, "yasla": 3}[ad]
            p.drawLine(QtCore.QPointF(x, y), QtCore.QPointF(x + uz, y))
    elif ad == "silgi":
        p.setBrush(QtGui.QColor("#f48fb1"))
        p.drawPolygon(P(3, 15, 12, 6, 20, 14, 13, 21, 8, 21))
        p.setBrush(QtGui.QColor("white"))
        p.drawPolygon(P(3, 15, 7, 11, 13, 17, 9, 21, 8, 21))
    elif ad == "yeni":
        p.setBrush(QtGui.QColor("white"))
        p.drawPolygon(P(5, 3, 15, 3, 19, 7, 19, 21, 5, 21))
        p.setPen(QtGui.QPen(QtGui.QColor("#2e7d32"), 2.2))
        p.drawLine(12, 10, 12, 18)
        p.drawLine(8, 14, 16, 14)
    elif ad == "word":
        p.setBrush(QtGui.QColor("#1e5aa8"))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(2, 3, 20, 18, 3, 3)
        f = QtGui.QFont("Arial", 11)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QtGui.QColor("white"))
        p.drawText(QtCore.QRectF(2, 3, 20, 18), Qt.AlignCenter, "W")
    elif ad == "birlestir":
        p.setBrush(QtGui.QColor("#e3f2fd"))
        p.drawRect(2, 3, 9, 12)
        p.drawRect(13, 3, 9, 12)
        p.setPen(QtGui.QPen(mavi, 2))
        p.drawLine(6, 17, 12, 21)
        p.drawLine(18, 17, 12, 21)
    elif ad == "bol":
        p.setBrush(QtGui.QColor("#e3f2fd"))
        p.drawRect(7, 2, 10, 12)
        p.setPen(QtGui.QPen(mavi, 2))
        p.drawLine(12, 15, 6, 21)
        p.drawLine(12, 15, 18, 21)
    elif ad == "ayikla":
        p.setBrush(QtGui.QColor("#e3f2fd"))
        p.drawRect(3, 3, 12, 15)
        p.setPen(QtGui.QPen(QtGui.QColor("#2e7d32"), 2))
        p.drawLine(13, 14, 21, 14)
        p.drawPolyline(P(18, 11, 21, 14, 18, 17))
    p.end()
    return QtGui.QIcon(pm)


class DokuKutusu(QtWidgets.QComboBox):
    """Şekil dolgusu için tarama dokusu."""
    degisti = Signal(str)

    def __init__(self, deger="duz"):
        super().__init__()
        self.setToolTip("Doku (dolgu deseni)")
        self.setIconSize(QtCore.QSize(22, 16))
        for k, ad in N.DOKULAR.items():
            self.addItem(self._ikon(k), ad, k)
        self.deger_ayarla(deger)
        self.currentIndexChanged.connect(lambda _: self.degisti.emit(self.deger()))

    @staticmethod
    def _ikon(tur):
        pm = QtGui.QPixmap(22, 16)
        pm.fill(QtGui.QColor("white"))
        p = QtGui.QPainter(pm)
        p.setPen(QtGui.QPen(QtGui.QColor("#455a64"), 1))
        a = 4
        if tur in ("yatay", "kareli"):
            for y in range(2, 16, a):
                p.drawLine(0, y, 22, y)
        if tur in ("dikey", "kareli"):
            for x in range(2, 22, a):
                p.drawLine(x, 0, x, 16)
        if tur in ("capraz", "kafes"):
            for c in range(-16, 22, a + 1):
                p.drawLine(c, 16, c + 16, 0)
        if tur in ("ters", "kafes"):
            for c in range(0, 38, a + 1):
                p.drawLine(c, 16, c - 16, 0)
        if tur == "noktali":
            p.setBrush(QtGui.QColor("#455a64"))
            for y in range(2, 16, a):
                for x in range(2 + (y // a % 2) * 2, 22, a):
                    p.drawRect(x, y, 1, 1)
        p.setPen(QtGui.QPen(QtGui.QColor("#90a4ae"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(0, 0, 21, 15)
        p.end()
        return QtGui.QIcon(pm)

    def deger(self):
        return self.currentData()

    def deger_ayarla(self, k):
        i = self.findData(k)
        self.blockSignals(True)
        self.setCurrentIndex(max(0, i))
        self.blockSignals(False)
