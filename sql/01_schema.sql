-- ============================================================================
-- PROJECT: Cooperative Credit Intelligence
-- BUILD ORDER: 01 | Database schema
-- PURPOSE: Create the seven relational tables, keys and native constraints.
-- REQUIRES: 00; connect to cooperative_credit.
-- ============================================================================

-- Cooperative Credit Intelligence
-- D-002 to D-006: structural integrity (PostgreSQL).
-- Run once in the cooperative_credit database, before the trigger script.
-- Cross-row and cross-table invariants are NOT enforced by this script alone.
-- Do not load project data until those triggers have been installed.
BEGIN;

CREATE TABLE public.branches (
    branch_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    branch_code VARCHAR(20) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    city VARCHAR(100) NOT NULL,
    state CHAR(2) NOT NULL
);

CREATE TABLE public.members (
    member_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    current_branch_id BIGINT NOT NULL REFERENCES public.branches(branch_id),
    segment VARCHAR(2) NOT NULL CHECK (segment IN ('PF', 'PJ')),
    joined_at DATE NOT NULL CHECK (isfinite(joined_at))
);

CREATE TABLE public.credit_products (
    product_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    description VARCHAR(255) NOT NULL
);

CREATE TABLE public.loans (
    loan_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id BIGINT NOT NULL REFERENCES public.members(member_id),
    product_id BIGINT NOT NULL REFERENCES public.credit_products(product_id),
    originating_branch_id BIGINT NOT NULL REFERENCES public.branches(branch_id),
    principal_amount NUMERIC(15,2) NOT NULL
        CHECK (principal_amount > 0 AND principal_amount <> 'NaN'::numeric),
    monthly_interest_rate NUMERIC(9,8) NOT NULL
        CHECK (monthly_interest_rate >= 0 AND monthly_interest_rate <> 'NaN'::numeric),
    term_months INTEGER NOT NULL CHECK (term_months > 0),
    amortization_system VARCHAR(5) NOT NULL CHECK (amortization_system IN ('SAC', 'PRICE')),
    contracted_at DATE NOT NULL CHECK (isfinite(contracted_at))
);

CREATE TABLE public.installments (
    installment_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    loan_id BIGINT NOT NULL REFERENCES public.loans(loan_id),
    installment_number INTEGER NOT NULL CHECK (installment_number > 0),
    due_date DATE NOT NULL CHECK (isfinite(due_date)),
    principal_amount NUMERIC(15,2) NOT NULL
        CHECK (principal_amount > 0 AND principal_amount <> 'NaN'::numeric),
    interest_amount NUMERIC(15,2) NOT NULL
        CHECK (interest_amount >= 0 AND interest_amount <> 'NaN'::numeric),
    UNIQUE (loan_id, installment_number)
);

-- member_id identifies the borrower whose obligations are being paid,
-- not necessarily the person who transferred the money.
-- One payment may settle installments of multiple loans of that borrower.
-- Matching borrower and installment ownership requires the subsequent triggers.
CREATE TABLE public.payments (
    payment_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    member_id BIGINT NOT NULL REFERENCES public.members(member_id),
    paid_at DATE NOT NULL CHECK (isfinite(paid_at)),
    amount NUMERIC(15,2) NOT NULL
        CHECK (amount > 0 AND amount <> 'NaN'::numeric)
);

CREATE TABLE public.payment_allocations (
    payment_id BIGINT NOT NULL REFERENCES public.payments(payment_id),
    installment_id BIGINT NOT NULL REFERENCES public.installments(installment_id),
    amount NUMERIC(15,2) NOT NULL
        CHECK (amount > 0 AND amount <> 'NaN'::numeric),
    PRIMARY KEY (payment_id, installment_id)
);

-- Default foreign-key deletion behavior (NO ACTION) deliberately avoids
-- cascading deletion of financial records.
-- Additional indexes are subject to D-007 empirical evaluation.
COMMIT;
