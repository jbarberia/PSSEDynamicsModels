"""La interfaz se prueba con eventos reales de mouse y teclado, sin ventana visible."""
import sys

import modelos
import pytest
from PyQt5.QtCore import QPoint, QPointF, Qt
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication, QDialog, QMessageBox

from app.fortran import generar
from app.interfaz import dibujo as D
from app.interfaz.propiedades import DatosModelo, Propiedades
from app.interfaz.ventana import Ventana
from app.nucleo import Documento
from app.nucleo.convertir import convertir

app = QApplication.instance() or QApplication([])
G = 10


@pytest.fixture
def v(monkeypatch):
    fallas = []
    # una ventana de aviso inesperada trabaría la prueba: cuenta como falla
    for f in ("warning", "critical", "question", "information"):
        monkeypatch.setattr(QMessageBox, f, lambda *a: fallas.append(a[-1]))
    monkeypatch.setattr(sys, "excepthook", lambda *a: fallas.append(a))
    w = Ventana()
    w.show()
    w.activateWindow()
    app.processEvents()
    yield w
    for p in w.paginas:
        p.historial.marcar_guardado()
    w.close()
    app.processEvents()
    assert not fallas, fallas


def pos(l, x, y):
    return l.mapFromScene(QPointF(x * G, y * G))


def clic(l, x, y, boton=Qt.LeftButton, mod=Qt.NoModifier):
    QTest.mouseMove(l.viewport(), pos(l, x, y))
    QTest.mouseClick(l.viewport(), boton, mod, pos(l, x, y))


def arrastra(l, a, b):
    QTest.mousePress(l.viewport(), Qt.LeftButton, Qt.NoModifier, pos(l, *a))
    for k in (0.3, 0.7, 1.0):
        q = pos(l, a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
        # QTest.mouseMove no lleva el botón apretado: se manda el evento completo
        from PyQt5.QtCore import QEvent
        from PyQt5.QtGui import QMouseEvent
        QApplication.sendEvent(l.viewport(), QMouseEvent(QEvent.MouseMove, QPointF(q), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    QTest.mouseRelease(l.viewport(), Qt.LeftButton, Qt.NoModifier, pos(l, *b))


def tecla(w, k, mod=Qt.ControlModifier):
    QTest.keyClick(w, k, mod)
    app.processEvents()


def traer(v, tipo, x, y, id=None, **params):
    """Copia un bloque de Master y lo pega en el modelo, con Ctrl+C y Ctrl+V."""
    v.pestanas.setCurrentIndex(0)
    m = v.master
    c = next(c for c in m.doc.componentes.values() if c.tipo == tipo)
    m.centerOn(c.x * G, c.y * G)
    app.processEvents()
    clic(m, c.x + (2 if tipo == "ETIQUETA" else 0), c.y - (3 if tipo == "SCOPE" else 0))
    tecla(m, Qt.Key_C)
    p = v.paginas[-1]
    v.pestanas.setCurrentWidget(p)
    p.sub.setCurrentIndex(0)
    app.processEvents()
    antes = set(p.doc.componentes)
    from PyQt5.QtGui import QCursor
    QCursor.setPos(p.lienzo.viewport().mapToGlobal(pos(p.lienzo, x, y)))
    tecla(p.lienzo, Qt.Key_V)
    nuevo, = set(p.doc.componentes) - antes
    c = p.doc.componentes[nuevo]
    assert (c.x, c.y) == (x, y)
    if id or params:
        d = Propiedades(p.doc, nuevo, p)
        if id:
            d.nombre.setText(id)
        for k, t in params.items():
            w = d.campos[k]
            w.setCurrentIndex(w.findData(t)) if hasattr(w, "findData") else w.setText(t)
        d.accept()
        assert d.result() == QDialog.Accepted, d.nota.text()
        p.cambio()
    return c


def cable(l, *pts):
    for q in pts:
        clic(l, *q)


def test_armar_sexs_desde_cero(v):
    """Etapa 3: el mismo modelo que el armado por código, hecho sólo con mouse y teclado."""
    ref = modelos.sexs()
    p = v.paginas[-1]
    p.lienzo.resetTransform()
    p.lienzo.centerOn(260, 0)
    for c in ref.componentes.values():
        traer(v, c.tipo, c.x, c.y, c.id, **c.params)
    # los CON se agregaron solos al nombrarlos; la planilla se completa pegando desde Excel
    assert {f.nombre for f in p.doc.con} == {f.nombre for f in ref.con}
    p.sub.setCurrentIndex(1)
    app.processEvents()
    QApplication.clipboard().setText("\n".join("\t".join((f.nombre, f.valor, f.unidad, f.descripcion)) for f in ref.con) + "\n")
    p.con.tabla.setFocus()
    tecla(p.con.tabla, Qt.Key_V)
    p.sub.setCurrentIndex(0)
    app.processEvents()

    l = p.lienzo
    tecla(l, Qt.Key_W)
    assert l.modo_cable and v.a_cable.isChecked()
    cable(l, (4, 0), (8, 0))                       # termina solo al llegar al puerto
    cable(l, (12, 0), (22, 0))
    cable(l, (30, 0), (36, 0))
    cable(l, (44, 0), (49, 0))
    cable(l, (4, 8), (10, 8), (10, 2))
    cable(l, (4, -8), (10, -2))                    # un solo clic en diagonal: dobla solo
    assert not l.trazo
    clic(l, 30, 20, Qt.RightButton)
    assert not l.modo_cable
    d = DatosModelo(p.doc, p)
    d.nombre.setText("misexs")
    d.descripcion.setText(ref.descripcion)
    d.accept()
    p.cambio()
    p.regenerar()
    assert not p.resultado.mensajes
    assert p.resultado == generar(ref, 36)
    assert "SUBROUTINE MISEXS" in p.fortran.toPlainText()
    p.version.setCurrentIndex(1)
    p.regenerar()
    assert "COMON4.INS" in p.fortran.toPlainText() and p.resultado == generar(ref, 34)


def test_cancelar_cable(v):
    l = v.pagina.lienzo
    l.ver_todo()
    tecla(l, Qt.Key_W)
    cable(l, (0, 0), (5, 0))
    tecla(l, Qt.Key_Escape, Qt.NoModifier)
    assert not l.trazo and l.modo_cable and not l.doc.cables
    cable(l, (0, 0), (5, 5))
    clic(l, 20, 20, Qt.RightButton)
    assert [c.puntos for c in l.doc.cables.values()] == [[(0, 0), (5, 0), (5, 5)]] and l.modo_cable
    tecla(l, Qt.Key_W)
    assert not l.modo_cable and v.pagina is not None


def test_mover_deshacer_y_rehacer(v):
    p = v.agregar(modelos.sexs())
    l = p.lienzo
    app.processEvents()
    antes = p.resultado.codigo
    arrastra(l, (40, 0), (42, 7))
    c = p.doc.componentes["LAG1"]
    assert (c.x, c.y) == (42, 7)
    p.regenerar()
    assert p.resultado.codigo == antes                 # los cables siguieron al bloque
    assert p.titulo.endswith("*")
    tecla(l, Qt.Key_Z)
    assert p.doc.componentes["LAG1"].x == 40 and not p.titulo.endswith("*")
    tecla(l, Qt.Key_Y)
    assert p.doc.componentes["LAG1"].x == 42


def test_mover_cualquier_bloque_conserva_las_conexiones():
    from app.nucleo import Redes

    def particion(d):
        r = {}
        for k, n in Redes(d).red_de.items():
            r.setdefault(n, set()).add(k)
        return sorted(map(sorted, r.values()))
    for hacer in (modelos.sexs, modelos.ieeet1, modelos.avr_con_lazo):
        base = hacer()
        scopes = [c.id for c in base.componentes.values() if c.tipo == "SCOPE"]
        base.borrar(scopes)                            # los scopes tocan el cable: no lo arrastran
        for id in base.componentes:
            for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                x = hacer()
                x.borrar(scopes)
                x.mover([id], *d)
                assert particion(x) == particion(base), (base.nombre, id, d)


def test_marco_copiar_entre_modelos_trae_los_con(v):
    a, b = v.agregar(modelos.sexs()), None
    b = v.nuevo()
    v.pestanas.setCurrentWidget(a)
    app.processEvents()
    arrastra(a.lienzo, (-8, -14), (60, 14))
    assert len(a.lienzo.elegidos) == len(a.doc.componentes) + len(a.doc.cables)
    tecla(a.lienzo, Qt.Key_C)
    v.pestanas.setCurrentWidget(b)
    app.processEvents()
    tecla(b.lienzo, Qt.Key_V)
    b.regenerar()
    assert len(b.doc.con) == 6 and not [m for m in b.resultado.mensajes if m.nivel == "error"]


def test_borrar_girar_y_espejar(v):
    p = v.agregar(modelos.sexs())
    app.processEvents()
    clic(p.lienzo, 40, 0)
    tecla(p.lienzo, Qt.Key_R)
    assert p.doc.componentes["LAG1"].rot == 1
    tecla(p.lienzo, Qt.Key_M)
    assert p.doc.componentes["LAG1"].espejo
    tecla(p.lienzo, Qt.Key_Delete, Qt.NoModifier)
    assert "LAG1" not in p.doc.componentes
    p.regenerar()
    assert p.resultado.codigo == "" and "EFD1" in p.mensajes.item(0).text()
    p._ir(p.mensajes.item(0))
    assert p.lienzo.elegidos == {"EFD1"}


def test_planilla(v, monkeypatch):
    malos = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: malos.append(a[-1]))
    p = v.agregar(modelos.sexs())
    t = p.con.tabla
    t.item(2, 1).setText("ganancia")
    assert p.doc.componentes["LAG1"].params["K"] == "GANANCIA"
    t.item(2, 2).setText("150,5")
    p.regenerar()
    assert "150.5" in p.resultado.dyr
    t.item(2, 2).setText("abc")
    assert malos and p.doc.con[2].valor == "150.5" and t.item(2, 2).text() == "150.5"
    t.setCurrentCell(2, 1)
    p.con.correr(-1)
    p.regenerar()
    assert [f.nombre for f in p.doc.con][:3] == ["TA_TB", "GANANCIA", "TB"] and "GET_CON(J+1), GET_CON(J+3)" in p.resultado.codigo


def test_scopes_y_orden_de_var(v):
    p = v.agregar(modelos.avr_con_lazo())
    antes = list(p.doc.orden_var)
    p.variables.var.setCurrentCell(0, 2)
    p.variables.correr(1)
    assert p.doc.orden_var[:2] == antes[1::-1]
    p.variables.var.item(0, 2).setText("Nueva")
    p.regenerar()
    assert "'%s: Nueva'" % antes[1] in p.resultado.codigo


def test_propiedades_pasar_a_con(v):
    p = v.pagina
    c = p.lienzo.insertar("GANANCIA")
    d = Propiedades(p.doc, c.id, p)
    d.campos["K"].setText("25")
    d._a_con("K")
    d.accept()
    assert c.params["K"] == "K_GAN1" and [(f.nombre, f.valor) for f in p.doc.con] == [("K_GAN1", "25")]
    d = Propiedades(p.doc, c.id, p)
    d.campos["K"].setText("1,5")
    d.accept()
    assert d.result() != QDialog.Accepted and "punto decimal" in d.nota.text()


def test_guardar_abrir_y_cerrar(v, tmp_path, monkeypatch):
    p = v.agregar(modelos.sexs())
    p.lienzo.elegidos = {"EFD1"}
    tecla(p.lienzo, Qt.Key_Right, Qt.NoModifier)
    p.ruta = str(tmp_path / "a.json")
    assert p.guardar() and not p.titulo.endswith("*")
    otra = v.abrir(p.ruta)
    assert otra is p                                   # ya estaba abierto
    tecla(p.lienzo, Qt.Key_Left, Qt.NoModifier)
    n = v.pestanas.count()
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Cancel)
    v.cerrar_pestana(v.pestanas.indexOf(p))
    assert v.pestanas.count() == n
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Discard)
    v.cerrar_pestana(v.pestanas.indexOf(p))
    assert v.pestanas.count() == n - 1
    q = v.abrir(str(tmp_path / "a.json"))
    assert not q.resultado.mensajes
    errores = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: errores.append(a[-1]))
    (tmp_path / "viejo.json").write_text("[]")
    assert v.abrir(str(tmp_path / "viejo.json")) is None and errores


def test_exportar(v, tmp_path):
    p = v.agregar(modelos.sexs())
    r = p.escribir_codigo(str(tmp_path))
    assert open(r[0]).read() == p.resultado.codigo and open(r[1]).read() == p.resultado.dyr


def test_todos_los_bloques_se_dibujan(v):
    d = modelos.uno_de_cada()
    p = v.agregar(d)
    for rot in range(4):
        for c in d.componentes.values():
            c.rot, c.espejo = rot, rot % 2 == 1
        p.lienzo.redibujar()
        assert not p.lienzo.imagen().isNull()


def test_pegar_planilla_en_otro_orden(v):
    p = v.agregar(modelos.sexs())
    p.con.pegar(0, 1, [["EMAX", "6"], ["emin", "-1", "pu", "Piso"], ["NUEVO", "3"]])
    assert [(f.nombre, f.valor) for f in p.doc.con][:4] == [("EMAX", "6"), ("EMIN", "-1"), ("NUEVO", "3"), ("TA_TB", "0.1")]
    assert p.doc.componentes["LAG1"].params["VMAX"] == "EMAX"


def test_grupos(v, monkeypatch):
    from PyQt5.QtWidgets import QInputDialog
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("Regulador", True))
    p = v.agregar(modelos.sexs())
    l = p.lienzo
    app.processEvents()
    arrastra(l, (20, -7), (46, 6))
    tecla(l, Qt.Key_G)
    assert {"LDLG1", "LAG1"} <= set(p.doc.grupos["Regulador"]) and "EFD1" not in p.doc.grupos["Regulador"]
    clic(l, 55, 20)
    assert not l.elegidos
    clic(l, 40, 0)
    assert "LDLG1" in l.elegidos                       # un clic elige el grupo entero
    antes = p.resultado.codigo
    arrastra(l, (40, 0), (40, 4))
    p.regenerar()
    assert p.doc.componentes["LDLG1"].y == 4 and p.resultado.codigo == antes
    tecla(l, Qt.Key_C)
    tecla(l, Qt.Key_V)
    assert "Regulador 1" in p.doc.grupos and "LAG2" in p.doc.grupos["Regulador 1"]
    clic(l, 40, 4, mod=Qt.AltModifier)
    assert l.elegidos == {"LAG1"}
    clic(l, 40, 4)
    tecla(l, Qt.Key_G, Qt.ControlModifier | Qt.ShiftModifier)
    assert "Regulador" not in p.doc.grupos
    l.imagen()


def test_cargar_una_tabla(v):
    """Se pega de Excel con coma decimal, se pasa a CON y quedan en orden en la planilla."""
    p = v.paginas[-1]
    traer(v, "TABLA", 20, 0, "T1")
    traer(v, "SATURACION", 40, 0, "S1", FORMA="POTENCIA", SALE="SE")
    d = Propiedades(p.doc, "T1", p)
    w = d.campos["PUNTOS"]
    d.setModal(True)                               # como se abre en el programa
    d.show()
    d.activateWindow()
    app.processEvents()
    w.tabla.setCurrentCell(0, 0)
    w.tabla.setFocus()
    QApplication.clipboard().setText("0\t0\n0,5\t0,3\n1\t0,9\n")
    tecla(w.tabla, Qt.Key_V)
    assert w.text() == "0,0; 0.5,0.3; 1,0.9" and w.tabla.rowCount() == 4
    w.tabla.item(3, 0).setText("KT")
    assert "cada punto" in d.nota.text()
    w.tabla.item(3, 1).setText("2")
    assert "KT" in d.nota.text() and w.tabla.rowCount() == 5
    d._a_con("PUNTOS")
    d.accept()
    assert d.result() == QDialog.Accepted
    p.cambio()
    assert p.doc.componentes["T1"].params["PUNTOS"] == "X1_T1,Y1_T1; X2_T1,Y2_T1; X3_T1,Y3_T1; KT,Y4_T1"
    assert [(f.nombre, f.valor) for f in p.doc.con] == [
        ("KT", "0.0"), ("X1_T1", "0"), ("Y1_T1", "0"), ("X2_T1", "0.5"), ("Y2_T1", "0.3"), ("X3_T1", "1"), ("Y3_T1", "0.9"),
        ("Y4_T1", "2")]


def test_convertir_abrir_y_editar_un_bloque(v, monkeypatch, tmp_path):
    from PyQt5.QtWidgets import QInputDialog
    monkeypatch.setenv("EDITOR_BIBLIOTECA", str(tmp_path))
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("regulador", True))
    p = v.agregar(modelos.sexs())
    l = p.lienzo
    app.processEvents()
    dyr = p.resultado.dyr
    arrastra(l, (20, -7), (46, 6))
    tecla(l, Qt.Key_B)
    b = p.doc.componentes["REGULADOR1"]
    p.regenerar()
    assert b.tipo == "#REGULADOR" and "LAG1" not in p.doc.componentes and p.resultado.dyr == dyr and not l.con_error
    assert not l.imagen().isNull()
    # el interior se abre en su pestaña y lo que se cambia ahí llega al modelo
    q = v.abrir_bloque(p, "REGULADOR")
    app.processEvents()
    assert v.pagina is q and "LAG1" in q.doc.componentes and v.abrir_bloque(p, "REGULADOR") is q
    q.doc.componentes["LAG1"].params["VMIN"] = "-9.5"
    q.cambio()
    p.regenerar()
    assert "-9.5" in p.resultado.codigo and p.titulo.endswith("*")
    tecla(q.lienzo, Qt.Key_Z)
    p.regenerar()
    assert "-9.5" not in p.resultado.codigo and q.doc.componentes["LAG1"].params["VMIN"] != "-9.5"
    q.con.tabla.item(0, 1).setText("RAZON")
    p.regenerar()
    assert "RAZON" in p.doc.componentes["REGULADOR1"].params and p.resultado.dyr == dyr
    q.poner_nombre("avr", "Regulador")
    p.regenerar()
    assert p.doc.componentes["REGULADOR1"].tipo == "#AVR" and p.resultado.codigo and q.titulo.endswith("AVR")
    # a Master y de ahí a otro modelo
    q.lienzo.guardar_en_master("AVR")
    assert [c.tipo for c in v.master.doc.componentes.values() if c.definido] == ["#AVR"]
    v.master.imagen()
    n = v.nuevo()
    c = traer(v, "#AVR", 20, 0)
    assert c.tipo == "#AVR" and "AVR" in n.doc.bloques
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.Yes)
    v.master.quitar("AVR")
    assert not [c for c in v.master.doc.componentes.values() if c.definido] and "AVR" in n.doc.bloques
    # deshacer la conversión cierra la pestaña del interior
    v.pestanas.setCurrentWidget(p)
    while p.historial.puede_deshacer:
        p.mover_historial(-1)
    assert not p.doc.bloques and not v.interiores


def test_bloques_uno_dentro_de_otro_se_dibujan(v):
    p = v.agregar(modelos.en_bloque())
    for n in list(p.doc.bloques):
        q = v.abrir_bloque(p, n)
        assert not q.lienzo.imagen().isNull() and "Sin errores" in q.mensajes.item(0).text(), q.mensajes.item(0).text()
    assert len(v.interiores) == 2
    p.historial.marcar_guardado()
    v.cerrar_pestana(v.pestanas.indexOf(p))
    assert not v.interiores and p not in v.paginas


def test_escribir_una_subrutina(v):
    p = v.agregar(modelos.rele())
    d = Propiedades(p.doc, "LOGICA", p)
    d.campos["MEMORIAS"].setText("desde, hecho, 2mal")
    assert "2MAL" in d.nota.text()
    d.campos["MEMORIAS"].setText("desde, hecho, cuenta")
    d.campos["PASO"].setText(d.campos["PASO"].text() + "\ncuenta = cuenta + 1.0   ! Así queda")
    d.accept()
    assert d.result() == QDialog.Accepted, d.nota.text()
    p.cambio()
    p.regenerar()
    assert p.doc.componentes["LOGICA"].params["PASO"].endswith("! Así queda")
    assert p.resultado.codigo and "LOGICA.CUENTA" in p.doc.orden_var and p.variables.var.rowCount() == 4
    assert not p.lienzo.imagen().isNull()


def test_que_se_puede_perturbar(v):
    q = v.agregar(modelos.sexs()).pruebas
    ver = lambda: [w.isVisibleTo(q) for w in (q.que, q.forma, q.par, q.solo)]
    op = [q.que.itemText(i) for i in range(q.que.count())]
    assert op[0].startswith("Señal V") and "CON KA" in op and ver() == [True, True, False, True]
    q.forma.setCurrentIndex(3)
    assert ver()[2] and "Frecuencia" in q.rotulo_par.text()
    q.que.setCurrentIndex(op.index("CON KA"))
    assert ver() == [True, False, False, True]
    q.ensayo.setCurrentIndex(1)
    assert ver() == [False] * 4


def _acepta(monkeypatch, texto, color="AMARILLO"):
    def exec_(d):
        d.campos["TEXTO"].setText(texto)
        d.campos["COLOR"].setCurrentIndex(d.campos["COLOR"].findData(color))
        QTest.keyClick(d.campos["TEXTO"], Qt.Key_Return, Qt.ControlModifier)
        return d.result()
    monkeypatch.setattr(Propiedades, "exec_", exec_)


def test_notas(v, monkeypatch, tmp_path):
    p = v.agregar(modelos.sexs())
    l, d, codigo = p.lienzo, p.doc, p.resultado.codigo
    l.centerOn(0, 0)
    app.processEvents()
    _acepta(monkeypatch, "Ajuste de KA\nsegún ensayo", "VERDE")
    tecla(l, Qt.Key_T)
    n, = [c for c in d.componentes.values() if c.tipo == "NOTA"]
    assert (n.params["TEXTO"], n.params["COLOR"]) == ("Ajuste de KA\nsegún ensayo", "VERDE")
    assert p.resultado.codigo == codigo and not p.resultado.mensajes                    # no pasa al código

    n.x, n.y = -20, -30                                                                 # lejos de los bloques
    l.centerOn(-120, -260)
    app.processEvents()
    arrastra(l, (-10, -28), (-7, -26))                                                  # del cuerpo se mueve
    n = p.doc.componentes[n.id]
    assert (n.x, n.y) == (-17, -28) and n.bloque.medidas(n.params) == (16, 8)
    arrastra(l, (-1.4, -20.4), (9, -15))                                                # de la esquina se agranda
    n = p.doc.componentes[n.id]
    assert (n.x, n.y) == (-17, -28) and n.bloque.medidas(n.params) == (26, 13)
    arrastra(l, (8.6, -15.4), (-30, -40))
    assert p.doc.componentes[n.id].bloque.medidas(p.doc.componentes[n.id].params) == (6, 4)
    tecla(l, Qt.Key_Z)
    assert p.doc.componentes[n.id].bloque.medidas(p.doc.componentes[n.id].params) == (26, 13)

    _acepta(monkeypatch, "\n".join("renglón %d" % k for k in range(30)))                # crece hasta que entra el texto
    p.propiedades(n.id)
    n = p.doc.componentes[n.id]
    assert int(n.params["ALTO"]) > 30 and D.alto_nota(n) == int(n.params["ALTO"])
    p.doc.guardar(str(tmp_path / "n.json"))
    assert Documento.abrir(str(tmp_path / "n.json")).componentes[n.id].params == n.params


def test_nota_detras_de_un_bloque(v):
    p = v.agregar(modelos.sexs())
    l, d = p.lienzo, p.doc
    c = next(c for c in d.componentes.values() if c.tipo == "SUMADOR")
    n = d.agregar("NOTA", c.x - 10, c.y - 40, ANCHO=20, ALTO=60)
    assert l._en(QPointF(c.x * G, c.y * G)) == c.id and l._en(QPointF((c.x - 9) * G, (c.y - 39) * G)) == n.id
    l.elegidos = {n.id}
    l.girar()
    assert (n.x, n.y, n.rot) == (c.x - 10, c.y - 40, 0)                                 # sola no gira
    with pytest.raises(ValueError):
        convertir(d, {n.id}, "SOLO")
    b = convertir(d, {n.id, c.id}, "CONNOTA")                                           # puede ir adentro de un bloque
    assert n.id in [x["id"] for x in d.bloques["CONNOTA"]["componentes"]] and n.id not in d.componentes
    assert generar(d, 36).codigo and b.id in d.componentes
