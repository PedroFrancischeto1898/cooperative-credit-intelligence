"""Deterministic contractual SAC and Price schedules, independent of persistence."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP, localcontext

CENT = Decimal("0.01")
RATE_UNIT = Decimal("0.00000001")
MAX_MONEY = Decimal("9999999999999.99")


@dataclass(frozen=True)
class Installment:
    number: int
    principal: Decimal
    interest: Decimal
    balance: Decimal

    @property
    def payment(self):
        return self.principal + self.interest


def money(value):
    return value.quantize(CENT, rounding=ROUND_HALF_UP)


def schedule(principal: Decimal, rate: Decimal, months: int, system: str):
    """Rate is a monthly fraction. Reject inputs not representable by the schema."""
    if not isinstance(principal, Decimal) or not isinstance(rate, Decimal):
        raise TypeError("principal and rate must be Decimal")
    if not principal.is_finite() or not rate.is_finite():
        raise ValueError("Non-finite input")
    if type(months) is not int or not 1 <= months <= 2147483647:
        raise ValueError("Invalid term")
    if system not in ("SAC", "PRICE"):
        raise ValueError("Unknown amortization system")
    with localcontext() as ctx:
        ctx.prec = 28
        if not CENT <= principal <= MAX_MONEY or principal != money(principal):
            raise ValueError("Invalid monetary principal")
        if not 0 <= rate < 10 or rate != rate.quantize(RATE_UNIT):
            raise ValueError("Invalid monthly rate")
        if principal < CENT * months:
            raise ValueError("Insufficient principal for positive cent amortizations")
        # Practical computational bound for this portfolio generator, not a bank rule.
        if months > 1200:
            raise ValueError("Term exceeds supported generator limit (1200 months)")
        constant_amort = money(principal / months)
        if system == "PRICE" and rate:
            fixed_payment = money(principal * rate / (1 - (1 + rate) ** (-months)))
        else:
            fixed_payment = constant_amort
        balance = principal
        rows = []
        for number in range(1, months + 1):
            interest = money(balance * rate)
            if number == months:
                amort = balance
            elif system == "SAC":
                amort = constant_amort
            else:
                amort = fixed_payment - interest
            if amort <= 0 or amort > balance or (number < months and amort == balance):
                raise ValueError("Schedule infeasible at cent precision")
            if interest > MAX_MONEY:
                raise ValueError("Interest exceeds storage capacity")
            balance -= amort
            rows.append(Installment(number, amort, interest, balance))
        return tuple(rows)


def present_value(rows, rate):
    with localcontext() as ctx:
        ctx.prec = 28
        return sum((row.payment / (1 + rate) ** row.number for row in rows), Decimal(0))


def present_value_error_bound(rows, rate):
    """Each rounded interest differs by at most half a cent from balance*rate.
    Discounting the recurrence telescopes, since the final balance is zero.
    Add a small relative allowance for finite Decimal evaluation.
    """
    with localcontext() as ctx:
        ctx.prec = 28
        bound = sum((CENT / 2 / (1 + rate) ** row.number for row in rows), Decimal(0))
        return bound + sum((row.principal for row in rows), Decimal(0)) * Decimal("1e-23")
