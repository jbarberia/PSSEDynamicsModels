"""Vista de sólo lectura del Fortran y del .dyr."""
import re

from PyQt5.QtGui import QColor, QFont, QFontDatabase, QSyntaxHighlighter, QTextCharFormat
from PyQt5.QtWidgets import QPlainTextEdit


class _Colores(QSyntaxHighlighter):
    REGLAS = [(r"\b(SUBROUTINE|END|IF|THEN|RETURN|SELECT|CASE|DEFAULT|DO|CALL|USE|INCLUDE|IMPLICIT|NONE|INTEGER|REAL|CHARACTER|"
               r"CONTAINS|INTENT|IN|OUT|LEN|FUNCTION|LOGICAL|ELSE|ELSEIF|WHILE|EXIT|CYCLE|BLOCK)\b", "#0b4f9e", True),
              (r"\b\w+_MODE[123]\b", "#7b1fa2", False), (r"\b(GET|SET)_\w+", "#00695c", False),
              (r"(?<![\w.])\d+\.?\d*(E[+-]?\d+)?\b", "#9a4b00", False), (r"'[^']*'", "#2e7d32", False), (r"!.*$", "#6b7785", False)]

    def __init__(self, doc):
        super().__init__(doc)
        self.r = []
        for t, c, negrita in self.REGLAS:
            f = QTextCharFormat()
            f.setForeground(QColor(c))
            if negrita:
                f.setFontWeight(QFont.Bold)
            self.r.append((re.compile(t, re.I), f))

    def highlightBlock(self, t):
        for r, f in self.r:
            for m in r.finditer(t):
                self.setFormat(m.start(), m.end() - m.start(), f)


class Codigo(QPlainTextEdit):
    def __init__(self, colores=True):
        super().__init__()
        self.setReadOnly(True)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        f = QFont("Consolas") if "Consolas" in QFontDatabase().families() else QFontDatabase.systemFont(QFontDatabase.FixedFont)
        f.setPixelSize(13)
        self.setFont(f)
        self._c = _Colores(self.document()) if colores else None

    def poner(self, t):
        if t != self.toPlainText():
            y = self.verticalScrollBar().value()
            self.setPlainText(t)
            self.verticalScrollBar().setValue(y)
