"""Corre el modelo de muestra de cada clase en PSSE: régimen permanente y falla. Con las dos versiones hechas, las compara.

    py -3.14 pruebas/psse/clases.py 34|36|comparar [CLASE ...] [--sin-compilar] [--sin-correr] [--solo]

Con --solo prueba la versión de ensayo: se perturba la primera señal y la red no se tiene que enterar.
Deja todo en .claude/scratchpad/clases/. Cada versión tarda un par de minutos."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, RAIZ)
from app.catalogo import CLASES  # noqa: E402
from app.ensayo import caso, leer, orden  # noqa: E402
from app.fortran import generar  # noqa: E402
from app.plantillas import acompanan, nombre, plantilla  # noqa: E402

DIR = os.path.join(RAIZ, ".claude", "scratchpad", "clases")


def modelo(clase):
    d = plantilla(clase)
    for f in d.icon:
        f.valor = "3"              # barra del caso donde están los equipos
    return d


def casos(clases):
    return [(c, t) for c in CLASES if not clases or c in clases for t in ("1234" if c == "AUX" else "1")]


SOLO = dict(senal=1, solo=1, forma="escalon", amp=0.01) if "--solo" in sys.argv else None


def registro(clase, version, tipo, prueba=None):
    return generar(modelo(clase), version, prueba, lugar=caso.lugar(CLASES[clase].equipo, tipo)).dyr


def corre(version, dll, clase, tipo, ensayo):
    base = os.path.join(DIR, "%s%s_%s_%d" % (clase, tipo if clase == "AUX" else "", ensayo, version))
    fijos, otros = acompanan(clase, tipo)
    with open(base + ".in", "w") as f:
        f.write(fijos + "".join(generar(plantilla(c, "ZQ" + c), version, lugar=caso.lugar(CLASES[clase].equipo, tipo)).dyr for c in otros))
    with open(base + ".in.prop", "w") as f:
        f.write(registro(clase, version, tipo, SOLO))
    for x in (".csv",):
        if os.path.exists(base + x):
            os.remove(base + x)
    py, args = orden(version, dll, base + ".in", ensayo, base, t=5 if ensayo == "falla" else 3, modelo=nombre(clase), tipo=clase,
                     equipo=caso.red(CLASES[clase].equipo, tipo))
    try:
        r = subprocess.run([py] + args, capture_output=True, text=True, errors="replace", timeout=120)
        return r.returncode, (r.stdout + r.stderr).strip().replace("\n", " | ")[-200:]
    except subprocess.TimeoutExpired:
        return -1, "no termina"


def movido(ruta, rele=False):
    """Lo que más se aparta de su valor inicial, relativo a max(1, |valor|)."""
    peor = (0.0, "")
    d = leer(ruta)
    for n, y in d.items():
        if n != "time" and not (rele and n.startswith("MOD_VAR")):          # los relés guardan ahí el tiempo
            peor = max(peor, (max(abs(v - y[0]) for v in y) / max(1.0, abs(y[0])), n))
    return peor


def avisos(ruta, nom):
    with open(ruta, errors="replace") as f:
        return sum("actua por" in x and x.split()[0] == nom for x in f)


def version_completa(version, clases):
    os.makedirs(DIR, exist_ok=True)
    fuentes = []
    for c in CLASES:
        fuentes.append(os.path.join(DIR, "%s%s_%d.f90" % (c, "S" if SOLO else "", version)))
        with open(fuentes[-1], "w") as f:
            f.write(generar(modelo(c), version, SOLO).codigo)
    for c in sorted({k for q in CLASES for t in "1234" for k in acompanan(q, t)[1]}):       # los que acompañan, con otro nombre
        fuentes.append(os.path.join(DIR, "ZQ%s_%d.f90" % (c, version)))
        with open(fuentes[-1], "w") as f:
            f.write(generar(plantilla(c, "ZQ" + c), version).codigo)
    dll = os.path.join(DIR, "%s%d.dll" % ("solo" if SOLO else "todo", version))
    if "--sin-compilar" not in sys.argv:
        if os.path.exists(dll):
            os.replace(dll, dll + ".vieja")            # así se puede aunque la tenga tomada una corrida colgada
        r = subprocess.run([sys.executable, os.path.join(RAIZ, "app", "fortran", "compilar.py"), str(version), dll] + fuentes, capture_output=True)
        if r.returncode:
            sys.exit("No compila:\n" + (r.stdout + r.stderr).decode(errors="replace")[-3000:])
    if "--sin-correr" in sys.argv:
        return 0
    todos = casos(clases)
    with ThreadPoolExecutor(5) as ex:
        trabajos = {(c, t, e): ex.submit(corre, version, dll, c, t, e) for c, t in todos for e in (("senal",) if SOLO else ("flat", "falla"))}
    if SOLO:
        return resumen_solo(version, todos, trabajos)
    mal = 0
    for c, t in todos:
        n = c + (t if c == "AUX" else "")
        p = {e: trabajos[c, t, e].result() for e in ("flat", "falla")}
        rele = CLASES[c].modo in ("rele", "principal")
        base = os.path.join(DIR, n + "_%s_" + str(version))
        q = movido(base % "flat" + ".csv", rele) if os.path.exists(base % "flat" + ".csv") else (9.0, "no corrió")
        m = movido(base % "falla" + ".csv") if os.path.exists(base % "falla" + ".csv") else (0.0, "no corrió")
        k = [avisos(base % e + ".log", nombre(c)) if os.path.exists(base % e + ".log") else -1 for e in ("flat", "falla")]
        bien = p["flat"][0] == 0 and p["falla"][0] == 0 and q[0] < 1e-3 and k == [0, int(rele)]
        mal += not bien
        print("%-5s %-7s quieto %.1e %-14s falla %8.3g %-14s avisos %s %s" % (
            "bien" if bien else "MAL", n, q[0], q[1], m[0], m[1], k, "" if bien else {e: (x[0], x[1][-110:]) for e, x in p.items()}))
    print("%d casos, %d mal" % (len(todos), mal))
    return mal


def resumen_solo(version, todos, trabajos):
    mal = 0
    for c, t in todos:
        rc, texto = trabajos[c, t, "senal"].result()
        ruta = os.path.join(DIR, "%s%s_senal_%d.csv" % (c, t if c == "AUX" else "", version))
        d = leer(ruta) if os.path.exists(ruta) else {}
        mov = {q: max([max(abs(x - y[0]) for x in y) for n, y in d.items() if n != "time" and (n.split("_")[0] in ("MOD", "EXC", "GOV", "STAB", "MINXL", "MAXXL") and "_" in n) == q] or [0.0]) for q in (True, False)}
        bien = rc == 0 and mov[False] < 1e-3 and mov[True] > 5e-3
        mal += not bien
        print("%-5s %-7s la red se mueve %.1e, el modelo %.3g %s" % ("bien" if bien else "MAL", c + t, mov[False], mov[True], "" if bien else (rc, texto[-110:])))
    print("%d casos, %d mal" % (len(todos), mal))
    return mal


def comparar(clases):
    mal = 0
    for c, t in casos(clases):
        n = c + (t if c == "AUX" else "")
        a, b = (leer(os.path.join(DIR, "%s_falla_%d.csv" % (n, v))) for v in (34, 36))
        peor = (0.0, "")
        for k in a:
            x, y = a[k], b.get(k)
            if k == "time" or y is None or len(x) != len(y):
                peor = max(peor, (9.0 if k != "time" or len(x) != len(y) else 0.0, k + " distinto largo") if y is None or len(x) != len(y) else (0.0, ""))
                continue
            esc = max(max(x) - min(x), 1e-2 * max(abs(v) for v in x), 1e-3)
            peor = max(peor, (max(abs(p - q) for p, q in zip(x, y)) / esc, k))
        bien = peor[0] < 0.01
        mal += not bien
        print("%-5s %-7s %.2f %% %s" % ("bien" if bien else "MAL", n, 100 * peor[0], peor[1]))
    print("%d mal" % mal)
    return mal


if __name__ == "__main__":
    cl = [x for x in sys.argv[2:] if not x.startswith("--")]
    sys.exit(bool(comparar(cl) if sys.argv[1] == "comparar" else version_completa(int(sys.argv[1]), cl)))
