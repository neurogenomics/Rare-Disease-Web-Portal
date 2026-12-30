"""Run with the scientific Python environment used to produce the sensitivity table."""
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


class PermutationTest(unittest.TestCase):
    def test_maximum_over_cells_uses_same_sample_for_each_population(self):
        import numpy as np
        from audit_atlas_gain import size_null
        x = np.array([[1., 7.], [3., 2.], [5., -2.], [4., 3.]])
        sizes = np.array([1, 2, 4])
        rng = np.random.default_rng(42)
        expected = []
        for _ in range(30):
            order = rng.permutation(len(x))
            expected.append([x[order[:n]].sum(axis=0).max() for n in sizes])
        np.testing.assert_allclose(size_null(x, sizes, 30, 42), expected)
