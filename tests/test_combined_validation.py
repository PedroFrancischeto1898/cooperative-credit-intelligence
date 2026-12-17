import unittest

from src.compare_validation import COMBINED_NAMES, scripts
from src.profile_diagnostics import CHECK_NAMES, validation_queries


class CombinedValidationTests(unittest.TestCase):
    def test_only_schedule_and_due_date_change(self):
        source = scripts()
        reference = validation_queries(source["reference"], CHECK_NAMES)
        combined = validation_queries(source["combined"], COMBINED_NAMES)
        self.assertEqual(tuple(combined), COMBINED_NAMES)
        for name in COMBINED_NAMES[1:]:
            self.assertEqual(reference[name], combined[name])
        expected = reference["loan_schedule"].replace(
            "GROUP BY l.loan_id, l.term_months, l.principal_amount",
            "GROUP BY l.loan_id, l.term_months, l.principal_amount, l.contracted_at"
        ).replace("OR max(i.installment_number) IS DISTINCT FROM l.term_months",
                  "OR max(i.installment_number) IS DISTINCT FROM l.term_months\n"
                  "       OR min(i.due_date) < l.contracted_at")
        self.assertEqual(combined["loan_schedule_and_due_date"], expected)


if __name__ == "__main__":
    unittest.main()
