"""Línea de comandos de MéridaSearch.

    python -m src.cli doctor                                  # revisa el entorno
    python -m src.cli check  Data/CPdescarga.xls              # diagnostica un archivo
    python -m src.cli repair entrada.csv salida_limpia.csv    # genera una copia limpia
    python -m src.cli shell  Data/CPdescarga.xls              # consola interactiva
    python -m src.cli cp 97000 --file Data/CPdescarga.xls     # una consulta suelta
Nunca muestra un traceback: todo error sale con un mensaje y el comando para arreglarlo
(usa --debug para ver el detalle técnico).
"""
import argparse
import importlib
import os
import sys
import time

from .engine import Engine, QueryError
from .history import Query
from .loader import DatasetError, repair_file

DEFAULT_FILE = os.path.join("Data", "CPdescarga.xls")

HELP = """Comandos:
  cp <CP>                 búsqueda exacta por código postal
  range <CP1> <CP2>       CP en un rango
  prefix <texto>          autocompletar colonia
  fuzzy <texto>           colonia aproximada (tolera errores de escritura)
  hops <CP> <N>           CP a N saltos en el grafo
  route <CP1> <CP2>       ruta más corta entre dos CP
  top [k]                 municipios con más colonias
  undo / redo / history   historial de consultas
  queue <consulta> / batch   encola consultas y las ejecuta en lote
  stats                   tamaños e índices construidos
  help / quit"""


def parse_query(tokens):
    if not tokens:
        raise QueryError("escribe un comando (help para ver la lista)")
    cmd, rest = tokens[0].lower(), tokens[1:]
    if cmd == "cp" and len(rest) == 1:
        return Query("cp", rest[0])
    if cmd == "range" and len(rest) == 2:
        return Query("range", rest[0], rest[1])
    if cmd in ("prefix", "fuzzy") and rest:
        return Query(cmd, " ".join(rest))
    if cmd == "hops" and len(rest) == 2:
        return Query("hops", rest[0], rest[1])
    if cmd == "route" and len(rest) == 2:
        return Query("route", rest[0], rest[1])
    if cmd == "top":
        return Query("top", rest[0] if rest else 10)
    raise QueryError(f"uso incorrecto de '{cmd}' (escribe help)")


def _print(text=""):
    try:
        print(text, flush=True)
    except BrokenPipeError:      # p. ej. al usar "| head": salir sin ruido
        sys.exit(0)


def _show(eng, q, result):
    _print(f"> {q.kind} {' '.join(str(a) for a in q.args)}")
    _print(eng.format(q, result))


def _load(path, duplicates="keep", tree="avl"):
    eng = Engine.from_file(path, duplicates, tree)
    _print(eng.report.describe())
    return eng


def cmd_doctor(_args):
    ok = True
    _print(f"Python {sys.version.split()[0]} en {sys.executable}")
    for mod, pip, why in (("xlrd", "xlrd", "leer .xls"), ("openpyxl", "openpyxl", "leer .xlsx (opcional)"),
                          ("matplotlib", "matplotlib", "gráficas de benchmarks"),
                          ("pytest", "pytest", "correr los tests")):
        try:
            importlib.import_module(mod)
            _print(f"  OK       {mod:<11} ({why})")
        except ImportError:
            ok = ok and mod in ("openpyxl",)
            _print(f"  FALTA    {mod:<11} ({why})  ->  python -m pip install {pip}")
    if os.path.exists(DEFAULT_FILE):
        _print(f"  OK       {DEFAULT_FILE} ({os.path.getsize(DEFAULT_FILE) // 1024} KB)")
    else:
        _print(f"  FALTA    {DEFAULT_FILE}  ->  git pull origin main   (o copia el archivo a la carpeta Data)")
        ok = False
    _print("Todo listo." if ok else "Corrige lo marcado como FALTA y vuelve a correr: python -m src.cli doctor")
    return 0 if ok else 1


def cmd_check(args):
    t = time.perf_counter()
    try:
        data, rep = __import__("src.loader", fromlist=["load_dataset"]).load_dataset(args.file, args.duplicates)
    except DatasetError as exc:
        _print(f"ERROR: {exc}")
        if exc.hint:
            _print(exc.hint)
        if exc.report is not None:
            _print(exc.report.describe())
            if args.rejected:
                exc.report.write_rejected(args.rejected)
                _print(f"Detalle de filas rechazadas en: {args.rejected}")
        return 2
    _print(rep.describe())
    _print(f"Tiempo: {time.perf_counter() - t:.1f}s")
    if args.rejected and rep.rejected_total:
        rep.write_rejected(args.rejected)
        _print(f"Detalle de filas rechazadas en: {args.rejected}")
    if rep.rejected_total or rep.fixed_text or rep.headerless:
        _print("Para obtener una copia limpia lista para usar:\n"
               f"  python -m src.cli repair \"{args.file}\" archivo_limpio.csv")
    else:
        _print("El archivo está limpio.")
    return 0


def cmd_repair(args):
    try:
        rep = repair_file(args.file, args.out, args.duplicates)
    except DatasetError as exc:
        _print(f"ERROR: {exc}")
        _print(exc.hint)
        return 2
    _print(rep.describe())
    _print(f"Archivo limpio guardado en: {args.out}")
    return 0


def cmd_query(args):
    eng = _load(args.file, args.duplicates, args.tree)
    q = parse_query([args.command] + args.words)
    _show(eng, q, eng.run(q))
    return 0


def cmd_shell(args):
    eng = _load(args.file, args.duplicates, args.tree)
    _print("\n" + HELP)
    while True:
        try:
            line = input("\nmerida> ").strip()
        except (EOFError, KeyboardInterrupt):
            _print()
            return 0
        if not line:
            continue
        tokens = line.split()
        cmd = tokens[0].lower()
        try:
            if cmd in ("quit", "exit", "salir"):
                return 0
            if cmd == "help":
                _print(HELP)
            elif cmd == "stats":
                _print(eng.stats())
                _print("tiempos de construcción: " + ", ".join(f"{k}={v:.2f}s" for k, v in eng.build_times.items()))
            elif cmd == "undo":
                out = eng.undo()
                _print("  (no hay nada que deshacer)") if out is None else _show(eng, *out)
            elif cmd == "redo":
                out = eng.redo()
                _print("  (no hay nada que rehacer)") if out is None else _show(eng, *out)
            elif cmd == "history":
                u, r = eng.history.sizes()
                _print(f"  actual: {eng.history.current}   |  deshacer: {u}   rehacer: {r}")
            elif cmd == "queue":
                eng.enqueue(parse_query(tokens[1:]))
                _print(f"  en cola: {len(eng.batch)} consulta(s)")
            elif cmd == "batch":
                results = eng.run_batch()
                _print(f"  {len(results)} consulta(s) ejecutadas")
                for q, res, err in results:
                    if err:
                        _print(f"> {q.kind} {' '.join(str(a) for a in q.args)}\n  ERROR: {err}")
                    else:
                        _show(eng, q, res)
            else:
                q = parse_query(tokens)
                _show(eng, q, eng.run(q))
        except QueryError as exc:
            _print(f"  Error: {exc}")
    return 0


def build_parser():
    p = argparse.ArgumentParser(prog="python -m src.cli", description="MéridaSearch")
    p.add_argument("--debug", action="store_true", help="muestra el traceback completo si algo falla")
    sub = p.add_subparsers(dest="command")
    sub.add_parser("doctor", help="revisa Python, librerías y archivo de datos")
    for name, helptext in (("check", "diagnostica un archivo de datos"), ("repair", "crea una copia limpia"),
                           ("shell", "consola interactiva")):
        sp = sub.add_parser(name, help=helptext)
        sp.add_argument("file", nargs="?" if name == "shell" else None, default=DEFAULT_FILE)
        if name == "repair":
            sp.add_argument("out")
        if name == "check":
            sp.add_argument("--rejected", help="CSV donde guardar las filas rechazadas")
        sp.add_argument("--duplicates", choices=("keep", "drop"), default="keep")
        if name == "shell":
            sp.add_argument("--tree", choices=("avl", "bst"), default="avl")
    for name in ("cp", "range", "prefix", "fuzzy", "hops", "route", "top"):
        sp = sub.add_parser(name, help=f"consulta '{name}'")
        sp.add_argument("words", nargs="*")
        sp.add_argument("--file", default=DEFAULT_FILE)
        sp.add_argument("--duplicates", choices=("keep", "drop"), default="keep")
        sp.add_argument("--tree", choices=("avl", "bst"), default="avl")
    return p


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    args = build_parser().parse_args(argv)
    if not args.command:
        build_parser().print_help()
        return 0
    try:
        if args.command == "doctor":
            return cmd_doctor(args)
        if args.command == "check":
            return cmd_check(args)
        if args.command == "repair":
            return cmd_repair(args)
        if args.command == "shell":
            return cmd_shell(args)
        return cmd_query(args)
    except DatasetError as exc:
        _print(f"ERROR: {exc}")
        if exc.hint:
            _print(exc.hint)
        return 2
    except QueryError as exc:
        _print(f"Error: {exc}")
        return 2
    except KeyboardInterrupt:
        _print("\nCancelado.")
        return 130
    except Exception as exc:  # noqa: BLE001
        if args.debug:
            raise
        _print(f"Error inesperado ({type(exc).__name__}): {exc}")
        _print("Diagnóstico:  python -m src.cli doctor\nDetalle técnico:  python -m src.cli --debug <comando>")
        return 1


if __name__ == "__main__":
    sys.exit(main())
