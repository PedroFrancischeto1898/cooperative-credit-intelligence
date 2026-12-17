import unittest

from src.compare_validation import COMBINED_NAMES, scripts
from src.profile_diagnostics import CHECK_NAMES, validation_queries
from src.validation_variants import variant, validate
from src.stream_load import _load_batches
from unittest.mock import Mock


class CombinedValidationTests(unittest.TestCase):
    def test_variant_dispatch(self):
        conn = Mock()
        for name, source in scripts().items():
            validate(conn, name)
            conn.execute.assert_called_with(source)
        self.assertEqual(variant("combined")[1], COMBINED_NAMES)

    def test_unknown_variant_before_database_access(self):
        conn = Mock()
        with self.assertRaises(ValueError):
            _load_batches(conn, (), validator="unknown")
        self.assertEqual(conn.mock_calls, [])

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
