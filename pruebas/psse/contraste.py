"""Modelos de muestra contra los modelos de la librería de PSSE, en el mismo caso y con la misma falla.   py -3.14 pruebas/psse/contraste.py

Hace falta haber corrido antes clases.py 36 (usa su DLL)."""
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from clases import DIR, registro
from app.ensayo import leer, orden
from app.fortran import generar
from app.plantillas import plantilla

REGCA1 = "3 'REGCA1' 1 0 0.02 999.0 0.5 0.0 1.0 1.2 0.02 0.01 -1.0 0.01 0.0 999.0 -999.0 1.0 /\n"


def carga(kpf, kqf):
    d = plantilla("CARGA")
    d.con[0].valor, d.con[1].valor = kpf, kqf
    return generar(d, 36, lugar=dict(BARRA="3", ID="1")).dyr


# nombre: (equipo, tipo, [(modelos aparte, modelo, nombre)] x 2, tolerancia de la comparación)
W = registro("WGEN", 36, "1")
CASOS = {
    "generador clásico contra GENCLS": ("MAQ", "GEN", ("", registro("GEN", 36, "1"), "MIGEN"), ("", "1 'GENCLS' 1 4.0 1.0 /\n", "GENCLS"), 0.01),
    "carga sin dependencia de la frecuencia contra la carga de PSSE": ("CARGA", "CARGA", ("", carga("0", "0"), "MODCBL"), ("", "\n", "NADA"), 0.01),
    "control de muestra con REGCA1 contra el mismo con MIWGEN": ("EOL", "WELE", (REGCA1, registro("WELE", 36, "1"), "MIWELE"),
                                                                (W, registro("WELE", 36, "1"), "MIWELE"), 0.05),
}


def corre(n, k, equipo, tipo, m):
    base = os.path.join(DIR, "contraste%d%s" % (n, "ab"[k]))
    for x, t in ((".in", m[0]), (".in.prop", m[1])):
        with open(base + x, "w") as f:
            f.write(t)
    py, args = orden(36, os.path.join(DIR, "todo36.dll"), base + ".in", "falla", base, t=5, modelo=m[2], tipo=tipo, equipo=equipo)
    r = subprocess.run([py] + args, capture_output=True, text=True, errors="replace", timeout=120)
    return r.returncode, r.stdout.strip()[-60:], leer(base + ".csv") if r.returncode in (0, 3) else {}


def main():
    with ThreadPoolExecutor(4) as ex:
        r = {(t, k): ex.submit(corre, n, k, q[0], q[1], q[2 + k]) for n, (t, q) in enumerate(CASOS.items()) for k in (0, 1)}
    mal = 0
    for t, q in CASOS.items():
        (ra, ma, a), (rb, mb, b) = r[t, 0].result(), r[t, 1].result()
        peor = (0.0, "")
        for n in a:
            if n in b and n not in ("time", "EFD") and not n.startswith("MOD"):       # GENCLS pone su tensión interna en EFD
                x, y = a[n], b[n]
                peor = max(peor, (max(abs(p - s) for p, s in zip(x, y)) / max(max(y) - min(y), 1e-2 * max(map(abs, y)), 1e-3), n))
        bien = ra == rb == 0 and peor[0] < q[4]
        mal += not bien
        print("%-5s %s: diferencia máxima %.2f %% (%s) %s" % ("bien" if bien else "MAL", t, 100 * peor[0], peor[1], "" if bien else (ra, ma, rb, mb)))
    return mal


if __name__ == "__main__":
    sys.exit(bool(main()))
