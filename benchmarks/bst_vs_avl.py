"""Compara BST simple vs AVL con el dataset real EN EL ORDEN DEL ARCHIVO (casi ordenado).

Uso (desde la raíz del repo):
    python benchmarks/bst_vs_avl.py            # n = 1,000 / 10,000 / 50,000 / completo
    python benchmarks/bst_vs_avl.py --skip-full-bst   # omite el BST con el dataset completo (tarda > 1 min)
Genera benchmarks/results/bst_vs_avl.csv
"""
import csv
import os
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.indexes import AVL, BST, build_cp_range_index  # noqa: E402
from src.loader import load_dataset  # noqa: E402

REPS = 7


def median_time(fn):
    ts = []
    for _ in range(REPS):
        t = time.perf_counter()
        fn()
        ts.append(time.perf_counter() - t)
    return statistics.median(ts)


def main():
    skip_full_bst = "--skip-full-bst" in sys.argv
    data, _ = load_dataset(os.path.join("Data", "CPdescarga.xls"))
    total = len(data)
    rows = []
    print(f"{'n':>8} {'estructura':>10} {'build_s':>9} {'altura':>7} {'rango_ms':>9} {'rot':>7}")
    for n in (1000, 10000, 50000, total):
        sub = [data[i] for i in range(n)]
        lo = sub[n // 2].cp_int
        hi = lo + 299
        for name, cls in (("BST", BST), ("AVL", AVL)):
            if name == "BST" and n == total and skip_full_bst:
                continue
            t0 = time.perf_counter()
            tree = build_cp_range_index(sub, cls())
            build = time.perf_counter() - t0
            q = median_time(lambda: tree.range(lo, hi))
            rot = tree.total_rotations() if name == "AVL" else 0
            rows.append((n, name, round(build, 4), tree.height(), round(q * 1e3, 4), rot))
            print(f"{n:>8} {name:>10} {build:>9.2f} {tree.height():>7} {q * 1e3:>9.3f} {rot:>7}")
    out = os.path.join("benchmarks", "results", "bst_vs_avl.csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["n", "estructura", "build_s", "altura", "rango_ms", "rotaciones"])
        w.writerows(rows)
    print("guardado en", out)


if __name__ == "__main__":
    main()
