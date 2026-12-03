"""İletişim kutuları."""
import json
import os

import pymupdf

from . import bilesenler as B
from . import islemler as I
from . import nesneler as N
from . import olustur as O
from . import yazitipleri as Y
from .qt import QActionGroup, QtCore, QtGui, QtWidgets, Qt, exec_  # noqa: F401


def _dugmeler(diyalog, tamam="Tamam", iptal="Vazgeç"):
    bb = QtWidgets.QDialogButtonBox()
    bb.addButton(tamam, QtWidgets.QDialogButtonBox.AcceptRole)
    bb.addButton(iptal, QtWidgets.QDialogButtonBox.RejectRole)
    bb.accepted.connect(diyalog.accept)
    bb.rejected.connect(diyalog.reject)
    return bb


def qt_yazitiplerini_yukle():
    """Programla gelen ve kullanıcının eklediği yazı tiplerini Qt'ye tanıtır."""
    for ad, yol in Y.kayit().tum_dosyalar():
        if Y.kayit().aileler[ad].kaynak in ("Program", "Eklenen"):
            QtGui.QFontDatabase.addApplicationFont(yol)


def ayarlar():
    from .arayuz import ayar_nesnesi
    return ayar_nesnesi()


def pixmap_to_qimage(pix):
    veri = bytes(pix.samples)
    fmt = QtGui.QImage.Format_RGB888 if pix.n == 3 else QtGui.QImage.Format_RGBA8888
    return QtGui.QImage(veri, pix.width, pix.height, pix.stride, fmt).copy()


# --------------------------------------------------------------------------
# QTextDocument -> sade HTML
# --------------------------------------------------------------------------

def _aile(fmt, varsayilan):
    """Biçimdeki yazı tipi ailesi; ayarlanmamışsa varsayılan. (Qt5 ve Qt6 güvenli)"""
    TF = QtGui.QTextFormat
    var = False
    for ad in ("FontFamilies", "FontFamily"):
        if hasattr(TF, ad) and fmt.hasProperty(getattr(TF, ad)):
            var = True
            break
    if not var:
        return varsayilan
    f = fmt.font()
    try:
        fams = f.families()
        if fams:
            return fams[0]
    except AttributeError:
        pass
    return f.family() or varsayilan


def _renk_css(brush):
    if brush.style() == Qt.NoBrush:
        return None
    return brush.color().name()


def belgeden_html(belge, varsayilan_aile, varsayilan_boyut):
    paragraflar = []
    blok = belge.begin()
    while blok.isValid():
        hiza = blok.blockFormat().alignment()
        if hiza & Qt.AlignHCenter:
            h = "center"
        elif hiza & Qt.AlignRight:
            h = "right"
        elif hiza & Qt.AlignJustify:
            h = "justify"
        else:
            h = "left"
        metin = blok.text()
        parcalar = []
        bicimler = blok.textFormats() if hasattr(blok, "textFormats") else []
        if not bicimler and metin:
            bicimler = [None]
        for fr in bicimler:
            if fr is None:
                bas, uz, fmt = 0, len(metin), blok.charFormat()
            else:
                bas, uz, fmt = fr.start, fr.length, fr.format
            parca = metin[bas:bas + uz].replace(" ", "\n").replace("￼", "")
            if not parca:
                continue
            boyut = fmt.fontPointSize() or varsayilan_boyut
            stil = [f"font-family:'{_aile(fmt, varsayilan_aile)}'", f"font-size:{boyut:g}pt"]
            f = fmt.font()
            if f.bold():
                stil.append("font-weight:bold")
            if fmt.fontItalic():
                stil.append("font-style:italic")
            dek = [d for d, v in (("underline", fmt.fontUnderline()),
                                  ("line-through", fmt.fontStrikeOut())) if v]
            if dek:
                stil.append("text-decoration:" + " ".join(dek))
            on = _renk_css(fmt.foreground())
            stil.append(f"color:{on or '#000000'}")
            arka = _renk_css(fmt.background())
            if arka:
                stil.append(f"background-color:{arka}")
            parcalar.append(f'<span style="{";".join(stil)}">{N._escape(parca)}</span>')
        if not parcalar:
            parcalar.append(f'<span style="font-size:{varsayilan_boyut:g}pt">&#160;</span>')
        paragraflar.append(f'<p style="text-align:{h}">' + "".join(parcalar) + "</p>")
        blok = blok.next()
    return "".join(paragraflar)


# --------------------------------------------------------------------------
# Metin kutusu düzenleyici
# --------------------------------------------------------------------------

VARSAYILAN_KUTU = {"dolgu": None, "dolgu_saydam": 1.0, "kenar": None, "kenar_kalin": 1.0,
                   "kenar_kesik": "duz", "yuvarlak": False, "ic_bosluk": 4, "satir": 1.2,
                   "sutun": 1, "sutun_bosluk": 12, "sutun_cizgi": False, "tasma": "uzat",
                   "saydam": 1.0}


class MetinKutusuDiyalog(QtWidgets.QDialog):
    """Biçimli metin: yazı tipi, boyut, kalın/italik/altı çizili/üstü çizili,
    yazı rengi, yazı arka planı, hizalama, kutu dolgusu, kenarlık, sütun."""

    def __init__(self, ust, html=None, kutu=None, genislik=300.0, yukseklik=None):
        super().__init__(ust)
        self.setWindowTitle("Metin kutusu")
        self.resize(900, 640)
        self.genislik = genislik
        self.yukseklik = yukseklik
        s = ayarlar()
        try:
            son = json.loads(s.value("metin_son") or "{}")
        except ValueError:
            son = {}
        self.kayit = Y.kayit()
        self.v_aile = son.get("aile") if son.get("aile") in self.kayit.aileler else self.kayit.varsayilan()
        self.v_boyut = float(son.get("boyut", 14))
        kutu = {**VARSAYILAN_KUTU, **(son.get("kutu") or {}), **(kutu or {})}

        ana = QtWidgets.QVBoxLayout(self)

        # --- yazı araç çubuğu
        tb = QtWidgets.QToolBar()
        tb.setIconSize(QtCore.QSize(18, 18))
        self.aile = QtWidgets.QComboBox()
        self.aile.setMinimumWidth(190)
        self.aile.setMaxVisibleItems(20)
        self.aile.setToolTip("Yazı tipi")
        self._aile_listesi()
        self.aile.currentTextChanged.connect(self._aile_degisti)
        tb.addWidget(self.aile)
        b = QtWidgets.QToolButton()
        b.setText("+")
        b.setToolTip("Yazı tipi ekle (.ttf / .otf)")
        b.clicked.connect(self._yazi_tipi_ekle)
        tb.addWidget(b)
        self.boyut = QtWidgets.QComboBox()
        self.boyut.setEditable(True)
        self.boyut.setToolTip("Yazı boyutu (pt)")
        for v in (6, 7, 8, 9, 10, 11, 12, 14, 16, 18, 20, 22, 24, 28, 32, 36, 40, 48, 60, 72, 96):
            self.boyut.addItem(str(v))
        self.boyut.setMinimumWidth(64)
        self.boyut.activated.connect(lambda _: self._boyut_degisti())
        self.boyut.lineEdit().editingFinished.connect(self._boyut_degisti)
        tb.addWidget(self.boyut)
        tb.addSeparator()
        self.a_kalin = self._bicim_dugme(tb, "K", "Kalın (Ctrl+B)", "Ctrl+B", bold=True)
        self.a_italik = self._bicim_dugme(tb, "İ", "İtalik (Ctrl+I)", "Ctrl+I", italic=True)
        self.a_alti = self._bicim_dugme(tb, "A", "Altı çizili (Ctrl+U)", "Ctrl+U", underline=True)
        self.a_ustu = self._bicim_dugme(tb, "Ü", "Üstü çizili", None, strike=True)
        self.a_kalin.toggled.connect(lambda v: self._bicim(lambda f: f.setFontWeight(
            QtGui.QFont.Bold if v else QtGui.QFont.Normal)))
        self.a_italik.toggled.connect(lambda v: self._bicim(lambda f: f.setFontItalic(v)))
        self.a_alti.toggled.connect(lambda v: self._bicim(lambda f: f.setFontUnderline(v)))
        self.a_ustu.toggled.connect(lambda v: self._bicim(lambda f: f.setFontStrikeOut(v)))
        tb.addSeparator()
        self.yazi_renk = B.RenkDugmesi("Yazı rengi", son.get("renk", [0, 0, 0]),
                                       ipucu="Yazı rengi (20 renk, 6 palet)")
        self.yazi_renk.degisti.connect(lambda r: self._bicim(
            lambda f: f.setForeground(QtGui.QBrush(B.rgb_qcolor(r) or QtGui.QColor("black")))))
        tb.addWidget(self.yazi_renk)
        self.vurgu_renk = B.RenkDugmesi("Yazı zemini", None, izin_yok=True, palet="Fosforlu",
                                        ipucu="Seçili yazının arka plan rengi")
        self.vurgu_renk.degisti.connect(self._vurgu)
        tb.addWidget(self.vurgu_renk)
        tb.addSeparator()
        self.hiza_grup = QActionGroup(self)
        for ikon_ad, ipucu, h in (("sola", "Sola hizala", Qt.AlignLeft), ("orta", "Ortala", Qt.AlignHCenter),
                                  ("saga", "Sağa hizala", Qt.AlignRight),
                                  ("yasla", "İki yana yasla", Qt.AlignJustify)):
            a = tb.addAction(B.ikon(ikon_ad), ipucu)
            a.setToolTip(ipucu)
            a.setCheckable(True)
            a.setData(int(h))
            self.hiza_grup.addAction(a)
            a.triggered.connect(lambda _=False, h=h: self.duzenleyici.setAlignment(h))
        self.hiza_grup.actions()[0].setChecked(True)
        ana.addWidget(tb)

        # --- kutu ayarları
        kutu_kutusu = QtWidgets.QGroupBox("Kutu ve yazdırma alanı")
        g = QtWidgets.QGridLayout(kutu_kutusu)
        self.dolgu = B.RenkDugmesi("Dolgu", kutu["dolgu"], izin_yok=True, palet="Pastel",
                                   ipucu="Kutunun dolgu rengi")
        self.dolgu_saydam = QtWidgets.QSpinBox()
        self.dolgu_saydam.setRange(10, 100)
        self.dolgu_saydam.setSuffix(" %")
        self.dolgu_saydam.setValue(int(kutu["dolgu_saydam"] * 100))
        self.dolgu_saydam.setToolTip("Kutunun dolgu renginin opaklığı (100 = tamamen dolu)")
        self.kutu_saydam = QtWidgets.QSpinBox()
        self.kutu_saydam.setRange(5, 100)
        self.kutu_saydam.setSuffix(" %")
        self.kutu_saydam.setValue(int(round(float(kutu.get("saydam", 1.0)) * 100)))
        self.kutu_saydam.setToolTip("Tüm kutunun (yazı + dolgu + kenarlık) opaklığı. Düşürürsen kutu silik görünür.")
        self.kenar = B.RenkDugmesi("Kenarlık", kutu["kenar"], izin_yok=True,
                                   ipucu="Kutunun kenarlık rengi")
        self.kenar_kalin = B.KalinlikKutusu(kutu["kenar_kalin"])
        self.kenar_kesik = B.KesikKutusu(kutu["kenar_kesik"])
        self.yuvarlak = QtWidgets.QCheckBox("Yuvarlak köşe")
        self.yuvarlak.setChecked(bool(kutu["yuvarlak"]))
        self.ic_bosluk = QtWidgets.QDoubleSpinBox()
        self.ic_bosluk.setRange(0, 60)
        self.ic_bosluk.setSuffix(" pt")
        self.ic_bosluk.setValue(float(kutu["ic_bosluk"]))
        self.satir = QtWidgets.QComboBox()
        for v in ("1.0", "1.15", "1.2", "1.5", "2.0", "2.5"):
            self.satir.addItem(v.replace(".", ","), float(v))
        self.satir.setCurrentIndex(max(0, self.satir.findData(float(kutu["satir"]))))
        self.sutun = QtWidgets.QSpinBox()
        self.sutun.setRange(1, 4)
        self.sutun.setValue(int(kutu["sutun"]))
        self.sutun_bosluk = QtWidgets.QDoubleSpinBox()
        self.sutun_bosluk.setRange(0, 100)
        self.sutun_bosluk.setSuffix(" pt")
        self.sutun_bosluk.setValue(float(kutu["sutun_bosluk"]))
        self.sutun_cizgi = QtWidgets.QCheckBox("Sütun çizgisi")
        self.sutun_cizgi.setChecked(bool(kutu["sutun_cizgi"]))
        self.tasma = QtWidgets.QComboBox()
        for k, ad in (("uzat", "Kutuyu uzat"), ("kucult", "Yazıyı küçült"), ("kes", "Taşanı kes")):
            self.tasma.addItem(ad, k)
        self.tasma.setCurrentIndex(max(0, self.tasma.findData(kutu["tasma"])))
        self.gen = QtWidgets.QDoubleSpinBox()
        self.gen.setRange(20, 3000)
        self.gen.setSuffix(" pt")
        self.gen.setValue(genislik)
        self.gen.setToolTip("Yazdırma alanının genişliği")
        self.yuk = QtWidgets.QDoubleSpinBox()
        self.yuk.setRange(0, 4000)
        self.yuk.setSuffix(" pt")
        self.yuk.setSpecialValueText("Otomatik")
        self.yuk.setValue(yukseklik or 0)
        self.yuk.setToolTip("Yazdırma alanının yüksekliği (0 = metne göre otomatik)")
        satirlar = [
            [("Dolgu:", self.dolgu), ("Dolgu opaklığı:", self.dolgu_saydam), ("", self.yuvarlak),
             ("Genişlik:", self.gen)],
            [("Kenarlık:", self.kenar), ("Kalınlık:", self.kenar_kalin), ("Çizgi:", self.kenar_kesik),
             ("Yükseklik:", self.yuk)],
            [("Sütun:", self.sutun), ("Sütun arası:", self.sutun_bosluk), ("", self.sutun_cizgi),
             ("Taşarsa:", self.tasma)],
            [("İç boşluk:", self.ic_bosluk), ("Satır aralığı:", self.satir),
             ("Kutu opaklığı:", self.kutu_saydam)],
        ]
        for r, satir in enumerate(satirlar):
            for c, (et, w) in enumerate(satir):
                if et:
                    g.addWidget(QtWidgets.QLabel(et), r, c * 2, Qt.AlignRight)
                g.addWidget(w, r, c * 2 + 1)
        ana.addWidget(kutu_kutusu)

        # --- düzenleyici + önizleme
        bolucu = QtWidgets.QSplitter()
        self.duzenleyici = QtWidgets.QTextEdit()
        self.duzenleyici.setAcceptRichText(True)
        self.duzenleyici.setPlaceholderText("Yazını buraya yaz. Bir bölümü seçip biçimini değiştirebilirsin.")
        bolucu.addWidget(self.duzenleyici)
        sag = QtWidgets.QWidget()
        sl = QtWidgets.QVBoxLayout(sag)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.addWidget(QtWidgets.QLabel("Önizleme (PDF'de böyle görünecek):"))
        self.onizleme = QtWidgets.QLabel()
        self.onizleme.setAlignment(Qt.AlignCenter)
        self.onizleme.setMinimumWidth(300)
        self.onizleme.setStyleSheet("background:#5f6368; padding:8px;")
        kay = QtWidgets.QScrollArea()
        kay.setWidgetResizable(True)
        kay.setWidget(self.onizleme)
        sl.addWidget(kay, 1)
        self.uyari = QtWidgets.QLabel()
        self.uyari.setStyleSheet("color:#c62828;")
        sl.addWidget(self.uyari)
        bolucu.addWidget(sag)
        bolucu.setSizes([520, 360])
        ana.addWidget(bolucu, 1)
        ana.addWidget(_dugmeler(self))

        varsayilan = QtGui.QFont(self.v_aile)
        varsayilan.setPointSizeF(self.v_boyut)
        self.duzenleyici.document().setDefaultFont(varsayilan)
        self.duzenleyici.document().setDefaultStyleSheet("p { margin:0; }")
        if html:
            self.duzenleyici.setHtml(html)
            c = self.duzenleyici.textCursor()
            c.movePosition(QtGui.QTextCursor.End)
            self.duzenleyici.setTextCursor(c)
        else:
            f = QtGui.QTextCharFormat()
            f.setFontFamily(self.v_aile) if not hasattr(f, "setFontFamilies") else f.setFontFamilies([self.v_aile])
            f.setFontPointSize(self.v_boyut)
            f.setForeground(QtGui.QBrush(B.rgb_qcolor(son.get("renk", [0, 0, 0]))))
            self.duzenleyici.setCurrentCharFormat(f)
        self.duzenleyici.currentCharFormatChanged.connect(self._bicim_goster)
        self.duzenleyici.cursorPositionChanged.connect(self._hiza_goster)
        self._bicim_goster(self.duzenleyici.currentCharFormat())

        self.zaman = QtCore.QTimer(self)
        self.zaman.setSingleShot(True)
        self.zaman.setInterval(350)
        self.zaman.timeout.connect(self._onizle)
        self.duzenleyici.textChanged.connect(self.zaman.start)
        for w in (self.dolgu, self.kenar, self.kenar_kalin, self.kenar_kesik):
            w.degisti.connect(lambda *_: self.zaman.start())
        for w in (self.dolgu_saydam, self.kutu_saydam, self.ic_bosluk, self.sutun, self.sutun_bosluk, self.gen,
                  self.yuk):
            w.valueChanged.connect(lambda *_: self.zaman.start())
        for w in (self.yuvarlak, self.sutun_cizgi):
            w.toggled.connect(lambda *_: self.zaman.start())
        for w in (self.satir, self.tasma):
            w.currentIndexChanged.connect(lambda *_: self.zaman.start())
        self.duzenleyici.setFocus()
        QtCore.QTimer.singleShot(50, self._onizle)

    # --- yardımcılar
    def _aile_listesi(self):
        self.aile.blockSignals(True)
        self.aile.clear()
        self.aile.addItems(self.kayit.adlar())
        for i in range(self.aile.count()):
            ad = self.aile.itemText(i)
            self.aile.setItemData(i, QtGui.QFont(ad, 11), Qt.FontRole)
            kaynak = self.kayit.aileler[ad].kaynak
            self.aile.setItemData(i, f"{ad} — {kaynak}", Qt.ToolTipRole)
        self.aile.setCurrentText(self.v_aile)
        self.aile.blockSignals(False)

    def _yazi_tipi_ekle(self):
        yollar, _ = QtWidgets.QFileDialog.getOpenFileNames(
            self, "Yazı tipi ekle", "", "Yazı tipleri (*.ttf *.otf)")
        eklenen, eksik = [], []
        for y in yollar:
            try:
                ad, tr = self.kayit.ekle(y)
            except Exception as e:  # noqa: BLE001
                QtWidgets.QMessageBox.warning(self, "Yazı tipi", f"Eklenemedi:\n{y}\n\n{e}")
                continue
            QtGui.QFontDatabase.addApplicationFont(
                os.path.join(Y.kullanici_klasoru(), os.path.basename(y)))
            eklenen.append(ad)
            if not tr:
                eksik.append(ad)
        if eklenen:
            self._aile_listesi()
            self.aile.setCurrentText(eklenen[-1])
            ek = ("\n\nUyarı: şu yazı tiplerinde bazı Türkçe harfler yok: " + ", ".join(eksik)) if eksik else ""
            QtWidgets.QMessageBox.information(self, "Yazı tipi", "Eklendi: " + ", ".join(eklenen) + ek)

    def _bicim_dugme(self, tb, metin, ipucu, kisayol, bold=False, italic=False, underline=False,
                     strike=False):
        a = tb.addAction(metin)
        f = QtGui.QFont()
        f.setBold(bold)
        f.setItalic(italic)
        f.setUnderline(underline)
        f.setStrikeOut(strike)
        a.setFont(f)
        a.setToolTip(ipucu)
        a.setCheckable(True)
        if kisayol:
            a.setShortcut(QtGui.QKeySequence(kisayol))
        return a

    def _bicim(self, fn):
        f = QtGui.QTextCharFormat()
        fn(f)
        c = self.duzenleyici.textCursor()
        if not c.hasSelection():
            self.duzenleyici.mergeCurrentCharFormat(f)
        else:
            c.mergeCharFormat(f)
            self.duzenleyici.mergeCurrentCharFormat(f)
        self.duzenleyici.setFocus()

    def _aile_degisti(self, ad):
        if not ad:
            return

        def fn(f):
            if hasattr(f, "setFontFamilies"):
                f.setFontFamilies([ad])
            else:
                f.setFontFamily(ad)
        self._bicim(fn)
        aile = self.kayit.aileler.get(ad)
        if aile:
            self.a_kalin.setEnabled(aile.var_mi("b"))
            self.a_italik.setEnabled(aile.var_mi("i"))

    def _boyut_degisti(self):
        try:
            v = float(self.boyut.currentText().replace(",", "."))
        except ValueError:
            return
        if 2 <= v <= 400:
            self._bicim(lambda f: f.setFontPointSize(v))

    def _vurgu(self, r):
        if r is None:
            self._bicim(lambda f: f.setBackground(QtGui.QBrush(Qt.NoBrush)))
            c = self.duzenleyici.textCursor()
            fmt = QtGui.QTextCharFormat()
            fmt.clearBackground()
            c.mergeCharFormat(fmt)
        else:
            self._bicim(lambda f: f.setBackground(QtGui.QBrush(B.rgb_qcolor(r))))

    def _bicim_goster(self, f):
        for a, v in ((self.a_kalin, f.font().bold()), (self.a_italik, f.fontItalic()),
                     (self.a_alti, f.fontUnderline()), (self.a_ustu, f.fontStrikeOut())):
            a.blockSignals(True)
            a.setChecked(bool(v))
            a.blockSignals(False)
        ad = _aile(f, self.v_aile)
        self.aile.blockSignals(True)
        self.aile.setCurrentText(ad)
        self.aile.blockSignals(False)
        aile = self.kayit.aileler.get(ad)
        if aile:
            self.a_kalin.setEnabled(aile.var_mi("b"))
            self.a_italik.setEnabled(aile.var_mi("i"))
        self.boyut.blockSignals(True)
        self.boyut.setEditText(f"{(f.fontPointSize() or self.v_boyut):g}")
        self.boyut.blockSignals(False)
        if f.foreground().style() != Qt.NoBrush:
            c = f.foreground().color()
            self.yazi_renk.renk_ayarla([c.redF(), c.greenF(), c.blueF()])

    def _hiza_goster(self):
        h = int(self.duzenleyici.alignment())
        for a in self.hiza_grup.actions():
            if int(a.data()) & h:
                a.setChecked(True)
                break

    # --- sonuç
    def html(self):
        return belgeden_html(self.duzenleyici.document(), self.v_aile, self.v_boyut)

    def kutu(self):
        return {"dolgu": self.dolgu.renk(), "dolgu_saydam": self.dolgu_saydam.value() / 100,
                "kenar": self.kenar.renk(), "kenar_kalin": self.kenar_kalin.deger(),
                "kenar_kesik": self.kenar_kesik.deger(), "yuvarlak": self.yuvarlak.isChecked(),
                "ic_bosluk": self.ic_bosluk.value(), "satir": self.satir.currentData(),
                "sutun": self.sutun.value(), "sutun_bosluk": self.sutun_bosluk.value(),
                "sutun_cizgi": self.sutun_cizgi.isChecked(), "tasma": self.tasma.currentData(),
                "saydam": self.kutu_saydam.value() / 100}

    def olcu(self):
        """(genişlik, yükseklik | None)"""
        return self.gen.value(), (self.yuk.value() or None)

    def spec(self):
        g, h = self.olcu()
        s = {"tur": "metin", "html": self.html(), "oto_yukseklik": h is None}
        s.update(self.kutu())
        return s, g, h or 40

    def _onizle(self):
        if not self.duzenleyici.toPlainText().strip():
            self.onizleme.setPixmap(QtGui.QPixmap())
            self.onizleme.setText("<span style='color:#eee'>(boş)</span>")
            self.uyari.setText("")
            return
        try:
            s, g, h = self.spec()
            belge, yeni_h, tasti = N.metin_sayfasi(s, g, h)
            olcek = min(2.0, 340 / max(g, 1))
            pix = belge[0].get_pixmap(matrix=pymupdf.Matrix(olcek * 1.4, olcek * 1.4), alpha=False)
            img = pixmap_to_qimage(pix)
            pm = QtGui.QPixmap.fromImage(img)
            pm.setDevicePixelRatio(1.4)
            self.onizleme.setPixmap(pm)
            self.uyari.setText("Metin alana sığmıyor; taşan kısım kesilecek." if tasti else "")
        except Exception as e:  # noqa: BLE001
            self.onizleme.setText(f"<span style='color:#fff'>Önizleme hatası: {e}</span>")

    def accept(self):
        if not self.duzenleyici.toPlainText().strip():
            QtWidgets.QMessageBox.information(self, "Metin kutusu", "Metin boş.")
            return
        c = self.duzenleyici.currentCharFormat()
        r = self.yazi_renk.renk()
        ayarlar().setValue("metin_son", json.dumps({
            "aile": _aile(c, self.v_aile), "boyut": c.fontPointSize() or self.v_boyut,
            "renk": r, "kutu": self.kutu()}))
        super().accept()


# --------------------------------------------------------------------------
# Yeni PDF
# --------------------------------------------------------------------------

class YeniPdfDiyalog(QtWidgets.QDialog):
    def __init__(self, ust):
        super().__init__(ust)
        self.setWindowTitle("Yeni PDF oluştur")
        self.resize(940, 640)
        ana = QtWidgets.QHBoxLayout(self)
        sol = QtWidgets.QVBoxLayout()
        form = QtWidgets.QFormLayout()
        self.boyut = QtWidgets.QComboBox()
        self.boyut.addItems(list(O.BOYUTLAR))
        self.yon = QtWidgets.QComboBox()
        self.yon.addItems(["Dikey", "Yatay"])
        self.sayfa = QtWidgets.QSpinBox()
        self.sayfa.setRange(1, 500)
        self.kenar = QtWidgets.QDoubleSpinBox()
        self.kenar.setRange(0, 80)
        self.kenar.setValue(20)
        self.kenar.setSuffix(" mm")
        self.sutun = QtWidgets.QSpinBox()
        self.sutun.setRange(1, 4)
        self.aralik = QtWidgets.QDoubleSpinBox()
        self.aralik.setRange(0, 50)
        self.aralik.setValue(8)
        self.aralik.setSuffix(" mm")
        self.ayirici = QtWidgets.QComboBox()
        for k, ad in (("yok", "Yok"), ("duz", "Düz çizgi"), ("kesikli", "Kesikli çizgi")):
            self.ayirici.addItem(ad, k)
        self.sablon = QtWidgets.QComboBox()
        for k, ad in O.SABLONLAR.items():
            self.sablon.addItem(ad, k)
        self.satir_mm = QtWidgets.QDoubleSpinBox()
        self.satir_mm.setRange(3, 30)
        self.satir_mm.setValue(8)
        self.satir_mm.setSuffix(" mm")
        self.ust_bilgi = QtWidgets.QCheckBox("Üst bilgi satırı")
        self.ust_alan = QtWidgets.QLineEdit("Ad Soyad, Sınıf, Tarih")
        self.ust_alan.setToolTip("Virgülle ayır")
        self.ust_alan.setEnabled(False)
        self.ust_bilgi.toggled.connect(self.ust_alan.setEnabled)
        for et, w in (("Sayfa boyutu:", self.boyut), ("Yön:", self.yon), ("En az sayfa:", self.sayfa),
                      ("Kenar boşluğu:", self.kenar), ("Sütun sayısı:", self.sutun),
                      ("Sütun arası:", self.aralik), ("Sütun ayırıcı:", self.ayirici),
                      ("Sayfa şablonu:", self.sablon), ("Satır/kare aralığı:", self.satir_mm),
                      ("", self.ust_bilgi), ("Alanlar:", self.ust_alan)):
            form.addRow(et, w)
        sol.addLayout(form)
        sol.addWidget(QtWidgets.QLabel("Metin (isteğe bağlı; sütunlara ve sayfalara akar):"))
        ms = QtWidgets.QHBoxLayout()
        self.aile = QtWidgets.QComboBox()
        self.aile.addItems(Y.kayit().adlar())
        self.aile.setCurrentText(Y.kayit().varsayilan())
        self.mboyut = QtWidgets.QSpinBox()
        self.mboyut.setRange(6, 72)
        self.mboyut.setValue(11)
        self.mboyut.setSuffix(" pt")
        self.mhiza = QtWidgets.QComboBox()
        for k, ad in (("left", "Sola"), ("justify", "İki yana"), ("center", "Ortala"), ("right", "Sağa")):
            self.mhiza.addItem(ad, k)
        ms.addWidget(self.aile, 1)
        ms.addWidget(self.mboyut)
        ms.addWidget(self.mhiza)
        sol.addLayout(ms)
        self.metin = QtWidgets.QPlainTextEdit()
        self.metin.setPlaceholderText("İstersen buraya metin yapıştır. Boş bırakırsan boş sayfalar oluşur.")
        sol.addWidget(self.metin, 1)
        sol.addWidget(_dugmeler(self, "Oluştur"))
        ana.addLayout(sol, 1)
        self.onizleme = QtWidgets.QLabel()
        self.onizleme.setAlignment(Qt.AlignCenter)
        self.onizleme.setMinimumWidth(320)
        self.onizleme.setStyleSheet("background:#5f6368;")
        ana.addWidget(self.onizleme)
        self.zaman = QtCore.QTimer(self)
        self.zaman.setSingleShot(True)
        self.zaman.setInterval(400)
        self.zaman.timeout.connect(self._onizle)
        for w in (self.boyut, self.yon, self.ayirici, self.sablon, self.aile, self.mhiza):
            w.currentIndexChanged.connect(lambda *_: self.zaman.start())
        for w in (self.sayfa, self.kenar, self.sutun, self.aralik, self.satir_mm, self.mboyut):
            w.valueChanged.connect(lambda *_: self.zaman.start())
        self.ust_bilgi.toggled.connect(lambda *_: self.zaman.start())
        self.ust_alan.textChanged.connect(lambda *_: self.zaman.start())
        self.metin.textChanged.connect(self.zaman.start)
        QtCore.QTimer.singleShot(30, self._onizle)

    def parametreler(self):
        metin = self.metin.toPlainText()
        html = None
        if metin.strip():
            html = N.duz_metinden_html(metin, self.aile.currentText(), self.mboyut.value(),
                                       hiza=self.mhiza.currentData())
        alanlar = [a.strip() for a in self.ust_alan.text().split(",") if a.strip()] \
            if self.ust_bilgi.isChecked() else None
        return dict(boyut=self.boyut.currentText(), yatay=self.yon.currentIndex() == 1,
                    sayfa_sayisi=self.sayfa.value(), kenar_mm=self.kenar.value(),
                    sutun=self.sutun.value(), aralik_mm=self.aralik.value(),
                    ayirici=self.ayirici.currentData(), sablon=self.sablon.currentData(),
                    satir_mm=self.satir_mm.value(), ust_bilgi=alanlar, html=html)

    def belge(self):
        return O.yeni_pdf(**self.parametreler())

    def _onizle(self):
        try:
            p = self.parametreler()
            p["sayfa_sayisi"] = 1
            if p["html"] and len(p["html"]) > 20000:
                p["html"] = p["html"][:20000]
            d = O.yeni_pdf(**p)
            pix = d[0].get_pixmap(dpi=40, alpha=False)
            self.onizleme.setPixmap(QtGui.QPixmap.fromImage(pixmap_to_qimage(pix)))
        except Exception as e:  # noqa: BLE001
            self.onizleme.setText(f"Önizleme hatası: {e}")


# --------------------------------------------------------------------------
# Word'e aktar
# --------------------------------------------------------------------------

class WordDiyalog(QtWidgets.QDialog):
    def __init__(self, ust, sayfa_sayisi):
        super().__init__(ust)
        self.setWindowTitle("Word belgesi olarak dışa aktar")
        self.n = sayfa_sayisi
        lay = QtWidgets.QVBoxLayout(self)
        g1 = QtWidgets.QGroupBox("Biçim")
        l1 = QtWidgets.QVBoxLayout(g1)
        from . import disaaktar
        bicimler = getattr(disaaktar, "BICIMLER", {"docx": ("Word 2007 ve sonrası", ".docx"),
                                                    "doc": ("Word 97-2003 uyumlu", ".doc"),
                                                    "rtf": ("Zengin Metin", ".rtf")})
        self.bicim_dugmeleri = {}
        for k, (ad, uz) in bicimler.items():
            b = QtWidgets.QRadioButton(f"{ad} ({uz})")
            l1.addWidget(b)
            self.bicim_dugmeleri[k] = b
        self.bicim_dugmeleri[next(iter(self.bicim_dugmeleri))].setChecked(True)
        self.bicimler = bicimler
        not1 = QtWidgets.QLabel("<small>.doc dosyası RTF biçiminde kaydedilir; Word 97, 2000, XP, 2003 ve "
                                "sonrası doğrudan açar. .odt dosyasını LibreOffice ve Word 2010+ açar.</small>")
        not1.setWordWrap(True)
        l1.addWidget(not1)
        lay.addWidget(g1)
        g2 = QtWidgets.QGroupBox("Aktarım yöntemi")
        l2 = QtWidgets.QVBoxLayout(g2)
        self.y_metin = QtWidgets.QRadioButton("Düzenlenebilir metin (yazılar değiştirilebilir)")
        self.y_gorsel = QtWidgets.QRadioButton("Sayfa görüntüsü (birebir aynı görünüm, metin düzenlenemez)")
        self.y_metin.setChecked(True)
        l2.addWidget(self.y_metin)
        l2.addWidget(self.y_gorsel)
        lay.addWidget(g2)
        f = QtWidgets.QFormLayout()
        self.aralik = QtWidgets.QLineEdit()
        self.aralik.setPlaceholderText(f"Boş = tüm sayfalar (1-{sayfa_sayisi}). Örnek: 1-3, 5")
        f.addRow("Sayfalar:", self.aralik)
        lay.addLayout(f)
        bilgi = QtWidgets.QLabel("<small>Taranmış (resim) PDF'lerde metin yoktur; bunlar için "
                                 "\"Sayfa görüntüsü\" seç.</small>")
        bilgi.setWordWrap(True)
        lay.addWidget(bilgi)
        lay.addWidget(_dugmeler(self, "Dışa aktar…"))

    def bicim(self):
        return next(k for k, b in self.bicim_dugmeleri.items() if b.isChecked())

    def uzanti(self):
        return self.bicimler[self.bicim()][1]

    def bicim_adi(self):
        return self.bicimler[self.bicim()][0]

    def yontem(self):
        return "metin" if self.y_metin.isChecked() else "gorsel"

    def sayfalar(self):
        return I.duz_liste(I.aralik_coz(self.aralik.text(), self.n))


# --------------------------------------------------------------------------
# İmza çiz
# --------------------------------------------------------------------------

class _ImzaAlani(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(520, 220)
        self.setStyleSheet("background:white;")
        self.cizgiler = []
        self.renk = QtGui.QColor("#0d47a1")
        self.kalinlik = 3.0
        self.setCursor(Qt.CrossCursor)

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor("white"))
        p.setPen(QtGui.QPen(QtGui.QColor("#cfd8dc"), 1, Qt.DashLine))
        p.drawLine(20, self.height() - 50, self.width() - 20, self.height() - 50)
        self._ciz(p)
        p.end()

    def _ciz(self, p, kayma=QtCore.QPointF(0, 0)):
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(self.renk, self.kalinlik, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for c in self.cizgiler:
            if len(c) > 1:
                p.drawPolyline(QtGui.QPolygonF([q - kayma for q in c]))

    def mousePressEvent(self, ev):
        from .qt import olay_konumu
        self.cizgiler.append([olay_konumu(ev)])

    def mouseMoveEvent(self, ev):
        from .qt import olay_konumu
        if self.cizgiler:
            self.cizgiler[-1].append(olay_konumu(ev))
            self.update()

    def temizle(self):
        self.cizgiler = []
        self.update()

    def png(self):
        pts = [q for c in self.cizgiler for q in c]
        if not pts:
            return None
        pad = self.kalinlik * 2
        x0 = min(q.x() for q in pts) - pad
        y0 = min(q.y() for q in pts) - pad
        x1 = max(q.x() for q in pts) + pad
        y1 = max(q.y() for q in pts) + pad
        olcek = 3
        img = QtGui.QImage(int((x1 - x0) * olcek), int((y1 - y0) * olcek),
                           QtGui.QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QtGui.QPainter(img)
        p.scale(olcek, olcek)
        self._ciz(p, QtCore.QPointF(x0, y0))
        p.end()
        tampon = QtCore.QBuffer()
        tampon.open(QtCore.QIODevice.WriteOnly)
        img.save(tampon, "PNG")
        return bytes(tampon.data())


class ImzaDiyalog(QtWidgets.QDialog):
    def __init__(self, ust):
        super().__init__(ust)
        self.setWindowTitle("İmza çiz")
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Fareyle imzanı at. Sonra sayfada imzanın yerini seç."))
        self.alan = _ImzaAlani()
        lay.addWidget(self.alan)
        s = QtWidgets.QHBoxLayout()
        self.renk = B.RenkDugmesi("Renk", [0.05, 0.28, 0.63])
        self.renk.degisti.connect(lambda r: (setattr(self.alan, "renk", B.rgb_qcolor(r) or
                                                     QtGui.QColor("black")), self.alan.update()))
        self.kal = B.KalinlikKutusu(3)
        self.kal.degisti.connect(lambda v: (setattr(self.alan, "kalinlik", v), self.alan.update()))
        t = QtWidgets.QPushButton("Temizle")
        t.clicked.connect(self.alan.temizle)
        self.son = QtWidgets.QPushButton("Son imzayı kullan")
        self.son.clicked.connect(self._son)
        self.son.setEnabled(os.path.isfile(self._son_yol()))
        for w in (QtWidgets.QLabel("Renk:"), self.renk, QtWidgets.QLabel("Kalınlık:"), self.kal, t,
                  self.son):
            s.addWidget(w)
        s.addStretch(1)
        lay.addLayout(s)
        lay.addWidget(_dugmeler(self, "Yerleştir"))
        self.veri = None

    @staticmethod
    def _son_yol():
        return os.path.join(os.path.dirname(Y.kullanici_klasoru()), "son_imza.png")

    def _son(self):
        with open(self._son_yol(), "rb") as f:
            self.veri = f.read()
        super().accept()

    def accept(self):
        self.veri = self.alan.png()
        if not self.veri:
            QtWidgets.QMessageBox.information(self, "İmza", "Önce imzanı çiz.")
            return
        try:
            os.makedirs(os.path.dirname(self._son_yol()), exist_ok=True)
            with open(self._son_yol(), "wb") as f:
                f.write(self.veri)
        except OSError:
            pass
        super().accept()


# --------------------------------------------------------------------------
# Birleştir / böl / resme çevir
# --------------------------------------------------------------------------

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
        lay.addWidget(_dugmeler(self, "Birleştir ve kaydet…"))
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
        lay.addWidget(_dugmeler(self, "Böl ve klasöre kaydet…"))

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
        lay.addRow(_dugmeler(self))


# --------------------------------------------------------------------------
# Filigran
# --------------------------------------------------------------------------

KONUMLAR = {"orta": "Orta", "ust": "Üst", "alt": "Alt", "sol_ust": "Sol üst", "sag_ust": "Sağ üst",
            "sol_alt": "Sol alt", "sag_alt": "Sağ alt"}


class FiligranDiyalog(QtWidgets.QDialog):
    """Metin ya da resim filigranı (önizlemeli)."""

    def __init__(self, ust, doc, gecerli=0):
        super().__init__(ust)
        self.setWindowTitle("Filigran ekle")
        self.resize(900, 600)
        self.doc = doc
        self.gecerli = gecerli
        self.resim_veri = None
        ana = QtWidgets.QHBoxLayout(self)
        sol = QtWidgets.QVBoxLayout()
        self.sekme = QtWidgets.QTabWidget()
        # metin sekmesi
        m = QtWidgets.QWidget()
        f = QtWidgets.QFormLayout(m)
        self.metin = QtWidgets.QLineEdit("GİZLİ")
        self.aile = QtWidgets.QComboBox()
        self.aile.addItems(Y.kayit().adlar())
        self.aile.setCurrentText(Y.kayit().varsayilan())
        self.boyut = QtWidgets.QSpinBox()
        self.boyut.setRange(8, 300)
        self.boyut.setValue(72)
        self.boyut.setSuffix(" pt")
        self.renk = B.RenkDugmesi("Renk", [0.6, 0.6, 0.6])
        self.kalin = QtWidgets.QCheckBox("Kalın")
        self.kalin.setChecked(True)
        self.italik = QtWidgets.QCheckBox("İtalik")
        bi = QtWidgets.QHBoxLayout()
        bi.addWidget(self.renk)
        bi.addWidget(self.kalin)
        bi.addWidget(self.italik)
        bi.addStretch(1)
        hizli = QtWidgets.QHBoxLayout()
        for t in ("GİZLİ", "TASLAK", "ÖRNEK", "KOPYA", "ONAYLANDI"):
            b = QtWidgets.QPushButton(t)
            b.clicked.connect(lambda _=False, t=t: self.metin.setText(t))
            hizli.addWidget(b)
        f.addRow("Metin:", self.metin)
        f.addRow("", hizli)
        f.addRow("Yazı tipi:", self.aile)
        f.addRow("Boyut:", self.boyut)
        f.addRow("", bi)
        self.sekme.addTab(m, "Metin filigranı")
        # resim sekmesi
        r = QtWidgets.QWidget()
        f2 = QtWidgets.QFormLayout(r)
        self.resim_btn = QtWidgets.QPushButton("Resim seç…")
        self.resim_btn.clicked.connect(self._resim_sec)
        self.olcek = QtWidgets.QSpinBox()
        self.olcek.setRange(5, 100)
        self.olcek.setValue(50)
        self.olcek.setSuffix(" % (sayfa genişliğine göre)")
        f2.addRow("Resim:", self.resim_btn)
        f2.addRow("Boyut:", self.olcek)
        self.sekme.addTab(r, "Resim filigranı")
        sol.addWidget(self.sekme)
        # ortak
        g = QtWidgets.QGroupBox("Yerleşim")
        f3 = QtWidgets.QFormLayout(g)
        self.saydam = QtWidgets.QSpinBox()
        self.saydam.setRange(5, 100)
        self.saydam.setValue(30)
        self.saydam.setSuffix(" %")
        self.aci = QtWidgets.QSpinBox()
        self.aci.setRange(-180, 180)
        self.aci.setValue(45)
        self.aci.setSuffix("°")
        self.konum = QtWidgets.QComboBox()
        for k, ad in KONUMLAR.items():
            self.konum.addItem(ad, k)
        self.dosen = QtWidgets.QCheckBox("Sayfayı döşe (tekrarla)")
        self.arkada = QtWidgets.QRadioButton("Yazının arkasında")
        self.onde = QtWidgets.QRadioButton("Yazının önünde")
        self.arkada.setChecked(True)
        ao = QtWidgets.QHBoxLayout()
        ao.addWidget(self.arkada)
        ao.addWidget(self.onde)
        self.aralik = QtWidgets.QLineEdit()
        self.aralik.setPlaceholderText(f"Boş = tüm sayfalar (1-{doc.page_count}). Örnek: 1-3, 5")
        f3.addRow("Örtücülük:", self.saydam)
        f3.addRow("Açı:", self.aci)
        f3.addRow("Konum:", self.konum)
        f3.addRow("", self.dosen)
        f3.addRow("Katman:", ao)
        f3.addRow("Sayfalar:", self.aralik)
        sol.addWidget(g)
        sol.addStretch(1)
        sol.addWidget(_dugmeler(self, "Ekle"))
        ana.addLayout(sol, 1)
        self.onizleme = QtWidgets.QLabel()
        self.onizleme.setAlignment(Qt.AlignCenter)
        self.onizleme.setMinimumWidth(340)
        self.onizleme.setStyleSheet("background:#5f6368;")
        ana.addWidget(self.onizleme)
        self.zaman = QtCore.QTimer(self)
        self.zaman.setSingleShot(True)
        self.zaman.setInterval(300)
        self.zaman.timeout.connect(self._onizle)
        for w in (self.metin,):
            w.textChanged.connect(lambda *_: self.zaman.start())
        for w in (self.aile, self.konum):
            w.currentIndexChanged.connect(lambda *_: self.zaman.start())
        for w in (self.boyut, self.saydam, self.aci, self.olcek):
            w.valueChanged.connect(lambda *_: self.zaman.start())
        for w in (self.kalin, self.italik, self.dosen, self.arkada):
            w.toggled.connect(lambda *_: self.zaman.start())
        self.renk.degisti.connect(lambda *_: self.zaman.start())
        self.sekme.currentChanged.connect(lambda *_: self.zaman.start())
        QtCore.QTimer.singleShot(30, self._onizle)

    def _resim_sec(self):
        yol, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Filigran resmi", "",
                                                       "Resimler (*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff)")
        if yol:
            with open(yol, "rb") as f:
                self.resim_veri = f.read()
            self.resim_btn.setText(os.path.basename(yol))
            self.zaman.start()

    def sayfalar(self):
        return I.duz_liste(I.aralik_coz(self.aralik.text(), self.doc.page_count))

    def uygula(self, doc, sayfalar):
        from . import filigran
        ortak = dict(sayfalar=sayfalar, saydam=self.saydam.value() / 100, aci=self.aci.value(),
                     konum=self.konum.currentData(), arkada=self.arkada.isChecked(), dosen=self.dosen.isChecked())
        if self.sekme.currentIndex() == 0:
            if not self.metin.text().strip():
                raise ValueError("Filigran metni boş.")
            return filigran.metin_filigrani_ekle(doc, self.metin.text(), aile=self.aile.currentText(),
                                                 boyut=self.boyut.value(), renk=tuple(self.renk.renk() or (0.6,) * 3),
                                                 kalin=self.kalin.isChecked(), italik=self.italik.isChecked(),
                                                 **ortak)
        if not self.resim_veri:
            raise ValueError("Önce bir resim seç.")
        return filigran.resim_filigrani_ekle(doc, self.resim_veri, olcek=self.olcek.value() / 100, **ortak)

    def _onizle(self):
        try:
            kopya = pymupdf.open()
            kopya.insert_pdf(self.doc, from_page=self.gecerli, to_page=self.gecerli)
            self.uygula(kopya, [0])
            pix = kopya[0].get_pixmap(dpi=45, alpha=False)
            self.onizleme.setPixmap(QtGui.QPixmap.fromImage(pixmap_to_qimage(pix)))
        except Exception as e:  # noqa: BLE001
            self.onizleme.setText(f"<span style='color:#fff'>{e}</span>")


class FiligranKaldirDiyalog(QtWidgets.QDialog):
    def __init__(self, ust, adaylar):
        super().__init__(ust)
        self.setWindowTitle("Filigranı kaldır")
        self.resize(640, 380)
        self.adaylar = adaylar
        lay = QtWidgets.QVBoxLayout(self)
        lay.addWidget(QtWidgets.QLabel("Bulunan filigranlar. Kaldırılacakları işaretle:"))
        self.liste = QtWidgets.QListWidget()
        guven = {"yuksek": "kesin", "orta": "büyük olasılıkla", "dusuk": "belki (logo olabilir)"}
        for a in adaylar:
            n = len(a.get("sayfalar", []))
            it = QtWidgets.QListWidgetItem(f"{a['aciklama']}  —  {n} sayfa  ·  {guven.get(a.get('guven'), '')}")
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if a.get("guven") in ("yuksek", "orta") else Qt.Unchecked)
            self.liste.addItem(it)
        lay.addWidget(self.liste, 1)
        bilgi = QtWidgets.QLabel("<small>Not: sayfa içeriğine düz yazı olarak gömülmüş filigranlar her zaman "
                                 "ayrı bir nesne olarak tanınamaz. Böyle bir filigranı \"Seç / Taşı\" aracıyla "
                                 "seçip silebilirsin.</small>")
        bilgi.setWordWrap(True)
        lay.addWidget(bilgi)
        lay.addWidget(_dugmeler(self, "Kaldır"))

    def secilenler(self):
        return [a for i, a in enumerate(self.adaylar) if self.liste.item(i).checkState() == Qt.Checked]


# --------------------------------------------------------------------------
# E-imza (dijital imza)
# --------------------------------------------------------------------------

def sertifika_klasoru():
    """Oluşturulan sertifikaların kaydedileceği klasör."""
    return os.path.join(os.path.dirname(Y.kullanici_klasoru()), "Sertifikalar")


class EImzaDiyalog(QtWidgets.QDialog):
    """Belgeyi sertifikayla dijital olarak imzalar (kriptografik; Adobe ve diğer okuyucular doğrular)."""

    def __init__(self, ust, imza_resmi_var=False):
        super().__init__(ust)
        self.setWindowTitle("Dijital imzala (e-imza)")
        self.resize(620, 560)
        self.pfx = None
        self.sifre = None
        lay = QtWidgets.QVBoxLayout(self)
        giris = QtWidgets.QLabel(
            "<b>Dijital imza</b>, belgenin sonradan değiştirilip değiştirilmediğini ve kimin imzaladığını "
            "gösterir. Adobe Acrobat gibi okuyucular imzayı doğrular.<br>"
            "<small>Not: imzalamak son adım olmalı; imzadan sonra belgeyi düzenlersen imza geçersiz olur.</small>")
        giris.setWordWrap(True)
        lay.addWidget(giris)

        g = QtWidgets.QGroupBox("1) Sertifika")
        gl = QtWidgets.QVBoxLayout(g)
        self.r_var = QtWidgets.QRadioButton("Sertifika dosyam var (.pfx / .p12)")
        self.r_yeni = QtWidgets.QRadioButton("Yeni sertifika oluştur (kendinden imzalı)")
        self.r_var.setChecked(True)
        gl.addWidget(self.r_var)
        f1 = QtWidgets.QFormLayout()
        sat = QtWidgets.QHBoxLayout()
        self.yol = QtWidgets.QLineEdit()
        self.yol.setPlaceholderText("Sertifika dosyası")
        b = QtWidgets.QPushButton("Gözat…")
        b.clicked.connect(self._gozat)
        sat.addWidget(self.yol, 1)
        sat.addWidget(b)
        self.parola = QtWidgets.QLineEdit()
        self.parola.setEchoMode(QtWidgets.QLineEdit.Password)
        self.bilgi = QtWidgets.QLabel()
        self.bilgi.setWordWrap(True)
        f1.addRow("Dosya:", sat)
        f1.addRow("Parola:", self.parola)
        f1.addRow("", self.bilgi)
        gl.addLayout(f1)
        gl.addWidget(self.r_yeni)
        f2 = QtWidgets.QFormLayout()
        self.ad = QtWidgets.QLineEdit()
        self.kurum = QtWidgets.QLineEdit()
        self.eposta = QtWidgets.QLineEdit()
        self.yeni_parola = QtWidgets.QLineEdit()
        self.yeni_parola.setEchoMode(QtWidgets.QLineEdit.Password)
        self.yeni_parola2 = QtWidgets.QLineEdit()
        self.yeni_parola2.setEchoMode(QtWidgets.QLineEdit.Password)
        f2.addRow("Ad Soyad:", self.ad)
        f2.addRow("Kurum (isteğe bağlı):", self.kurum)
        f2.addRow("E-posta (isteğe bağlı):", self.eposta)
        f2.addRow("Parola belirle:", self.yeni_parola)
        f2.addRow("Parola (tekrar):", self.yeni_parola2)
        gl.addLayout(f2)
        not2 = QtWidgets.QLabel("<small>Oluşturulan sertifika bilgisayarında saklanır; bir daha imzalarken "
                                "\"Sertifika dosyam var\" seçeneğiyle kullanırsın. Parolanı unutma, "
                                "kurtarılamaz.</small>")
        not2.setWordWrap(True)
        gl.addWidget(not2)
        lay.addWidget(g)

        g2 = QtWidgets.QGroupBox("2) İmza bilgileri")
        f3 = QtWidgets.QFormLayout(g2)
        self.neden = QtWidgets.QLineEdit()
        self.neden.setPlaceholderText("Örnek: Onaylıyorum")
        self.yer = QtWidgets.QLineEdit()
        self.yer.setPlaceholderText("Örnek: Ankara")
        self.iletisim = QtWidgets.QLineEdit()
        f3.addRow("Neden:", self.neden)
        f3.addRow("Yer:", self.yer)
        f3.addRow("İletişim:", self.iletisim)
        lay.addWidget(g2)

        g3 = QtWidgets.QGroupBox("3) Görünüm")
        l3 = QtWidgets.QVBoxLayout(g3)
        self.gorunur = QtWidgets.QCheckBox("İmzayı sayfada göster (OK'tan sonra yerini sürükleyerek seçeceksin)")
        self.gorunur.setChecked(True)
        self.resimli = QtWidgets.QCheckBox("Çizdiğim imza resmini de ekle")
        self.resimli.setEnabled(imza_resmi_var)
        self.resimli.setChecked(imza_resmi_var)
        if not imza_resmi_var:
            self.resimli.setToolTip("Önce araç çubuğundaki İmza aracıyla imzanı çiz.")
        l3.addWidget(self.gorunur)
        l3.addWidget(self.resimli)
        lay.addWidget(g3)
        lay.addWidget(_dugmeler(self, "Devam"))
        self.yol.textChanged.connect(lambda *_: self.bilgi.setText(""))

    def _gozat(self):
        y, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Sertifika dosyası", sertifika_klasoru(),
                                                     "Sertifika (*.pfx *.p12);;Tüm dosyalar (*)")
        if y:
            self.yol.setText(y)
            self.r_var.setChecked(True)

    def accept(self):
        from . import eimza
        try:
            if self.r_var.isChecked():
                if not self.yol.text().strip():
                    raise eimza.EImzaHatasi("Bir sertifika dosyası seç ya da yeni sertifika oluştur.")
                bilgi = eimza.sertifika_bilgisi(self.yol.text().strip(), self.parola.text())
                with open(self.yol.text().strip(), "rb") as f:
                    self.pfx, self.sifre = f.read(), self.parola.text()
                self.bilgi.setText(f"{bilgi['ad']} — geçerlilik sonu: {bilgi['gecerlilik_bitis']:%d.%m.%Y}")
            else:
                if not self.ad.text().strip():
                    raise eimza.EImzaHatasi("Ad Soyad boş olamaz.")
                if len(self.yeni_parola.text()) < 4:
                    raise eimza.EImzaHatasi("Parola en az 4 karakter olmalı.")
                if self.yeni_parola.text() != self.yeni_parola2.text():
                    raise eimza.EImzaHatasi("Parolalar aynı değil.")
                self.pfx = eimza.sertifika_olustur(self.ad.text().strip(), self.kurum.text().strip(),
                                                   self.eposta.text().strip(), sifre=self.yeni_parola.text())
                self.sifre = self.yeni_parola.text()
                os.makedirs(sertifika_klasoru(), exist_ok=True)
                temiz = "".join(c for c in self.ad.text().strip() if c.isalnum() or c in " -_").strip() or "sertifika"
                self.kayit_yolu = os.path.join(sertifika_klasoru(), temiz + ".pfx")
                eimza.pfx_kaydet(self.pfx, self.kayit_yolu)
                QtWidgets.QMessageBox.information(
                    self, "Sertifika oluşturuldu",
                    f"Sertifikan kaydedildi:\n{self.kayit_yolu}\n\nBir dahaki imzada bu dosyayı ve parolanı kullan. "
                    "Dosyayı ve parolayı kimseyle paylaşma.")
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Dijital imza", str(e))
            return
        super().accept()

    def sonuc(self):
        return {"pfx": self.pfx, "sifre": self.sifre, "neden": self.neden.text().strip(),
                "yer": self.yer.text().strip(), "iletisim": self.iletisim.text().strip(),
                "gorunur": self.gorunur.isChecked(), "resimli": self.resimli.isChecked()}
