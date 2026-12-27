"""Lienzo del diagrama: selección, mover, modo cable (Ctrl+W), copiar, pegar, girar."""
import json
import os

from PyQt5.QtCore import QMimeData, QPoint, QPointF, QRectF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QDrag, QPainter, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QGraphicsScene, QGraphicsView, QInputDialog, QMenu, QMessageBox

from .. import biblioteca
from ..catalogo import BLOQUES, FAMILIAS, NOTA_MIN
from ..nucleo import Documento, Redes
from ..nucleo.convertir import convertir
from ..nucleo.documento import girar, ortogonal, simplificar
from ..nucleo.redes import en_cable, firma
from . import dibujo as D

MIME = "application/x-psse-bloques"
G = D.G


class Lienzo(QGraphicsView):
    editado = pyqtSignal()                 # el documento cambió: hay que registrar el paso y regenerar
    abrir_propiedades = pyqtSignal(str)
    modo_cambiado = pyqtSignal(bool)
    aviso = pyqtSignal(str)
    abrir_bloque = pyqtSignal(str)         # nombre de la definición
    biblioteca_cambiada = pyqtSignal()

    def __init__(self, doc, solo_lectura=False):
        super().__init__()
        self.setScene(QGraphicsScene(-4000, -4000, 12000, 12000, self))
        self.setRenderHint(QPainter.Antialiasing)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(not solo_lectura)
        self.setFrameShape(QGraphicsView.NoFrame)
        self.solo_lectura = solo_lectura
        self.elegidos, self.con_error = set(), set()
        self.modo_cable = False
        self.trazo = []                    # vértices del cable en curso
        self._mouse = QPointF()
        self._arrastre = None              # (punto de grilla inicial, documento inicial, desplazamiento)
        self._marco = None
        self._estira = None                # (nota, ancho y alto al empezar)
        self._mano = None
        self.poner(doc)

    def poner(self, doc):
        self.doc = doc
        self.elegidos &= set(doc.componentes) | set(doc.cables)
        self.redibujar()

    def redibujar(self):
        self.redes = Redes(self.doc)
        self.viewport().update()

    # ---- dibujo ------------------------------------------------------------------------------------------------------
    def drawBackground(self, p, r):
        p.fillRect(r, QColor("#f7f8fa") if self.solo_lectura else QColor("#ffffff"))
        if self.solo_lectura or self.transform().m11() < 0.55:
            return
        p.setPen(QPen(QColor("#cfd6df"), 0))
        x0, y0 = int(r.left() // G) * G, int(r.top() // G) * G
        p.drawPoints(*[QPointF(x, y) for x in range(x0, int(r.right()) + G, G) for y in range(y0, int(r.bottom()) + G, G)])

    def drawForeground(self, p, _):
        if self.redes.ids != firma(self.doc):
            self.redes = Redes(self.doc)                # cambió el documento y todavía no se avisó
        self.dibujar_extra(p)
        D.diagrama(p, self.doc, self.redes, self.elegidos, self.con_error)
        if self.trazo:
            D.cable(p, self._recorrido(self._grilla(self._mouse)), provisorio=True)
        if self.modo_cable:
            x, y = self._grilla(self._mouse)
            p.setPen(QPen(D.SELECCION, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QPointF(x * G, y * G), 5, 5)
        if self._marco:
            p.setPen(QPen(D.SELECCION, 0, Qt.DashLine))
            p.setBrush(QColor(224, 123, 0, 25))
            p.drawRect(QRectF(*self._marco).normalized())

    def dibujar_extra(self, p):
        pass

    # ---- ubicación ---------------------------------------------------------------------------------------------------
    @staticmethod
    def _grilla(q):
        return round(q.x() / G), round(q.y() / G)

    def _en(self, q):
        """Id del componente o cable bajo el punto, o None."""
        notas = [(i, c) for i, c in self.doc.componentes.items() if c.tipo == "NOTA"]
        for i, c in reversed([x for x in self.doc.componentes.items() if x not in notas]):
            if D.rect(c).adjusted(-3, -3, 3, 3).contains(q):
                return i
        for i, c in self.doc.cables.items():
            for a, b in zip(c.puntos, c.puntos[1:]):
                if QRectF(QPointF(a[0] * G, a[1] * G), QPointF(b[0] * G, b[1] * G)).normalized().adjusted(-4, -4, 4, 4).contains(q):
                    return i
        return next((i for i, c in reversed(notas) if D.rect(c).contains(q)), None)        # están detrás de todo

    def _en_esquina(self, q):
        """La nota de la que se puede tirar para cambiarle el tamaño, o None."""
        i = None if self.solo_lectura or self.modo_cable else self._en(q)
        return i if i in self.doc.componentes and self.doc.componentes[i].tipo == "NOTA" and D.esquina(self.doc.componentes[i]).contains(q) else None

    def ver_todo(self):
        r = D.limites(self.doc)
        if r.isEmpty():
            self.resetTransform()
            self.centerOn(200, 150)
            return
        self.fitInView(r.adjusted(-40, -40, 40, 40), Qt.KeepAspectRatio)
        if self.transform().m11() > 1.4:
            self.resetTransform()
            self.scale(1.4, 1.4)
            self.centerOn(r.center())

    def mostrar(self, id):
        if id in self.doc.componentes:
            self.elegidos = {id}
            self.centerOn(D.rect(self.doc.componentes[id]).center())
        elif id in self.doc.cables:
            self.elegidos = {id}
            x, y = self.doc.cables[id].puntos[0]
            self.centerOn(x * G, y * G)
        self.viewport().update()

    # ---- modo cable --------------------------------------------------------------------------------------------------
    def poner_modo_cable(self, si):
        self.modo_cable, self.trazo = si and not self.solo_lectura, []
        self.viewport().setCursor(Qt.CrossCursor if self.modo_cable else Qt.ArrowCursor)
        self.modo_cambiado.emit(self.modo_cable)
        self.viewport().update()

    def _recorrido(self, fin):
        """Trazo hasta `fin`. Dobla después del tramo horizontal; con Mayús, después del vertical."""
        a = self.trazo[-1]
        if a[0] != fin[0] and a[1] != fin[1] and QApplication.keyboardModifiers() & Qt.ShiftModifier:
            return ortogonal(self.trazo + [(a[0], fin[1]), fin])
        return ortogonal(self.trazo + [fin])

    def _toca(self, xy):
        return (any((p.x, p.y) == xy for c in self.doc.componentes.values() for p in c.puertos())
                or any(en_cable(xy, c) for c in self.doc.cables.values()))

    def _clic_cable(self, xy):
        if not self.trazo:
            self.trazo = [xy]
        elif xy != self.trazo[-1]:
            self.trazo = simplificar(self._recorrido(xy))
            if self._toca(xy):             # llegó a un puerto o a otro cable: termina solo
                self.terminar_cable()
        self.viewport().update()

    def terminar_cable(self):
        pts, self.trazo = self.trazo, []
        if len(pts) > 1 and self.doc.conectar(*pts):
            self._cambio()
        self.viewport().update()

    # ---- edición -----------------------------------------------------------------------------------------------------
    def _cambio(self):
        self.redibujar()
        self.editado.emit()

    def borrar(self):
        if self.elegidos and not self.solo_lectura:
            self.doc.borrar(self.elegidos)
            self.elegidos = set()
            self._cambio()

    def elegir_todo(self):
        self.elegidos = set(self.doc.componentes) | set(self.doc.cables)
        self.viewport().update()

    def agrupar(self):
        """Los elegidos pasan a moverse, copiarse y borrarse juntos."""
        if self.solo_lectura or len(self.elegidos) < 2:
            return
        n, ok = QInputDialog.getText(self, "Agrupar", "Nombre del grupo:", text=self.doc.grupo_libre())
        if ok and n.strip():
            self.doc.agrupar(self.elegidos, n.strip())
            self._cambio()

    def convertir(self):
        """Lo elegido pasa a ser un bloque con entradas, salidas y parámetros propios."""
        if self.solo_lectura or not self.elegidos & set(self.doc.componentes):
            self.aviso.emit("Primero elegir los componentes que van en el bloque")
            return
        n, ok = QInputDialog.getText(self, "Convertir en bloque", "Nombre del bloque:")
        if ok and n.strip():
            try:
                b = convertir(self.doc, set(self.elegidos), n)
            except ValueError as e:
                QMessageBox.warning(self, "Convertir en bloque", str(e))
                return
            self.elegidos = {b.id}
            self._cambio()

    def guardar_en_master(self, nombre):
        if os.path.exists(biblioteca.ruta(nombre)) and QMessageBox.question(
                self, "Guardar en Master", "Ya hay un bloque %s en Master. ¿Reemplazarlo?" % nombre) != QMessageBox.Yes:
            return
        try:
            biblioteca.guardar(self.doc, nombre)
        except OSError as e:
            QMessageBox.critical(self, "Guardar en Master", str(e))
            return
        self.biblioteca_cambiada.emit()
        self.aviso.emit("%s quedó en Master, en «Mis bloques»" % nombre)

    def desagrupar(self):
        if not self.solo_lectura and self.doc.desagrupar(self.elegidos):
            self._cambio()

    def _mime(self):
        m = QMimeData()
        m.setData(MIME, json.dumps(self.doc.copiar(self.elegidos)).encode())
        return m

    def copiar(self):
        if self.elegidos:
            QApplication.clipboard().setMimeData(self._mime())
            n = len(self.elegidos)
            self.aviso.emit("Copiado: %d %s" % (n, "elemento" if n == 1 else "elementos"))

    def cortar(self):
        if not self.solo_lectura:
            self.copiar()
            self.borrar()

    def pegar(self, mime=None, punto=None):
        mime = mime or QApplication.clipboard().mimeData()
        if self.solo_lectura or not mime.hasFormat(MIME):
            return
        datos = json.loads(bytes(mime.data(MIME)).decode())
        xs = [(c["x"], c["y"]) for c in datos["componentes"]] or [tuple(p) for c in datos["cables"] for p in c["puntos"]]
        if not xs:
            return
        cx = (min(x for x, _ in xs) + max(x for x, _ in xs)) // 2
        cy = (min(y for _, y in xs) + max(y for _, y in xs)) // 2
        if punto is None:
            q = self.viewport().mapFromGlobal(QCursor.pos())
            punto = self.mapToScene(q if self.viewport().rect().contains(q) else self.viewport().rect().center())
        gx, gy = self._grilla(punto)
        ocupados = {(c.x, c.y) for c in self.doc.componentes.values()}
        while any((x - cx + gx, y - cy + gy) in ocupados for x, y in xs):      # pegar dos veces no tapa lo anterior
            gx, gy = gx + 2, gy + 2
        self.elegidos = set(self.doc.pegar(datos, gx - cx, gy - cy))
        self._cambio()

    def girar(self, espejo=False):
        if self.solo_lectura:
            return
        cs = [self.doc.componentes[i] for i in self.elegidos if i in self.doc.componentes]
        if not cs:
            return
        # el conjunto gira alrededor de su centro; un solo componente, sobre sí mismo
        xs = [(c.x, c.y) for c in cs]
        ox, oy = (min(x for x, _ in xs) + max(x for x, _ in xs)) // 2, (min(y for _, y in xs) + max(y for _, y in xs)) // 2

        def g(x, y):
            a, b = girar(x - ox, y - oy, 0 if espejo else 1, espejo)
            return a + ox, b + oy
        for c in cs:
            if c.tipo == "NOTA":           # se corre con el conjunto, pero sigue derecha
                a, h = c.bloque.medidas(c.params)
                if len(cs) > 1:
                    x, y = g(c.x + a // 2, c.y + h // 2)
                    c.x, c.y = x - a // 2, y - h // 2
                continue
            c.x, c.y = g(c.x, c.y)
            if espejo:
                c.espejo = not c.espejo
                c.rot = -c.rot % 4
            else:
                c.rot = (c.rot + 1) % 4
        for i in self.elegidos:
            if i in self.doc.cables:
                self.doc.cables[i].puntos = [g(x, y) for x, y in self.doc.cables[i].puntos]
        self._cambio()

    def insertar(self, tipo, punto=None):
        punto = punto or self.mapToScene(self.viewport().rect().center())
        c = self.doc.agregar(tipo, *self._grilla(punto))
        if c.definido:                     # los datos que llevan su mismo nombre en la planilla quedan enlazados
            hay = {f.nombre for f in self.doc.con + self.doc.icon}
            c.params.update({n: n for n in c.params if n in hay})
        self.elegidos = {c.id}
        self._cambio()
        return c

    def nueva_nota(self, punto=None):
        """Pone una nota donde está el mouse y abre su texto."""
        if self.solo_lectura:
            return
        if punto is None:
            q = self.viewport().mapFromGlobal(QCursor.pos())
            punto = self.mapToScene(q if self.viewport().rect().contains(q) else self.viewport().rect().center())
        self.abrir_propiedades.emit(self.insertar("NOTA", punto).id)

    # ---- mouse -------------------------------------------------------------------------------------------------------
    def mousePressEvent(self, e):
        q = self._mouse = self.mapToScene(e.pos())
        if e.button() == Qt.MiddleButton:
            self._mano = e.pos()
            self.viewport().setCursor(Qt.ClosedHandCursor)
            return
        if self.modo_cable:
            if e.button() == Qt.LeftButton:
                self._clic_cable(self._grilla(q))
            elif self.trazo:
                self.terminar_cable()
            else:
                self.poner_modo_cable(False)
            return
        if e.button() != Qt.LeftButton:
            return
        i = self._en_esquina(q)
        if i:
            c = self.doc.componentes[i]
            self.elegidos, self._estira = {i}, (c, c.bloque.medidas(c.params))
            self.viewport().update()
            return
        i = self._en(q)
        varios = e.modifiers() & (Qt.ControlModifier | Qt.ShiftModifier)
        if i is None:
            if not varios:
                self.elegidos = set()
            self._marco = [q, q]
        elif varios:
            self.elegidos ^= self.doc.con_grupo({i})
        else:
            if e.modifiers() & Qt.AltModifier:         # Alt: un solo elemento, aunque esté en un grupo
                self.elegidos = {i}
            elif i not in self.elegidos:
                self.elegidos = self.doc.con_grupo({i})
            self._arrastre = (self._grilla(q), Documento.de_dict(self.doc.a_dict()), (0, 0), e.pos())
        self.viewport().update()

    def mouseMoveEvent(self, e):
        q = self._mouse = self.mapToScene(e.pos())
        if self._mano is not None:
            d, self._mano = e.pos() - self._mano, e.pos()
            for b, v in ((self.horizontalScrollBar(), d.x()), (self.verticalScrollBar(), d.y())):
                b.setValue(b.value() - v)
        elif self._estira:
            c, (x, y) = self._estira[0], self._grilla(q)
            c.params.update(ANCHO=str(max(NOTA_MIN[0], x - c.x)), ALTO=str(max(NOTA_MIN[1], y - c.y)))
        elif self._marco:
            self._marco[1] = q
        elif self._arrastre:
            ini, antes, hecho, pos = self._arrastre
            if self.solo_lectura:
                if (e.pos() - pos).manhattanLength() > QApplication.startDragDistance():
                    self._arrastre = None
                    d = QDrag(self)
                    d.setMimeData(self._mime())
                    d.setPixmap(self._miniatura())
                    d.exec_(Qt.CopyAction)
                return
            x, y = self._grilla(q)
            d = (x - ini[0], y - ini[1])
            if d != hecho:
                doc = Documento.de_dict(antes.a_dict())
                doc.mover(self.elegidos, *d)
                for i, c in doc.componentes.items():
                    c.definiciones = self.doc.bloques
                    self.doc.componentes[i] = c
                self.doc.cables = doc.cables
                self._arrastre = (ini, antes, d, pos)
                self.redibujar()
        elif not self.modo_cable:
            self.viewport().setCursor(Qt.SizeFDiagCursor if self._en_esquina(q) else Qt.ArrowCursor)
        self.viewport().update()

    def _miniatura(self):
        r = QRectF()
        for i in self.elegidos & set(self.doc.componentes):
            r = r.united(D.zona(self.doc.componentes[i]))
        r = r if not r.isEmpty() else QRectF(0, 0, 40, 20)
        m = QPixmap(r.size().toSize())
        m.fill(Qt.transparent)
        p = QPainter(m)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(-r.topLeft())
        for i in self.elegidos & set(self.doc.componentes):
            D.componente(p, self.doc.componentes[i])
        p.end()
        return m

    def mouseReleaseEvent(self, e):
        if self._mano is not None and e.button() == Qt.MiddleButton:
            self._mano = None
            self.viewport().setCursor(Qt.CrossCursor if self.modo_cable else Qt.ArrowCursor)
        elif self._estira:
            (c, antes), self._estira = self._estira, None
            if c.bloque.medidas(c.params) != antes:
                self._cambio()
        elif self._marco:
            r = QRectF(*self._marco).normalized()
            self._marco = None
            if r.width() > 3 or r.height() > 3:
                self.elegidos |= {i for i, c in self.doc.componentes.items() if r.contains(D.rect(c).center())}
                self.elegidos |= {i for i, c in self.doc.cables.items() if all(r.contains(x * G, y * G) for x, y in c.puntos)}
                self.elegidos = self.doc.con_grupo(self.elegidos)
        elif self._arrastre:
            hecho, self._arrastre = self._arrastre[2], None
            if hecho != (0, 0):
                self._cambio()
        self.viewport().update()

    def mouseDoubleClickEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        if self.modo_cable:
            self.terminar_cable()
            return
        i = self._en(self.mapToScene(e.pos()))
        self._arrastre = None
        if i in self.doc.componentes:
            self.abrir_propiedades.emit(i)

    def contextMenuEvent(self, e):
        if self.modo_cable or self.solo_lectura:
            return
        q = self.mapToScene(e.pos())
        i = self._en(q)
        m = QMenu(self)
        if i:
            if i not in self.elegidos:
                self.elegidos = self.doc.con_grupo({i})
                self.viewport().update()
            if i in self.doc.componentes:
                m.addAction("Propiedades…", lambda: self.abrir_propiedades.emit(i))
                if self.doc.componentes[i].definido:
                    b = self.doc.componentes[i].tipo[1:]
                    m.addAction("Abrir el bloque", lambda: self.abrir_bloque.emit(b))
                    m.addAction("Guardar en Master", lambda: self.guardar_en_master(b))
            m.addAction("Copiar", self.copiar)
            m.addAction("Cortar", self.cortar)
            m.addAction("Girar", self.girar)
            m.addAction("Espejar", lambda: self.girar(True))
            m.addAction("Borrar", self.borrar)
            m.addSeparator()
            m.addAction("Convertir en bloque…", self.convertir)
            m.addAction("Agrupar", self.agrupar).setEnabled(len(self.elegidos) > 1)
            m.addAction("Desagrupar", self.desagrupar).setEnabled(any(self.elegidos & set(g) for g in self.doc.grupos.values()))
        else:
            m.addAction("Pegar", lambda: self.pegar(punto=q)).setEnabled(QApplication.clipboard().mimeData().hasFormat(MIME))
            m.addAction("Cable (Ctrl+W)", lambda: self.poner_modo_cable(True))
            m.addAction("Nota (Ctrl+T)", lambda: self.nueva_nota(q))
            ins = m.addMenu("Insertar")
            for f in [f for f in FAMILIAS if f != "Notas"]:
                s = ins.addMenu(f)
                for b in BLOQUES.values():
                    if b.familia == f:
                        s.addAction(b.titulo, lambda t=b.tipo: self.insertar(t, q))
            if self.doc.bloques:
                s = ins.addMenu("Bloques de este modelo")
                for n in self.doc.bloques:
                    s.addAction(n, lambda n=n: self.insertar("#" + n, q))
        m.exec_(e.globalPos())

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.acercar(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)

    def acercar(self, f):
        if 0.2 < self.transform().m11() * f < 5:
            self.scale(f, f)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            if self.trazo:
                self.trazo = []
            elif self.modo_cable:
                self.poner_modo_cable(False)
            else:
                self.elegidos = set()
            self.viewport().update()
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and self.trazo:
            self.terminar_cable()
        elif e.key() in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and self.elegidos and not self.solo_lectura:
            d = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0), Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}[e.key()]
            self.doc.mover(self.elegidos, *d)
            self._cambio()
        else:
            super().keyPressEvent(e)

    # ---- arrastrar desde Master --------------------------------------------------------------------------------------
    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME) and not self.solo_lectura:
            e.acceptProposedAction()

    dragMoveEvent = dragEnterEvent

    def dropEvent(self, e):
        self.pegar(e.mimeData(), self.mapToScene(e.pos()))
        self.setFocus()
        e.acceptProposedAction()

    # ---- imagen ------------------------------------------------------------------------------------------------------
    def imagen(self, escala=2.0):
        r = D.limites(self.doc).adjusted(-20, -20, 20, 20)
        m = QPixmap((r.size() * escala).toSize())
        m.fill(Qt.white)
        p = QPainter(m)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(escala, escala)
        p.translate(-r.topLeft())
        D.diagrama(p, self.doc, self.redes)
        p.end()
        return m


class Master(Lienzo):
    """Biblioteca: un ejemplar de cada bloque, para copiar y pegar o arrastrar."""

    def __init__(self):
        super().__init__(self._armar(), solo_lectura=True)
        self._medir()

    def recargar(self):
        self.elegidos = set()
        self.poner(self._armar())
        self._medir()

    def _medir(self):
        self.setSceneRect(-60, -30, 1220, self.alto * G + 30)

    def _armar(self):
        doc, self.titulos = Documento("MASTER"), []
        y = 0
        for f in FAMILIAS:
            self.titulos.append((f, y))
            y += 7
            for n, b in enumerate(x for x in BLOQUES.values() if x.familia == f):
                if n and n % 6 == 0:
                    y += 11
                if b.tipo == "NOTA":
                    doc.agregar(b.tipo, 0, y - 2, TEXTO="Nota: doble clic para escribir")
                    continue
                doc.agregar(b.tipo, 8 + 19 * (n % 6), y + (2 if b.tipo == "SCOPE" else 0))
            y += 9
        propios, self.malos = biblioteca.leer()
        if propios:
            self.titulos.append(("Mis bloques", y))
            y += 7
            for n, (nombre, defs) in enumerate(propios):
                if n and n % 6 == 0:
                    y += 13
                usa = doc.traer_bloques(defs)
                alto = doc._nuevo("X", "#" + usa[nombre]).bloque.alto
                doc.agregar("#" + usa[nombre], 8 + 19 * (n % 6), y + max(0, alto // 2 - 2))
            y += 13
        self.alto = y
        return doc

    def contextMenuEvent(self, e):
        i = self._en(self.mapToScene(e.pos()))
        if i in self.doc.componentes and self.doc.componentes[i].definido:
            n = self.doc.componentes[i].tipo[1:]
            m = QMenu(self)
            m.addAction("Copiar", lambda: (setattr(self, "elegidos", {i}), self.copiar()))
            m.addAction("Quitar de Master…", lambda: self.quitar(n))
            m.exec_(e.globalPos())

    def quitar(self, nombre):
        if QMessageBox.question(self, "Quitar de Master", "Se borra el archivo %s. Los modelos que ya usan el bloque no cambian. "
                                "¿Quitarlo?" % biblioteca.ruta(nombre)) == QMessageBox.Yes:
            try:
                biblioteca.quitar(nombre)
            except OSError as e:
                QMessageBox.critical(self, "Quitar de Master", str(e))
            self.recargar()

    def dibujar_extra(self, p):
        for t, y in self.titulos:
            D._texto(p, QRectF(0, y * G - 6, 400, 22), t, 16, D.TINTA, Qt.AlignLeft | Qt.AlignVCenter)
            p.setPen(QPen(QColor("#c9d2de"), 1))
            p.drawLine(QPointF(0, y * G + 18), QPointF(1120, y * G + 18))
        for c in self.doc.componentes.values():
            abajo = 36 if not c.definido else c.bloque.alto * G / 2 + 18
            if c.tipo != "NOTA" and c.bloque.titulo != c.tipo[1:]:
                D._texto(p, QRectF(c.x * G - 90, c.y * G + abajo, 180, 14), c.bloque.titulo, 11, D.TENUE)
