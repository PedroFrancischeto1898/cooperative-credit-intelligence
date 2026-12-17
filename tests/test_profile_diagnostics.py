import unittest

from src.generate_data import VALIDATION_SQL
from src.profile_diagnostics import CHECK_NAMES, validation_queries


class ValidationQueriesTests(unittest.TestCase):
    def test_extract_current_sql(self):
        queries = validation_queries(VALIDATION_SQL.read_text(encoding="utf-8"))
        self.assertEqual(tuple(queries), CHECK_NAMES)
        for query in queries.values():
            self.assertTrue(query.startswith("SELECT "))
            self.assertTrue(query.endswith("LIMIT 1"))
            self.assertNotIn("INTO bad", query)
        self.assertIn("count(i.installment_id)", queries["loan_schedule"])
        self.assertIn("i.due_date < l.contracted_at", queries["due_date"])
        self.assertIn("coalesce(sum(a.amount), 0) <> p.amount", queries["payment_total"])
        self.assertIn("sum(a.amount) > i.principal_amount + i.interest_amount",
                      queries["installment_overpayment"])
        self.assertIn("p.member_id <> l.member_id OR p.paid_at < l.contracted_at",
                      queries["payment_borrower_date"])

    def test_reject_unknown_layout(self):
        with self.assertRaises(ValueError):
            validation_queries("SELECT 1;")


if __name__ == "__main__":
    unittest.main()
