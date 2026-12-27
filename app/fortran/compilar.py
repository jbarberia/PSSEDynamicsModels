"""Compila uno o más .f90 a una DLL de PSSE 34 o 36. Es un proceso aparte del editor:

    py -3.14 app/fortran/compilar.py 36 salida.dll modelo.f90 [otro.f90 ...]
"""
import os
import sys


def main():
    sys.stdout.reconfigure(errors="replace")          # el compilador mezcla codificaciones
    version, dll = int(sys.argv[1]), os.path.abspath(sys.argv[2])
    fuentes = [os.path.abspath(f) for f in sys.argv[3:]]
    os.makedirs(os.path.dirname(dll), exist_ok=True)
    import psse3606  # noqa: F401  (deja psse_env_manager en el camino; sirve también para compilar en 34)
    from pssetools.utils.dll import compilacion
    compilacion(dll, fuentes, psse_vrsn=version)
    if not os.path.isfile(dll):
        sys.exit("No se generó la DLL")
    print("DLL lista: " + dll)


if __name__ == "__main__":
    main()
