"""Explicit, fixed SQL variants for the experimental stream loader."""
from src.generate_data import VALIDATION_SQL

COMBINED_SQL = VALIDATION_SQL.with_name("validate_bulk_combined.sql")
REFERENCE_NAMES = (
    "loan_schedule", "due_date", "payment_total",
    "installment_overpayment", "payment_borrower_date",
)
COMBINED_NAMES = (
    "loan_schedule_and_due_date", "payment_total",
    "installment_overpayment", "payment_borrower_date",
)
VARIANTS = {
    "reference": (VALIDATION_SQL, REFERENCE_NAMES),
    "combined": (COMBINED_SQL, COMBINED_NAMES),
}


def variant(name):
    try:
        return VARIANTS[name]
    except KeyError:
        raise ValueError(f"Unknown validation variant: {name}") from None


def validate(conn, name):
    path, _ = variant(name)
    conn.execute(path.read_text(encoding="utf-8"))
