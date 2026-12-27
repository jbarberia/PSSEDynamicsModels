"""Bloques del usuario guardados para usar en cualquier modelo: un archivo por bloque en la carpeta `biblioteca`."""
import json
import os

from .nucleo import Documento

CARPETA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "biblioteca")


def carpeta():
    return os.environ.get("EDITOR_BIBLIOTECA", CARPETA)


def ruta(nombre):
    return os.path.join(carpeta(), nombre + ".json")


def leer():
    """[(nombre, {definiciones})] y los archivos que no se pudieron leer."""
    r, malos = [], []
    if os.path.isdir(carpeta()):
        for a in sorted(os.listdir(carpeta())):
            if a.lower().endswith(".json"):
                try:
                    with open(os.path.join(carpeta(), a), encoding="utf-8") as f:
                        d = json.load(f)
                    prueba = Documento("X")
                    prueba.traer_bloques(d["bloques"])
                    prueba.agregar("#" + d["nombre"])
                    prueba.bloques.interior(d["nombre"])
                    r.append((d["nombre"], d["bloques"]))
                except (OSError, ValueError, KeyError, TypeError):
                    malos.append(a)
    return r, malos


def guardar(doc, nombre):
    os.makedirs(carpeta(), exist_ok=True)
    with open(ruta(nombre), "w", encoding="utf-8") as f:
        json.dump({"nombre": nombre, "bloques": doc.dependencias([nombre])}, f, ensure_ascii=False, indent=1)


def quitar(nombre):
    os.remove(ruta(nombre))
