"""Verifica con cuentas propias las funciones de transferencia, a partir de las señales registradas con scopes por validar.py.
Integra cada bloque por separado con pasos finos y compara la salida.   py -3.14 pruebas/psse/funciones.py [carpeta]"""
import math
import os
import sys

from validar import RAIZ, lee
import modelos


def filtra(t, u, x0, f, y):
    """Integra dx/dt = f(x,u) con 20 subpasos por muestra; devuelve y(x,u)."""
    x, r = list(x0), [y(x0, u[0])]
    for a in range(1, len(t)):
        dt = (t[a] - t[a - 1]) / 20
        for k in range(20):
            v = u[a - 1] + (u[a] - u[a - 1]) * (k + 0.5) / 20
            d1 = f(x, v)
            d2 = f([p + dt / 2 * q for p, q in zip(x, d1)], v)
            x = [p + dt * q for p, q in zip(x, d2)]
        r.append(y(x, u[a]))
    return r


def curva_tabla(q, extrapola=False):
    def f(x):
        if not extrapola:
            x = min(max(x, q[0][0]), q[-1][0])
        a, b = next((w for w in zip(q, q[1:]) if x <= w[1][0]), q[-2:])
        return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
    return f


def curva_satura(forma, sale, e1, s1, e2, s2):
    """Las fórmulas escritas de nuevo, de otra manera que en el Fortran."""
    if forma == "EXPONENCIAL":
        b = math.log(s2 / s1) / (e2 - e1)
        se = lambda e: s1 / math.exp(b * e1) * math.exp(b * e)
    elif forma == "POTENCIA":
        b = math.log(s2 / s1) / math.log(e2 / e1)
        se = lambda e: s1 / e1 ** b * e ** b if e > 0 else 0.0
    else:                                   # raíz(E*SE) es una recta: raíz(B)*(E - A)
        rb = (math.sqrt(e2 * s2) - math.sqrt(e1 * s1)) / (e2 - e1)
        cero = e1 - math.sqrt(e1 * s1) / rb
        se = lambda e: (rb * (e - cero)) ** 2 / e if e > cero else 0.0
    return (lambda e: e * se(e)) if sale == "E*SE" else se


def curvas(v):
    """(nombre, salida de PSSE, salida esperada) de cada bloque de GOVCURVA."""
    fs = [("Tabla por puntos", curva_tabla(modelos.TABLA_GOV))]
    fs += [("Saturacion " + q[0].lower(), curva_satura(*q)) for q in modelos.CURVAS_GOV]
    z = [v["GOV_VAR%d" % n] for n in range(5)]
    return [(n, z[k + 1], [f(x) for x in z[k]]) for k, (n, f) in enumerate(fs)]


def main():
    dt = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RAIZ, ".claude", "scratchpad", "psse")
    mal = 0
    for v in (34, 36):
        a, b = lee(os.path.join(dt, "AVRLAZO_vref_%d.csv" % v)), lee(os.path.join(dt, "AVRPID_vref_%d.csv" % v))
        # VAR en el orden de los scopes: AVRLAZO = PROPIA X ERR VR EFDX REAL ; AVRPID = ERR VR
        ta, tb = a["time"], b["time"]
        err, vr, efd, rea = (a["EXC_VAR%d" % n] for n in (2, 3, 4, 5))
        casos = [("PI    KP + KI/s", vr, filtra(ta, err, [vr[0]], lambda x, u: [20 * u], lambda x, u: x[0] + 50 * u)),
                 ("Washout  K s/(1+sT)", rea, filtra(ta, efd, [efd[0]], lambda x, u: [u - x[0]], lambda x, u: 0.02 * (u - x[0]))),
                 ("Integrador  1/(sT) con lazo KE", efd, filtra(ta, vr, [efd[0]], lambda x, u: [(u - x[0]) / 0.5], lambda x, u: x[0])),
                 ("PID   KP + KI/s + KD s/(1+sTD)", b["EXC_VAR1"], filtra(
                     tb, b["EXC_VAR0"], [b["EXC_VAR1"][0], 0.0], lambda x, u: [10 * u, (u - x[1]) / 0.05],
                     lambda x, u: x[0] + 40 * u + 5 / 0.05 * (u - x[1])))]
        for e in ("gref", "falla"):
            casos += [("%s, %s" % (n, e), p, y) for n, p, y in curvas(lee(os.path.join(dt, "GOVCURVA_%s_%d.csv" % (e, v))))]
        for n, psse, yo in casos:
            rango = max(psse) - min(psse)
            e = 100 * max(abs(p - q) for p, q in zip(psse, yo)) / rango
            mal += e > 2
            print("%-9s PSSE %d  %-34s %7.3f %% de %.4f" % ("cumple" if e <= 2 else "NO CUMPLE", v, n, e, rango))
    return 1 if mal else 0


if __name__ == "__main__":
    sys.exit(main())
