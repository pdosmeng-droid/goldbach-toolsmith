"""黑段尺：小例子必须能手工核对。"""
import unittest

from gbtk import blackrun

if blackrun.np is None:  # pragma: no cover
    raise unittest.SkipTest("numpy not installed")


class MaskTest(unittest.TestCase):
    def test_zero_and_one_are_black(self):
        mask, _ = blackrun.sieve_mask(30, 5)
        self.assertTrue(mask[0])
        self.assertTrue(mask[1])
        self.assertFalse(mask[7])


class LongestRunTest(unittest.TestCase):
    def test_n6_y3_is_fully_black_yet_has_a_pair(self):
        """N=6、y=3：窗口整个是黑的，但 3+3 成立——黑不等于没有素数对。"""
        mask, _ = blackrun.sieve_mask(10, 3)
        longest, white = blackrun.longest_black_run(mask, 6, 3)
        self.assertEqual(white, 0)
        self.assertEqual(longest, 1)

    def test_n10_y3_has_one_white_between_two_black_runs(self):
        mask, _ = blackrun.sieve_mask(10, 3)
        longest, white = blackrun.longest_black_run(mask, 10, 3)
        self.assertEqual(white, 1)
        self.assertEqual(longest, 2)

    def test_window_that_collapses_returns_empty(self):
        mask, _ = blackrun.sieve_mask(10, 3)
        self.assertEqual(blackrun.longest_black_run(mask, 6, 3), (1, 0))
        self.assertEqual(blackrun.longest_black_run(mask, 6, 4), (0, 0))


class SampleTest(unittest.TestCase):
    def test_samples_are_even_and_inside_range(self):
        xs = blackrun.geometric_samples(1000, 100_000, 12)
        self.assertEqual(len(xs), len(set(xs)))
        self.assertTrue(all(x % 2 == 0 for x in xs))
        self.assertTrue(all(1000 <= x <= 100_000 for x in xs))
        self.assertEqual(xs, sorted(xs))

    def test_scan_skips_windows_that_are_too_short(self):
        rows = blackrun.scan(1000, [1500, 5000])
        self.assertEqual([r["n"] for r in rows], [5000])

    def test_ratio_never_exceeds_window_length(self):
        rows = blackrun.scan(100, [10_000, 20_000])
        for r in rows:
            self.assertLessEqual(r["black_run"], r["n"] - 2 * r["y"] + 1)


if __name__ == "__main__":
    unittest.main()
