import unittest
from src.generate_data import generate
from src.stream_load import catalog_branches, iter_batches


def materialize(seed, n, size):
    members, loans, installments, payments = [], [], [], []
    for m, l, i, p in iter_batches(seed, n, size):
        mo, lo, io = len(members), len(loans), len(installments)
        members.extend(m)
        loans.extend((member + mo, *rest) for member, *rest in l)
        installments.extend((loan + lo, *rest) for loan, *rest in i)
        payments.extend((member + mo, paid, tuple((idx + io, amount) for idx, amount in alloc))
                        for member, paid, alloc in p)
    return catalog_branches(), tuple(members), tuple(loans), tuple(installments), tuple(payments)


class StreamGeneratorTests(unittest.TestCase):
    def test_exact_equivalence(self):
        for seed in (0, 42, 97):
            reference = generate(seed, 103)
            for size in (1, 7, 32, 100, 1000):
                with self.subTest(seed=seed, batch_size=size):
                    self.assertEqual(materialize(seed, 103, size), reference)

    def test_batch_bound_and_tail(self):
        self.assertEqual([len(b[0]) for b in iter_batches(42, 103, 20)], [20]*5+[3])

    def test_invalid_sizes(self):
        with self.assertRaises(ValueError):
            next(iter_batches(42, 100, 0))


if __name__ == "__main__":
    unittest.main()
