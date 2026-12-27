# code_preview.py
from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPlainTextEdit, 
    QPushButton, QMessageBox, QFileDialog, QApplication,
    QTabWidget, QLabel
)
from PyQt5.QtGui import QFont, QColor, QTextCharFormat, QSyntaxHighlighter
from PyQt5.QtCore import Qt, QRegExp


class FortranSyntaxHighlighter(QSyntaxHighlighter):
    """Resaltador de sintaxis para Fortran 77 / 90 (PSS/E models)"""
    def __init__(self, document):
        super().__init__(document)
        self.rules = []

        # Palabras clave Fortran
        kw_fmt = QTextCharFormat()
        kw_fmt.setForeground(QColor("#0000FF"))  # Azul
        kw_fmt.setFontWeight(QFont.Bold)
        keywords = [
            r"\bSUBROUTINE\b", r"\bEND\b", r"\bCALL\b", r"\bRETURN\b",
            r"\bIF\b", r"\bTHEN\b", r"\bELSE\b", r"\bINTEGER\b",
            r"\bREAL\b", r"\bDO\b", r"\bIMPLICIT\b", r"\bNONE\b",
            r"\bENTRY\b", r"\bCOMMON\b", r"\bDIMENSION\b", r"\bDATA\b"
        ]
        for kw in keywords:
            self.rules.append((QRegExp(kw, Qt.CaseInsensitive), kw_fmt))

        # Arreglos clave de PSS/E (CON, ICON, STATE, DSTATE, VAR, VOLT, EFD, etc.)
        psse_fmt = QTextCharFormat()
        psse_fmt.setForeground(QColor("#795E26"))  # Ocre
        psse_fmt.setFontWeight(QFont.Bold)
        for pv in [r"\bCON\b", r"\bICON\b", r"\bSTATE\b", r"\bDSTATE\b", r"\bVAR\b",
                   r"\bVOLT\b", r"\bEFD\b", r"\bVREF\b", r"\bPELEC\b", r"\bQELEC\b"]:
            self.rules.append((QRegExp(pv, Qt.CaseInsensitive), psse_fmt))

        # Números
        num_fmt = QTextCharFormat()
        num_fmt.setForeground(QColor("#098658"))  # Verde oscuro
        self.rules.append((QRegExp(r"\b[0-9]+(\.[0-9]+)?([eE][+-]?[0-9]+)?\b"), num_fmt))

        # Comentarios Fortran ('!' o columnas 1 con 'C', 'c', '*')
        self.comment_fmt = QTextCharFormat()
        self.comment_fmt.setForeground(QColor("#6A9955"))  # Verde comentario
        self.comment_fmt.setFontItalic(True)

    def highlightBlock(self, text):
        for pattern, fmt in self.rules:
            expression = QRegExp(pattern)
            index = expression.indexIn(text)
            while index >= 0:
                length = expression.matchedLength()
                self.setFormat(index, length, fmt)
                index = expression.indexIn(text, index + length)

        if text.startswith(('C', 'c', '*')):
            self.setFormat(0, len(text), self.comment_fmt)
        else:
            c_idx = text.find('!')
            if c_idx != -1:
                self.setFormat(c_idx, len(text) - c_idx, self.comment_fmt)


class CodePreviewWidget(QWidget):
    """Widget que muestra tanto la subrutina Fortran como el registro .DYR generado en pestañas."""
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)

        self.tabs = QTabWidget()

        # --- Pestaña 1: Código Fortran ---
        fortran_tab = QWidget()
        fortran_layout = QVBoxLayout(fortran_tab)
        fortran_layout.setContentsMargins(4, 4, 4, 4)

        self.editor = QPlainTextEdit()
        self.editor.setFont(QFont("Consolas", 10))
        self.editor.setReadOnly(True)
        self.editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.highlighter = FortranSyntaxHighlighter(self.editor.document())
        fortran_layout.addWidget(self.editor)

        f_btn_layout = QHBoxLayout()
        self.btn_copy_f = QPushButton("Copiar Código Fortran")
        self.btn_save_f = QPushButton("Exportar archivo .f90")
        self.btn_copy_f.clicked.connect(self.copy_fortran_to_clipboard)
        self.btn_save_f.clicked.connect(self.save_fortran_to_file)
        f_btn_layout.addStretch()
        f_btn_layout.addWidget(self.btn_copy_f)
        f_btn_layout.addWidget(self.btn_save_f)
        fortran_layout.addLayout(f_btn_layout)

        self.tabs.addTab(fortran_tab, "Subrutina Fortran (.f90)")

        # --- Pestaña 2: Registro DYR ---
        dyr_tab = QWidget()
        dyr_layout = QVBoxLayout(dyr_tab)
        dyr_layout.setContentsMargins(4, 4, 4, 4)

        self.dyr_editor = QPlainTextEdit()
        self.dyr_editor.setFont(QFont("Consolas", 10))
        self.dyr_editor.setReadOnly(True)
        self.dyr_editor.setLineWrapMode(QPlainTextEdit.NoWrap)
        dyr_layout.addWidget(self.dyr_editor)

        dyr_btn_layout = QHBoxLayout()
        self.btn_copy_dyr = QPushButton("Copiar Registro DYR")
        self.btn_save_dyr = QPushButton("Exportar archivo .dyr")
        self.btn_copy_dyr.clicked.connect(self.copy_dyr_to_clipboard)
        self.btn_save_dyr.clicked.connect(self.save_dyr_to_file)
        dyr_btn_layout.addStretch()
        dyr_btn_layout.addWidget(self.btn_copy_dyr)
        dyr_btn_layout.addWidget(self.btn_save_dyr)
        dyr_layout.addLayout(dyr_btn_layout)

        self.tabs.addTab(dyr_tab, "Registro PSS/E (.dyr)")

        layout.addWidget(self.tabs)

    def set_code(self, code_str: str):
        """Método público para inyectar el código Fortran generado"""
        self.editor.setPlainText(code_str)

    def set_dyr(self, dyr_str: str):
        """Método público para inyectar el contenido del archivo DYR generado"""
        self.dyr_editor.setPlainText(dyr_str)

    def copy_fortran_to_clipboard(self):
        QApplication.clipboard().setText(self.editor.toPlainText())
        QMessageBox.information(self, "Portapapeles", "Código Fortran copiado exitosamente.")

    def save_fortran_to_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar Subrutina Fortran", "", "Archivos Fortran (*.f90 *.f)")
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(self.editor.toPlainText())
            QMessageBox.information(self, "Guardado", f"Archivo Fortran guardado en:\n{path}")

    def copy_dyr_to_clipboard(self):
        QApplication.clipboard().setText(self.dyr_editor.toPlainText())
        QMessageBox.information(self, "Portapapeles", "Registro DYR copiado exitosamente.")

    def save_dyr_to_file(self):
        path, _ = QFileDialog.getSaveFileName(self, "Guardar Archivo DYR", "", "Archivos PSS/E Dynamics (*.dyr *.txt)")
        if path:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(self.dyr_editor.toPlainText())
            QMessageBox.information(self, "Guardado", f"Archivo DYR guardado en:\n{path}")
