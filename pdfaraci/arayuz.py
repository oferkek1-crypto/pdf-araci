"""PDF Aracı ana penceresi."""
import os
import sys

import pymupdf

from . import __version__
from . import islemler as I
from .qt import (QAction, QActionGroup, QShortcut, QtCore, QtGui, QtPrintSupport,
                 QtWidgets, Qt, Signal, exec_, olay_konumu)

UYGULAMA = "PDF Aracı"
GERI_AL_SINIRI = 20
KUCUK_RESIM_OLCEK = 0.18

ARACLAR = [
    # (anahtar, etiket, ipucu, sürükleme mi)
    ("imlec", "İmleç", "Gezin. Sağ tık: açıklamayı sil, metni kopyala", False),
    ("sec", "Metin seç", "Alan seç, metni panoya kopyala", True),
    ("metin", "Metin ekle", "Tıkla, yazını yaz (Türkçe karakterli)", False),
    ("vurgu", "Vurgula", "Sürükle: alandaki sözcükler vurgulanır", True),
    ("kalem", "Kalem", "Serbest çizim", True),
    ("kutu", "Kutu", "Sürükle: kırmızı çerçeve", True),
    ("beyaz", "Beyazlat", "Sürükle: alttaki metni siler, beyazla örter", True),
    ("resim", "Resim/İmza", "Sürükle: alana resim ya da imza koy", True),
    ("not", "Not", "Tıkla: yapışkan not ekle", False),
]


def pixmap_to_qimage(pix):
    fmt = QtGui.QImage.Format_RGB888
    veri = bytes(pix.samples)  # PySide2 memoryview ile çöküyor; bytes güvenli
    img = QtGui.QImage(veri, pix.width, pix.height, pix.stride, fmt)
    return img.copy()  # veri yaşamadan önce kopyala


def ikon_olustur():
    """Uygulama simgesi (kırmızı belge)."""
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


# --------------------------------------------------------------------------
# Sayfa görünümü
# --------------------------------------------------------------------------

class SayfaWidget(QtWidgets.QWidget):
    """Tek bir sayfanın görüntüsü; fare araçlarını işler."""

    def __init__(self, pencere, no):
        super().__init__()
        self.pencere = pencere
        self.no = no
        self.resim = None
        self.surukle_bas = None
        self.surukle_son = None
        self.kalem_noktalari = []
        self.setMouseTracking(False)
        self.boyut_ayarla()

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
        pix = self.pencere.doc[self.no].get_pixmap(
            matrix=pymupdf.Matrix(z * dpr, z * dpr), alpha=False)
        img = pixmap_to_qimage(pix)
        img.setDevicePixelRatio(dpr)
        self.resim = img

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("white"))
        if self.resim is not None:
            p.drawImage(0, 0, self.resim)
        z = self.pencere.zoom
        # arama sonuçları
        for no, r in self.pencere.arama_sonuclari:
            if no != self.no:
                continue
            renk = QtGui.QColor(255, 140, 0, 110)
            if (no, r) == self.pencere.aktif_sonuc():
                renk = QtGui.QColor(255, 60, 0, 150)
            p.fillRect(QtCore.QRectF(r.x0 * z, r.y0 * z, r.width * z, r.height * z), renk)
        # sürükleme önizlemesi
        if self.surukle_bas is not None and self.surukle_son is not None:
            if self.pencere.arac == "kalem" and len(self.kalem_noktalari) > 1:
                p.setPen(QtGui.QPen(QtGui.QColor("#1a33d9"), 2))
                pts = [QtCore.QPointF(x * z, y * z) for x, y in self.kalem_noktalari]
                p.drawPolyline(QtGui.QPolygonF(pts))
            else:
                p.setPen(QtGui.QPen(QtGui.QColor("#1565c0"), 1, Qt.DashLine))
                p.setBrush(QtGui.QColor(21, 101, 192, 40))
                p.drawRect(QtCore.QRectF(self.surukle_bas, self.surukle_son).normalized())
        p.setPen(QtGui.QPen(QtGui.QColor("#9e9e9e"), 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.rect().adjusted(0, 0, -1, -1))
        p.end()

    def sayfa_noktasi(self, qp):
        z = self.pencere.zoom
        return pymupdf.Point(qp.x() / z, qp.y() / z)

    def sayfa_dikdortgeni(self):
        a = self.sayfa_noktasi(self.surukle_bas)
        b = self.sayfa_noktasi(self.surukle_son)
        r = pymupdf.Rect(a, b)
        r.normalize()
        return r

    def mousePressEvent(self, ev):
        pos = olay_konumu(ev)
        self.pencere.gecerli_sayfa_ayarla(self.no)
        arac = self.pencere.arac
        if ev.button() == Qt.RightButton:
            self.sag_tik(pos, ev)
            return
        if ev.button() != Qt.LeftButton:
            return
        surukleme = dict((a[0], a[3]) for a in ARACLAR)[arac]
        if surukleme:
            self.surukle_bas = self.surukle_son = pos
            if arac == "kalem":
                n = self.sayfa_noktasi(pos)
                self.kalem_noktalari = [(n.x, n.y)]
        elif arac == "metin":
            self.pencere.metin_ekle(self.no, self.sayfa_noktasi(pos))
        elif arac == "not":
            self.pencere.not_ekle(self.no, self.sayfa_noktasi(pos))

    def mouseMoveEvent(self, ev):
        if self.surukle_bas is None:
            return
        self.surukle_son = olay_konumu(ev)
        if self.pencere.arac == "kalem":
            n = self.sayfa_noktasi(self.surukle_son)
            self.kalem_noktalari.append((n.x, n.y))
        self.update()

    def mouseReleaseEvent(self, ev):
        if self.surukle_bas is None:
            return
        self.surukle_son = olay_konumu(ev)
        r = self.sayfa_dikdortgeni()
        noktalar = list(self.kalem_noktalari)
        self.surukle_bas = self.surukle_son = None
        self.kalem_noktalari = []
        self.update()
        arac = self.pencere.arac
        if arac == "kalem":
            if len(noktalar) > 1:
                self.pencere.duzenle(lambda pg: I.kalem(pg, noktalar), self.no)
            return
        if r.width < 3 or r.height < 3:
            return
        self.pencere.alan_islemi(arac, self.no, r)

    def sag_tik(self, pos, ev):
        page = self.pencere.doc[self.no]
        nokta = self.sayfa_noktasi(pos)
        menu = QtWidgets.QMenu(self)
        annot = I.nokta_altindaki_not(page, nokta)
        if annot is not None:
            tur = annot.type[1]
            sil = menu.addAction(f"Açıklamayı sil ({tur})")
            sil.triggered.connect(lambda: self.pencere.aciklama_sil(self.no, nokta))
        kopya = menu.addAction("Bu sayfanın metnini kopyala")
        kopya.triggered.connect(lambda: self.pencere.panoya(page.get_text("text", sort=True)))
        menu.addSeparator()
        for etiket, aci in (("Sayfayı sağa döndür", 90), ("Sayfayı sola döndür", -90)):
            a = menu.addAction(etiket)
            a.triggered.connect(lambda _=False, aci=aci: self.pencere.sayfa_dondur([self.no], aci))
        a = menu.addAction("Sayfayı sil")
        a.triggered.connect(lambda: self.pencere.sayfa_sil([self.no]))
        gp = ev.globalPos() if hasattr(ev, "globalPos") else ev.globalPosition().toPoint()
        exec_(menu, gp)


class KucukResimListesi(QtWidgets.QListWidget):
    """Sol kenardaki sayfa küçük resimleri; sürükleyerek sıralanır."""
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
        self.setUniformItemSizes(False)

    def dropEvent(self, ev):
        super().dropEvent(ev)
        self.siralandi.emit()


# --------------------------------------------------------------------------
# İletişim kutuları
# --------------------------------------------------------------------------

class MetinDiyalog(QtWidgets.QDialog):
    def __init__(self, ust, baslik="Metin ekle", etiket="Metin:"):
        super().__init__(ust)
        self.setWindowTitle(baslik)
        self.renk = QtGui.QColor("black")
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(etiket))
        self.metin = QtWidgets.QPlainTextEdit()
        self.metin.setMinimumSize(380, 120)
        lay.addWidget(self.metin)
        satir = QtWidgets.QHBoxLayout()
        satir.addWidget(QtWidgets.QLabel("Boyut:"))
        self.boyut = QtWidgets.QSpinBox()
        self.boyut.setRange(5, 120)
        self.boyut.setValue(12)
        satir.addWidget(self.boyut)
        self.renk_btn = QtWidgets.QPushButton("Renk")
        self.renk_btn.clicked.connect(self.renk_sec)
        satir.addWidget(self.renk_btn)
        satir.addStretch(1)
        lay.addLayout(satir)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok |
                                        QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._renk_goster()

    def renk_sec(self):
        r = QtWidgets.QColorDialog.getColor(self.renk, self, "Yazı rengi")
        if r.isValid():
            self.renk = r
            self._renk_goster()

    def _renk_goster(self):
        self.renk_btn.setStyleSheet(f"color: {self.renk.name()}; font-weight: bold;")

    def deger(self):
        c = self.renk
        return (self.metin.toPlainText(), self.boyut.value(),
                (c.redF(), c.greenF(), c.blueF()))


class BirlestirDiyalog(QtWidgets.QDialog):
    def __init__(self, ust, baslangic=None):
        super().__init__(ust)
        self.setWindowTitle("PDF birleştir")
        self.resize(560, 420)
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(
            "Dosyaları ekle ve sırala (PDF ya da resim). Sürükleyerek de sıralayabilirsin."))
        orta = QtWidgets.QHBoxLayout()
        self.liste = QtWidgets.QListWidget()
        self.liste.setDragDropMode(QtWidgets.QAbstractItemView.InternalMove)
        self.liste.setSelectionMode(QtWidgets.QAbstractItemView.ExtendedSelection)
        orta.addWidget(self.liste, 1)
        dugmeler = QtWidgets.QVBoxLayout()
        for etiket, fn in (("Ekle…", self.ekle), ("Çıkar", self.cikar),
                           ("Yukarı", lambda: self.tasi(-1)), ("Aşağı", lambda: self.tasi(1))):
            b = QtWidgets.QPushButton(etiket)
            b.clicked.connect(fn)
            dugmeler.addWidget(b)
        dugmeler.addStretch(1)
        orta.addLayout(dugmeler)
        lay.addLayout(orta)
        self.ac_kutu = QtWidgets.QCheckBox("Birleştirdikten sonra aç")
        self.ac_kutu.setChecked(True)
        lay.addWidget(self.ac_kutu)
        bb = QtWidgets.QDialogButtonBox()
        bb.addButton("Birleştir ve kaydet…", QtWidgets.QDialogButtonBox.AcceptRole)
        bb.addButton("Vazgeç", QtWidgets.QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        for y in baslangic or []:
            self._ekle_yol(y)

    def _ekle_yol(self, yol):
        it = QtWidgets.QListWidgetItem(os.path.basename(yol))
        it.setToolTip(yol)
        it.setData(Qt.UserRole, yol)
        self.liste.addItem(it)

    def ekle(self):
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Dosya ekle", "",
            "PDF ve resimler (*.pdf *.png *.jpg *.jpeg *.bmp *.tif *.tiff);;Tüm dosyalar (*)")
        for y in yollar:
            self._ekle_yol(y)

    def cikar(self):
        for it in self.liste.selectedItems():
            self.liste.takeItem(self.liste.row(it))

    def tasi(self, yon):
        r = self.liste.currentRow()
        h = r + yon
        if r < 0 or not (0 <= h < self.liste.count()):
            return
        it = self.liste.takeItem(r)
        self.liste.insertItem(h, it)
        self.liste.setCurrentRow(h)

    def yollar(self):
        return [self.liste.item(i).data(Qt.UserRole) for i in range(self.liste.count())]


class BolDiyalog(QtWidgets.QDialog):
    def __init__(self, ust, sayfa_sayisi):
        super().__init__(ust)
        self.setWindowTitle("PDF böl")
        self.n = sayfa_sayisi
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel(f"Belge {sayfa_sayisi} sayfa. Nasıl bölünsün?"))
        self.r_her = QtWidgets.QRadioButton("Her sayfa ayrı dosya")
        self.r_n = QtWidgets.QRadioButton("Her N sayfada bir dosya:")
        self.r_aralik = QtWidgets.QRadioButton("Aralıklara göre (her aralık bir dosya):")
        self.r_her.setChecked(True)
        self.n_kutu = QtWidgets.QSpinBox()
        self.n_kutu.setRange(1, max(1, sayfa_sayisi))
        self.n_kutu.setValue(min(2, max(1, sayfa_sayisi)))
        self.aralik = QtWidgets.QLineEdit()
        self.aralik.setPlaceholderText("Örnek: 1-3, 4-10, 11-")
        lay.addWidget(self.r_her)
        s = QtWidgets.QHBoxLayout()
        s.addWidget(self.r_n)
        s.addWidget(self.n_kutu)
        s.addStretch(1)
        lay.addLayout(s)
        lay.addWidget(self.r_aralik)
        lay.addWidget(self.aralik)
        bb = QtWidgets.QDialogButtonBox()
        bb.addButton("Böl ve klasöre kaydet…", QtWidgets.QDialogButtonBox.AcceptRole)
        bb.addButton("Vazgeç", QtWidgets.QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def gruplar(self):
        if self.r_her.isChecked():
            return I.her_n_sayfa(self.n, 1)
        if self.r_n.isChecked():
            return I.her_n_sayfa(self.n, self.n_kutu.value())
        return I.aralik_coz(self.aralik.text(), self.n)


class ResimeDiyalog(QtWidgets.QDialog):
    def __init__(self, ust, sayfa_sayisi):
        super().__init__(ust)
        self.setWindowTitle("PDF'yi resme çevir")
        self.n = sayfa_sayisi
        lay = QtWidgets.QFormLayout(self)
        self.aralik = QtWidgets.QLineEdit()
        self.aralik.setPlaceholderText("Boş = tüm sayfalar. Örnek: 1-3, 7")
        self.dpi = QtWidgets.QSpinBox()
        self.dpi.setRange(50, 600)
        self.dpi.setValue(150)
        self.bicim = QtWidgets.QComboBox()
        self.bicim.addItems(["png", "jpg"])
        lay.addRow("Sayfalar:", self.aralik)
        lay.addRow("Çözünürlük (DPI):", self.dpi)
        lay.addRow("Biçim:", self.bicim)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Ok |
                                        QtWidgets.QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addRow(bb)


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
        self.geri = []
        self.ileri = []
        self.sayfalar = []
        self.arac = "imlec"
        self.arama_sonuclari = []
        self.arama_indeks = -1
        self.arama_metni = ""
        self._kucuk_sira = []

        self.setWindowTitle(UYGULAMA)
        self.setWindowIcon(ikon_olustur())
        self.resize(1200, 850)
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
    def _eylem(self, metin, fn, kisayol=None, ipucu=None):
        a = QAction(metin, self)
        a.triggered.connect(fn)
        if kisayol:
            a.setShortcut(QtGui.QKeySequence(kisayol))
        if ipucu:
            a.setToolTip(ipucu)
            a.setStatusTip(ipucu)
        return a

    def _arayuz_kur(self):
        mb = self.menuBar()
        st = QtWidgets.QStyle

        def ik(s):
            return self.style().standardIcon(s)

        self.a_ac = self._eylem("Aç…", self.ac_diyalog, "Ctrl+O")
        self.a_ac.setIcon(ik(st.SP_DialogOpenButton))
        self.a_kaydet = self._eylem("Kaydet", self.kaydet, "Ctrl+S")
        self.a_kaydet.setIcon(ik(st.SP_DialogSaveButton))
        self.a_farkli = self._eylem("Farklı kaydet…", self.farkli_kaydet, "Ctrl+Shift+S")
        self.a_sifreli = self._eylem("Şifreli kaydet…", self.sifreli_kaydet)
        self.a_kucult = self._eylem("Boyutunu küçülterek kaydet…", self.kucult)
        self.a_yazdir = self._eylem("Yazdır…", self.yazdir, "Ctrl+P")
        self.a_kapat = self._eylem("Belgeyi kapat", self.belge_kapat, "Ctrl+W")
        self.a_cikis = self._eylem("Çıkış", self.close, "Alt+F4")

        self.a_geri = self._eylem("Geri al", self.geri_al, "Ctrl+Z")
        self.a_ileri = self._eylem("Yinele", self.yinele, "Ctrl+Y")
        self.a_geri.setIcon(ik(st.SP_ArrowBack))
        self.a_ileri.setIcon(ik(st.SP_ArrowForward))
        self.a_bul = self._eylem("Bul…", lambda: (self.arama.setFocus(), self.arama.selectAll()), "Ctrl+F")
        self.a_kopyala = self._eylem("Sayfa metnini kopyala", self.sayfa_metni_kopyala)

        self.a_yak = self._eylem("Yakınlaştır", lambda: self.zoom_ayarla(self.zoom * 1.25), "Ctrl++")
        self.a_uzak = self._eylem("Uzaklaştır", lambda: self.zoom_ayarla(self.zoom / 1.25), "Ctrl+-")
        self.a_genislik = self._eylem("Genişliğe sığdır", self.genislige_sigdir, "Ctrl+2")
        self.a_sayfa = self._eylem("Sayfaya sığdır", self.sayfaya_sigdir, "Ctrl+1")
        self.a_gercek = self._eylem("Gerçek boyut", lambda: self.zoom_ayarla(1.0), "Ctrl+0")
        self.a_tam = self._eylem("Tam ekran", self.tam_ekran, "F11")

        self.a_sag = self._eylem("Sağa döndür", lambda: self.sayfa_dondur(self.secili_sayfalar(), 90), "Ctrl+R")
        self.a_sol = self._eylem("Sola döndür", lambda: self.sayfa_dondur(self.secili_sayfalar(), -90), "Ctrl+L")
        self.a_sil = self._eylem("Seçili sayfaları sil", lambda: self.sayfa_sil(self.secili_sayfalar()), "Del")
        self.a_ayikla = self._eylem("Seçili sayfaları yeni PDF olarak kaydet…", self.sayfa_ayikla, "Ctrl+E")
        self.a_ayikla.setIconText("Sayfa ayıkla")
        self.a_aralik_ayikla = self._eylem("Sayfa aralığı ayıkla…", self.aralik_ayikla)
        self.a_bos = self._eylem("Boş sayfa ekle", self.bos_sayfa)
        self.a_pdf_ekle = self._eylem("Başka PDF'den sayfa ekle…", self.pdf_ekle)
        self.a_resim_sayfa = self._eylem("Resimden sayfa ekle…", self.resim_sayfa_ekle)
        self.a_tumunu_sec = self._eylem("Tüm sayfaları seç", lambda: self.kucukler.selectAll(), "Ctrl+A")

        self.a_birlestir = self._eylem("PDF birleştir…", self.birlestir, "Ctrl+M")
        self.a_bol = self._eylem("PDF böl…", self.bol)
        self.a_resme = self._eylem("PDF'yi resme çevir…", self.resme_cevir)
        self.a_resimden = self._eylem("Resimlerden PDF yap…", self.resimden_pdf)
        self.a_metin_aktar = self._eylem("Metni .txt olarak dışa aktar…", self.metin_aktar)
        self.a_bilgi = self._eylem("Belge bilgileri…", self.belge_bilgisi)
        self.a_hakkinda = self._eylem("Hakkında", self.hakkinda)

        m = mb.addMenu("&Dosya")
        for a in (self.a_ac, None, self.a_kaydet, self.a_farkli, self.a_sifreli, self.a_kucult,
                  None, self.a_yazdir, None, self.a_bilgi, self.a_kapat, self.a_cikis):
            m.addSeparator() if a is None else m.addAction(a)
        self.son_menu = QtWidgets.QMenu("Son açılanlar", self)
        m.insertMenu(m.actions()[1], self.son_menu)
        self.son_menu.aboutToShow.connect(self._son_menu_doldur)

        m = mb.addMenu("Dü&zen")
        for a in (self.a_geri, self.a_ileri, None, self.a_bul, self.a_kopyala):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Görünüm")
        for a in (self.a_yak, self.a_uzak, None, self.a_genislik, self.a_sayfa, self.a_gercek,
                  None, self.a_tam):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Sayfa")
        for a in (self.a_tumunu_sec, None, self.a_sag, self.a_sol, self.a_sil, None,
                  self.a_ayikla, self.a_aralik_ayikla, None, self.a_bos, self.a_pdf_ekle,
                  self.a_resim_sayfa):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Araçlar")
        for a in (self.a_birlestir, self.a_bol, None, self.a_resme, self.a_resimden,
                  self.a_metin_aktar):
            m.addSeparator() if a is None else m.addAction(a)
        m = mb.addMenu("&Yardım")
        m.addAction(self.a_hakkinda)

        # araç çubuğu 1: dosya + görünüm
        tb = self.addToolBar("Dosya")
        tb.setMovable(False)
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        tb.addAction(self.a_ac)
        tb.addAction(self.a_kaydet)
        tb.addSeparator()
        tb.addAction(self.a_geri)
        tb.addAction(self.a_ileri)
        tb.addSeparator()
        b = QtWidgets.QToolButton()
        b.setText("−")
        b.clicked.connect(self.a_uzak.trigger)
        tb.addWidget(b)
        self.zoom_kutu = QtWidgets.QComboBox()
        self.zoom_kutu.setEditable(True)
        self.zoom_kutu.addItems(["%50", "%75", "%100", "%125", "%150", "%200", "%300",
                                 "Genişlik", "Sayfa"])
        self.zoom_kutu.setMinimumWidth(90)
        self.zoom_kutu.activated.connect(self._zoom_kutudan)
        self.zoom_kutu.lineEdit().returnPressed.connect(self._zoom_kutudan)
        tb.addWidget(self.zoom_kutu)
        b = QtWidgets.QToolButton()
        b.setText("+")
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
        tb.addAction(self.a_birlestir)
        tb.addAction(self.a_bol)
        tb.addAction(self.a_ayikla)
        bosluk = QtWidgets.QWidget()
        bosluk.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred)
        tb.addWidget(bosluk)
        self.arama = QtWidgets.QLineEdit()
        self.arama.setPlaceholderText("Belgede ara (Enter)")
        self.arama.setClearButtonEnabled(True)
        self.arama.setMaximumWidth(260)
        self.arama.returnPressed.connect(lambda: self.ara(1))
        tb.addWidget(self.arama)
        b = QtWidgets.QToolButton()
        b.setText("▲")
        b.setToolTip("Önceki (Shift+F3)")
        b.clicked.connect(lambda: self.ara(-1))
        tb.addWidget(b)
        b = QtWidgets.QToolButton()
        b.setText("▼")
        b.setToolTip("Sonraki (F3)")
        b.clicked.connect(lambda: self.ara(1))
        tb.addWidget(b)
        QShortcut(QtGui.QKeySequence("F3"), self, activated=lambda: self.ara(1))
        QShortcut(QtGui.QKeySequence("Shift+F3"), self, activated=lambda: self.ara(-1))

        # araç çubuğu 2: düzenleme araçları
        self.addToolBarBreak()
        tb2 = self.addToolBar("Düzenleme")
        tb2.setMovable(False)
        tb2.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.arac_grubu = QActionGroup(self)
        self.arac_grubu.setExclusive(True)
        for anahtar, etiket, ipucu, _ in ARACLAR:
            a = QAction(etiket, self)
            a.setCheckable(True)
            a.setToolTip(ipucu)
            a.setStatusTip(ipucu)
            a.setData(anahtar)
            if anahtar == "imlec":
                a.setChecked(True)
            a.triggered.connect(lambda _=False, k=anahtar: self.arac_sec(k))
            self.arac_grubu.addAction(a)
            tb2.addAction(a)
        tb2.addSeparator()
        tb2.addAction(self.a_sol)
        tb2.addAction(self.a_sag)
        tb2.addAction(self.a_sil)
        QShortcut(QtGui.QKeySequence("Esc"), self, activated=lambda: self.arac_sec("imlec"))

        # orta alan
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
            "<p style='font-size:28px;'><b>PDF Aracı</b></p>"
            "<p>Bir PDF açmak için <b>Ctrl+O</b>'ya bas ya da dosyayı buraya sürükle.</p>"
            "<p>Birleştirmek için <b>Araçlar → PDF birleştir</b> (Ctrl+M).</p></div>")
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
        if len(yollar) > 1:
            d = BirlestirDiyalog(self, yollar)
            if exec_(d):
                self._birlestir_calistir(d)
        elif pdfler:
            self.ac(pdfler[0])
        elif yollar and yollar[0].lower().endswith(I.RESIM_UZANTILARI):
            self.resimden_pdf(yollar)

    def closeEvent(self, ev):
        if self.kaydedilsin_mi():
            self._ayarlar().setValue("pencere", self.saveGeometry())
            ev.accept()
        else:
            ev.ignore()

    def keyPressEvent(self, ev):
        if self.doc is not None:
            if ev.key() in (Qt.Key_PageDown,) and ev.modifiers() & Qt.ControlModifier:
                self.sayfaya_git(self.gecerli + 1)
                return
            if ev.key() in (Qt.Key_PageUp,) and ev.modifiers() & Qt.ControlModifier:
                self.sayfaya_git(self.gecerli - 1)
                return
            if ev.key() == Qt.Key_Home and ev.modifiers() & Qt.ControlModifier:
                self.sayfaya_git(0)
                return
            if ev.key() == Qt.Key_End and ev.modifiers() & Qt.ControlModifier:
                self.sayfaya_git(self.doc.page_count - 1)
                return
        super().keyPressEvent(ev)

    # ---------- ayarlar ----------
    def _ayarlar(self):
        return QtCore.QSettings("PDFAraci", "PDFAraci")

    def _son_ekle(self, yol):
        s = self._ayarlar()
        liste = [y for y in (s.value("son") or []) if y != yol]
        if isinstance(liste, str):
            liste = [liste]
        liste.insert(0, yol)
        s.setValue("son", liste[:10])

    def _son_menu_doldur(self):
        self.son_menu.clear()
        liste = self._ayarlar().value("son") or []
        if isinstance(liste, str):
            liste = [liste]
        liste = [y for y in liste if os.path.isfile(y)]
        if not liste:
            a = self.son_menu.addAction("(boş)")
            a.setEnabled(False)
        for y in liste:
            a = self.son_menu.addAction(y)
            a.triggered.connect(lambda _=False, y=y: self.ac(y))

    # ---------- belge ----------
    def ac_diyalog(self):
        yol, _ = QtWidgets.QFileDialog.getOpenFileName(
            self, "PDF aç", self._son_klasor(), "PDF dosyaları (*.pdf);;Tüm dosyalar (*)")
        if yol:
            self.ac(yol)

    def _son_klasor(self):
        if self.yol:
            return os.path.dirname(self.yol)
        return self._ayarlar().value("klasor") or ""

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
                self, "Şifreli PDF", f"{os.path.basename(yol)} için şifre:",
                QtWidgets.QLineEdit.Password)
            if not ok:
                return
            if not doc.authenticate(sifre):
                self.hata("Şifre yanlış.")
        self.doc = doc
        self.yol = yol
        self.sifre = sifre
        self.degisti = False
        self.geri.clear()
        self.ileri.clear()
        self.arama_sonuclari = []
        self.gecerli = 0
        self._ayarlar().setValue("klasor", os.path.dirname(yol))
        self._son_ekle(yol)
        self.yeniden_kur()
        QtCore.QTimer.singleShot(0, self.genislige_sigdir)

    def belge_kapat(self):
        if not self.kaydedilsin_mi():
            return
        self.doc = None
        self.yol = None
        self.degisti = False
        self.geri.clear()
        self.ileri.clear()
        self.yeniden_kur()

    def kaydedilsin_mi(self):
        if self.doc is None or not self.degisti:
            return True
        c = QtWidgets.QMessageBox.question(
            self, UYGULAMA, "Değişiklikler kaydedilsin mi?",
            QtWidgets.QMessageBox.Save | QtWidgets.QMessageBox.Discard |
            QtWidgets.QMessageBox.Cancel, QtWidgets.QMessageBox.Save)
        if c == QtWidgets.QMessageBox.Save:
            return self.kaydet()
        return c == QtWidgets.QMessageBox.Discard

    def kaydet(self):
        if self.doc is None:
            return False
        if not self.yol:
            return self.farkli_kaydet()
        return self._kaydet_yol(self.yol, self.sifre)

    def _kaydet_yol(self, yol, sifre=None):
        try:
            I.kaydet(self.doc, yol, sifre)
        except Exception as e:  # noqa: BLE001
            self.hata(f"Kaydedilemedi:\n{e}\n\nDosya başka bir programda açık olabilir.")
            return False
        self.yol = yol
        self.degisti = False
        self._son_ekle(yol)
        self._durum_guncelle()
        self.durum.showMessage(f"Kaydedildi: {yol}", 5000)
        return True

    def _kaydet_yolu_sor(self, baslik, onek=""):
        ad = os.path.splitext(os.path.basename(self.yol or "belge.pdf"))[0]
        varsayilan = os.path.join(self._son_klasor(), f"{ad}{onek}.pdf")
        yol, _ = QtWidgets.QFileDialog.getSaveFileName(self, baslik, varsayilan,
                                                       "PDF dosyaları (*.pdf)")
        if yol and not yol.lower().endswith(".pdf"):
            yol += ".pdf"
        return yol

    def farkli_kaydet(self):
        if self.doc is None:
            return False
        yol = self._kaydet_yolu_sor("Farklı kaydet")
        return bool(yol) and self._kaydet_yol(yol, self.sifre)

    def sifreli_kaydet(self):
        if self.doc is None:
            return
        s1, ok = QtWidgets.QInputDialog.getText(self, "Şifreli kaydet", "Yeni şifre:",
                                                QtWidgets.QLineEdit.Password)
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
        self.bilgi(f"Kaydedildi: {yol}\n\n{once / 1048576:.2f} MB → {sonra / 1048576:.2f} MB")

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
                pix = self.doc[s].get_pixmap(dpi=dpi, alpha=False)
                img = pixmap_to_qimage(pix)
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
            self.geri.pop()
            self.hata(f"İşlem yapılamadı:\n{e}")
            return
        self.degisti = True
        self.sayfa_yenile(sayfa_no)

    def belge_duzenle(self, fn, sayfa=None):
        """Sayfa yapısını değiştiren işlem (geri alınabilir)."""
        self.anlik_kaydet()
        try:
            fn(self.doc)
        except Exception as e:  # noqa: BLE001
            self.geri.pop()
            self.hata(f"İşlem yapılamadı:\n{e}")
            return False
        self.degisti = True
        if sayfa is not None:
            self.gecerli = sayfa
        self.gecerli = max(0, min(self.gecerli, self.doc.page_count - 1))
        self.yeniden_kur(koru=True)
        return True

    # ---------- görünüm ----------
    def yeniden_kur(self, koru=False):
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
            boyut = QtCore.QSize(120, int(120 * r.height / max(r.width, 1)))
            bos = QtGui.QPixmap(boyut)
            bos.fill(QtGui.QColor("#eeeeee"))
            it.setIcon(QtGui.QIcon(bos))
            self.kucukler.addItem(it)
        self._kucuk_sira = list(range(self.doc.page_count))
        self.kucuk_zamanlayici.start()
        self.sayfa_kutu.blockSignals(True)
        self.sayfa_kutu.setMaximum(self.doc.page_count)
        self.sayfa_kutu.blockSignals(False)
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
        alt = ust + self.kaydirma.viewport().height()
        return w.y() + w.height() > ust and w.y() < alt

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
            pix = self.doc[i].get_pixmap(matrix=pymupdf.Matrix(KUCUK_RESIM_OLCEK * 1.2,
                                                                KUCUK_RESIM_OLCEK * 1.2),
                                         alpha=False)
            self.kucukler.item(i).setIcon(QtGui.QIcon(QtGui.QPixmap.fromImage(pixmap_to_qimage(pix))))

    def sayfa_yenile(self, no):
        if 0 <= no < len(self.sayfalar):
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
                w.resim = None  # belleği boşalt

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
        QtCore.QTimer.singleShot(0, lambda: (sb.setValue(int(oran * sb.maximum())),
                                             self.gorunenleri_ciz()))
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
        for a in (self.a_sag, self.a_sol, self.a_sil, None, self.a_ayikla, None,
                  self.a_bos, self.a_pdf_ekle, self.a_resim_sayfa):
            menu.addSeparator() if a is None else menu.addAction(a)
        exec_(menu, self.kucukler.mapToGlobal(pos))

    def secili_sayfalar(self):
        if self.doc is None:
            return []
        s = sorted(self.kucukler.row(it) for it in self.kucukler.selectedItems())
        return s or [self.gecerli]

    def _durum_guncelle(self):
        var = self.doc is not None
        for a in (self.a_kaydet, self.a_farkli, self.a_sifreli, self.a_kucult, self.a_yazdir,
                  self.a_kapat, self.a_sag, self.a_sol, self.a_sil, self.a_ayikla,
                  self.a_aralik_ayikla, self.a_bos, self.a_pdf_ekle, self.a_resim_sayfa,
                  self.a_bol, self.a_resme, self.a_metin_aktar, self.a_bilgi, self.a_kopyala,
                  self.a_yak, self.a_uzak, self.a_genislik, self.a_sayfa, self.a_gercek):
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
            r = self.doc[self.gecerli].rect if n else pymupdf.Rect()
            self.durum_etiket.setText(
                f"Sayfa {self.gecerli + 1}/{n}  ·  {r.width * 25.4 / 72:.0f}×"
                f"{r.height * 25.4 / 72:.0f} mm  ·  %{round(self.zoom * 100)}")
        else:
            self.sayfa_toplam.setText(" / 0 ")
            self.durum_etiket.setText("")

    # ---------- araçlar ----------
    def arac_sec(self, anahtar):
        self.arac = anahtar
        for a in self.arac_grubu.actions():
            a.setChecked(a.data() == anahtar)
        imlec = {"imlec": Qt.ArrowCursor, "metin": Qt.IBeamCursor, "not": Qt.PointingHandCursor,
                 "kalem": Qt.CrossCursor}.get(anahtar, Qt.CrossCursor)
        for w in self.sayfalar:
            w.setCursor(imlec)
        ipucu = dict((a[0], a[2]) for a in ARACLAR)[anahtar]
        self.durum.showMessage(ipucu, 8000)

    def metin_ekle(self, no, nokta):
        d = MetinDiyalog(self)
        if not exec_(d):
            return
        metin, boyut, renk = d.deger()
        if not metin.strip():
            return
        self.duzenle(lambda pg: I.metin_yaz(pg, nokta, metin, boyut, renk), no)

    def not_ekle(self, no, nokta):
        metin, ok = QtWidgets.QInputDialog.getMultiLineText(self, "Not ekle", "Not:")
        if ok and metin.strip():
            self.duzenle(lambda pg: I.not_ekle(pg, nokta, metin), no)

    def alan_islemi(self, arac, no, r):
        if arac == "sec":
            metin = I.alan_metni(self.doc[no], r)
            self.panoya(metin)
            return
        if arac == "vurgu":
            self.duzenle(lambda pg: I.vurgula(pg, r), no)
        elif arac == "kutu":
            self.duzenle(lambda pg: I.kutu(pg, r), no)
        elif arac == "beyaz":
            self.duzenle(lambda pg: I.beyazlat(pg, r), no)
        elif arac == "resim":
            yol, _ = QtWidgets.QFileDialog.getOpenFileName(
                self, "Resim ya da imza seç", self._son_klasor(),
                "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
            if yol:
                self.duzenle(lambda pg: I.resim_ekle(pg, r, yol), no)

    def aciklama_sil(self, no, nokta):
        def sil(pg):
            a = I.nokta_altindaki_not(pg, nokta)
            if a is not None:
                pg.delete_annot(a)
        self.duzenle(sil, no)

    def panoya(self, metin):
        QtWidgets.QApplication.clipboard().setText(metin or "")
        self.durum.showMessage(f"Panoya kopyalandı ({len(metin or '')} karakter).", 4000)

    def sayfa_metni_kopyala(self):
        if self.doc is not None:
            self.panoya(self.doc[self.gecerli].get_text("text", sort=True))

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
            # geçerli sayfadan başla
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
        self.durum.showMessage(
            f"'{metin}': {self.arama_indeks + 1} / {len(self.arama_sonuclari)} sonuç", 8000)
        self._tum_sayfalar_guncelle()

    def _tum_sayfalar_guncelle(self):
        for w in self.sayfalar:
            w.update()

    # ---------- sayfa işlemleri ----------
    def sayfa_dondur(self, sayfalar, aci):
        if self.doc is None or not sayfalar:
            return
        self.belge_duzenle(lambda d: I.dondur(d, sayfalar, aci))
        self._secimi_geri_yukle(sayfalar)

    def _secimi_geri_yukle(self, sayfalar):
        for s in sayfalar:
            if 0 <= s < self.kucukler.count():
                self.kucukler.item(s).setSelected(True)

    def sayfa_sil(self, sayfalar):
        if self.doc is None or not sayfalar:
            return
        if len(sayfalar) >= self.doc.page_count:
            self.hata("Tüm sayfalar silinemez; en az bir sayfa kalmalı.")
            return
        c = QtWidgets.QMessageBox.question(
            self, UYGULAMA, f"{len(sayfalar)} sayfa silinsin mi? (Geri al: Ctrl+Z)")
        if c != QtWidgets.QMessageBox.Yes:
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
            f"Sayfalar (örnek: 1-3, 7, 10-). Belge {self.doc.page_count} sayfa.\n"
            "Hepsi tek PDF'de birleşir:")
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
        if not yol:
            return
        k = self.gecerli + 1
        self.belge_duzenle(lambda d: I.sayfa_ekle_pdf(d, yol, k), sayfa=k)

    def resim_sayfa_ekle(self):
        if self.doc is None:
            return
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Resimler", self._son_klasor(),
            "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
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
        d = BirlestirDiyalog(self, [self.yol] if self.yol and not self.degisti else None)
        if exec_(d):
            self._birlestir_calistir(d)

    def _birlestir_calistir(self, d):
        yollar = d.yollar()
        if len(yollar) < 2:
            self.hata("Birleştirmek için en az iki dosya ekle.")
            return
        cikti, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Birleşik PDF'yi kaydet",
            os.path.join(os.path.dirname(yollar[0]), "birlesik.pdf"), "PDF dosyaları (*.pdf)")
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
        d = BolDiyalog(self, self.doc.page_count)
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
        d = ResimeDiyalog(self, self.doc.page_count)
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
            yollar = I.pdf_to_resim(self.doc, sayfalar, klasor, ad, d.dpi.value(),
                                    d.bicim.currentText())
        self.bilgi(f"{len(yollar)} resim kaydedildi:\n{klasor}", klasor=klasor)

    def resimden_pdf(self, yollar=None):
        if not yollar:
            yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
                self, "Resimleri seç (sırayla)", self._son_klasor(),
                "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if not yollar:
            return
        a4 = QtWidgets.QMessageBox.question(
            self, UYGULAMA, "Sayfalar A4 boyutunda olsun mu?\n"
            "(Hayır: her sayfa resim boyutunda olur)") == QtWidgets.QMessageBox.Yes
        cikti, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "PDF'yi kaydet", os.path.join(os.path.dirname(yollar[0]), "resimler.pdf"),
            "PDF dosyaları (*.pdf)")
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
        ad = os.path.splitext(os.path.basename(self.yol or "belge"))[0]
        yol, _ = QtWidgets.QFileDialog.getSaveFileName(
            self, "Metni kaydet", os.path.join(self._son_klasor(), ad + ".txt"),
            "Metin dosyası (*.txt)")
        if not yol:
            return
        I.metni_disa_aktar(self.doc, yol)
        bos = all(not self.doc[i].get_text().strip() for i in range(min(5, self.doc.page_count)))
        ek = ("\n\nNot: Sayfalarda metin bulunamadı; belge taranmış (resim) olabilir."
              if bos else "")
        self.bilgi(f"Metin kaydedildi:\n{yol}{ek}")

    def belge_bilgisi(self):
        if self.doc is None:
            return
        md = self.doc.metadata or {}
        boyut = len(self.doc.tobytes()) / 1048576
        satirlar = [
            f"<b>Dosya:</b> {self.yol or 'Adsız'}",
            f"<b>Sayfa:</b> {self.doc.page_count}",
            f"<b>Boyut (yaklaşık):</b> {boyut:.2f} MB",
            f"<b>Başlık:</b> {md.get('title') or '-'}",
            f"<b>Yazar:</b> {md.get('author') or '-'}",
            f"<b>Oluşturan:</b> {md.get('creator') or '-'}",
            f"<b>Üretici:</b> {md.get('producer') or '-'}",
            f"<b>Biçim:</b> {md.get('format') or '-'}",
            f"<b>Şifreli:</b> {'Evet' if md.get('encryption') else 'Hayır'}",
        ]
        QtWidgets.QMessageBox.information(self, "Belge bilgileri", "<br>".join(satirlar))

    def hakkinda(self):
        QtWidgets.QMessageBox.about(
            self, "Hakkında",
            f"<b>{UYGULAMA}</b> {__version__}<br><br>"
            "PDF okuma, düzenleme, birleştirme, bölme ve ayıklama aracı.<br>"
            f"PyMuPDF {pymupdf.VersionBind} · Qt {QtCore.qVersion()}<br><br>"
            "Kısayollar: Ctrl+O aç · Ctrl+S kaydet · Ctrl+Z geri al · Ctrl+F ara · "
            "Ctrl+M birleştir · Ctrl+E seçili sayfaları kaydet · Del sayfa sil · "
            "Ctrl+R / Ctrl+L döndür · Ctrl+tekerlek yakınlaştır · F11 tam ekran")

    # ---------- yardımcılar ----------
    def hata(self, metin):
        QtWidgets.QMessageBox.warning(self, UYGULAMA, metin)

    def bilgi(self, metin, ac=None, klasor=None):
        k = QtWidgets.QMessageBox(self)
        k.setWindowTitle(UYGULAMA)
        k.setText(metin)
        k.setIcon(QtWidgets.QMessageBox.Information)
        ac_btn = k.addButton("Aç", QtWidgets.QMessageBox.ActionRole) if ac else None
        kl_btn = (k.addButton("Klasörü aç", QtWidgets.QMessageBox.ActionRole)
                  if (klasor or ac) else None)
        k.addButton("Tamam", QtWidgets.QMessageBox.AcceptRole)
        exec_(k)
        if ac_btn is not None and k.clickedButton() is ac_btn:
            self.ac(ac)
        elif kl_btn is not None and k.clickedButton() is kl_btn:
            QtGui.QDesktopServices.openUrl(
                QtCore.QUrl.fromLocalFile(klasor or os.path.dirname(ac)))

    class _Bekleme:
        def __enter__(self):
            QtWidgets.QApplication.setOverrideCursor(Qt.WaitCursor)
            QtWidgets.QApplication.processEvents()

        def __exit__(self, *a):
            QtWidgets.QApplication.restoreOverrideCursor()

    def _bekle(self):
        return self._Bekleme()


def calistir(argv=None):
    argv = list(sys.argv if argv is None else argv)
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
    p = AnaPencere()
    geo = p._ayarlar().value("pencere")
    if geo is not None:
        p.restoreGeometry(geo)
    if "--oztest" in argv:
        return _oztest(app, p)
    p.show()
    dosyalar = [a for a in argv[1:] if not a.startswith("-") and os.path.isfile(a)]
    if dosyalar:
        QtCore.QTimer.singleShot(0, lambda: p.ac(dosyalar[0]))
    return exec_(app)


def _oztest(app, p):
    """Paketlenmiş exe'nin eksiksiz olduğunu denetler (derleme sırasında)."""
    import tempfile
    klasor = tempfile.mkdtemp()
    d = pymupdf.open()
    for i in range(3):
        d.new_page().insert_text((72, 100), f"Sayfa {i + 1}")
    yol = os.path.join(klasor, "deneme.pdf")
    d.save(yol)
    p.show()
    p.ac(yol)
    app.processEvents()
    p.gorunenleri_ciz()
    cizildi = p.sayfalar[0].resim is not None
    p.duzenle(lambda pg: I.metin_yaz(pg, pymupdf.Point(72, 200), "Türkçe ğüşıöç", 12), 0)
    p.sayfa_dondur([1], 90)
    tamam = (cizildi and p.doc.page_count == 3 and "ğüşıöç" in p.doc[0].get_text()
             and p.doc[1].rotation == 90 and I.yazi_tipi_yolu() is not None)
    tamam = tamam and p._kaydet_yol(os.path.join(klasor, "kayit.pdf"))
    p.degisti = False
    print("OZTEST", "TAMAM" if tamam else "HATA")
    return 0 if tamam else 1
