import unittest

from mskip.breaks import agreed, compare, tidy


class Breaks(unittest.TestCase):
    def test_tidy_joins_and_stays_inside(self):
        self.assertEqual(tidy([[50, 70], [-5, 10], [60, 80], [95, 120], [30, 30]], 100), [[0, 10], [50, 80], [95, 100]])

    def test_agreed(self):
        a, b, c = [[0, 10], [20, 30]], [[5, 25]], [[10, 20], [28, 40]]
        self.assertEqual(agreed([a, b, c], 1), [[0, 40]])
        self.assertEqual(agreed([a, b, c], 2), [[5, 25], [28, 30]])
        self.assertEqual(agreed([a, b, c], 3), [])
        self.assertEqual(agreed([[], []], 1), [])

    def test_compare(self):
        self.assertEqual(compare([[10, 40], [90, 95]], [[0, 30]]), (10, 15))
        self.assertEqual(compare([], [[0, 30]]), (30, 0))
        self.assertEqual(compare([[0, 30]], [[0, 30]]), (0, 0))
