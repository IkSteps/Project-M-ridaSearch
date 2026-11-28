"""Modelo de datos común (acordado entre Persona A y Persona B).

PostalRecord es lo único que comparten todos los módulos: los índices lo
guardan/apuntan, el ordenamiento lo compara y el grafo lo agrupa por municipio.
"""
import unicodedata


def normalize_text(s):
    """Minúsculas, sin acentos, espacios colapsados: ' Ánimas  NORTE ' -> 'animas norte'."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    return " ".join(s.lower().split())


def normalize_cp(raw):
    """Devuelve el CP como str de 5 dígitos, o None si es inválido.
    Repara el cero inicial perdido: '1000' -> '01000'."""
    raw = raw.strip()
    if not raw.isdigit() or len(raw) > 5:
        return None
    return raw.zfill(5)


class PostalRecord:
    """Un asentamiento del catálogo de Correos de México.

    cp se guarda como str de 5 dígitos (un int perdería el cero de '01000');
    cp_int sirve como clave numérica para el BST/AVL.
    """
    __slots__ = ("cp", "colonia", "tipo", "municipio", "estado", "colonia_norm")

    def __init__(self, cp, colonia, tipo, municipio, estado):
        self.cp = cp
        self.colonia = colonia
        self.tipo = tipo
        self.municipio = municipio
        self.estado = estado
        self.colonia_norm = normalize_text(colonia)  # clave del trie

    @property
    def cp_int(self):
        return int(self.cp)

    def __repr__(self):
        return (f"PostalRecord({self.cp}, {self.colonia!r}, {self.tipo!r}, "
                f"{self.municipio!r}, {self.estado!r})")
