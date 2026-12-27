"""Deshacer y rehacer guardando el documento completo: los modelos son chicos y así no queda ninguna edición afuera."""
import json

from .documento import Documento


class Historial:
    def __init__(self, doc, limite=200):
        self.limite = limite
        self._pasos = [self._foto(doc)]
        self._pos = self._guardado = 0

    @staticmethod
    def _foto(doc):
        return json.dumps(doc.a_dict())

    def registrar(self, doc):
        """Devuelve True si hubo cambios respecto del último paso."""
        f = self._foto(doc)
        if f == self._pasos[self._pos]:
            return False
        if self._guardado is not None and self._guardado > self._pos:
            self._guardado = None
        del self._pasos[self._pos + 1:]
        self._pasos.append(f)
        self._pos += 1
        sobra = len(self._pasos) - self.limite
        if sobra > 0:
            del self._pasos[:sobra]
            self._pos -= sobra
            if self._guardado is not None:
                self._guardado = self._guardado - sobra if self._guardado >= sobra else None
        return True

    puede_deshacer = property(lambda s: s._pos > 0)
    puede_rehacer = property(lambda s: s._pos < len(s._pasos) - 1)
    modificado = property(lambda s: s._pos != s._guardado)

    def marcar_guardado(self):
        self._guardado = self._pos

    def mover(self, paso):
        self._pos = max(0, min(len(self._pasos) - 1, self._pos + paso))
        return Documento.de_dict(json.loads(self._pasos[self._pos]))
