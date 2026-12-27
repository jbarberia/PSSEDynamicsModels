"""Compila los modelos de ejemplo, los corre en PSSE 34 y 36 y los compara con los estándar.

    py -3.14 pruebas/psse/validar.py [carpeta de trabajo]

Cumple: sin condiciones iniciales sospechosas, deriva < 0,1 % en régimen y diferencia < 1 % del rango de cada señal."""
import csv
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(os.path.dirname(AQUI))
sys.path[:0] = [RAIZ, os.path.dirname(AQUI)]
import modelos  # noqa: E402
from app.fortran import generar  # noqa: E402

PY = {34: [r"C:\Python27\python.exe"], 36: ["py", "-3.14"]}
ESTANDAR = {
    "MISEXS": "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n",
    "MITGOV": "1 'SEXS' 1 0.1 10.0 100.0 0.05 0.0 5.0 /\n1 'TGOV1' 1 0.05 0.5 1.0 0.0 2.1 7.0 0.2 /\n",
    "MIIEEET1": "1 'IEEET1' 1 0.02 50.0 0.05 6.0 -6.0 0.5 0.4 0.05 1.0 0 3.0 0.0 4.0 0.0 /\n",
    "MIIEEET1S": "1 'IEEET1' 1 0.02 50.0 0.05 6.0 -6.0 0.5 0.4 0.05 1.0 0 2.0 0.1 3.0 0.3 /\n",
    # el bloque del usuario reemplaza al adelanto-retardo con ganancia uno
    "PROPIOAV": "1 'SEXS' 1 1.0 10.0 100.0 0.05 0.0 5.0 /\n",
}
ESTANDAR["ENBLOQUE"], ESTANDAR["GOVBLOQ"] = ESTANDAR["MIIEEET1S"], ESTANDAR["MITGOV"]
EVENTOS = {"MISEXS": "vref falla", "MITGOV": "gref falla", "MIIEEET1": "vref falla", "AVRLAZO": "vref falla",
           "AVRPID": "vref falla", "MIIEEET1S": "vref falla", "GOVCURVA": "gref falla",
           "PROPIOAV": "vref falla", "ENBLOQUE": "vref falla", "GOVBLOQ": "gref falla"}
SENALES = ("ETRM", "EFD", "PMEC", "SPD", "POWR", "VARS")


def corre(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True, errors="replace")
    return r.returncode, (r.stdout + r.stderr)


def lee(ruta):
    with open(ruta) as f:
        filas = list(csv.reader(f))
    datos = [[float(x) for x in fila] for fila in filas[1:]]
    return {n: [d[i] for d in datos] for i, n in enumerate(filas[0])}


PISO = {"ETRM": 0.01, "EFD": 0.05, "PMEC": 0.01, "SPD": 0.0005, "POWR": 0.01, "VARS": 0.01}


def diferencia(a, b):
    """(peor diferencia en % del rango, señal)"""
    peor = (0.0, "-")
    for n in a:
        s = next((x for x in SENALES if n.startswith(x)), None)
        if s and n in b:
            rango = max(max(a[n]) - min(a[n]), PISO[s])
            if len(a[n]) != len(b[n]):
                return float("inf"), "cantidad de puntos"
            peor = max(peor, (100 * max(abs(x - y) for x, y in zip(a[n], b[n])) / rango, n))
    return peor


def main():
    dt = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, ".claude", "scratchpad", "psse"))
    os.makedirs(dt, exist_ok=True)
    docs = [modelos.sexs(), modelos.tgov1(), modelos.ieeet1(), modelos.avr_con_lazo(), modelos.avr_pid(), modelos.ieeet1_sat(),
            modelos.gov_curvas(), modelos.propio(), modelos.en_bloque(), modelos.gov_en_bloque(), modelos.uno_de_cada()]
    fuentes, cambio = {34: [], 36: []}, set()
    for d in docs:
        for v in fuentes:
            r = generar(d, v)
            if not r.codigo:
                sys.exit("%s: %s" % (d.nombre, r.mensajes))
            ruta = os.path.join(dt, "%s_%d.f90" % (d.nombre, v))
            fuentes[v].append(ruta)
            if not os.path.isfile(ruta) or open(ruta, encoding="ascii").read() != r.codigo:
                cambio.add(v)
                with open(ruta, "w", encoding="ascii") as f:
                    f.write(r.codigo)
        with open(os.path.join(dt, d.nombre + ".dyr"), "w") as f:
            if d.clase == "GOV":
                f.write(ESTANDAR["MISEXS"])
            f.write(r.dyr)
    for n, t in ESTANDAR.items():
        with open(os.path.join(dt, n + "_std.dyr"), "w") as f:
            f.write(t)
    dll = {v: os.path.join(dt, "usr%d" % v, "usr%d.dll" % v) for v in fuentes}
    comp = os.path.join(RAIZ, "app", "fortran", "compilar.py")
    hacer = [v for v in fuentes if v in cambio or not os.path.isfile(dll[v])]      # sólo si cambió el Fortran
    with ThreadPoolExecutor(8) as ex:
        for v in hacer:                    # de a una: el compilador de PSSE usa una carpeta temporal común
            rc, t = corre(["py", "-3.14", comp, str(v), dll[v]] + fuentes[v])
            with open(os.path.join(dt, "compila%d.log" % v), "w", encoding="utf-8") as f:
                f.write(t)
            if rc:
                os.remove(fuentes[v][0])
                sys.exit("No compila en PSSE %d: ver compila%d.log en %s" % (v, v, dt))
            print("Compilados en PSSE %d" % v)
        tareas = [(n, v, e, s) for n, ev in EVENTOS.items() for v in (34, 36) for e in ["flat"] + ev.split()
                  for s in ("", "_std") if not s or n in ESTANDAR]

        def una(t):
            n, v, e, s = t
            sal = os.path.join(dt, "%s%s_%s_%d" % (n, s, e, v))
            if os.path.exists(sal + ".csv"):
                os.remove(sal + ".csv")
            return corre(PY[v] + [os.path.join(RAIZ, "app", "ensayo", "corrida.py"), str(v), dll[v], os.path.join(dt, n + s + ".dyr"), e, sal])
        res = dict(zip(tareas, ex.map(una, tareas)))
    mal = 0
    for t, (rc, texto) in res.items():
        if rc:
            mal += 1
            print("NO CORRE %s: %s" % (t, [x for x in texto.splitlines() if x.strip()][-1:]))
    if mal:
        return 1
    datos = {t: lee(os.path.join(dt, "%s%s_%s_%d.csv" % (t[0], t[3], t[2], t[1]))) for t, r in res.items() if not r[0]}

    def informa(titulo, x, limite):
        nonlocal mal
        ok = x[0] < limite
        mal += not ok
        print("%-9s %-46s %8.4f %%  %s" % ("cumple" if ok else "NO CUMPLE", titulo, x[0], x[1]))
    for (n, v, e, s), a in datos.items():
        if s:
            continue
        if e == "flat":
            peor = max((100 * (max(a[k]) - min(a[k])) / max(1.0, abs(a[k][0])), k) for k in a if k != "time")
            informa("%s, PSSE %d, deriva" % (n, v), peor, 0.1)
        elif (n, v, e, "_std") in datos:
            informa("%s contra el estándar, PSSE %d, %s" % (n, v, e), diferencia(a, datos[n, v, e, "_std"]), 1.0)
        if v == 34 and e != "flat" and (n, 36, e, s) in datos:
            informa("%s, PSSE 34 contra 36, %s" % (n, e), diferencia(a, datos[n, 36, e, s]), 1.0)
    print("TODO CUMPLE" if not mal else "%d controles no cumplen" % mal)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
