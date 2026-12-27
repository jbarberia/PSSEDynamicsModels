"""El panel de pruebas y el botón Compilar DLL con un compilador y un PSSE de mentira: se prueban también las fallas."""
import json
import os
import sys

import modelos
import pytest
from PyQt5.QtCore import QEvent, QPointF, Qt
from PyQt5.QtGui import QMouseEvent
from PyQt5.QtWidgets import QApplication, QFileDialog, QMessageBox

import app.interfaz.pagina as pagina
import app.interfaz.pruebas as panel
from app.ensayo import leer
from app.interfaz.graficos import Grafico, divisiones
from app.interfaz.ventana import Ventana
from test_psse import corre

qt = QApplication.instance() or QApplication([])

COMPILA = """import sys, os
if os.path.exists(os.path.join(r"%s", "no_compila")):
    print("x.f90(3): error #5082: Syntax error"); sys.exit(1)
open(sys.argv[2], "w").write("dll"); print("DLL lista")
"""
CORRE = """import sys, csv, json, os
d = r"%s"
v, dll, dyr, evento, sal = sys.argv[1:6]
with open(os.path.join(d, "llamadas.txt"), "a") as f:
    f.write(json.dumps(sys.argv[1:]) + "\\n")
if os.path.exists(os.path.join(d, "no_corre")):
    print("ERROR 3 en dyre"); sys.exit(2)
if os.path.exists(os.path.join(d, "colgado")):
    import time; time.sleep(60)
tipo = open(os.path.join(d, "tipo")).read()
nv = int(open(dyr).read().split("USRMDL")[1].split()[8 - 0]) if "USRMDL" in open(dyr).read() else 0
ids = ["ETRM", "EFD", "PMEC", "SPD", "POWR", "VARS"] + ["%%s_VAR%%d" %% (tipo, n) for n in range(nv)] + [tipo + "_STATE0"]
with open(sal + ".csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["time"] + ids)
    for n in range(101):
        t = n * 0.05
        w.writerow([t] + [1.0 + (0.1 if t > 1 else 0.0) * (k + 1) for k in range(len(ids))])
open(sal + ".log", "w").write(open(os.path.join(d, "log")).read() if os.path.exists(os.path.join(d, "log")) else "")
sys.exit(3 if os.path.exists(os.path.join(d, "sospechosa")) else 0)
"""


@pytest.fixture
def falso(tmp_path, monkeypatch):
    """Reemplaza el compilador y la corrida. Los archivos que se crean en la carpeta deciden qué falla."""
    for n, t in (("compila.py", COMPILA), ("corre.py", CORRE)):
        (tmp_path / n).write_text(t % tmp_path, encoding="utf-8")
    (tmp_path / "tipo").write_text("EXC")
    monkeypatch.setattr(panel, "COMPILADOR", str(tmp_path / "compila.py"))
    monkeypatch.setattr(panel.E, "orden", lambda v, dll, dyr, e, sal, **d: (sys.executable, [
        str(tmp_path / "corre.py"), str(v), dll or "-", dyr, e, sal] + ["%s=%s" % x for x in sorted(d.items())]))
    return tmp_path


@pytest.fixture
def q(falso):
    v = Ventana()
    p = v.agregar(modelos.sexs())
    yield p.pruebas
    p.historial.marcar_guardado()
    v.close()
    assert not panel.Pruebas.compilando


def llamadas(d):
    f = d / "llamadas.txt"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.exists() else []


def elegir(q, ensayo, que=None):
    q.ensayo.setCurrentIndex(q.ensayo.findData(ensayo))
    if que:
        i = q.que.findText(que, Qt.MatchStartsWith)
        assert i >= 0, que
        q.que.setCurrentIndex(i)


def test_corrida_buena(q, falso):
    assert corre(q.pagina, 20), q.estado.text()
    a, = llamadas(falso)
    assert a[3] == "senal" and "modelo=MISEXS" in a and "tipo=EXC" in a
    assert len(q.graficos) == 2 and "corrió bien" in q.estado.text() and "de 1.7000 a" not in q.estado.text()
    # la segunda corrida con lo mismo no vuelve a compilar, y se puede superponer
    antes = dict(q.dlls)
    q.superponer.setChecked(True)
    q.amp.setText("0,05")
    assert corre(q.pagina, 20) and q.dlls == antes and len(q.graficos[0].curvas) == 2
    # otro código sí
    q.pagina.doc.componentes["LAG1"].params["K"] = "KA*1.0"
    assert corre(q.pagina, 20) and len(q.dlls) == 2


def test_cada_perturbacion_pasa_sus_datos(q, falso):
    q.pagina.pruebas.forma.setCurrentIndex(q.forma.findData("pulso"))
    q.par.setText("0.5")
    assert corre(q.pagina, 20)
    assert "corte=1.5" in llamadas(falso)[-1]
    dyr = open(llamadas(falso)[-1][2]).read().split()
    assert dyr[-3:-1] == ["0.02", "0.5"]                        # amplitud y duración, al final de los CON
    elegir(q, "senal", "CON KA")
    q.amp.setText("5")
    assert corre(q.pagina, 20)
    a = llamadas(falso)[-1]
    assert "con=%d" % [f.nombre for f in q.pagina.doc.con].index("KA") in a and "amp=5.0" in a
    assert open(a[2]).read().split()[-3] == "0.0"               # el escalón lo da la corrida, no el modelo
    elegir(q, "vref")
    assert corre(q.pagina, 20) and not [x for x in llamadas(falso)[-1] if x.startswith(("con=", "modelo=", "corte="))]


def test_dos_versiones_y_comparacion(q, falso):
    elegir(q, "vref")
    q.otra.setChecked(True)
    q.estandar.setPlainText("1 'SEXS' 1 0.1 10 100 0.05 0 5")
    assert not corre(q.pagina, 20) and "terminar en /" in q.estado.text()
    q.estandar.setPlainText("1 'SEXS' 1 0.1 10 100 0.05 0 5 /")
    assert corre(q.pagina, 20)
    assert [(a[0], a[1] == "-") for a in llamadas(falso)] == [("36", False), ("34", False), ("36", True)]
    assert len(q.corridas) == 3


@pytest.mark.parametrize("campo,valor,texto", [("t", "diez", "duración"), ("t", "0.5", "duración"), ("dt", "1", "paso"), ("x", "0", "reactancia"),
                                               ("h", "", "inercia"), ("p", "500", "potencia")])
def test_dato_malo_no_corre(q, falso, campo, valor, texto):
    getattr(q, campo).setText(valor)
    assert not corre(q.pagina, 20) and texto in q.estado.text() and not llamadas(falso)


def test_forma_mal_cargada(q, falso):
    q.forma.setCurrentIndex(q.forma.findData("seno"))
    for v, t in (("0", "mayor que 0"), ("x", "mayor que 0"), ("50", "20 pasos")):
        q.par.setText(v)
        assert not corre(q.pagina, 20) and t in q.estado.text()
    elegir(q, "falla")
    q.amp.setText("9.9")
    assert not corre(q.pagina, 20) and "falla" in q.estado.text() and not llamadas(falso)


def test_fallas_de_afuera(q, falso):
    (falso / "no_compila").touch()
    assert not corre(q.pagina, 20) and "No compila en PSSE 36" in q.estado.text() and "#5082" in q.estado.text() and not q.dlls
    assert q.registro.isEnabled()
    (falso / "no_compila").unlink()
    (falso / "no_corre").touch()
    assert not corre(q.pagina, 20) and "ERROR 3 en dyre" in q.estado.text()
    (falso / "no_corre").unlink()
    (falso / "sospechosa").touch()
    (falso / "log").write_text(" MISEXS en       1 1 : LAG1 arranca por encima del limite superior\n" * 2)
    assert corre(q.pagina, 20) and "sospechosas" in q.estado.text() and q.estado.text().count("LAG1 arranca") == 1


def test_diagrama_con_errores(q, falso):
    q.pagina.doc.borrar(["LAG1"])
    assert not corre(q.pagina, 20) and "tiene errores" in q.estado.text() and not llamadas(falso)


def test_detener(q, falso):
    from PyQt5.QtCore import QTimer
    (falso / "colgado").touch()
    QTimer.singleShot(4000, q.cancelar)
    assert not corre(q.pagina, 30) and "Detenido" in q.estado.text() and q.proceso is None
    (falso / "colgado").unlink()
    assert corre(q.pagina, 20)


def test_otra_compilacion_en_curso(q):
    panel.Pruebas.compilando = True
    try:
        assert not corre(q.pagina, 20) and "Hay otra compilación" in q.estado.text()
    finally:
        panel.Pruebas.compilando = False


def test_cambiar_el_modelo_no_mezcla_curvas(q):
    elegir(q, "vref")
    assert corre(q.pagina, 20)
    d = q.pagina.doc
    d.agregar("SCOPE", 45, 0, "Z9")
    q.pagina.cambio()
    q.superponer.setChecked(True)
    assert corre(q.pagina, 20)
    assert not [c for c in q.anterior[1] if c.startswith("EXC_")] and "ETRM" in q.anterior[1]
    # al borrar un scope los nombres siguen siendo los de la corrida que se muestra
    antes = [q.senales.item(i).text() for i in range(q.senales.count())]
    d.borrar(["Z9"])
    q.pagina.cambio()
    q._lista()
    assert antes == [q.senales.item(i).text() for i in range(q.senales.count())]


def test_elegir_senales_a_mano(q):
    assert corre(q.pagina, 20)
    n = len(q.graficos)
    libre = next(q.senales.item(i) for i in range(q.senales.count()) if not q.senales.item(i).checkState())
    libre.setCheckState(Qt.Checked)
    assert len(q.graficos) == n + 1
    assert corre(q.pagina, 20) and len(q.graficos) == n + 1     # se conserva la elección
    q.graficos[0].cursor.emit(2.0)
    assert all(g.x == 2.0 for g in q.graficos)


# ---- compilar y exportar ---------------------------------------------------------------------------------------------
def espera(p, segundos=20):
    from PyQt5.QtTest import QTest
    for _ in range(segundos * 20):
        if not p.proceso:
            return
        QTest.qWait(50)
    raise AssertionError("no terminó")


def test_compilar_dll(falso, monkeypatch, tmp_path):
    # el botón arma la ruta del compilador él mismo: se cambia la orden que arranca
    real = pagina.QProcess.start
    monkeypatch.setattr(pagina.QProcess, "start", lambda s, prog, a: real(s, prog, [str(falso / "compila.py")] + a[1:]))
    v = Ventana()
    p = v.agregar(modelos.sexs())
    dll = str(tmp_path / "sal.dll")
    p.compilar(dll)
    assert not p.boton_dll.isEnabled() and p.proceso
    espera(p)
    assert os.path.exists(dll) and open(str(tmp_path / "sal.f90")).read() == p.resultado.codigo
    assert "lista" in p.mensajes.item(0).text() and p.boton_dll.isEnabled()
    (falso / "no_compila").touch()
    p.compilar(dll)
    espera(p)
    assert "#5082" in p.mensajes.item(0).text() and not panel.Pruebas.compilando
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: ("", ""))
    p.compilar()
    assert p.proceso is None
    dicho = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: dicho.append(a[-1]))
    panel.Pruebas.compilando = True
    try:
        p.compilar(dll)
    finally:
        panel.Pruebas.compilando = False
    assert dicho and p.proceso is None
    p.historial.marcar_guardado()
    v.close()


# ---- gráficos --------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("a,b,n", [(0, 10, 5), (-0.001, 0.0013, 4), (1e5, 1.2e5, 6), (0.99999, 1.00001, 3)])
def test_divisiones(a, b, n):
    r, dec = divisiones(a, b, n)
    assert 2 <= len(r) <= n + 2 and all(a - 1e-9 <= x <= b + (b - a) * 1e-6 for x in r)
    assert len({"%.*f" % (dec, x) for x in r}) == len(r)        # los rótulos no se repiten


def test_grafico():
    t = [k * 0.01 for k in range(501)]
    g = Grafico("Algo", [("a", t, [1.0] * 501), ("b", t, [x * x for x in t])])
    g.resize(600, 220)
    vistos = []
    g.cursor.connect(vistos.append)
    for x in (300, 5):
        g.mouseMoveEvent(QMouseEvent(QEvent.MouseMove, QPointF(x, 100), Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    assert 0 < vistos[0] < 5 and vistos[1] is None
    g.marcar(vistos[0])
    assert not g.grab().isNull() and t[g._cerca(t, 2.004)] == pytest.approx(2.0)
    g.leaveEvent(None)
    assert vistos[-1] is None
    quieta = Grafico("Quieta", [("a", t, [1.0 + 1e-9 * (k % 2) for k in range(501)])])
    assert quieta.y1 - quieta.y0 >= 1e-3                        # no amplía el redondeo


def test_leer_csv(tmp_path):
    (tmp_path / "a.csv").write_text("time,A\n0,1\n0.5,2\n")
    assert dict(leer(str(tmp_path / "a.csv"))) == {"time": [0.0, 0.5], "A": [1.0, 2.0]}
