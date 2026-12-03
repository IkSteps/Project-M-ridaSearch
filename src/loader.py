"""Parser tolerante del catálogo de Correos de México -> DynamicArray de PostalRecord.

Diseñado para NO caerse con archivos sucios: cualquier problema por fila se
rechaza y se reporta; solo un archivo realmente inutilizable lanza DatasetError,
y esa excepción trae un `hint` con los comandos de terminal para arreglarlo.

Qué tolera:
  * Formato detectado por CONTENIDO, no por extensión: .xls (OLE), .xlsx (zip) o texto
    (un .csv renombrado a .xls también funciona).
  * Texto en utf-8 (con/sin BOM), utf-16, cp1252 y latin-1; mojibake ('MÃ©rida') reparado.
  * Delimitador '|', ',', ';' o tabulador (autodetectado) y encabezado en cualquier línea,
    con nombres alternos (d_codigo / CP / código postal ...), mayúsculas, acentos o comillas.
  * Archivo SIN encabezado si las columnas siguen el orden oficial.
  * NUL, caracteres de control, espacios raros, comillas sin cerrar, filas cortas o largas,
    encabezados repetidos, líneas en blanco, celdas de error de Excel, CP como número (1000.0).
Duplicados exactos (mismo CP, colonia, municipio y estado):
  duplicates="keep" (default) los conserva; "drop" descarta los repetidos.
"""
import csv
import os
import re
import unicodedata

from .models import PostalRecord, normalize_text
from .storage import DynamicArray

csv.field_size_limit(10 * 1024 * 1024)

MAX_REJECTED_KEPT = 10000       # filas rechazadas guardadas con detalle (el conteo siempre es exacto)
MAX_CELL = 200                  # texto más largo se trunca (dato corrupto)
CP_MIN, CP_MAX = 1000, 99999    # rango válido de códigos postales de México

COLUMN_ALIASES = {
    "cp": ("d_codigo", "codigo", "cp", "c_p", "codigo_postal", "codigopostal", "postal", "zip", "zipcode"),
    "colonia": ("d_asenta", "asentamiento", "colonia", "asenta", "nombre_asentamiento"),
    "tipo": ("d_tipo_asenta", "tipo_asentamiento", "tipo_asenta", "tipo"),
    "municipio": ("d_mnpio", "municipio", "mnpio", "delegacion", "alcaldia", "municipio_alcaldia"),
    "estado": ("d_estado", "estado", "entidad", "entidad_federativa"),
}
REQUIRED = ("cp", "colonia")
DEFAULTS = {"tipo": "", "municipio": "(sin municipio)", "estado": "(sin estado)"}
HEADERLESS_ORDER = ("cp", "colonia", "tipo", "municipio", "estado")
DELIMS = ("|", ",", ";", "\t")


class DatasetError(ValueError):
    """Archivo inutilizable. `hint` = qué hacer (con comandos de terminal)."""

    def __init__(self, message, hint="", report=None):
        super().__init__(message)
        self.hint = hint
        self.report = report


class LoadReport:
    def __init__(self):
        self.total_rows = 0
        self.loaded = 0
        self.cp_repaired = 0
        self.duplicates = 0          # duplicados exactos descartados (solo con "drop")
        self.rejected = []           # (origen, num_fila, motivo), hasta MAX_REJECTED_KEPT
        self.rejected_total = 0
        self.reasons = {}            # motivo genérico -> cantidad
        self.blank_lines = 0
        self.header_repeats = 0
        self.fixed_text = 0          # celdas con mojibake / caracteres raros reparadas
        self.fmt = ""
        self.encoding = ""
        self.delimiter = ""
        self.sheets = []
        self.headerless = False
        self.warnings = []

    def reject(self, source, row_no, reason):
        self.rejected_total += 1
        generic = reason.split(":")[0]
        self.reasons[generic] = self.reasons.get(generic, 0) + 1
        if len(self.rejected) < MAX_REJECTED_KEPT:
            self.rejected.append((source, row_no, reason))

    def warn(self, text):
        if text not in self.warnings:
            self.warnings.append(text)

    def summary(self):
        return (f"filas leídas={self.total_rows}, cargadas={self.loaded}, "
                f"CP reparados={self.cp_repaired}, duplicados descartados={self.duplicates}, "
                f"rechazadas={self.rejected_total}")

    def describe(self):
        lines = [f"Formato: {self.fmt or '?'}"
                 + (f" | codificación: {self.encoding}" if self.encoding else "")
                 + (f" | delimitador: {self.delimiter!r}" if self.delimiter else "")]
        if self.sheets:
            lines.append(f"Hojas usadas: {len(self.sheets)}")
        lines.append(self.summary())
        if self.headerless:
            lines.append("AVISO: sin encabezado; se asumió el orden oficial de columnas.")
        if self.fixed_text:
            lines.append(f"Celdas reparadas (texto raro/mojibake): {self.fixed_text}")
        if self.blank_lines or self.header_repeats:
            lines.append(f"Líneas en blanco: {self.blank_lines} | encabezados repetidos: {self.header_repeats}")
        for reason, n in sorted(self.reasons.items(), key=lambda kv: -kv[1]):
            lines.append(f"  rechazadas por {reason}: {n}")
        for w in self.warnings:
            lines.append(f"AVISO: {w}")
        return "\n".join(lines)

    def write_rejected(self, path):
        """Guarda las filas rechazadas en un CSV para revisarlas en Excel."""
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            w.writerow(["origen", "fila", "motivo"])
            w.writerows(self.rejected)
            if self.rejected_total > len(self.rejected):
                w.writerow(["...", "...", f"{self.rejected_total - len(self.rejected)} filas más sin detalle"])
        return path


# ---------------------------------------------------------------- limpieza de celdas
_CONTROL = {i: " " for i in range(0, 32)}
_CONTROL.update({i: " " for i in range(127, 160)})
_CONTROL.update({0x00A0: " ", 0x200B: None, 0x200C: None, 0x200D: None, 0x200E: None,
                 0x200F: None, 0x2028: " ", 0x2029: " ", 0xFEFF: None, 0x00AD: None})
_MOJIBAKE = ("Ã", "Â", "â€")


def _cell_to_str(v):
    """Celdas numéricas de Excel llegan como float (1000.0): conviértelas a '1000'."""
    if v is None:
        return ""
    if isinstance(v, float):
        if v != v:                       # NaN
            return ""
        if v.is_integer():
            return str(int(v))
    return str(v)


def _fix_mojibake(s):
    for enc in ("cp1252", "latin-1"):
        try:
            return s.encode(enc).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return s


class _Cleaner:
    def __init__(self, report):
        self.report = report

    def text(self, v):
        s = _cell_to_str(v)
        if not s:
            return ""
        changed = False
        if not s.isascii():
            if any(m in s for m in _MOJIBAKE):
                fixed = _fix_mojibake(s)
                if fixed != s:
                    s = fixed
                    changed = True
            if not s.isprintable():
                s = s.translate(_CONTROL)
                changed = True
        elif not s.isprintable():
            s = s.translate(_CONTROL)
            changed = True
        s = " ".join(s.split())
        if len(s) > MAX_CELL:
            s = s[:MAX_CELL]
            changed = True
        if changed:
            self.report.fixed_text += 1
        return s


_CP_JUNK = re.compile(r"[\s'\"`´\u00a0\u200b\ufeff]")


def clean_cp(raw):
    """'01000', '1000', '1000.0', " '97000 ", '97 000' -> str de 5 dígitos; None si inválido."""
    s = _CP_JUNK.sub("", _cell_to_str(raw))
    m = re.fullmatch(r"(\d+)[.,]0+", s)
    if m:
        s = m.group(1)
    if not s.isdigit() or not s.isascii() or len(s) > 5:
        return None
    s = s.zfill(5)
    if not CP_MIN <= int(s) <= CP_MAX:
        return None
    return s


# ---------------------------------------------------------------- encabezados
def _norm_header(h):
    t = unicodedata.normalize("NFD", str(h).replace("\ufeff", ""))
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn").lower()
    t = re.sub(r"[^a-z0-9]+", "_", t).strip("_")
    return t


def _find_columns(header):
    names = [_norm_header(h) for h in header]
    mapping = {}
    for field, aliases in COLUMN_ALIASES.items():
        for a in aliases:
            if a in names:
                mapping[field] = names.index(a)
                break
    for need in REQUIRED:
        if need not in mapping:
            return None
    return mapping


def _split(line, delim):
    if '"' in line:
        try:
            return next(csv.reader([line], delimiter=delim))
        except (csv.Error, StopIteration):
            return line.replace('"', "").split(delim)
    return line.split(delim)


def _looks_numeric_cp(v):
    s = _CP_JUNK.sub("", _cell_to_str(v))
    return bool(re.fullmatch(r"\d{4,5}([.,]0+)?", s))


# ---------------------------------------------------------------- constructor de registros
class _Builder:
    """Procesa filas ya separadas en campos y llena el arreglo + reporte."""

    def __init__(self, duplicates, report):
        if duplicates not in ("keep", "drop"):
            raise ValueError("duplicates debe ser 'keep' o 'drop'")
        self.data = DynamicArray()
        self.report = report
        self.clean = _Cleaner(report)
        # set solo para limpieza en el loader; NO forma parte de las estructuras del motor
        self._seen = set() if duplicates == "drop" else None
        self.header_norm = None

    def add(self, source, row_no, row, mapping):
        rep = self.report
        try:
            self._add(source, row_no, row, mapping)
        except Exception as exc:  # noqa: BLE001 - una fila rara jamás debe tumbar la carga
            rep.reject(source, row_no, f"error inesperado: {type(exc).__name__}")

    def _add(self, source, row_no, row, mapping):
        rep = self.report
        if all(_cell_to_str(c).strip() == "" for c in row):
            rep.blank_lines += 1
            return
        if self.header_norm is not None and len(row) >= 2 and not _cell_to_str(row[0])[:1].isdigit():
            if [_norm_header(c) for c in row[:len(self.header_norm)]] == self.header_norm:
                rep.header_repeats += 1
                return
        rep.total_rows += 1
        if len(row) <= max(mapping.values()):
            rep.reject(source, row_no, "fila incompleta")
            return
        raw_cp = _cell_to_str(row[mapping["cp"]])
        cp = clean_cp(raw_cp)
        if cp is None:
            rep.reject(source, row_no, f"CP inválido: {raw_cp[:30]!r}")
            return
        colonia = self.clean.text(row[mapping["colonia"]])
        if not colonia:
            rep.reject(source, row_no, "colonia vacía")
            return
        municipio = self.clean.text(row[mapping["municipio"]]) if "municipio" in mapping else DEFAULTS["municipio"]
        estado = self.clean.text(row[mapping["estado"]]) if "estado" in mapping else DEFAULTS["estado"]
        if not municipio or not estado:
            rep.reject(source, row_no, "municipio o estado vacío")
            return
        tipo = self.clean.text(row[mapping["tipo"]]) if "tipo" in mapping else DEFAULTS["tipo"]
        if self._seen is not None:
            key = (cp, normalize_text(colonia), municipio, estado)
            if key in self._seen:
                rep.duplicates += 1
                return
            self._seen.add(key)
        if raw_cp.strip() != cp:
            rep.cp_repaired += 1
        self.data.append(PostalRecord(cp, colonia, tipo, municipio, estado))
        rep.loaded += 1


# ---------------------------------------------------------------- lectores por formato
def _detect_format(path):
    with open(path, "rb") as f:
        head = f.read(2048)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "xls"
    if head.startswith(b"PK\x03\x04"):
        return "xlsx"
    low = head.lower()
    if b"<html" in low or b"<table" in low or b"<!doctype" in low:
        return "html"
    if head.startswith(b"%PDF"):
        return "pdf"
    return "text"


def _sheet_rows_xls(sh):
    from xlrd.biffh import XL_CELL_ERROR
    for r in range(sh.nrows):
        vals = sh.row_values(r)
        types = sh.row_types(r)
        if XL_CELL_ERROR in types:
            vals = [("" if t == XL_CELL_ERROR else v) for v, t in zip(vals, types)]
        yield r + 1, vals


def _load_sheets(sheet_iter, b, source_fmt):
    """sheet_iter: genera (nombre, fábrica_de_filas) ; una hoja = (nombre, iterable de (n, valores))."""
    rep = b.report
    candidates = []
    for name, rows_fn in sheet_iter:
        mapping = None
        header_row = None
        buffered = []
        for n, vals in rows_fn():
            buffered.append((n, vals))
            if mapping is None and n <= 40:
                m = _find_columns(vals)
                if m is not None:
                    mapping, header_row = m, n
                    break
            if n > 40:
                break
        candidates.append((name, rows_fn, mapping, header_row))
    used_any = False
    for name, rows_fn, mapping, header_row in candidates:
        if mapping is None:
            continue
        used_any = True
        rep.sheets.append(name)
        b.header_norm = None
        for n, vals in rows_fn():
            if n <= header_row:
                if n == header_row:
                    b.header_norm = [_norm_header(c) for c in vals]
                continue
            b.add(name, n, vals, mapping)
    if not used_any:
        # sin encabezado reconocible en ninguna hoja: intentar el orden oficial
        for name, rows_fn, _m, _h in candidates:
            sample = []
            for n, vals in rows_fn():
                sample.append(vals)
                if len(sample) >= 30:
                    break
            if _headerless_ok(sample):
                rep.headerless = True
                rep.sheets.append(name)
                mapping = {k: i for i, k in enumerate(HEADERLESS_ORDER)}
                for n, vals in rows_fn():
                    b.add(name, n, vals, mapping)
                used_any = True
    return used_any


def _headerless_ok(sample_rows):
    good = total = 0
    for r in sample_rows:
        if all(_cell_to_str(c).strip() == "" for c in r):
            continue
        total += 1
        if len(r) >= 5 and _looks_numeric_cp(r[0]):
            good += 1
    return total >= 1 and good / total >= 0.8


def _load_xls(path, b):
    try:
        import xlrd
    except ImportError as exc:
        raise DatasetError("Falta la librería xlrd para leer archivos .xls.",
                           "Ejecuta en la terminal:\n  python -m pip install xlrd") from exc
    try:
        wb = xlrd.open_workbook(path, on_demand=True)
    except Exception as exc:  # noqa: BLE001
        raise DatasetError(f"No se pudo abrir el .xls ({type(exc).__name__}): {exc}",
                           "El archivo está dañado. Ábrelo en Excel y guárdalo como CSV (UTF-8), luego:\n"
                           "  python -m src.cli check ruta\\archivo.csv") from exc

    def sheets():
        for i in range(wb.nsheets):
            sh = wb.sheet_by_index(i)
            if sh.nrows == 0:
                continue
            yield sh.name, (lambda sh=sh: _sheet_rows_xls(sh))
    try:
        ok = _load_sheets(sheets(), b, "xls")
    finally:
        wb.release_resources()
    return ok


def _load_xlsx(path, b):
    try:
        import openpyxl
    except ImportError as exc:
        raise DatasetError("Falta la librería openpyxl para leer archivos .xlsx.",
                           "Ejecuta en la terminal:\n  python -m pip install openpyxl") from exc
    try:
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise DatasetError(f"No se pudo abrir el .xlsx ({type(exc).__name__}): {exc}",
                           "El archivo está dañado o protegido. Guárdalo como CSV (UTF-8) desde Excel.") from exc

    def sheets():
        for ws in wb.worksheets:
            def rows(ws=ws):
                for n, vals in enumerate(ws.iter_rows(values_only=True), start=1):
                    yield n, ["" if v is None else v for v in vals]
            yield ws.title, rows
    try:
        ok = _load_sheets(sheets(), b, "xlsx")
    finally:
        wb.close()
    return ok


def _decode(raw, rep):
    raw = raw.replace(b"\x00", b"") if raw[:2] not in (b"\xff\xfe", b"\xfe\xff") else raw
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        rep.encoding = "utf-16"
        return raw.decode("utf-16", errors="replace")
    try:
        text = raw.decode("utf-8-sig")
        rep.encoding = "utf-8"
        return text
    except UnicodeDecodeError:
        pass
    try:
        text = raw.decode("cp1252")
        rep.encoding = "cp1252"
        return text
    except UnicodeDecodeError:
        rep.encoding = "latin-1"
        return raw.decode("latin-1")


def _load_text(path, b):
    rep = b.report
    with open(path, "rb") as f:
        raw = f.read()
    text = _decode(raw, rep)
    del raw
    lines = re.split(r"\r\n|\r|\n", text)
    del text
    mapping = delim = None
    start = 0
    for i, line in enumerate(lines[:300]):
        if not line.strip():
            continue
        best = None
        for d in DELIMS:
            if d not in line:
                continue
            cells = _split(line, d)
            m = _find_columns(cells)
            if m is not None and (best is None or len(cells) > best[2]):
                best = (m, d, len(cells), cells)
        if best is not None:
            mapping, delim, _n, cells = best
            start = i + 1
            b.header_norm = [_norm_header(c) for c in cells]
            break
    if mapping is None:
        # sin encabezado: ¿las primeras líneas siguen el orden oficial?
        sample = [ln for ln in lines[:60] if ln.strip()]
        for d in DELIMS:
            rows = [_split(ln, d) for ln in sample]
            if _headerless_ok(rows):
                mapping = {k: i for i, k in enumerate(HEADERLESS_ORDER)}
                delim, start = d, 0
                rep.headerless = True
                break
    if mapping is None:
        return False
    rep.delimiter = delim
    for n in range(start, len(lines)):
        line = lines[n]
        if not line.strip():
            rep.blank_lines += 1
            continue
        b.add("texto", n + 1, _split(line, delim), mapping)
    return True


def load_dataset(path, duplicates="keep"):
    """Devuelve (DynamicArray[PostalRecord], LoadReport). Lanza DatasetError (ValueError)
    solo si el archivo no se puede usar; el mensaje y `hint` explican cómo arreglarlo."""
    if duplicates not in ("keep", "drop"):
        raise ValueError("duplicates debe ser 'keep' o 'drop'")
    path = str(path)
    if not os.path.exists(path):
        raise DatasetError(f"No existe el archivo: {path}",
                           "Revisa la ruta y el nombre. En PowerShell:\n  dir Data\n"
                           "Ejemplo de uso:\n  python -m src.cli check Data\\CPdescarga.xls")
    if os.path.isdir(path):
        raise DatasetError(f"{path} es una carpeta, no un archivo.",
                           "Indica el archivo, por ejemplo:\n  python -m src.cli check Data\\CPdescarga.xls")
    if os.path.getsize(path) == 0:
        raise DatasetError("El archivo está vacío (0 bytes).",
                           "Vuelve a descargarlo/copiarlo. Si viene de OneDrive, marca "
                           "'Mantener siempre en este dispositivo' y espera a que sincronice.")
    try:
        fmt = _detect_format(path)
    except OSError as exc:
        raise DatasetError(f"No se pudo leer el archivo: {exc}",
                           "Cierra el archivo si está abierto en Excel y verifica permisos:\n"
                           "  icacls ruta\\archivo.csv") from exc
    if fmt in ("html", "pdf"):
        raise DatasetError(f"El archivo es en realidad {fmt.upper()}, no una tabla de datos.",
                           "Ábrelo en Excel y guárdalo como CSV UTF-8 (Archivo > Guardar como), luego:\n"
                           "  python -m src.cli check ruta\\archivo.csv")
    rep = LoadReport()
    rep.fmt = fmt
    b = _Builder(duplicates, rep)
    try:
        if fmt == "xls":
            ok = _load_xls(path, b)
        elif fmt == "xlsx":
            ok = _load_xlsx(path, b)
        else:
            ok = _load_text(path, b)
    except DatasetError:
        raise
    except MemoryError as exc:
        raise DatasetError("El archivo es demasiado grande para la memoria disponible.",
                           "Cierra otros programas o divide el archivo en partes más chicas.") from exc
    except OSError as exc:
        raise DatasetError(f"Error de lectura: {exc}",
                           "Cierra el archivo si está abierto en Excel y reintenta.") from exc
    if not ok:
        raise DatasetError("No se encontró encabezado ni columnas reconocibles (d_codigo, d_asenta ...).",
                           "Revisa que la primera fila tenga: d_codigo|d_asenta|d_tipo_asenta|D_mnpio|d_estado\n"
                           "o ejecuta el diagnóstico:\n  python -m src.cli check ruta\\archivo.csv",
                           report=rep)
    if rep.loaded == 0:
        raise DatasetError("El archivo se leyó pero ninguna fila es válida.",
                           "Mira el motivo por el que se rechazaron:\n"
                           "  python -m src.cli check ruta\\archivo.csv --rejected rechazadas.csv",
                           report=rep)
    if rep.rejected_total and rep.rejected_total > rep.total_rows * 0.2:
        rep.warn(f"más del 20% de las filas fueron rechazadas ({rep.rejected_total}/{rep.total_rows}); "
                 "revisa el archivo con: python -m src.cli check ruta\\archivo.csv --rejected rechazadas.csv")
    return b.data, rep


def repair_file(src, dst, duplicates="keep"):
    """Escribe una copia LIMPIA (utf-8 con BOM, delimitador '|', encabezado oficial)."""
    data, rep = load_dataset(src, duplicates)
    with open(dst, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter="|")
        w.writerow(["d_codigo", "d_asenta", "d_tipo_asenta", "D_mnpio", "d_estado"])
        for i in range(len(data)):
            r = data[i]
            w.writerow([r.cp, r.colonia, r.tipo, r.municipio, r.estado])
    return rep
