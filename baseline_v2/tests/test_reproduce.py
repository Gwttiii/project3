import math
import unittest
from datetime import date

from reproduce import compare, drawdown, factors, hac, measures, portfolios, summary, verify_inputs


class MetricsTests(unittest.TestCase):
    def test_first_session_cost_and_unrecovered_drawdown(self):
        result = drawdown(["base", "one", "two"], [1, .95, .8])
        self.assertEqual((result["peak"], result["trough"], result["recovered"]), ("base", "two", ""))
        self.assertAlmostEqual(result["mdd"], .2)

    def test_recovery_and_ties(self):
        result = drawdown(list(range(6)), [1, 1.5, 1.5, 1, 1.5, 1])
        self.assertEqual((result["peak"], result["trough"], result["recovered"]), (1, 3, 4))

    def test_actual_calendar_annualization(self):
        dates = [date(2020, 1, 1), date(2022, 1, 1), date(2024, 1, 1)]
        self.assertAlmostEqual(measures(dates, [2, 2.3, 2 * 1.1**4])["annual"], .1)

    def test_bad_nav(self):
        for bad in [0, -1, math.nan, math.inf]:
            with self.assertRaises(ValueError):
                drawdown(["x", "y"], [1, bad])

    def test_hac(self):
        self.assertEqual(hac([5, 5, 5, 5]), 0)
        self.assertAlmostEqual(hac([-1, 1]), .5)


class IntegrationTests(unittest.TestCase):
    def test_files(self):
        verify_inputs()

    def test_portfolios(self):
        values = portfolios()
        compare(values, "portfolio_reference.csv", ["scenario", "strategy", "period"])
        self.assertEqual(len(values), 375)
        result = summary(values)
        self.assertEqual((result["branches"], result["smaller_drawdown"], result["higher_return"],
                          result["better_both"]), (12, 12, 6, 6))

    def test_factors(self):
        values = factors()
        compare(values, "factor_reference.csv", ["outcome", "factor", "scenario", "period"])
        self.assertEqual(len(values), 648)


if __name__ == "__main__":
    unittest.main()
