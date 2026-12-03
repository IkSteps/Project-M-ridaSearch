"""Benchmarks de todo el proyecto (1,000 / 10,000 / 50,000 / completo).

Uso (desde la raíz del repo):
    python benchmarks/run_benchmarks.py              # todo (≈1-2 min)
    python benchmarks/run_benchmarks.py --quick      # solo 1,000 y 10,000
    python benchmarks/run_benchmarks.py --file ruta.csv   # otro archivo de datos
Genera benchmarks/results/benchmarks.csv y las gráficas sorting.png, topk.png, graph.png, search.png
"""
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from src.graph import build_graph  # noqa: E402
from src.indexes import AVL, build_colonia_trie, build_cp_index, build_cp_range_index  # noqa: E402
from src.loader import DatasetError, load_dataset  # noqa: E402
from src.models import normalize_text  # noqa: E402
from src.sorting import heap_sort, insertion_sort, merge_sort, sort_by_location, top_k  # noqa: E402
from src.storage import FixedArray  # noqa: E402

QUADRATIC_MAX = 10000   # el cuadrático se omite por encima (50k tardaría minutos)
RESULTS = os.path.join(ROOT, "benchmarks", "results")


def timed(fn, reps=1):
    best = None
    for _ in range(reps):
        t = time.perf_counter()
        fn()
        dt = time.perf_counter() - t
        if best is None or dt < best:
            best = dt
    return best


def sample(records, n, seed=42):
    idx = list(range(len(records)))
    random.Random(seed).shuffle(idx)          # desordenado: caso realista para ordenar
    out = FixedArray(min(n, len(records)))
    for i in range(len(out)):
        out[i] = records[idx[i]]
    return out


def fresh(data):
    out = FixedArray(len(data))
    for i in range(len(data)):
        out[i] = data[i]
    return out


def bench_sorting(data, rows, label):
    key = lambda r: r.cp  # noqa: E731
    for name, algo in (("insertion_sort", insertion_sort), ("merge_sort", merge_sort), ("heap_sort", heap_sort)):
        if algo is insertion_sort and len(data) > QUADRATIC_MAX:
            rows.append(("sorting", name, label, len(data), ""))
            continue
        copy = fresh(data)
        rows.append(("sorting", name, label, len(data), timed(lambda: algo(copy, key=key))))
    copy = fresh(data)
    rows.append(("sorting", "multi_key_merge", label, len(data), timed(lambda: sort_by_location(copy, merge_sort))))


def bench_topk(data, rows, label, k=10):
    key = lambda r: r.colonia_norm  # noqa: E731
    rows.append(("topk", "min_heap", label, len(data), timed(lambda: top_k(data, k, key=key), 3)))

    def brute():
        copy = fresh(data)
        merge_sort(copy, key=key, reverse=True)
        return [copy[i] for i in range(min(k, len(copy)))]
    rows.append(("topk", "sort_all_bruteforce", label, len(data), timed(brute, 3)))


def bench_graph(data, rows, label):
    t = time.perf_counter()
    g = build_graph(data)
    rows.append(("graph", "build", label, len(data), time.perf_counter() - t))
    if g.n_nodes < 2:
        return
    src, dst = g.cps[g.n_nodes // 2], g.cps[g.n_nodes // 3]
    rows.append(("graph", "bfs_3_hops", label, len(data), timed(lambda: g.bfs_n_hops(src, 3), 5)))
    rows.append(("graph", "bfs_3_hops_bruteforce", label, len(data), timed(lambda: g.bfs_n_hops_bruteforce(src, 3), 5)))
    rows.append(("graph", "dijkstra", label, len(data), timed(lambda: g.shortest_path(src, dst), 3)))
    print("   grafo %s: %d nodos, %d aristas" % (label, g.n_nodes, g.n_edges))


def bench_search(data, rows, label):
    n = len(data)
    target = data[n // 2]
    lo = target.cp_int
    hi = lo + 299
    prefix = target.colonia_norm[:4]

    t = time.perf_counter(); table = build_cp_index(data); rows.append(("search", "hash_build", label, n, time.perf_counter() - t))
    t = time.perf_counter(); tree = build_cp_range_index(data, AVL()); rows.append(("search", "avl_build", label, n, time.perf_counter() - t))
    t = time.perf_counter(); trie = build_colonia_trie(data); rows.append(("search", "trie_build", label, n, time.perf_counter() - t))

    def scan_cp():
        c = 0
        for i in range(n):
            if data[i].cp == target.cp:
                c += 1
        return c

    def scan_range():
        c = 0
        for i in range(n):
            if lo <= data[i].cp_int <= hi:
                c += 1
        return c

    def scan_prefix():
        c = 0
        for i in range(n):
            if data[i].colonia_norm.startswith(prefix):
                c += 1
        return c

    rows.append(("search", "hash_exact", label, n, timed(lambda: table.get(target.cp), 20)))
    rows.append(("search", "linear_exact", label, n, timed(scan_cp, 3)))
    rows.append(("search", "avl_range", label, n, timed(lambda: tree.range(lo, hi), 20)))
    rows.append(("search", "linear_range", label, n, timed(scan_range, 3)))
    rows.append(("search", "trie_prefix", label, n, timed(lambda: trie.autocomplete(prefix, 10), 20)))
    rows.append(("search", "linear_prefix", label, n, timed(scan_prefix, 3)))
    rows.append(("search", "trie_fuzzy_1", label, n, timed(lambda: trie.fuzzy(normalize_text(target.colonia), 1, 10), 3)))


def save_csv(rows):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "benchmarks.csv"), "w", encoding="utf-8") as f:
        f.write("category,algorithm,size_label,n,seconds\n")
        for cat, algo, label, n, sec in rows:
            f.write("%s,%s,%s,%d,%s\n" % (cat, algo, label, n, "" if sec == "" else "%.6f" % sec))


def save_charts(rows):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib no está instalado: se omiten las gráficas (python -m pip install matplotlib)")
        return

    def chart(category, algos, title, fname):
        plt.figure(figsize=(7, 4.5))
        for algo in algos:
            pts = [(n, s) for c, a, _l, n, s in rows if c == category and a == algo and s != ""]
            if pts:
                plt.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=algo)
        plt.xscale("log")
        plt.yscale("log")
        plt.xlabel("Registros (n)")
        plt.ylabel("Tiempo (s)")
        plt.title(title)
        plt.grid(True, which="both", alpha=0.3)
        plt.legend()
        plt.tight_layout()
        plt.savefig(os.path.join(RESULTS, fname), dpi=150)
        plt.close()

    chart("sorting", ["insertion_sort", "merge_sort", "heap_sort", "multi_key_merge"],
          "Ordenamiento por CP: tiempo vs tamaño", "sorting.png")
    chart("topk", ["min_heap", "sort_all_bruteforce"], "Top-10: Min-Heap vs ordenar todo", "topk.png")
    chart("graph", ["bfs_3_hops", "bfs_3_hops_bruteforce", "dijkstra"], "Grafo: BFS 3 saltos y Dijkstra", "graph.png")
    chart("search", ["hash_exact", "linear_exact", "avl_range", "linear_range", "trie_prefix", "linear_prefix"],
          "Búsquedas: estructura vs recorrido lineal", "search.png")


def main():
    quick = "--quick" in sys.argv
    path = os.path.join(ROOT, "Data", "CPdescarga.xls")
    if "--file" in sys.argv:
        path = sys.argv[sys.argv.index("--file") + 1]
    print("Cargando archivo...")
    try:
        full, rep = load_dataset(path)
    except DatasetError as exc:
        print("ERROR:", exc)
        print(exc.hint)
        sys.exit(2)
    print(rep.summary())
    sizes = [1000, 10000] if quick else [1000, 10000, 50000, None]
    rows = []
    for size in sizes:
        data = full if size is None else sample(full, size)
        label = "completo" if size is None else str(size)
        print("Tamaño %s (%d registros)" % (label, len(data)))
        bench_sorting(data, rows, label)
        bench_topk(data, rows, label)
        bench_graph(data, rows, label)
        bench_search(data, rows, label)
    save_csv(rows)
    save_charts(rows)
    print("\nResultados en benchmarks/results/")
    for cat, algo, label, n, sec in rows:
        print("%-8s %-24s %-9s %s" % (cat, algo, label, "omitido" if sec == "" else "%.4fs" % sec))


if __name__ == "__main__":
    main()
