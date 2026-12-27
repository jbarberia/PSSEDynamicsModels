"""Todas las clases de modelos: código, registro .dyr, señales permitidas, caso de prueba y ventanas."""
import re

import modelos
import pytest
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication

from app.catalogo import CAMPOS, CLASES, ENTRADAS, EQUIPOS, NOTAS, SALIDAS, de_clase
from app.ensayo import ENSAYOS, caso
from app.ensayo.modelo import DE_MAQUINA, preparar, reserva
from app.fortran import generar
from app.interfaz.propiedades import DatosModelo, Propiedades
from app.interfaz.ventana import Ventana
from app.nucleo import Documento, FilaIcon
from app.plantillas import plantilla

app = QApplication.instance() or QApplication([])
# tipos de modelo del curso, menos los llamados desde CONEC y CONET, que en PSSE 36 no existen. El 413 va como 513 (ver NOTAS)
CURSO = set(range(1, 6)) | {9, 10, 11, 12, 13, 14, 17, 18, 19, 20, 21, 23, 24, 25} | set(range(101, 108)) | {301, 302, 303} | (
    set(range(403, 411))) | set(range(501, 514))
REGISTRO = {  # lo que va antes del nombre del modelo, y lo que sigue a NV
    "GEN": ("1 'USRMDL' '1'", ""), "XGOV": ("1 'USRMDL' '1'", " 1 '2'"), "CARGA": ("1 'USRLOD' '1'", " 0"), "RCAR": ("1 'USRLOD' '1'", " 0"),
    "OCAR": ("1 'USRLOD' '1'", " 0"), "RLIN": ("1 'USRREL' 2 '1' 1", " 0"), "AUX": ("'EQUIPO' 'USRAUX' 1 1", ""), "DC2": ("'EQUIPO' 'USRDCL'", ""),
    "MTDC": ("'EQUIPO' 'USRDCL'", ""), "VSC": ("'EQUIPO' 'USRDCL'", ""), "FACTS": ("'EQUIPO' 'USRFCT'", ""), "IND": ("1 'USRIMC' '1'", ""),
    "DRAM": ("1 'USRBRN' 2 '1'", ""), "DTR2": ("1 'USR2WT' 2 '1'", ""), "DTR3": ("1 'USR3WT' 2 3 '1'", ""), "OBAR": ("1 'USRBUS'", ""),
    "MISC": ("1 'USRMSC'", ""), "WGEN": ("1 'USRMDL' '1'", "")}


def errores(r):
    return [m.texto for m in r.mensajes if m.nivel == "error"]


def test_estan_todos_los_tipos_del_curso():
    assert {c.ic for c in CLASES.values()} == CURSO and "413" in NOTAS["PIND"]


@pytest.mark.parametrize("version", [34, 36])
@pytest.mark.parametrize("clase", list(CLASES))
def test_modelo_de_muestra(clase, version):
    d = plantilla(clase)
    r = generar(d, version)
    assert r.codigo and not r.mensajes
    assert generar(Documento.de_dict(d.a_dict()), version) == r                      # se guarda y se abre igual
    c, q = CLASES[clase], EQUIPOS[CLASES[clase].equipo]
    cabeza = re.search(r"^SUBROUTINE %s\((.*)\)" % d.nombre, r.codigo, re.M)
    assert cabeza and [x.strip() for x in cabeza.group(1).split(",")] == ([q.var] if q.var not in q.args else []) + list(q.args) or clase == "AUX"
    entrada = "SUBROUTINE T%s(" % d.nombre[1:]
    assert (entrada in r.codigo) == (c.modo in ("rele", "inyecta") and c.it > 0)
    for a in ("CURNT",):                                                             # sólo existe durante la solución de la red
        assert a not in r.codigo.split(entrada)[0].split("CONTAINS")[0]
    if version == 36:
        assert "COMON4" not in r.codigo and "USE PSSDM" in r.codigo
    datos = r.dyr.split("/")[0].split("'%s'" % d.nombre)[1].split()
    ic, it, ni, nc, ns, nv = (int(x) for x in datos[:6])
    assert (ic, it) == (c.ic, c.it) and nc == len(d.con) and ns == len(d.estados())
    assert nv == len(d.orden_var) + len(reserva(clase)) and ni == len(d.icon) + len(q.guarda)
    assert len(datos) == 6 + len(REGISTRO.get(clase, ("", ""))[1].split()) + ni + nc
    if clase in REGISTRO:
        antes, sigue = REGISTRO[clase]
        assert r.dyr.startswith(antes + " '%s'" % d.nombre) and " ".join(datos[6:]).startswith(sigue.strip())


def test_shunt_segun_la_version():
    d = plantilla("SHUNT")
    d.lugar.update(BARRA="55", ID="A")
    assert generar(d, 34).dyr.startswith("55 'USRSWS' 'MISHUNT'") and generar(d, 36).dyr.startswith("55 'USRSWS2' 'A' 'MISHUNT'")


@pytest.mark.parametrize("clase", list(CLASES))
def test_las_senales_se_controlan(clase):
    q = CLASES[clase].equipo
    d = Documento("XXXXBL", clase)
    for tipo, todas in (("ENTRADA", ENTRADAS), ("SALIDA", SALIDAS)):
        for s in de_clase(tipo, clase):
            assert q in todas[s].equipos
    ajena = next(n for n, s in ENTRADAS.items() if q not in s.equipos)
    d.agregar("ENTRADA", 0, 0, "E", SENAL=ajena)
    d.agregar("SCOPE", 10, 0, "V")
    d.conectar((4, 0), (10, 0))
    r = generar(d, 36)
    assert not r.codigo and any(ajena in t for t in errores(r))


def test_senal_de_arranque_segun_la_clase():
    d = Documento("M", "VSC")
    assert d.agregar("ENTRADA").params["SENAL"] in de_clase("ENTRADA", "VSC") and d.agregar("SALIDA").params["SENAL"] == "P1"
    assert d.agregar("ENTRADA", SENAL="EFD").params["SENAL"] == "EFD"              # lo que se pide no se toca


def test_nombre_de_los_modelos_de_carga():
    for c in ("CARGA", "RCAR"):
        assert any("BL" in t for t in errores(generar(plantilla(c, "MICARGA"), 36)))
        assert generar(plantilla(c, "XXXXBL9"), 36).codigo


def test_salidas_que_faltan():
    d = plantilla("DC2")
    d.componentes.pop("SQ1")
    assert not generar(d, 36).codigo


def test_el_integrador_no_depende_del_paso():
    """Con T <= 2 DELT, INT_MODE3 de PSSE deja pasar la entrada."""
    r = generar(plantilla("GEN"), 36).codigo
    assert "INT_MODE1(1.0, " in r and not re.search(r"\bINT_MODE\d\((?!1\.0,)", r)


def test_el_compensador_escribe_tambien_en_mode_2():
    r = generar(plantilla("COMP"), 36).codigo
    assert "SET_ECOMP" in r.split("CASE (2)")[1].split("CASE (3)")[0]


@pytest.mark.parametrize("version", [34, 36])
def test_mediciones_de_barra_y_rama(version):
    r = generar(modelos.con_mediciones(), version)
    assert r.codigo and not r.mensajes and "BRNFLO" in r.codigo and "BSSQNC" in r.codigo
    assert r.dyr.split("/")[0].split("'MIMED'")[1].split()[6:9] == ["4021", "4021", "4022"]


def test_medicion_sin_barra():
    d = modelos.con_mediciones()
    d.componentes["FREC"].params["NUMERO"] = ""
    assert errores(generar(d, 36))


# ---- caso de prueba ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("clase", list(CLASES))
def test_preparar_el_caso(clase):
    d = plantilla(clase)
    d.lugar["BARRA"] = "4021"
    for f in d.icon:
        f.valor = "4021"
    p = preparar(d)
    assert (p.equipo is None) == (clase in DE_MAQUINA) and d.lugar["BARRA"] == "4021" and all(f.valor == "4021" for f in d.icon)
    assert bool(p.notas) == bool(d.icon) and all(f.valor in "1234" for f in p.doc.icon)
    assert "4021" not in generar(p.doc, 36, lugar=p.lugar).dyr
    assert all(generar(x, v, lugar=p.lugar).codigo for x in p.otros for v in (34, 36))
    assert all(clase in ENSAYOS[k].clases for k in ("senal", "falla", "flat"))
    for v in (34, 36):                                                               # la versión de ensayo
        r = generar(p.doc, v, dict(senal=1, solo=1, forma="escalon", amp=0.01), p.lugar)
        assert r.codigo and r.senales


def test_la_red_tiene_el_equipo():
    for k, q in EQUIPOS.items():
        if k in ("CARGA", "CARGAP", "MAQ", "MAQP", "BUS", "MISC", "RAMA", "LINEA"):
            continue
        for t in "1234" if k == "AUX" else "1":
            assert caso.texto(caso.red(k, t)) != caso.texto("BUS").replace("BUS", caso.red(k, t))


# ---- ventanas ----------------------------------------------------------------------------------------------------------
@pytest.fixture
def v():
    w = Ventana()
    yield w
    for p in w.paginas:
        p.historial.marcar_guardado()
    w.close()


@pytest.mark.parametrize("clase", ["CARGA", "WGEN", "VSC", "AUX", "RLIN", "MISC", "XGOV", "PTR3"])
def test_modelo_de_muestra_en_la_ventana(v, clase):
    p, q = v.muestra(clase), v.muestra(clase)
    assert p.doc.clase == clase and p.resultado.codigo and q.doc.nombre == p.doc.nombre + "2" and q.resultado.codigo
    assert [p.pruebas.ensayo.itemData(i) for i in range(p.pruebas.ensayo.count())] == ["senal", "falla", "flat"]
    d = DatosModelo(p.doc, p)
    assert {k for k, w in d.campos.items() if not w.isHidden()} == set(EQUIPOS[CLASES[clase].equipo].campos)


def test_datos_del_modelo_cambian_de_clase(v):
    p = v.agregar(modelos.sexs())
    d = DatosModelo(p.doc, p)
    assert sum(d.clase.itemData(i) is not None for i in range(d.clase.count())) == len(CLASES)
    assert not d.clase.model().item(0).flags() & Qt.ItemIsEnabled
    d.clase.setCurrentIndex(d.clase.findData("PIND"))
    assert not d.aviso.isHidden() and "513" in d.aviso.text()
    d.clase.setCurrentIndex(d.clase.findData("AUX"))
    assert d.aviso.isHidden()
    for k, mal, dice in (("TIPO", "5", "de 1 a 4"), ("NOMBRE", "A'B", "comillas"), ("PUNTO", "x", "de 1 a 12")):
        antes = d.campos[k].text()
        d.campos[k].setText(mal)
        d.accept()
        assert not d.result() and dice in d.nota.text()
        d.campos[k].setText(antes)
    d.campos["NOMBRE"].setText("RODEO 1")
    d.accept()
    assert d.result() and p.doc.clase == "AUX" and p.doc.lugar["NOMBRE"] == "RODEO 1"
    p.cambio()
    p.regenerar()
    assert not p.resultado.codigo                                                    # las señales de una excitación ya no sirven
    x = Propiedades(p.doc, next(i for i, c in p.doc.componentes.items() if c.tipo == "SALIDA"), p)
    assert "no corresponde" in x.campos["SENAL"].currentText() and x.campos["SENAL"].count() == 2


def test_senales_que_se_ofrecen(v):
    p = v.muestra("DC2")
    x = Propiedades(p.doc, "SP1", p)
    c = x.campos["SENAL"]
    assert [c.itemData(i) for i in range(c.count())] == ["P1", "Q1", "P2", "Q2"]
    assert "hacia atrás" in x.campos["INICIO"].itemText(1)


def test_perturbar_cuenta_las_var_reservadas(v):
    p = v.muestra("IND")
    q = p.pruebas
    hay = {q.que.itemText(i): q.que.itemData(i) for i in range(q.que.count())}
    assert len(reserva("IND")) == 6 and hay["VAR PEJE"] == "var:%d" % (6 + p.doc.orden_var.index("PEJE"))


def test_campos_conocidos():
    assert all(set(q.campos) <= set(CAMPOS) for q in EQUIPOS.values())
