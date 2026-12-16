from decimal import Decimal as D
import unittest

from src.amortization import schedule, present_value, present_value_error_bound


class AmortizationTests(unittest.TestCase):
    def check_schedule(self, principal, rate, months, system):
        rows = schedule(principal, rate, months, system)
        self.assertEqual(len(rows), months)
        self.assertEqual([r.number for r in rows], list(range(1, months + 1)))
        self.assertEqual(sum(r.principal for r in rows), principal)
        self.assertEqual(rows[-1].balance, D("0"))
        balance = principal
        for r in rows:
            self.assertGreater(r.principal, 0)
            self.assertGreaterEqual(r.interest, 0)
            self.assertEqual(r.principal, r.principal.quantize(D(".01")))
            self.assertEqual(r.interest, r.interest.quantize(D(".01")))
            self.assertLessEqual(abs(r.interest - balance * rate), D(".005"))
            balance -= r.principal
            self.assertEqual(r.balance, balance)
        self.assertLessEqual(abs(present_value(rows, rate) - principal),
                             present_value_error_bound(rows, rate))
        return rows

    def test_sac_reference(self):
        rows = self.check_schedule(D("12000"), D(".02"), 6, "SAC")
        self.assertEqual([r.payment for r in rows],
                         list(map(D, ["2240","2200","2160","2120","2080","2040"])))

    def test_price_reference(self):
        rows = self.check_schedule(D("6000"), D(".02"), 6, "PRICE")
        self.assertEqual(rows[0].payment, D("1071.15"))
        self.assertTrue(all(r.payment == rows[0].payment for r in rows[:-1]))
        self.assertEqual(rows[0].interest, D("120.00"))
        self.assertEqual(rows[0].principal, D("951.15"))

    def test_rounding_residue(self):
        rows = self.check_schedule(D("1000"), D("0"), 3, "SAC")
        self.assertEqual([r.principal for r in rows], list(map(D, ["333.33","333.33","333.34"])))

    def test_zero_rate(self):
        for system in ("SAC", "PRICE"):
            with self.subTest(system=system):
                rows = self.check_schedule(D("1000"), D("0"), 3, system)
                self.assertTrue(all(r.interest == 0 for r in rows))

    def test_matrix(self):
        for system in ("SAC", "PRICE"):
            for principal in map(D, ["1000.01", "12345.67", "500000"]):
                for rate in map(D, ["0", ".00000001", ".015", ".035"]):
                    for months in (1, 6, 12, 60):
                        with self.subTest(system=system, principal=principal, rate=rate, months=months):
                            self.check_schedule(principal, rate, months, system)

    def test_invalid_inputs(self):
        for args in [
            (D("0"), D(".02"), 6, "SAC"),
            (D("100"), D("-.01"), 6, "PRICE"),
            (D("100"), D("0"), 0, "SAC"),
            (D("100"), D("0"), 6, "OTHER"),
            (D("0.02"), D("0"), 3, "SAC"),
            (D("1.001"), D("0"), 1, "SAC"),
            (D("100"), D(".000000001"), 1, "PRICE"),
            (D("NaN"), D("0"), 1, "SAC"),
            (D("100"), D("Infinity"), 1, "PRICE"),
        ]:
            with self.subTest(args=args), self.assertRaises(ValueError):
                schedule(*args)


if __name__ == "__main__":
    unittest.main()
