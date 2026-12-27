"""Los cinco temporizadores en PSSE 34 y 36, en el T-ENTRY (otro de barra) y en MODE 3 (estabilizador), paso a paso contra una cuenta aparte.
Después, los cables con enteros, las conversiones y el texto de los mensajes.
   py -3.14 pruebas/psse/digitales.py"""
import math
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [RAIZ, os.path.join(RAIZ, "pruebas")]
import modelos  # noqa: E402
from app.catalogo import CLASES  # noqa: E402
from app.ensayo import caso, leer, orden  # noqa: E402
from app.fortran import generar  # noqa: E402

DIR = os.path.join(RAIZ, ".claude", "scratchpad", "timers")
DT, N = 0.005, 60                             # PT = 0,3 s
# corto; largo con RESET en el medio; dos cortos que sólo TONR suma; uno que cae justo al cumplirse; uno con el RESET justo al cumplirse
SET = [(0.1, 0.25), (0.5, 1.4), (1.6, 1.75), (1.85, 2.05), (2.4, 2.7), (3.0, 3.6)]
RESET = [(1.0, 1.05), (2.2, 2.25), (3.3, 3.35)]


def cuenta(tipo, s, r):
    """[(Q, ET)] por paso, llevando sólo cuántos pasos pasaron desde que empezó a contar."""
    sal, n, viejo, s0, q = [], None, 0, False, False
    for a, b in zip(s, r):
        if tipo == "TON" or tipo == "SOLO":
            if tipo == "SOLO":                # se borra al final del paso en que sube su Q, y vuelve a empezar en el siguiente
                b, n = False, None if q else n
            n = None if b or not a else 0 if n is None else n + 1
            q, e = n is not None and n >= N, n or 0
        elif tipo == "TOF":
            if b:
                n = None
            elif a:
                n = -1
            elif n is not None:
                n += 1
            q, e = n is not None and n < N, max(n or 0, 0)
        elif tipo == "TP":
            if n is not None and n >= N and not s0:       # terminó y SET ya estaba abajo: vuelve a cero
                n = None
            n = None if b else n + 1 if n is not None else 0 if a and not s0 else None
            q, e = n is not None and n < N, n or 0
        elif tipo == "TONR":
            if b:
                n, viejo = None, 0
            else:
                n = (0 if n is None else n + 1) if a else n if n is None else n + 1
            e = viejo + (n or 0)
            if not a and n is not None:
                viejo, n = min(e, N), None
            q = e >= N
        else:
            n = None if b else n + 1 if n is not None else 0 if a else None
            q, e = n is not None and n >= N, n or 0
        s0 = a
        sal.append((float(q), min(e, N) * DT))
    return sal


def modelo(clase):
    if clase == "DIGITAL":
        return modelos.digital()
    d = modelos.timers("PLC" + clase, clase, SET, RESET)
    d.agregar("FORTRAN", 40, 100, "ACTUA", ENTRADAS="Q", SALIDAS="", MEMORIAS="HECHO", CALCULO="", INICIO="HECHO = 0.0",
              PASO="IF (Q .AND. .NOT. HECHO) CALL AVISA('actua')\nHECHO = Q".replace("Q .AND. .NOT. HECHO", "Q > HECHO"))
    p, = d.componentes["ACTUA"].puertos()
    d.agregar("ETIQUETA", p.x, p.y, "E_ACTUA", NOMBRE="TON")
    p = next(x for x in d.componentes["TON"].puertos() if x.nombre == "Q")
    d.agregar("ETIQUETA", p.x, p.y, "E_TON", NOMBRE="TON")
    if clase == "STAB":
        d.agregar("CONSTANTE", 0, 120, "CERO", VALOR="0.0")
        d.agregar("SALIDA", 7, 120, "SAL", SENAL="VOTHSG")
    d.ordenar_var()
    return d


def corre(k):
    v, cual = k
    d, b, clase = modelo(cual), os.path.join(DIR, "%s_%d" % (cual, v)), "OBAR" if cual == "DIGITAL" else cual
    if os.path.exists(b + ".csv"):
        os.remove(b + ".csv")
    datos = dict(t=4, dt=DT, tipo=clase, modelo=d.nombre)
    with open(b + ".in", "w") as f:
        f.write("1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n" + ("" if clase == "OBAR" else generar(d, v, lugar={"BARRA": "1", "ID": "1"}).dyr))
    if clase == "OBAR":
        q = CLASES[clase].equipo
        datos["equipo"] = caso.red(q, "1")
        with open(b + ".in.prop", "w") as f:
            f.write(generar(d, v, lugar=caso.lugar(q, "1")).dyr)
    py, a = orden(v, os.path.join(DIR, "t%d.dll" % v), b + ".in", "flat", b, **datos)
    r = subprocess.run([py] + a, capture_output=True, text=True, errors="replace", timeout=100)
    if r.returncode or not os.path.exists(b + ".csv"):
        return ["no corre: " + (r.stdout + r.stderr)[-300:]]
    if cual == "DIGITAL":
        return digital(d, b)
    y, var, mal = leer(b + ".csv"), "MOD_VAR%d" if clase == "OBAR" else "STAB_VAR%d", []
    canal = lambda n: y[var % d.orden_var.index(n)]
    ts, k0 = y["time"], [round(t / DT) for t in y["time"]]
    paso = {k: i for i, k in enumerate(k0)}                 # si un tiempo se repite vale el último
    ks = [k for k in sorted(paso) if k >= 0]
    dentro = lambda w, k: any(round(p / DT) <= k < round(q / DT) for p, q in w)
    s, r = [dentro(SET, k) for k in ks], [dentro(RESET, k) for k in ks]
    if [canal("V_SET")[paso[k]] > 0.5 for k in ks] != s or [canal("V_RESET")[paso[k]] > 0.5 for k in ks] != r:
        mal.append("las señales de entrada no son las esperadas")
    subidas = []
    for t in ("TON", "TOF", "TP", "TONR", "PULSO", "SOLO"):
        c = cuenta(t, s, r)
        for j, n in enumerate(("Q_", "ET_")):
            x = canal(n + t)
            e = [(ts[paso[k]], x[paso[k]], z[j]) for k, z in zip(ks, c) if abs(x[paso[k]] - z[j]) > 1e-4]
            if e:
                mal.append("%s%s: %d pasos distintos, el primero (t, PSSE, cuenta) %s" % (n, t, len(e), e[0]))
        subidas.append("%s %d" % (t, sum(b > a for (a, _), (b, _) in zip(c, c[1:]))))
    c = [q for q, _ in cuenta("TON", s, r)]
    debe = [round(k * DT, 3) for a, b, k in zip(c, c[1:], ks[1:]) if b > a]
    with open(b + ".log", errors="replace") as f:
        hay = [round(float(x.split("t =")[1].split(":")[0]), 3) for x in f if ": actua" in x]
    if hay != debe:
        mal.append("el bloque que sigue actuó en %s y tenía que ser en %s" % (hay, debe))
    return mal or "%d pasos iguales; veces que sube Q: %s" % (len(ks), ", ".join(subidas))


def digital(d, b):
    y, mal = leer(b + ".csv"), []
    canal = lambda n: y["MOD_VAR%d" % d.orden_var.index(n)]
    paso = {round(t / DT): i for i, t in enumerate(y["time"])}
    ks = [k for k in sorted(paso) if k >= 0]
    redondea = lambda x: math.copysign(math.floor(abs(x) + 0.5), x)
    x = {k: 10.0 * k * DT - 7.3 for k in ks}
    n = {k: redondea(x[k]) for k in ks}
    debe = {"V_REDONDEA": n, "V_TRUNCA": {k: float(int(x[k])) for k in ks}, "V_ABAJO": {k: math.floor(x[k]) for k in ks},
            "V_ARRIBA": {k: math.ceil(x[k]) for k in ks}, "V_REAL": n, "V_SUMA": {k: n[k] - 3 for k in ks}, "V_BAR": {k: 4021 for k in ks},
            # PSSE arranca en -2 DT: en t = 0 ya terminó un paso, el de -DT
            "V_BREAL": {k: 4021 for k in ks}, "V_MITAD": {k: int(n[k] / 2) + 3 * min(k + 1, 5) for k in ks}}
    for q, z in debe.items():
        # en el borde justo entre dos enteros la simple precisión de TIME decide: ahí no se compara
        e = [(k * DT, canal(q)[paso[k]], z[k]) for k in ks if canal(q)[paso[k]] != z[k] and abs(2 * x[k] - round(2 * x[k])) > 1e-3]
        if e:
            mal.append("%s: %d pasos distintos, el primero (t, PSSE, cuenta) %s" % (q, len(e), e[0]))
    with open(b + ".log", errors="replace") as f:
        log = [z.strip() for z in f]
    hay = [(round(float(z.split("t =")[1].split(":")[0]), 3), z.split(": ", 1)[1], (log + [""])[i + 1]) for i, z in enumerate(log) if z.startswith("DIGITAL en")]
    una = [z[:2] for z in hay if z[1].startswith("Corriente")]
    if una != [(0.5, "Corriente -2.30 A, umbral 720.5; N=-2, barra 4021, 'ckt' A1 en 3, t")] or "0.5" not in log:
        mal.append("mensaje con valores: %s" % una)
    if [z[0] for z in hay if z[1] == "cambio"] != [0.5, 1.5]:
        mal.append("mensaje por cambio: %s" % [z for z in hay if z[1] == "cambio"])
    s = [z for z in hay if z[1].startswith("sigue")]
    if len(s) != 200 or any(" ".join(z[1:]) != "sigue y sigue con un texto bastante largo que no entra en un solo renglon del registro de PSSE, asi que se parte" for z in s):
        mal.append("mensaje mientras: %d veces, %s" % (len(s), s[:1]))
    return mal or "%d señales y 3 mensajes iguales a la cuenta en %d pasos" % (len(debe), len(ks))


def main():
    os.makedirs(DIR, exist_ok=True)
    for v in (34, 36):                        # de a una: PSSE usa una carpeta común
        fs = []
        for c in ("OBAR", "STAB", "DIGITAL"):
            r = generar(modelo(c), v)
            if not r.codigo:
                sys.exit(str(r.mensajes))
            fs.append(os.path.join(DIR, "%s_%d.f90" % (c, v)))
            with open(fs[-1], "w") as f:
                f.write(r.codigo)
        q = subprocess.run([sys.executable, os.path.join(RAIZ, "app", "fortran", "compilar.py"), str(v), os.path.join(DIR, "t%d.dll" % v)] + fs, capture_output=True)
        if q.returncode:
            sys.exit("No compila en %d\n%s" % (v, (q.stdout + q.stderr).decode(errors="replace")[-2500:]))
    ks, mal = [(v, c) for v in (34, 36) for c in ("OBAR", "STAB", "DIGITAL")], 0
    with ThreadPoolExecutor(6) as ex:
        for (v, c), r in zip(ks, ex.map(corre, ks)):
            mal += isinstance(r, list)
            print("%-9s PSSE %d en %-7s %s" % ("NO CUMPLE" if isinstance(r, list) else "cumple", v, {"OBAR": "T-ENTRY", "STAB": "MODE 3"}.get(c, "digital"), r))
    return mal


if __name__ == "__main__":
    sys.exit(main())
