"""Barre las funciones TABLA y SATURA del código generado en todo su rango, con sus inversas, contra cuentas propias.
No usa PSSE, sólo el compilador Intel.   py -3.14 pruebas/psse/curvas.py"""
import glob
import math
import os
import subprocess
import sys
import tempfile

from validar import RAIZ  # noqa: F401  (agrega las rutas)
import modelos
from app.fortran.bloques import AUXILIARES, FORMAS
from funciones import curva_satura, curva_tabla

TABLAS = [modelos.TABLA_GOV, ((-1.0, 2.0), (0.5, 1.0), (2.0, -3.0)), ((0.0, 0.0), (1.0, 5.0))]
SATURAS = [(f, s, 2.0, 0.1, 3.0, 0.3) for f in FORMAS for s in ("E*SE", "SE")] + [("CUADRATICA", "E*SE", 3.0, 0.0, 4.0, 0.2)]


def main():
    x = [-2.0 + 0.05 * n for n in range(161)]
    p, casos = [], []
    for t in TABLAS:
        for ext in (False, True):
            q = "(/%s/), (/%s/), .%s." % (", ".join(str(a) for a, _ in t), ", ".join(str(b) for _, b in t), str(ext).upper())
            p.append(("TABLA(X, %s)" % q, "INV_TABLA(Y, %s)" % q))
            casos.append(("tabla de %d puntos%s" % (len(t), ", extrapola" if ext else ""), curva_tabla(t, ext)))
    for s in SATURAS:
        q = "%d, %s" % (FORMAS[s[0]], ", ".join(map(str, s[2:])))
        prod = s[1] == "E*SE"
        p.append((("X*" if prod else "") + "SATURA(X, %s)" % q, "INV_SATURA(Y, .%s., %s)" % (str(prod).upper(), q)))
        casos.append(("%s %s, SE1=%g" % (s[0].lower(), s[1], s[3]), curva_satura(*s)))
    f = ["PROGRAM P", "IMPLICIT NONE", "INTEGER IERR, N", "REAL X, Y, Z"]
    for a, b in p:
        f += ["DO N = 0, %d" % (len(x) - 1), "X = -2.0 + 0.05*N", "Y = " + a, "X = " + b, "Z = " + a, "WRITE(*,*) Y, Z, IERR", "END DO"]
    f += ["CONTAINS"] + [AUXILIARES[k] for k in AUXILIARES] + ["END PROGRAM P"]
    with tempfile.TemporaryDirectory() as dt:
        open(os.path.join(dt, "p.f90"), "w").write("\n".join(f))
        ifx = sorted(glob.glob(r"C:\Program Files (x86)\Intel\oneAPI\setvars.bat"))[0]
        open(os.path.join(dt, "c.bat"), "w").write('@call "%s" intel64 >nul\n@ifx /nologo /check:all p.f90 && .\\p.exe\n' % ifx)
        env = {k: v for k, v in os.environ.items() if k.upper() != "NODEFAULTCURRENTDIRECTORYINEXEPATH"}   # setvars.bat no anda con ella
        env["PATH"] = r"C:\Program Files (x86)\Microsoft Visual Studio\Installer;" + env["PATH"]
        r = subprocess.run(["cmd", "/c", ".\\c.bat"], cwd=dt, env=env, capture_output=True, text=True, errors="replace")
    datos = [q.split() for q in r.stdout.splitlines() if len(q.split()) == 3 and q.split()[2].isdigit()]
    if len(datos) != len(x) * len(casos):
        sys.exit("No compiló o no corrió:\n" + (r.stdout + r.stderr)[-2000:])
    mal = 0
    for n, (nombre, g) in enumerate(casos):
        z = [(float(a), float(b), int(c)) for a, b, c in datos[n * len(x):(n + 1) * len(x)]]
        rango = max(1.0, max(abs(a) for a, _, _ in z))
        e1 = max(abs(a - g(u)) for u, (a, _, _) in zip(x, z)) / rango
        # la inversa tiene que devolver un punto con la misma salida; las saturaciones sólo tienen inversa con E >= 0
        e2 = max(abs(a - b) for u, (a, b, i) in zip(x, z) if "tabla" in nombre or u >= 0) / rango
        aviso = sum(i != 0 for u, (_, _, i) in zip(x, z) if "tabla" in nombre or u >= 0)
        ok = e1 < 1e-5 and e2 < 2e-4 and not aviso
        mal += not ok
        print("%-9s %-34s curva %.1e   ida y vuelta %.1e   avisos %d" % ("cumple" if ok else "NO CUMPLE", nombre, e1, e2, aviso))
    print("TODO CUMPLE" if not mal else "%d no cumplen" % mal)
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
