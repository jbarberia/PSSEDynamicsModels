"""Errores que tiene que avisar el generador, inversas de los bloques evaluadas con números y archivos auxiliares."""
import json
import re

import modelos
import pytest

from app import biblioteca, ensayo
from app.catalogo import BLOQUES
from app.fortran import bloques as B
from app.fortran import generar
from app.fortran.dialecto import Dialecto
from app.fortran.propio import traducir_bat
from app.nucleo import Documento, ErrorExpresion, FilaCon, FilaIcon


def errores(d, version=36):
    r = generar(d, version)
    e = [m.texto for m in r.mensajes if m.nivel == "error"]
    assert not e or not r.codigo                       # con errores nunca sale código
    return " | ".join(e)


# ---- planilla y nombres ----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("nombre,texto", [("2MALO", "Nombre de modelo"), ("CON ESPACIO", "Nombre de modelo"), ("A" * 17, "hasta 16"),
                                          ("", "Nombre de modelo"), ("REVISA", "no se puede llamar")])
def test_nombre_del_modelo(nombre, texto):
    assert texto in errores(modelos.sexs(nombre))


@pytest.mark.parametrize("fila,texto", [(FilaCon("1X", "1"), "nombre no válido"), (FilaCon("KA", "1"), "repetido"),
                                        (FilaCon("Z", "abc"), "valor no válido"), (FilaCon("Z", ""), "valor no válido"),
                                        (FilaCon("Z", "1e60"), "valor no válido"), (FilaCon("Z", "nan"), "valor no válido")])
def test_fila_de_con_mala(fila, texto):
    d = modelos.sexs()
    d.con.append(fila)
    assert texto in errores(d)


def test_icon_tiene_que_ser_entero():
    d = modelos.uno_de_cada()
    d.icon[0].valor = "1.5"
    assert "valor no válido" in errores(d)


def test_con_sin_usar_sólo_avisa():
    d = modelos.sexs()
    d.con.append(FilaCon("SOBRA", "1"))
    r = generar(d, 36)
    assert r.codigo and any("SOBRA no se usa" in m.texto for m in r.mensajes)


@pytest.mark.parametrize("tipo,params,texto", [
    ("SELECTOR", {"ICON": "NOESTA"}, "elegir un ICON"), ("SUMADOR", {"SIGNOS": "+*"}, "signos"), ("SUMADOR", {"SIGNOS": "+" * 9}, "signos"),
    ("SUMADOR", {"SIGNOS": ""}, "signos"), ("ETIQUETA", {"NOMBRE": " "}, "falta el nombre"), ("MAXIMO", {"ENTRADAS": "9"}, "de 2 a 8"),
    ("SATURACION", {"FORMA": "OTRA"}, "no admite"), ("GANANCIA", {"K": "2*"}, "K"), ("GANANCIA", {"K": "0"}, "no puede ser cero"),
    ("LIMITADOR", {"VMAX": "-1", "VMIN": "1"}, "límite superior")])
def test_parametro_malo(tipo, params, texto):
    d = modelos.sexs()
    c = d.agregar(tipo, 200, 200, **params)
    if tipo in ("GANANCIA", "LIMITADOR"):              # estos controles necesitan la red armada
        d.conectar((49, 0), (49, 60), (200 - c.bloque.medidas(c.params)[0] // 2 - 20, 60))
        p = next(p for p in c.puertos() if p.sentido == "E")
        d.agregar("CONSTANTE", 150, 200, "K1")
        s, = d.componentes["K1"].puertos()
        d.conectar((s.x, s.y), (p.x, p.y))
    assert texto in errores(d)


def test_salida_repetida():
    d = modelos.sexs()
    d.agregar("SALIDA", 100, 100, "OTRA", SENAL="EFD")
    d.agregar("CONSTANTE", 60, 100, "K1")
    s, = d.componentes["K1"].puertos()
    e, = d.componentes["OTRA"].puertos()
    d.conectar((s.x, s.y), (e.x, e.y))
    assert "ya la escribe" in errores(d)


def test_version_desconocida():
    with pytest.raises(ValueError):
        Dialecto(35)


# ---- Fortran del usuario ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cambio,texto", [
    ({"MEMORIAS": "2X"}, "nombre no válido"), ({"MEMORIAS": "TIEMPO"}, "reservado"), ({"MEMORIAS": "V"}, "repetidos"),
    ({"MEMORIAS": "VMAX, DESDE, HECHO"}, "también es un dato"), ({"SALIDAS": "Y"}, "no da la salida Y"),
    ({"CALCULO": "CALL DISPARA_MAQUINA(1, '1')"}, "sólo en «Una vez por paso»"), ({"PASO": "BAT_FDNS,1"}, "no se puede ejecutar"),
    ({"PASO": "BAT_DIST_BRANCH_TRIP,1,2"}, "lleva 3 datos"), ({"PASO": "CALL DIST_BUS_TRIPAPI(1, 2, IERR)"}, "lleva 1 datos y el código de error"),
    ({"PASO": "CALL BAT_DIST_BUS_TRIP"}, "una sola línea"), ({"PASO": "CALL MACDAT(V, '1', 'P', DESDE, IERR)"}, "tiene que ser entero"),
    ({"PASO": "CALL MACDAT(1, TD, 'P', DESDE, IERR)"}, "tiene que ser texto"),
    ({"MEMORIAS": ", ".join("X%d" % n for n in range(3)), "ENTRADAS": ", ".join("E%d" % n for n in range(21))}, "hasta 20")])
def test_codigo_propio_malo(cambio, texto):
    d = modelos.rele()
    d.componentes["LOGICA"].params.update(cambio)
    assert texto in errores(d)


def test_dato_con_nombre_reservado():
    d = modelos.rele()
    d.con.append(FilaCon("DT", "1"))
    assert "nombre reservado" in errores(d)


@pytest.mark.parametrize("linea,sale", [
    ("BAT_DIST_MACHINE_TRIP,1,'2'", "CALL DISPARA_MAQUINA(1, '2')"),
    ("psspy.dist_machine_trip(4021, r\"\"\"1\"\"\")", "CALL DISPARA_MAQUINA(4021, '1')"),
    ("psspy.dist_branch_trip(1,2,\"1\")", "CALL ABRE_RAMA(1, 2, '1')"),
    ("IF (V > 1.0) BAT_DIST_BUS_TRIP,3", "IF (V > 1.0) CALL DESCONECTA_BARRA(3)"),
    ("CALL DIST_MACHINE_TRIPAPI(NB, ID, IERR)", "CALL DISPARA_MAQUINA(NB, ID, IERR)"),
    ("   IF (X > 0) call dist_machine_tripapi(1, \"1\", IE)  ! CALL DIST_BUS_TRIPAPI(1, IE)",
     "   IF (X > 0) CALL DISPARA_MAQUINA(1, '1', IE)  ! CALL DIST_BUS_TRIPAPI(1, IE)"),
    ("CALL DIST_BRANCH_TRIPAPI(1, 2, 'A!', IE)", "CALL ABRE_RAMA(1, 2, 'A!', IE)"),
    ("IERR = DIST_BUS_TRIPAPI(1)", "CALL DESCONECTA_BARRA(1, IERR)"),
    ("BAT_DIST_BUS_TRIP,3 ! abre", "CALL DESCONECTA_BARRA(3) ! abre"), ("! CALL DIST_BUS_TRIPAPI(1, IE)", "! CALL DIST_BUS_TRIPAPI(1, IE)"),
    ("BAT_DIST_BUS_TRIP,BARRA;", "CALL DESCONECTA_BARRA(BARRA)"),
    ("! BAT_DIST_BUS_TRIP,3", "! BAT_DIST_BUS_TRIP,3"), ("X = 1.0", "X = 1.0"),
    ("CALL AVISA('BAT_DIST_BUS_TRIP,3')", "CALL AVISA('BAT_DIST_BUS_TRIP,3')")])
def test_traducir_una_linea(linea, sale):
    assert traducir_bat(linea) == sale


def test_linea_que_no_se_traduce():
    with pytest.raises(ErrorExpresion):
        traducir_bat("psspy.run(0, 1.0, 0, 1, 0)")


@pytest.mark.parametrize("version", (34, 36))
@pytest.mark.parametrize("accion,rutina", [("BAT_DIST_MACHINE_TRIP,1,'2'", "GENTRP"), ("BAT_DIST_BUS_TRIP,3", "BSDSCN1"),
                                           ("BAT_DIST_BRANCH_TRIP,1,2,'1'", "LINTRP")])
def test_cada_maniobra_llama_a_su_rutina(version, accion, rutina):
    r = generar(modelos.rele(accion=accion), version)
    assert "CALL %s(" % rutina in r.codigo and "TRIPAPI" not in r.codigo
    ni = int(r.dyr.split()[6])
    assert ni == (3 if rutina == "LINTRP" else 0)       # LINTRP lee sus datos de tres ICON


def test_dos_bloques_comparten_los_subprogramas():
    d = modelos.propio()
    antes = set(d.componentes)
    d.pegar(d.copiar(["GAN2"]), 0, 60)
    otro, = set(d.componentes) - antes
    e, s = [next((p.x, p.y) for p in d.componentes[otro].puertos() if p.sentido == t) for t in "ES"]
    d.conectar((14, 0), (14, e[1]), e)                  # cuelga del mismo cable y termina en un scope
    d.conectar(s, (s[0] + 10, s[1]))
    d.agregar("SCOPE", s[0] + 5, s[1], "Z")
    r = generar(d, 36)
    assert r.codigo.count("END FUNCTION DOBLE") == 1 and r.codigo.count("END SUBROUTINE BLQ_") == 2, r.mensajes


# ---- la inversa de cada bloque, con números --------------------------------------------------------------------------
def cuenta(texto, valores):
    t = re.sub(r"(\d)\.(?![\d])", r"\1.0", texto)
    return eval(t, {"MAX": max, "MIN": min, "MERGE": lambda a, b, c: a if c else b, "ABS": abs}, dict(valores))


@pytest.mark.parametrize("tipo,params,p", [
    ("GANANCIA", {}, {"K": "2.5"}), ("SUMADOR", {"SIGNOS": "+-+"}, {}), ("SUMADOR", {"SIGNOS": "--"}, {}), ("SUMADOR", {"SIGNOS": "+"}, {}),
    ("PRODUCTO", {}, {}), ("COCIENTE", {}, {}), ("BANDA", {}, {"ALTO": "0.1", "BAJO": "-0.2"})])
def test_la_inversa_devuelve_la_entrada(tipo, params, p):
    d = Documento("X")
    c = d.agregar(tipo, 0, 0, **params)
    n = sum(q.sentido == "E" for q in c.puertos())
    e = ["A%d" % i for i in range(n)]
    for caso in ((1.7, -0.6, 0.45), (-2.0, 3.0, 5.0), (0.9, 0.8, -0.7)):
        v = dict(zip(e, caso))
        y = cuenta(B.directo(c, p, e), v)
        for k in range(n):
            otras = {x: v[x] for x in e if x != e[k]}      # la inversa no puede usar la incógnita
            assert cuenta(B.inverso(c, p, e, k, "Y"), dict(otras, Y=y)) == pytest.approx(v[e[k]]), (caso, k)


def test_la_inversa_en_la_banda_muerta_da_un_punto_de_la_banda():
    d = Documento("X")
    c = d.agregar("BANDA", 0, 0)
    p = {"ALTO": "0.1", "BAJO": "-0.2"}
    x = cuenta(B.inverso(c, p, ["A"], 0, "Y"), {"Y": 0.0})
    assert -0.2 <= x <= 0.1 and cuenta(B.directo(c, p, ["A"]), {"A": x}) == 0


def test_bloque_desconocido():
    c = Documento("X").agregar("CONSTANTE", 0, 0)
    for f in (lambda: B.directo(c, {}, []), lambda: B.inverso(c, {}, [], 0, "Y")):
        with pytest.raises(KeyError):
            f()


# ---- estructura del código -------------------------------------------------------------------------------------------
TODOS = [modelos.sexs, modelos.avr_con_lazo, modelos.tgov1, modelos.uno_de_cada, modelos.gov_curvas, modelos.ieeet1_sat, modelos.avr_pid,
         modelos.rele, modelos.propio, modelos.en_bloque, modelos.gov_en_bloque]


@pytest.mark.parametrize("version", (34, 36))
@pytest.mark.parametrize("hacer", TODOS)
def test_forma_del_fortran(hacer, version):
    for prueba in (None, dict(senal=1, solo=1, amp=0.1)):
        r = generar(hacer(), version, prueba)
        lineas = r.codigo.split("\n")
        assert max(map(len, lineas)) <= 132 and r.codigo.isascii()
        limpio = [re.sub(r"'(?:[^']|'')*'", "''", x).split("!")[0] for x in lineas]
        for abre, cierra in ((r"^\s*SUBROUTINE ", r"^\s*END SUBROUTINE"), (r"\bTHEN\s*$", r"^\s*END IF"), (r"SELECT CASE", r"END SELECT"),
                             (r"^\s*BLOCK\s*$", r"^\s*END BLOCK")):
            a, b = (sum(bool(re.search(e, x)) for x in limpio) for e in (abre, cierra))
            c = sum(bool(re.search(r"^\s*ELSE ?IF.*THEN", x)) for x in limpio) if "THEN" in abre else 0
            f = sum(bool(re.search(cierra, x)) for x in limpio if "SELECT" in cierra)
            assert a - c - (0) == b, (abre, a, b, f)
        assert all(x.count("(") == x.count(")") for x in " ".join(limpio).replace("&", "").split(";"))


@pytest.mark.parametrize("version", (34, 36))
@pytest.mark.parametrize("hacer", TODOS)
def test_el_dyr_tiene_lo_que_declara(hacer, version):
    d = hacer()
    for prueba in (None, dict(senal=1, solo=0, forma="seno", amp=0.1, par=2.0)):
        r = generar(d, version, prueba)
        t = r.dyr.split()
        ic, it, ni, nc, ns, nv = map(int, t[4:10])
        assert (ic, it) == (d.ic, d.it) and t[-1] == "/" and len(t[10:-1]) == ni + nc
        assert ns == len(d.estados()) and nv >= len(d.orden_var) and max(map(len, r.dyr.split("\n"))) < 200
        if prueba is None:
            assert nv == len(d.orden_var)


def test_generar_dos_veces_da_lo_mismo_y_no_toca_el_modelo():
    for h in TODOS:
        d = h()
        antes = json.dumps(d.a_dict(), sort_keys=True)
        a = generar(d, 36), generar(d, 34)
        assert a == (generar(d, 36), generar(d, 34)) and json.dumps(d.a_dict(), sort_keys=True) == antes


# ---- biblioteca y ensayos --------------------------------------------------------------------------------------------
def test_biblioteca(tmp_path, monkeypatch):
    monkeypatch.setenv("EDITOR_BIBLIOTECA", str(tmp_path / "b"))
    assert biblioteca.leer() == ([], [])
    d = modelos.en_bloque()
    biblioteca.guardar(d, "LAZO")
    (tmp_path / "b" / "roto.json").write_text("{")
    (tmp_path / "b" / "otro.json").write_text('{"nombre": "A"}')
    (tmp_path / "b" / "leeme.txt").write_text("no es un bloque")
    hay, malos = biblioteca.leer()
    assert [n for n, _ in hay] == ["LAZO"] and set(hay[0][1]) == {"LAZO", "EXCITATRIZ"} and sorted(malos) == ["otro.json", "roto.json"]
    e = Documento("NUEVO")                             # el bloque trae lo que usa adentro
    usa = e.traer_bloques(hay[0][1])
    e.agregar("#" + usa["LAZO"])
    assert len(e.estados()) == 3
    biblioteca.quitar("LAZO")
    assert biblioteca.leer()[0] == []


def test_orden_de_una_corrida(monkeypatch):
    monkeypatch.setenv("PSSE34_PYTHON", "otro.exe")
    py, a = ensayo.orden(34, "x.dll", "m.dyr", "vref", "sal", t=5, amp=0.1)
    assert py == "otro.exe" and a[1:] == ["34", "x.dll", "m.dyr", "vref", "sal", "amp=0.1", "t=5"]
    assert ensayo.orden(36, None, "m.dyr", "flat", "sal")[1][2] == "-"


def test_catalogo_completo():
    d = Documento("X")
    for t in BLOQUES:
        c = d.agregar(t, 0, 0)
        assert c.bloque.titulo and c.bloque.familia and len({(p.x, p.y) for p in c.puertos()}) == len(list(c.puertos()))
        assert set(c.params) == {p.nombre for p in c.bloque.parametros}
    s = d.agregar("SUMADOR", 0, 0, SIGNOS="+-+-+")
    assert sum(p.sentido == "E" for p in s.puertos()) == 5
