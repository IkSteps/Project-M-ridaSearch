import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
sys.path.insert(0, HERE)

from dev_loader import load_all, sample
from sorting import insertion_sort, merge_sort, heap_sort, top_k, sort_by_location
from graph import build_graph

SIZES = [1000, 10000, 50000, None]  # None = completo
QUADRATIC_MAX = 10000  # el cuadratico se omite por encima de este tamano (50k tardaria minutos)
RESULTS = os.path.join(HERE, "results")


def timed(fn, reps=1):
    best = None
    for _ in range(reps):
        t = time.perf_counter()
        fn()
        dt = time.perf_counter() - t
        if best is None or dt < best:
            best = dt
    return best


def fresh(data):
    out = [None] * len(data)
    for i in range(len(data)):
        out[i] = data[i]
    return out


def bench_sorting(data, rows, label):
    key = lambda r: r.cp
    for name, algo in (("insertion_sort", insertion_sort), ("merge_sort", merge_sort), ("heap_sort", heap_sort)):
        if algo is insertion_sort and len(data) > QUADRATIC_MAX:
            rows.append(("sorting", name, label, len(data), ""))
            continue
        copy = fresh(data)
        dt = timed(lambda: algo(copy, key=key))
        rows.append(("sorting", name, label, len(data), dt))
    copy = fresh(data)
    rows.append(("sorting", "multi_key_merge", label, len(data), timed(lambda: sort_by_location(copy, merge_sort))))


def bench_topk(data, rows, label, k=10):
    rows.append(("topk", "min_heap", label, len(data), timed(lambda: top_k(data, k, key=lambda r: r.colonia_norm), 3)))

    def brute():
        copy = fresh(data)
        merge_sort(copy, key=lambda r: r.colonia_norm, reverse=True)
        return [copy[i] for i in range(min(k, len(copy)))]

    rows.append(("topk", "sort_all_bruteforce", label, len(data), timed(brute, 3)))


def bench_graph(data, rows, label):
    t = time.perf_counter()
    g = build_graph(data)
    rows.append(("graph", "build", label, len(data), time.perf_counter() - t))
    if g.n_nodes < 2:
        return
    src = g.cps[g.n_nodes // 2]
    dst = g.cps[g.n_nodes // 3]
    rows.append(("graph", "bfs_3_hops", label, len(data), timed(lambda: g.bfs_n_hops(src, 3), 5)))
    rows.append(("graph", "bfs_3_hops_bruteforce", label, len(data), timed(lambda: g.bfs_n_hops_bruteforce(src, 3), 5)))
    rows.append(("graph", "dijkstra", label, len(data), timed(lambda: g.shortest_path(src, dst), 3)))
    print("   grafo %s: %d nodos, %d aristas" % (label, g.n_nodes, g.n_edges))


def save_csv(rows):
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "benchmarks.csv"), "w", encoding="utf-8") as f:
        f.write("category,algorithm,size_label,n,seconds\n")
        for cat, algo, label, n, sec in rows:
            f.write("%s,%s,%s,%d,%s\n" % (cat, algo, label, n, "" if sec == "" else "%.6f" % sec))


def save_charts(rows):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def chart(category, algos, title, fname, logy=True):
        plt.figure(figsize=(7, 4.5))
        for algo in algos:
            pts = [(n, s) for c, a, l, n, s in rows if c == category and a == algo and s != ""]
            if pts:
                plt.plot([p[0] for p in pts], [p[1] for p in pts], marker="o", label=algo)
        plt.xscale("log")
        if logy:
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
          "Ordenamiento por CP: tiempo vs tamano", "sorting.png")
    chart("topk", ["min_heap", "sort_all_bruteforce"], "Top-10: Min-Heap vs ordenar todo", "topk.png")
    chart("graph", ["bfs_3_hops", "bfs_3_hops_bruteforce", "dijkstra"],
          "Grafo: BFS 3 saltos y Dijkstra", "graph.png")


def main():
    print("Cargando archivo...")
    full = load_all()
    print("Registros validos: %d" % len(full))
    rows = []
    for size in SIZES:
        data = full if size is None else sample(full, size)
        label = "completo" if size is None else str(size)
        print("Tamano %s (%d registros)" % (label, len(data)))
        bench_sorting(data, rows, label)
        bench_topk(data, rows, label)
        bench_graph(data, rows, label)
    save_csv(rows)
    save_charts(rows)
    print("\nResultados en benchmarks/results/ (benchmarks.csv, sorting.png, topk.png, graph.png)")
    for cat, algo, label, n, sec in rows:
        print("%-8s %-24s %-9s %s" % (cat, algo, label, "omitido" if sec == "" else "%.4fs" % sec))


if __name__ == "__main__":
    main()
