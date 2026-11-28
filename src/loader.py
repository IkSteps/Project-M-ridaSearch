"""Parser del catálogo de Correos de México -> DynamicArray de PostalRecord.

Acepta:
  * .xls oficial (una hoja por estado; se ignoran hojas sin encabezado, p.ej. 'Nota')
  * .txt/.csv delimitado por '|' o ',' (latin-1 o utf-8)
Limpia espacios, repara CPs de 4 dígitos y reporta toda fila rechazada
(útil para la ronda sorpresa con datos sucios).

Política de duplicados exactos (mismo CP, colonia, municipio y estado):
  duplicates="keep" (default) los conserva; "drop" descarta los repetidos.
"""
import csv

from .models import PostalRecord, normalize_cp, normalize_text
from .storage import DynamicArray

COLUMN_ALIASES = {
    "cp": ("d_codigo", "codigo", "cp", "codigo_postal"),
    "colonia": ("d_asenta", "asentamiento", "colonia"),
    "tipo": ("d_tipo_asenta", "tipo_asentamiento", "tipo"),
    "municipio": ("d_mnpio", "municipio", "mnpio"),
    "estado": ("d_estado", "estado"),
}


class LoadReport:
    def __init__(self):
        self.total_rows = 0
        self.loaded = 0
        self.cp_repaired = 0
        self.duplicates = 0          # duplicados exactos descartados (solo con "drop")
        self.rejected = []           # (origen, num_fila, motivo)

    def reject(self, source, row_no, reason):
        self.rejected.append((source, row_no, reason))

    def summary(self):
        return (f"filas leídas={self.total_rows}, cargadas={self.loaded}, "
                f"CP reparados={self.cp_repaired}, duplicados descartados={self.duplicates}, "
                f"rechazadas={len(self.rejected)}")


def _cell_to_str(v):
    """Celdas numéricas de Excel llegan como float (1000.0): conviértelas a '1000'."""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def _find_columns(header):
    names = [str(h).strip().lower() for h in header]
    mapping = {}
    for field, aliases in COLUMN_ALIASES.items():
        for a in aliases:
            if a in names:
                mapping[field] = names.index(a)
                break
        else:
            return None
    return mapping


class _Builder:
    """Procesa filas ya separadas en campos y llena el arreglo + reporte."""

    def __init__(self, duplicates):
        if duplicates not in ("keep", "drop"):
            raise ValueError("duplicates debe ser 'keep' o 'drop'")
        self.data = DynamicArray()
        self.report = LoadReport()
        # set solo para limpieza en el loader; NO forma parte de las estructuras del motor
        self._seen = set() if duplicates == "drop" else None

    def add(self, source, row_no, row, mapping):
        rep = self.report
        rep.total_rows += 1
        if len(row) <= max(mapping.values()):
            rep.reject(source, row_no, "fila incompleta")
            return
        raw_cp = _cell_to_str(row[mapping["cp"]])
        cp = normalize_cp(raw_cp)
        if cp is None:
            rep.reject(source, row_no, f"CP inválido: {raw_cp!r}")
            return
        colonia = " ".join(_cell_to_str(row[mapping["colonia"]]).split())
        if not colonia:
            rep.reject(source, row_no, "colonia vacía")
            return
        municipio = " ".join(_cell_to_str(row[mapping["municipio"]]).split())
        estado = " ".join(_cell_to_str(row[mapping["estado"]]).split())
        if not municipio or not estado:
            rep.reject(source, row_no, "municipio o estado vacío")
            return
        tipo = " ".join(_cell_to_str(row[mapping["tipo"]]).split())
        if self._seen is not None:
            key = (cp, normalize_text(colonia), municipio, estado)
            if key in self._seen:
                rep.duplicates += 1
                return
            self._seen.add(key)
        if len(raw_cp.strip()) < 5:
            rep.cp_repaired += 1
        self.data.append(PostalRecord(cp, colonia, tipo, municipio, estado))
        rep.loaded += 1


def _load_xls(path, b):
    import xlrd  # solo para leer el archivo, no se usa dentro de las estructuras
    wb = xlrd.open_workbook(path, on_demand=True)
    for i in range(wb.nsheets):
        sh = wb.sheet_by_index(i)
        if sh.nrows == 0:
            continue
        mapping = _find_columns(sh.row_values(0))
        if mapping is None:      # hoja sin encabezado esperado (p.ej. 'Nota')
            wb.unload_sheet(i)
            continue
        for r in range(1, sh.nrows):
            b.add(sh.name, r + 1, sh.row_values(r), mapping)
        wb.unload_sheet(i)


def _load_text(path, b):
    lines = None
    for enc in ("utf-8-sig", "latin-1"):
        try:
            with open(path, encoding=enc) as f:
                lines = f.read().splitlines()
            break
        except UnicodeDecodeError:
            continue
    if lines is None:
        raise ValueError("no se pudo decodificar el archivo")
    start = next((i for i, l in enumerate(lines) if "d_codigo" in l.lower()), None)
    if start is None:
        raise ValueError("no se encontró encabezado (d_codigo)")
    delim = "|" if "|" in lines[start] else ","
    rows = csv.reader(lines[start:], delimiter=delim)
    mapping = _find_columns(next(rows))
    if mapping is None:
        raise ValueError("el encabezado no tiene las columnas esperadas")
    for n, row in enumerate(rows, start=start + 2):
        b.add("texto", n, row, mapping)


def load_dataset(path, duplicates="keep"):
    """Devuelve (DynamicArray[PostalRecord], LoadReport)."""
    b = _Builder(duplicates)
    if str(path).lower().endswith(".xls"):
        _load_xls(path, b)
    else:
        _load_text(path, b)
    if b.report.loaded == 0 and b.report.total_rows == 0:
        raise ValueError("el archivo no contiene filas de datos reconocibles")
    return b.data, b.report
