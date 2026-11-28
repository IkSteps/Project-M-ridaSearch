import os
import random
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from models import PostalRecord
from sorting import (insertion_sort, merge_sort, heap_sort, multi_key_sort, sort_by_location,
                     MinHeap, top_k, count_by, top_k_groups)

ALGOS = [insertion_sort, merge_sort, heap_sort]


class TestSorting(unittest.TestCase):
    def test_numbers(self):
        rng = random.Random(1)
        for algo in ALGOS:
            for n in (0, 1, 2, 5, 100, 500):
                data = [rng.randint(-50, 50) for _ in range(n)]
                self.assertEqual(algo(list(data)), sorted(data), algo.__name__)

    def test_reverse_and_key(self):
        data = [("a", 3), ("b", 1), ("c", 2)]
        for algo in ALGOS:
            self.assertEqual(algo(list(data), key=lambda x: x[1], reverse=True),
                             [("a", 3), ("c", 2), ("b", 1)])

    def test_already_sorted_and_reversed(self):
        for algo in ALGOS:
            self.assertEqual(algo(list(range(50))), list(range(50)))
            self.assertEqual(algo(list(range(50, 0, -1))), list(range(1, 51)))

    def test_stability(self):
        data = [(1, "x"), (0, "a"), (1, "y"), (0, "b"), (1, "z")]
        for algo in (insertion_sort, merge_sort):
            self.assertEqual(algo(list(data), key=lambda t: t[0]),
                             [(0, "a"), (0, "b"), (1, "x"), (1, "y"), (1, "z")])

    def _records(self):
        return [
            PostalRecord("97000", "Zona Centro", "Colonia", "Mérida", "Yucatán"),
            PostalRecord("97130", "Álamos", "Colonia", "Mérida", "Yucatán"),
            PostalRecord("97000", "Ábside", "Colonia", "Mérida", "Yucatán"),
            PostalRecord("20000", "Centro", "Colonia", "Aguascalientes", "Aguascalientes"),
            PostalRecord("97300", "Centro", "Colonia", "Kanasín", "Yucatán"),
        ]

    def test_multi_key_location(self):
        for algo in ALGOS:
            out = sort_by_location(self._records(), algo)
            self.assertEqual([r.colonia for r in out],
                             ["Centro", "Centro", "Ábside", "Álamos", "Zona Centro"])
            self.assertEqual(out[0].estado, "Aguascalientes")

    def test_multi_key_desc(self):
        specs = [(lambda r: r.estado_key, True), (lambda r: r.cp, False)]
        out = multi_key_sort(self._records(), specs)
        self.assertEqual(out[-1].estado, "Aguascalientes")

    def test_record_cleaning(self):
        r = PostalRecord(1000.0, "  Col   Nueva ", None, " Mérida", "Yucatán")
        self.assertEqual(r.cp, "01000")
        self.assertEqual(r.colonia, "Col Nueva")
        self.assertEqual(r.tipo, "")


class TestTopK(unittest.TestCase):
    def test_heap_order(self):
        h = MinHeap(10)
        for v in [5, 3, 8, 1, 9, 2]:
            h.push(v)
        out = []
        while len(h):
            out.append(h.pop())
        self.assertEqual(out, [1, 2, 3, 5, 8, 9])

    def test_top_k_matches_sorted(self):
        rng = random.Random(7)
        data = [rng.randint(0, 1000) for _ in range(500)]
        for k in (1, 5, 50, 500, 800):
            self.assertEqual(top_k(data, k), sorted(data, reverse=True)[:k])

    def test_top_k_zero(self):
        self.assertEqual(len(top_k([1, 2, 3], 0)), 0)

    def test_groups(self):
        recs = [PostalRecord("1", "a", "", "M1", "E"), PostalRecord("2", "b", "", "M1", "E"),
                PostalRecord("3", "c", "", "M2", "E"), PostalRecord("4", "d", "", "M1", "E"),
                PostalRecord("5", "e", "", "M3", "E"), PostalRecord("6", "f", "", "M3", "E")]
        counts = count_by(recs, lambda r: r.municipio)
        self.assertEqual([(g.key, g.count) for g in counts], [("M1", 3), ("M2", 1), ("M3", 2)])
        top = top_k_groups(recs, 2, lambda r: r.municipio)
        self.assertEqual([(g.key, g.count) for g in top], [("M1", 3), ("M3", 2)])


if __name__ == "__main__":
    unittest.main()
