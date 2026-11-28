import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from models import PostalRecord
from graph import build_graph


def recs():
    data = [
        ("97000", "Centro", "Mérida", "Yucatán"),
        ("97010", "Norte", "Mérida", "Yucatán"),
        ("97020", "Sur", "Mérida", "Yucatán"),
        ("97300", "Kanasín", "Kanasín", "Yucatán"),
        ("77000", "Chetumal", "Othón P. Blanco", "Quintana Roo"),
        ("97000", "Otra colonia", "Mérida", "Yucatán"),
    ]
    return [PostalRecord(cp, c, "Colonia", m, e) for cp, c, m, e in data]


class TestGraph(unittest.TestCase):
    def setUp(self):
        self.g = build_graph(recs(), k=2)

    def test_nodes_unique_sorted(self):
        self.assertEqual(self.g.cps, ["77000", "97000", "97010", "97020", "97300"])

    def test_find(self):
        self.assertEqual(self.g.find("97010"), 2)
        self.assertEqual(self.g.find("00000"), -1)

    def test_bfs_hops(self):
        out = dict(self.g.bfs_n_hops("97000", 1))
        self.assertEqual(out["97000"], 0)
        self.assertIn("97010", out)
        self.assertIn("97020", out)
        self.assertIn("77000", out)
        self.assertNotIn("97300", out)
        self.assertIn("97300", dict(self.g.bfs_n_hops("97000", 2)))

    def test_bfs_matches_bruteforce(self):
        for n in (0, 1, 2, 3):
            a = sorted(self.g.bfs_n_hops("97010", n))
            b = sorted(self.g.bfs_n_hops_bruteforce("97010", n))
            self.assertEqual(a, b)

    def test_shortest_path(self):
        res = self.g.shortest_path("97000", "97020")
        self.assertEqual(res.path[0], "97000")
        self.assertEqual(res.path[-1], "97020")
        self.assertAlmostEqual(res.distance, 1.2, places=5)  # 1 + 20/100 directo; via 97010 cuesta 2.2

    def test_shortest_path_cross_state_costs_more(self):
        a = self.g.shortest_path("97000", "97020").distance
        b = self.g.shortest_path("97000", "77000").distance
        self.assertGreater(b, a)

    def test_missing_node(self):
        self.assertIsNone(self.g.shortest_path("97000", "00000"))
        self.assertEqual(self.g.bfs_n_hops("00000", 2), [])


if __name__ == "__main__":
    unittest.main()
