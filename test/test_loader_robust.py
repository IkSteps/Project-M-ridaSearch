"""El cargador NO puede romperse con archivos sucios: o carga lo que sirve o lanza
DatasetError con un hint (nunca otra excepción)."""
import os
import random
import sys

import pytest

from src.loader import DatasetError, clean_cp, load_dataset, repair_file

HEADER = "d_codigo|d_asenta|d_tipo_asenta|D_mnpio|d_estado"
ROWS = [
    "97000|Centro|Colonia|Mérida|Yucatán",
    "01000|San Ángel|Colonia|Álvaro Obregón|Ciudad de México",
    "77500|Zona Hotelera|Fraccionamiento|Benito Juárez|Quintana Roo",
    "20000|Zona Centro|Colonia|Aguascalientes|Aguascalientes",
]


def put(tmp_path, content, name="datos.csv", encoding="utf-8"):
    p = tmp_path / name
    p.write_bytes(content if isinstance(content, bytes) else content.encode(encoding))
    return str(p)


def good(extra=()):
    return "\n".join([HEADER, *ROWS, *extra]) + "\n"


def test_baseline(tmp_path):
    data, rep = load_dataset(put(tmp_path, good()))
    assert len(data) == 4 and rep.rejected_total == 0 and rep.delimiter == "|"


@pytest.mark.parametrize("delim", [",", ";", "\t"])
def test_other_delimiters(tmp_path, delim):
    text = good().replace("|", delim)
    data, rep = load_dataset(put(tmp_path, text))
    assert len(data) == 4 and rep.delimiter == delim


@pytest.mark.parametrize("enc", ["utf-8-sig", "cp1252", "latin-1", "utf-16"])
def test_encodings(tmp_path, enc):
    data, _ = load_dataset(put(tmp_path, good().encode(enc)))
    assert data[0].municipio == "Mérida" and data[1].colonia == "San Ángel"


def test_mojibake_repaired(tmp_path):
    text = good().encode("utf-8").decode("latin-1")      # 'MÃ©rida'
    data, rep = load_dataset(put(tmp_path, text.encode("utf-8")))
    assert data[0].municipio == "Mérida" and rep.fixed_text > 0


def test_nul_bytes_and_control_chars(tmp_path):
    raw = good().replace("Centro", "Cen\x00tro\x07").encode("utf-8")
    data, _ = load_dataset(put(tmp_path, raw))
    assert data[0].colonia == "Centro"


def test_headerless(tmp_path):
    data, rep = load_dataset(put(tmp_path, "\n".join(ROWS)))
    assert len(data) == 4 and rep.headerless


def test_junk_before_header_and_blank_lines(tmp_path):
    text = "Catálogo oficial\n\n\n" + good()
    data, rep = load_dataset(put(tmp_path, text))
    assert len(data) == 4 and rep.rejected_total == 0


def test_repeated_header_and_blank_lines(tmp_path):
    text = HEADER + "\n" + ROWS[0] + "\n\n" + HEADER + "\n" + ROWS[1] + "\n\n\n"
    data, rep = load_dataset(put(tmp_path, text))
    assert len(data) == 2 and rep.header_repeats == 1 and rep.rejected_total == 0


def test_unclosed_quote_does_not_swallow_rows(tmp_path):
    text = good(['97100|"Colonia rota|Colonia|Mérida|Yucatán', "97200|Norte|Colonia|Mérida|Yucatán"])
    data, _ = load_dataset(put(tmp_path, text))
    assert len(data) >= 5                    # las filas siguientes sobreviven


def test_quoted_fields_with_delimiter(tmp_path):
    text = 'd_codigo,d_asenta,d_tipo_asenta,D_mnpio,d_estado\n97000,"Centro, Norte",Colonia,Mérida,Yucatán\n'
    data, _ = load_dataset(put(tmp_path, text))
    assert data[0].colonia == "Centro, Norte"


def test_extra_columns_ok_short_rows_rejected(tmp_path):
    text = good(["97300|Norte|Colonia|Mérida|Yucatán|extra|extra", "97400|Corta"])
    data, rep = load_dataset(put(tmp_path, text))
    assert len(data) == 5 and rep.rejected_total == 1


def test_missing_optional_columns(tmp_path):
    data, _ = load_dataset(put(tmp_path, "CP|Colonia\n97000|Centro\n"))
    assert len(data) == 1 and data[0].estado == "(sin estado)"


def test_header_variants(tmp_path):
    text = "Código Postal;Asentamiento;Tipo;Municipio;Estado\n97000;Centro;Colonia;Mérida;Yucatán\n"
    data, _ = load_dataset(put(tmp_path, text))
    assert len(data) == 1


@pytest.mark.parametrize("raw,expected", [
    ("97000", "97000"), ("1000", "01000"), ("1000.0", "01000"), (" '97000 ", "97000"),
    ("97 000", "97000"), (1000.0, "01000"), (97000, "97000"),
    ("123456", None), ("00000", None), ("abcde", None), ("", None), (None, None), ("9.7e4", None),
])
def test_clean_cp(raw, expected):
    assert clean_cp(raw) == expected


def test_huge_cell_truncated(tmp_path):
    data, _ = load_dataset(put(tmp_path, good(["97100|" + "X" * 50000 + "|Colonia|Mérida|Yucatán"])))
    assert len(data) == 5 and len(data[4].colonia) <= 200


@pytest.mark.parametrize("eol", ["\r\n", "\r", "\n"])
def test_line_endings(tmp_path, eol):
    data, _ = load_dataset(put(tmp_path, good().replace("\n", eol)))
    assert len(data) == 4


def test_csv_renamed_xls_is_read_as_text(tmp_path):
    data, rep = load_dataset(put(tmp_path, good(), name="falso.xls"))
    assert len(data) == 4 and rep.fmt == "text"


def test_xlsx(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Aviso"])
    ws.append(HEADER.split("|"))
    ws.append([1000, "San Ángel", "Colonia", "Álvaro Obregón", "Ciudad de México"])
    ws.append([97000.0, "  Centro  ", "Colonia", "Mérida", "Yucatán"])
    ws.append(["xx", "Roto", "Colonia", "Mérida", "Yucatán"])
    p = str(tmp_path / "datos.xlsx")
    wb.save(p)
    data, rep = load_dataset(p)
    assert len(data) == 2 and data[0].cp == "01000" and data[1].colonia == "Centro" and rep.rejected_total == 1


# ---------------------------------------------------------------- archivos inutilizables
def test_missing_file_has_hint(tmp_path):
    with pytest.raises(DatasetError) as e:
        load_dataset(str(tmp_path / "nada.csv"))
    assert "dir Data" in e.value.hint


def test_directory(tmp_path):
    with pytest.raises(DatasetError):
        load_dataset(str(tmp_path))


def test_empty_file(tmp_path):
    with pytest.raises(DatasetError):
        load_dataset(put(tmp_path, b""))


def test_html_disguised(tmp_path):
    with pytest.raises(DatasetError) as e:
        load_dataset(put(tmp_path, "<html><table><tr><td>x</td></tr></table></html>", name="x.xls"))
    assert "CSV" in e.value.hint


def test_binary_garbage(tmp_path):
    with pytest.raises(DatasetError):
        load_dataset(put(tmp_path, bytes(random.Random(1).randrange(256) for _ in range(5000))))


def test_all_rows_invalid(tmp_path):
    with pytest.raises(DatasetError) as e:
        load_dataset(put(tmp_path, HEADER + "\nabc|x|y|z|w\nzzz|x|y|z|w\n"))
    assert e.value.report.rejected_total == 2


def test_bad_policy(tmp_path):
    with pytest.raises(ValueError):
        load_dataset(put(tmp_path, good()), duplicates="otra")


def test_xlrd_missing_gives_install_hint(monkeypatch):
    real = os.path.join("Data", "CPdescarga.xls")
    if not os.path.exists(real):
        pytest.skip("dataset real no está en Data/")
    monkeypatch.setitem(sys.modules, "xlrd", None)
    with pytest.raises(DatasetError) as e:
        load_dataset(real)
    assert "pip install xlrd" in e.value.hint


# ---------------------------------------------------------------- reparar y reportar
def test_repair_roundtrip(tmp_path):
    dirty = put(tmp_path, ("Aviso\n" + good(["abc|X|Y|Z|W", "97300|Norte|Colonia|Mérida|Yucatán", HEADER])).encode("cp1252"),
                name="sucio.csv")
    out = str(tmp_path / "limpio.csv")
    rep = repair_file(dirty, out)
    assert rep.rejected_total == 1
    data, rep2 = load_dataset(out)
    assert len(data) == 5 and rep2.rejected_total == 0 and rep2.fixed_text == 0


def test_rejected_report_file(tmp_path):
    _, rep = load_dataset(put(tmp_path, good(["abc|X|Y|Z|W"])))
    out = rep.write_rejected(str(tmp_path / "rech.csv"))
    assert "CP inválido" in open(out, encoding="utf-8-sig").read()


def test_duplicate_policy(tmp_path):
    text = good([ROWS[0], ROWS[0].replace("Centro", "CENTRO")])
    keep, _ = load_dataset(put(tmp_path, text))
    drop, rep = load_dataset(put(tmp_path, text), duplicates="drop")
    assert len(keep) == 6 and len(drop) == 4 and rep.duplicates == 2


# ---------------------------------------------------------------- fuzz
def mutate(raw, rng):
    b = bytearray(raw)
    for _ in range(rng.randint(1, 40)):
        op = rng.randrange(6)
        if not b:
            b.append(rng.randrange(256))
        i = rng.randrange(len(b))
        if op == 0:
            b[i] = rng.randrange(256)
        elif op == 1:
            del b[i]
        elif op == 2:
            b.insert(i, rng.choice([0, 10, 13, 34, 39, 124, 44, 59, 9, 255, 0xC3]))
        elif op == 3:
            j = min(len(b), i + rng.randint(1, 80))
            del b[i:j]
        elif op == 4:
            b[i:i] = b[max(0, i - 30):i]
        else:
            b[i:i] = bytes(rng.randrange(256) for _ in range(rng.randint(1, 20)))
    return bytes(b)


@pytest.mark.parametrize("seed", range(6))
def test_fuzz_never_crashes(tmp_path, seed):
    rng = random.Random(seed)
    base = (HEADER + "\n" + "\n".join(ROWS * 30) + "\n").encode("utf-8")
    p = tmp_path / "fuzz.csv"
    for _ in range(60):
        p.write_bytes(mutate(base, rng))
        try:
            data, rep = load_dataset(str(p))
            assert rep.loaded == len(data)
            assert rep.loaded + rep.rejected_total + rep.duplicates <= rep.total_rows
        except DatasetError as exc:
            assert exc.hint or str(exc)
