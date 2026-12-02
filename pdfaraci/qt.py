"""PySide6 (Qt6) ya da PySide2 (Qt5) ile çalışmak için ince katman.

Windows paketi PySide2 (Qt 5.15) ile derlenir: Qt5, Windows 10'un tüm
sürümlerinde (1507 ve sonrası) çalışır. Geliştirmede PySide6 da olur.
"""
try:
    from PySide2 import QtCore, QtGui, QtWidgets, QtPrintSupport  # noqa: F401
    from PySide2.QtWidgets import QAction, QActionGroup, QShortcut  # noqa: F401
    QT6 = False
except ImportError:  # pragma: no cover - geliştirme ortamı
    from PySide6 import QtCore, QtGui, QtWidgets, QtPrintSupport  # noqa: F401
    from PySide6.QtGui import QAction, QActionGroup, QShortcut  # noqa: F401
    QT6 = True

Qt = QtCore.Qt
Signal = QtCore.Signal


def exec_(obj, *args):
    """Qt5'te exec_, Qt6'da exec."""
    fn = getattr(obj, "exec", None) or getattr(obj, "exec_")
    return fn(*args)


def olay_konumu(ev):
    """Fare olayının yerel konumu (QPointF)."""
    if hasattr(ev, "position"):
        return ev.position()
    return QtCore.QPointF(ev.pos())
