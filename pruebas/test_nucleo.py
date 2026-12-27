import itertools

import modelos
import pytest

from app.catalogo import BLOQUES
from app.fortran import generar
from app.fortran.generador import _parte
from app.nucleo import Documento, ErrorExpresion, FilaCon, Historial, Redes, traducir


def textos(r, nivel="error"):
    return [m.texto for m in r.mensajes if m.nivel == nivel]


@pytest.mark.parametrize("hacer", [modelos.sexs, modelos.avr_con_lazo, modelos.tgov1, modelos.uno_de_cada,
                                   modelos.gov_curvas, modelos.ieeet1_sat])
def test_guardar_y_abrir(hacer, tmp_path):
    d = hacer()
    d.guardar(str(tmp_path / "m.json"))
    e = Documento.abrir(str(tmp_path / "m.json"))
    assert e.a_dict() == d.a_dict()
    assert generar(e, 36) == generar(d, 36)


def test_todos_los_bloques_tienen_prueba():
    usados = {c.tipo for f in (modelos.uno_de_cada, modelos.avr_con_lazo) for c in f().componentes.values()}
    assert usados == set(BLOQUES)


def test_cables_que_se_cruzan_no_se_conectan():
    d = Documento()
    for id, x, y in (("A", 0, 0), ("B", 0, 10)):
        d.agregar("CONSTANTE", x, y, id)
    d.conectar((3, 0), (10, 0), (10, 10))
    r = Redes(d)
    assert r.red_de["A", "S"] != r.red_de["B", "S"]
    d.conectar((3, 10), (20, 10))                    # ahora el extremo del primero toca el interior del segundo
    r = Redes(d)
    assert r.red_de["A", "S"] == r.red_de["B", "S"] and (10, 10) in r.nodos
    d = Documento()
    d.conectar((0, 0), (10, 0))
    d.conectar((5, -5), (5, 5))
    assert len(set(Redes(d).red_cable.values())) == 2


def test_puerto_sobre_cable_y_etiquetas():
    d = Documento()
    d.agregar("CONSTANTE", 0, 0, "A")
    d.conectar((3, 0), (20, 0))
    d.agregar("SCOPE", 10, 0, "X")
    d.agregar("ETIQUETA", 20, 0, "E1", NOMBRE="U")
    d.agregar("ETIQUETA", 50, 50, "E2", NOMBRE="u")
    d.agregar("SCOPE", 50, 50, "Y")
    r = Redes(d)
    assert r.red_de["A", "S"] == r.red_de["X", "E1"] == r.red_de["Y", "E1"]


def test_giro_y_espejo_mueven_los_puertos():
    d = Documento()
    c = d.agregar("GANANCIA", 0, 0)
    pos = []
    for esp, rot in itertools.product((False, True), range(4)):
        c.espejo, c.rot = esp, rot
        pos.append([(p.x, p.y) for p in c.puertos()])
    assert pos[0] == [(-3, 0), (3, 0)] and pos[1] == [(0, -3), (0, 3)] and pos[4] == [(3, 0), (-3, 0)]


def test_expresiones():
    acc = {"KA": "CON(J)", "TB": "CON(J+1)"}.__getitem__
    assert traducir("ka", acc) == "CON(J)"
    assert traducir("1/TB", acc) == "1.0 / CON(J+1)"
    assert traducir("KA-(TB-1)", acc) == "CON(J) - (CON(J+1) - 1.0)"
    assert traducir("KA/(TB*2)", acc) == "CON(J) / (CON(J+1) * 2.0)"
    assert traducir("-KA*2", acc) == "(-CON(J)) * 2.0"
    assert traducir("KA*-2", acc) == "CON(J) * (-2.0)"
    assert traducir("1e-7", acc) == "1.0E-07"
    for mala in ("", "1,5", "KA(3)", "__import__('os')", "KA>1", "K A", "True"):
        with pytest.raises(ErrorExpresion):
            traducir(mala, acc)


def test_renombrar_un_con_cambia_los_bloques():
    d = modelos.sexs()
    d.renombrar_fila(d.con[0], "TX")
    assert d.componentes["LDLG1"].params["T1"] == "TX*TB"
    assert not textos(generar(d))
    with pytest.raises(ValueError):
        d.renombrar_fila(d.con[0], "KA")


def test_el_valor_va_al_dyr_y_no_al_codigo():
    a, d = generar(modelos.sexs()), modelos.sexs()
    d.con[2].valor = "123.25"
    b = generar(d)
    assert a.codigo == b.codigo and "123.25" in b.dyr
    assert a.dyr.split("\n")[0] == "1 'USRMDL' '1' 'MISEXS' 4 0 0 6 2 1"


def test_orden_de_la_planilla():
    d = modelos.sexs()
    d.con[0], d.con[2] = d.con[2], d.con[0]
    assert "GET_CON(J), GET_CON(J+3), GET_CON(J+5)" in generar(d).codigo


def test_errores_claros():
    d = modelos.sexs()
    d.componentes["LAG1"].params["K"] = "KX"
    assert "KX" in textos(generar(d))[0]
    d = modelos.sexs()
    d.con[2].valor = "0"
    assert any("no puede ser cero" in t for t in textos(generar(d)))
    d = modelos.sexs()
    d.borrar(["VREF"])
    assert any("SUM1: la entrada E1" in t for t in textos(generar(d)))
    d = modelos.sexs()
    d.con.append(FilaCon("SOBRA", "1"))
    assert any("SOBRA no se usa" in t for t in textos(generar(d), "aviso"))


def test_sin_referencia_avisa():
    d = modelos.sexs()
    d.componentes["VREF"].params["SENAL"] = "ETERM"
    r = generar(d)
    assert r.codigo and any("sobredeterminada" in t for t in textos(r, "aviso"))


def test_dos_referencias_en_un_sumador_es_error():
    d = modelos.sexs()
    d.componentes["VS"].params["SENAL"] = "GREF"
    assert any("valor inicial" in t for t in textos(generar(d)))


def test_lazo_algebraico():
    d = Documento("LAZO", "STAB")
    d.agregar("ENTRADA", 0, 0, "W", SENAL="SPEED")
    d.agregar("SUMADOR", 10, 0, "S1", SIGNOS="+-")
    d.agregar("GANANCIA", 20, 0, "G1")
    d.agregar("SALIDA", 32, 0, "VS", SENAL="VOTHSG")
    modelos.cadena(d, "W", "S1", "G1", "VS")
    d.conectar((25, 0), (25, 8), (10, 8), (10, 2))
    t = textos(generar(d))
    assert any("S1" in x and "G1" in x and "Lazo" in x for x in t)


def test_copiar_y_pegar():
    d = modelos.sexs()
    n = len(d.componentes)
    creados = d.pegar(d.copiar(list(d.componentes) + list(d.cables)), 0, 100)
    assert len(d.componentes) == 2 * n and "LAG2" in creados
    assert Redes(d).red_de["LAG2", "S"] == Redes(d).red_de["EFD2", "E1"]
    assert Redes(d).red_de["LAG2", "S"] != Redes(d).red_de["LAG1", "S"]


def test_deshacer():
    d = modelos.sexs()
    h = Historial(d)
    assert not h.registrar(d) and not h.modificado
    d.agregar("GANANCIA", 0, 50)
    assert h.registrar(d) and h.modificado
    d = h.mover(-1)
    assert "GAN1" not in d.componentes and not h.modificado
    assert "GAN1" in h.mover(1).componentes


def test_lineas_cortadas():
    x = "      V = F(%s, 'un texto con espacios que no se corta')" % ", ".join("GET_CON(J+%d)" % i for i in range(30))
    r = _parte(x)
    assert all(len(y) <= 124 for y in r) and "'un texto con espacios que no se corta'" in r[-1]
    for f in (modelos.uno_de_cada, modelos.avr_con_lazo):
        for v in (34, 36):
            assert max(map(len, generar(f(), v).codigo.split("\n"))) <= 132


def test_tabla_con_puntos_de_la_planilla():
    d = modelos.gov_curvas()
    r = generar(d, 36)
    assert not r.mensajes
    assert "(/GET_CON(J), GET_CON(J+2), GET_CON(J+4), GET_CON(J+6)/)" in r.codigo.replace("&\n", "").replace("  ", "")
    d.renombrar_fila(d.con[0], "XA")
    assert d.componentes["T1"].params["PUNTOS"].startswith("XA,Y1; X2,Y2")
    e = Documento("OTRO", "GOV")
    e.pegar(d.copiar(["T1"]))
    assert len(e.con) == 8
    d.con[2].valor = "-1"
    assert any("de menor a mayor" in t for t in textos(generar(d)))


@pytest.mark.parametrize("mal", ["", "1,2", "1,2,3; 4,5", "0,0; ,1", "0,0; 1,NADA"])
def test_tabla_mal_cargada(mal):
    d = modelos.gov_curvas()
    d.componentes["T1"].params["PUNTOS"] = mal
    assert any(t.startswith("T1") for t in textos(generar(d)))


def test_tabla_que_repite_valores_avisa():
    d = modelos.gov_curvas()
    d.con[3].valor = "0.0"
    assert any("primer tramo" in t for t in textos(generar(d), "aviso"))


def test_datos_de_saturacion():
    d = modelos.ieeet1_sat()
    for f in d.con[-4:]:
        if f.nombre.startswith("SE"):
            f.valor = "0"
    assert not textos(generar(d))                    # los dos en cero: sin saturación
    d.con[-1].valor = "0.3"
    assert not textos(generar(d))
    d.componentes["SAT"].params["FORMA"] = "POTENCIA"
    assert any("no puede ser cero" in t for t in textos(generar(d)))
    d.con[-2].valor = "1.0"
    assert any("E1 < E2" in t for t in textos(generar(d)))


def test_nombre_reservado():
    d = modelos.gov_curvas("TABLA")
    assert any("no se puede llamar" in t for t in textos(generar(d)))
