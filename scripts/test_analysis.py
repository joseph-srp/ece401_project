import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_analysis import RatePair, poisson_vector, rank_group, score_distribution


class AnalysisTests(unittest.TestCase):
    def test_poisson_tail_and_probability_sum(self):
        vector = poisson_vector(2.25)
        self.assertLess(abs(1.0 - vector.sum()), 1e-8)
        result = score_distribution(RatePair(1.7, 1.1))
        self.assertAlmostEqual(result["p_home_win"] + result["p_draw"] + result["p_away_win"], 1.0, places=12)

    def test_head_to_head_precedes_overall_goal_difference(self):
        teams = ["A", "B", "C", "D"]
        scores = {
            ("A", "B"): (0, 1), ("A", "C"): (4, 0), ("A", "D"): (1, 0),
            ("B", "C"): (1, 0), ("B", "D"): (0, 3), ("C", "D"): (1, 0),
        }
        order, _table, _fallback = rank_group(teams, scores, np.random.default_rng(1))
        self.assertLess(order.index("B"), order.index("A"))

    def test_head_to_head_breaks_equal_overall_record(self):
        teams = ["A", "B", "C", "D"]
        scores = {
            ("A", "B"): (1, 0), ("A", "C"): (0, 1), ("A", "D"): (1, 0),
            ("B", "C"): (1, 0), ("B", "D"): (1, 0), ("C", "D"): (0, 1),
        }
        order, _table, _fallback = rank_group(teams, scores, np.random.default_rng(2))
        self.assertLess(order.index("A"), order.index("B"))

    def test_overall_goal_difference_breaks_unresolved_head_to_head_tie(self):
        teams = ["A", "B", "C", "D"]
        scores = {
            ("A", "B"): (0, 0), ("A", "C"): (4, 0), ("A", "D"): (0, 1),
            ("B", "C"): (1, 0), ("B", "D"): (0, 1), ("C", "D"): (1, 0),
        }
        order, _table, _fallback = rank_group(teams, scores, np.random.default_rng(4))
        self.assertLess(order.index("A"), order.index("B"))

    def test_head_to_head_is_reapplied_to_remaining_subset(self):
        teams = ["A", "B", "C", "D"]
        scores = {
            ("A", "B"): (1, 0), ("B", "C"): (2, 0), ("C", "D"): (3, 0),
            ("D", "A"): (4, 0), ("A", "C"): (0, 0), ("B", "D"): (1, 1),
        }
        order, _table, fallback = rank_group(teams, scores, np.random.default_rng(5))
        self.assertEqual(order, ["D", "B", "C", "A"])
        self.assertFalse(fallback)

    def test_residual_tie_uses_seeded_fallback(self):
        teams = ["A", "B", "C", "D"]
        scores = {
            ("A", "B"): (0, 0), ("A", "C"): (0, 0), ("A", "D"): (0, 0),
            ("B", "C"): (0, 0), ("B", "D"): (0, 0), ("C", "D"): (0, 0),
        }
        order1, _table, fallback1 = rank_group(teams, scores, np.random.default_rng(3))
        order2, _table, fallback2 = rank_group(teams, scores, np.random.default_rng(3))
        self.assertTrue(fallback1 and fallback2)
        self.assertEqual(order1, order2)


if __name__ == "__main__":
    unittest.main()
