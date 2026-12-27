"""Gráficos de las corridas: uno por señal, con cursor común."""
import math

from PyQt5.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen, QPolygonF
from PyQt5.QtWidgets import QSizePolicy, QWidget

from .dibujo import TENUE, TINTA, _texto

SERIES = [QColor("#257de0"), QColor("#f47230"), QColor("#00b894")]
IZQ, DER, ARR, ABA = 74, 14, 24, 22


def divisiones(a, b, n=5):
    """Valores redondos entre a y b."""
    paso = (b - a) / max(1, n)
    base = 10 ** math.floor(math.log10(paso))
    paso = base * next(k for k in (1, 2, 5, 10) if k * base >= paso * 0.999)
    r, v = [], math.ceil(a / paso - 1e-9) * paso
    while v <= b + paso * 1e-9:
        r.append(0.0 if abs(v) < paso * 1e-9 else v)
        v += paso
    return r, max(0, -math.floor(math.log10(paso)))


class Grafico(QWidget):
    cursor = pyqtSignal(object)

    def __init__(self, titulo, curvas):
        """curvas: [(nombre, t, y)]; el color va por posición y es el mismo en todos los gráficos."""
        super().__init__()
        self.titulo, self.curvas, self.x = titulo, curvas, None
        self.setMinimumHeight(170)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.t0, self.t1 = min(c[1][0] for c in curvas), max(c[1][-1] for c in curvas)
        a, b = min(min(c[2]) for c in curvas), max(max(c[2]) for c in curvas)
        minimo = max(1e-4, 1e-3 * max(abs(a), abs(b)))         # una señal quieta no se amplía hasta mostrar redondeo
        if b - a < minimo:
            a, b = (a + b - minimo) / 2, (a + b + minimo) / 2
        self.y0, self.y1 = a - 0.08 * (b - a), b + 0.08 * (b - a)

    def _area(self):
        return QRectF(IZQ, ARR, max(10, self.width() - IZQ - DER), max(10, self.height() - ARR - ABA))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor("#ffffff"))
        r = self._area()

        def px(t):
            return r.left() + (t - self.t0) / (self.t1 - self.t0) * r.width()

        def py(y):
            return r.bottom() - (y - self.y0) / (self.y1 - self.y0) * r.height()
        ys, dec = divisiones(self.y0, self.y1, max(2, int(r.height() / 38)))
        for y in ys:
            p.setPen(QPen(QColor("#e6eaf0"), 1))
            p.drawLine(QPointF(r.left(), py(y)), QPointF(r.right(), py(y)))
            _texto(p, QRectF(0, py(y) - 8, IZQ - 6, 16), "%.*f" % (dec, y), 11, TENUE, Qt.AlignRight | Qt.AlignVCenter)
        ts, dec = divisiones(self.t0, self.t1, max(2, int(r.width() / 90)))
        for t in ts:
            _texto(p, QRectF(px(t) - 30, r.bottom() + 3, 60, 16), "%.*f s" % (dec, t), 11, TENUE)
        p.setPen(QPen(QColor("#b8c2cf"), 1))
        p.drawLine(r.bottomLeft(), r.bottomRight())
        p.setClipRect(r.adjusted(-2, -2, 2, 2))
        p.setBrush(Qt.NoBrush)
        for i in reversed(range(len(self.curvas))):
            _, t, y = self.curvas[i]
            p.setPen(QPen(SERIES[i], 2 + 2.5 * i, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline(QPolygonF([QPointF(px(a), py(b)) for a, b in zip(t, y)]))
        p.setClipping(False)
        _texto(p, QRectF(IZQ, 3, r.width() * 0.5, 18), self.titulo, 12, TINTA, Qt.AlignLeft | Qt.AlignVCenter)
        if self.x is not None and self.t0 <= self.x <= self.t1:
            p.setPen(QPen(QColor("#8793a3"), 1))
            p.drawLine(QPointF(px(self.x), r.top()), QPointF(px(self.x), r.bottom()))
            partes = []
            for i, (n, t, y) in enumerate(self.curvas):
                k = min(range(len(t)), key=lambda j: abs(t[j] - self.x)) if len(t) < 50 else self._cerca(t, self.x)
                p.setPen(QPen(QColor("#ffffff"), 2))
                p.setBrush(SERIES[i])
                p.drawEllipse(QPointF(px(t[k]), py(y[k])), 4.5, 4.5)
                partes.append(("%s: " % n if len(self.curvas) > 1 else "") + "%.5g" % y[k])
            _texto(p, QRectF(r.left() + r.width() * 0.3, 3, r.width() * 0.7, 18), "t = %.3f s    %s" % (self.x, "    ".join(partes)),
                   11, TINTA, Qt.AlignRight | Qt.AlignVCenter)
        p.end()

    @staticmethod
    def _cerca(t, x):
        a, b = 0, len(t) - 1
        while b - a > 1:
            m = (a + b) // 2
            a, b = (m, b) if t[m] <= x else (a, m)
        return a if x - t[a] <= t[b] - x else b

    def mouseMoveEvent(self, e):
        r = self._area()
        x = self.t0 + (e.x() - r.left()) / r.width() * (self.t1 - self.t0)
        self.cursor.emit(x if self.t0 <= x <= self.t1 else None)

    def leaveEvent(self, _):
        self.cursor.emit(None)

    def marcar(self, x):
        self.x = x
        self.update()
