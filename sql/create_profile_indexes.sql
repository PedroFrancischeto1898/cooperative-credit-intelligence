-- Reproduce the five additional indexes used in the scale experiments.
-- Optional, run once after 01_schema.sql; does not change financial rules.
-- Individual benefit has not been established for every analytical workload.
BEGIN;
CREATE INDEX bench_loans_member ON public.loans (member_id);
CREATE INDEX bench_loans_branch_date ON public.loans (originating_branch_id, contracted_at);
CREATE INDEX bench_installments_due ON public.installments (due_date);
CREATE INDEX bench_payments_date ON public.payments (paid_at);
CREATE INDEX bench_allocations_installment ON public.payment_allocations (installment_id);
COMMIT;
