"""Ventana principal: pestaña Master y una pestaña por modelo."""
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont, QKeySequence
from PyQt5.QtWidgets import QAction, QApplication, QFileDialog, QLineEdit, QMainWindow, QMessageBox, QPlainTextEdit, QTabBar, QTabWidget, QTableWidget

from ..catalogo import CLASES
from ..nucleo import Documento
from ..plantillas import nombre, plantilla
from .lienzo import Master
from .pagina import Pagina, PaginaBloque

ESTILO = """
QMainWindow, QWidget#encabezado { background: #eef1f5; }
QTabBar::tab { padding: 5px 14px; }
QListWidget { border: none; border-top: 1px solid #c9d2de; }
"""

class Ventana(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Editor de modelos dinámicos para PSSE")
        self.resize(1280, 820)
        QApplication.setFont(QFont("Segoe UI", 9))
        self.setStyleSheet(ESTILO)
        self.pestanas = QTabWidget()
        self.pestanas.setDocumentMode(True)
        self.pestanas.setTabsClosable(True)
        self.pestanas.tabBar().setAcceptDrops(True)
        self.pestanas.tabBar().setChangeCurrentOnDrag(True)      # arrastrar desde Master hasta la pestaña del modelo
        self.pestanas.tabCloseRequested.connect(self.cerrar_pestana)
        self.setCentralWidget(self.pestanas)
        self.master = Master()
        self.master.aviso.connect(self.avisar)
        self.pestanas.addTab(self.master, "Master")
        self.pestanas.tabBar().setTabButton(0, QTabBar.RightSide, None)
        self.pestanas.tabBar().setTabButton(0, QTabBar.LeftSide, None)
        self._menus()
        self.pestanas.currentChanged.connect(self._al_cambiar)
        self.nuevo()
        if self.master.malos:
            self.avisar("No se pudieron leer estos bloques de Master: " + ", ".join(self.master.malos))

    # ---- menús -------------------------------------------------------------------------------------------------------
    def _menus(self):
        def accion(menu, texto, f, tecla=None, marcable=False):
            a = QAction(texto, self)
            if tecla:
                a.setShortcuts([QKeySequence(t) for t in ([tecla] if isinstance(tecla, str) else tecla)])
            a.setCheckable(marcable)
            a.triggered.connect(f)
            menu.addAction(a)
            return a
        b = self.menuBar()
        m = b.addMenu("&Archivo")
        nuevo = accion(m, "Nuevo modelo", lambda: self.nuevo(), "Ctrl+N")
        grupos = {}
        clases = m.addMenu("Nuevo modelo de muestra")
        for k, c in CLASES.items():
            if c.grupo not in grupos:
                grupos[c.grupo] = clases.addMenu(c.grupo)
            accion(grupos[c.grupo], "%s (IC=%d)" % (c.descripcion, c.ic), lambda _=False, k=k: self.muestra(k))
        abrir = accion(m, "Abrir…", lambda: self.abrir(), "Ctrl+O")
        guardar = accion(m, "Guardar", lambda: self._pag("guardar"), "Ctrl+S")
        accion(m, "Guardar como…", lambda: self._pag("guardar", True), "Ctrl+Shift+S")
        m.addSeparator()
        accion(m, "Exportar .f90 y .dyr…", lambda: self._pag("exportar"), "Ctrl+E")
        accion(m, "Compilar DLL…", lambda: self._pag("compilar"), "F7")
        accion(m, "Guardar imagen del diagrama…", self.imagen)
        m.addSeparator()
        accion(m, "Salir", self.close, "Alt+F4")
        m = b.addMenu("&Edición")
        des = accion(m, "Deshacer", lambda: self._pag("mover_historial", -1), "Ctrl+Z")
        reh = accion(m, "Rehacer", lambda: self._pag("mover_historial", 1), ["Ctrl+Y", "Ctrl+Shift+Z"])
        m.addSeparator()
        accion(m, "Cortar", lambda: self._editar("cortar", "cut"), "Ctrl+X")
        accion(m, "Copiar", lambda: self._editar("copiar", "copy"), "Ctrl+C")
        accion(m, "Pegar", lambda: self._editar("pegar", "paste"), "Ctrl+V")
        accion(m, "Borrar", self._borrar, "Del")
        accion(m, "Seleccionar todo", lambda: self._editar("elegir_todo", "selectAll"), "Ctrl+A")
        m.addSeparator()
        self.a_cable = accion(m, "Cable", lambda si: self._lienzo() and self._lienzo().poner_modo_cable(si), "Ctrl+W", True)
        nota = accion(m, "Nota", lambda: self._lienzo() and self._lienzo().nueva_nota(), "Ctrl+T")
        girar = accion(m, "Girar", lambda: self._lienzo() and self._lienzo().girar(), "Ctrl+R")
        accion(m, "Espejar", lambda: self._lienzo() and self._lienzo().girar(True), "Ctrl+M")
        accion(m, "Agrupar…", lambda: self._lienzo() and self._lienzo().agrupar(), "Ctrl+G")
        accion(m, "Convertir en bloque…", lambda: self._lienzo() and self._lienzo().convertir(), "Ctrl+B")
        accion(m, "Desagrupar", lambda: self._lienzo() and self._lienzo().desagrupar(), "Ctrl+Shift+G")
        m = b.addMenu("&Ver")
        todo = accion(m, "Ver todo", lambda: self._lienzo() and self._lienzo().ver_todo(), "Ctrl+0")
        accion(m, "Acercar", lambda: self._lienzo() and self._lienzo().acercar(1.2), ["Ctrl++", "Ctrl+="])
        accion(m, "Alejar", lambda: self._lienzo() and self._lienzo().acercar(1 / 1.2), "Ctrl+-")
        accion(m, "Regenerar el código", lambda: self._pag("regenerar"), "F5")
        m = b.addMenu("A&yuda")
        accion(m, "Atajos y uso", self.ayuda, "F1")
        t = self.addToolBar("Principal")
        t.setMovable(False)
        t.setContextMenuPolicy(Qt.PreventContextMenu)
        for a in (nuevo, abrir, guardar, None, des, reh, None, self.a_cable, nota, girar, todo):
            t.addSeparator() if a is None else t.addAction(a)

    def ayuda(self):
        QMessageBox.information(self, "Atajos y uso", "<br>".join((
            "<b>Bloques:</b> en Master, seleccionar y Ctrl+C; en el modelo, Ctrl+V. También se arrastran hasta la pestaña del modelo.",
            "<b>Cable:</b> Ctrl+W entra al modo. Cada clic pone un vértice; termina al tocar un puerto u otro cable, o con clic derecho. "
            "Mayús dobla primero en vertical. Esc cancela y, sin cable en curso, sale del modo.",
            "<b>Conexión:</b> por contacto. Dos cables que sólo se cruzan no se unen.",
            "<b>Scope:</b> apoyar su punta sobre un cable. Esa señal queda como VAR.",
            "<b>Parámetros:</b> doble clic en el bloque. Se escribe un número, el nombre de un CON o una cuenta.",
            "<b>Vista:</b> Ctrl+rueda acerca, botón central desplaza, Ctrl+0 muestra todo.",
            "<b>Girar y espejar:</b> Ctrl+R y Ctrl+M.",
            "<b>Grupos:</b> Ctrl+G agrupa lo elegido y Ctrl+Mayús+G desagrupa. Alt+clic elige un solo elemento del grupo.",
            "<b>Bloques propios:</b> Ctrl+B convierte lo elegido en un bloque. Con doble clic se cambian sus datos y con «Abrir el bloque» se "
            "entra. Clic derecho > Guardar en Master lo deja para otros modelos.",
            "<b>Fortran:</b> el bloque «Fortran del usuario» lleva una subrutina escrita a mano; ahí se elige si corre en MODE 2, MODE 3 o T-ENTRY.",
            "<b>Notas:</b> Ctrl+T pone una nota donde está el mouse. Doble clic cambia el texto y el color; de la esquina doblada se agranda.",
            "<b>Pruebas:</b> la pestaña de abajo compila el modelo, lo corre en PSSE y grafica la respuesta.")))

    # ---- acciones ----------------------------------------------------------------------------------------------------
    @property
    def pagina(self):
        w = self.pestanas.currentWidget()
        return w if isinstance(w, (Pagina, PaginaBloque)) else None

    @property
    def paginas(self):
        return [w for w in map(self.pestanas.widget, range(self.pestanas.count())) if isinstance(w, Pagina)]

    @property
    def interiores(self):
        return [w for w in map(self.pestanas.widget, range(self.pestanas.count())) if isinstance(w, PaginaBloque)]

    def abrir_bloque(self, duena, nombre):
        """Pestaña con el interior de un bloque, al lado de la de su modelo. Sin nombre, vuelve al modelo."""
        if not nombre:
            self.pestanas.setCurrentWidget(duena)
            return None
        for p in self.interiores:
            if p.duena is duena and p.nombre == nombre:
                self.pestanas.setCurrentWidget(p)
                return p
        p = PaginaBloque(duena, nombre)
        p.abrir_bloque.connect(lambda n: self.abrir_bloque(duena, n))
        p.cerrar.connect(lambda: self._sacar(p))
        self._conectar(p)
        ultimo = max([self.pestanas.indexOf(duena)] + [self.pestanas.indexOf(q) for q in self.interiores if q.duena is duena])
        self.pestanas.setCurrentIndex(self.pestanas.insertTab(ultimo + 1, p, p.titulo))
        p.lienzo.ver_todo()
        return p

    def _sacar(self, p):
        i = self.pestanas.indexOf(p)
        if i >= 0:
            p.duena.recargado.disconnect(p.refrescar)
            self.pestanas.removeTab(i)
            p.deleteLater()

    def _conectar(self, p):
        p.titulo_cambiado.connect(lambda: self._titulo(p))
        p.aviso.connect(self.avisar)
        p.lienzo.modo_cambiado.connect(self._modo)
        p.lienzo.biblioteca_cambiada.connect(self.master.recargar)
        p.sub.currentChanged.connect(self._al_cambiar)

    def _pag(self, f, *a):
        if self.pagina:
            getattr(self.pagina, f)(*a)

    def _lienzo(self):
        p = self.pagina
        if p is None:
            return self.master
        return p.lienzo if p.sub.currentWidget() is p.lienzo else None

    def _editar(self, del_lienzo, del_texto):
        """Ctrl+C y compañía: van al texto o la planilla que tenga el foco; si no, al lienzo."""
        w = QApplication.focusWidget()
        if isinstance(w, (QLineEdit, QPlainTextEdit)):
            getattr(w, del_texto)()
        elif isinstance(w, QTableWidget):
            if del_texto == "selectAll":
                w.selectAll()
            elif del_texto == "copy":
                w.copiar()
            elif del_texto == "paste":
                w.keyPressEvent(_tecla(Qt.Key_V))
        elif self._lienzo():
            getattr(self._lienzo(), del_lienzo)()

    def _borrar(self):
        w = QApplication.focusWidget()
        if isinstance(w, QLineEdit):
            w.del_()
        elif not isinstance(w, (QTableWidget, QPlainTextEdit)) and self._lienzo():
            self._lienzo().borrar()

    def avisar(self, t):
        self.statusBar().showMessage(t, 6000)

    def _al_cambiar(self):
        self._modo(bool(self._lienzo() and self._lienzo().modo_cable))
        if self._lienzo():
            self._lienzo().setFocus()

    def _modo(self, si):
        self.a_cable.setChecked(si)
        self.statusBar().showMessage("Modo cable: clic para cada vértice, clic derecho termina, Esc cancela" if si else "")

    # ---- documentos --------------------------------------------------------------------------------------------------
    def nuevo(self):
        hay = {p.doc.nombre for p in self.paginas}
        n = 1
        while "MODELO%d" % n in hay:
            n += 1
        return self.agregar(Documento("MODELO%d" % n))

    def muestra(self, clase):
        """Modelo chico de esa clase, para partir de ahí."""
        hay = {p.doc.nombre for p in self.paginas}
        base = nombre(clase)
        return self.agregar(plantilla(clase, next(x for x in [base] + ["%s%d" % (base, n) for n in range(2, 999)] if x not in hay)))

    def agregar(self, doc, ruta=None):
        p = Pagina(doc, ruta)
        self._conectar(p)
        p.abrir_bloque.connect(lambda n: self.abrir_bloque(p, n))
        self.pestanas.setCurrentIndex(self.pestanas.addTab(p, p.titulo))
        p.lienzo.ver_todo()
        return p

    def _titulo(self, p):
        i = self.pestanas.indexOf(p)
        self.pestanas.setTabText(i, p.titulo)
        self.pestanas.setTabToolTip(i, "Bloque del usuario" if isinstance(p, PaginaBloque) else p.ruta or "Sin guardar")

    def abrir(self, ruta=None):
        if not ruta:
            ruta, _ = QFileDialog.getOpenFileName(self, "Abrir modelo", "", "Modelo (*.json)")
        if not ruta:
            return None
        for p in self.paginas:
            if p.ruta and p.ruta.lower() == ruta.lower():
                self.pestanas.setCurrentWidget(p)
                return p
        try:
            doc = Documento.abrir(ruta)
        except (OSError, ValueError, KeyError, TypeError) as e:
            QMessageBox.critical(self, "Abrir", "No se pudo abrir %s:\n%s" % (ruta, e))
            return None
        vacia = [p for p in self.paginas if not p.ruta and not p.historial.puede_deshacer and not p.doc.componentes]
        p = self.agregar(doc, ruta)
        for v in vacia:
            self.pestanas.removeTab(self.pestanas.indexOf(v))
        return p

    def imagen(self):
        if self.pagina:
            ruta, _ = QFileDialog.getSaveFileName(self, "Imagen del diagrama", self.pagina.doc.nombre + ".png", "Imagen (*.png)")
            if ruta and not self.pagina.lienzo.imagen().save(ruta):
                QMessageBox.critical(self, "Imagen", "No se pudo guardar " + ruta)

    def _puede_cerrar(self, p):
        if not p.historial.modificado:
            return True
        self.pestanas.setCurrentWidget(p)
        r = QMessageBox.question(self, "Cambios sin guardar", "¿Guardar los cambios de %s?" % p.doc.nombre,
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return p.guardar() if r == QMessageBox.Save else r == QMessageBox.Discard

    def cerrar_pestana(self, i):
        p = self.pestanas.widget(i)
        if isinstance(p, PaginaBloque):
            self._sacar(p)
        elif isinstance(p, Pagina) and self._puede_cerrar(p):
            for q in [q for q in self.interiores if q.duena is p]:
                self._sacar(q)
            p.pruebas.cerrar()
            self.pestanas.removeTab(self.pestanas.indexOf(p))
            p.deleteLater()

    def closeEvent(self, e):
        for p in self.paginas:
            if not self._puede_cerrar(p):
                e.ignore()
                return
        for p in self.paginas:
            p.pruebas.cerrar()
        e.accept()

def _tecla(k):
    from PyQt5.QtCore import QEvent
    from PyQt5.QtGui import QKeyEvent
    return QKeyEvent(QEvent.KeyPress, k, Qt.ControlModifier)
