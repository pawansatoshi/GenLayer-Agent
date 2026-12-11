import unittest

from research.ethpq import coset_radix16_carry as kernel


class Radix16CarryTests(unittest.TestCase):
    def test_complete_coefficient_geometry(self):
        result = kernel.certificate()
        self.assertEqual(result['monomials'], 8192)
        self.assertEqual(result['saturated_carry_parity_indices'], [16, 17])
        self.assertFalse(result['official_evm_equivalence'])

    def test_differential_basis_saturation_and_random(self):
        self.assertEqual(kernel.differential(), 12992)

    def test_uncorrected_full_product_is_not_equivalent(self):
        a, b = kernel.M64, kernel.LANES
        uncorrected = 0
        for r in range(4):
            for s in range(4):
                uncorrected ^= ((a & kernel.MASKS[r]) *
                                (b & (kernel.MASKS[s] | kernel.MASKS[s] << 128))) & kernel.PARITY[(r+s)%4]
        self.assertNotEqual(uncorrected, kernel.reference(a,b))
        self.assertEqual(kernel.evaluate(a,b), kernel.reference(a,b))

    def test_rejects_out_of_domain_and_emits_caller_interface(self):
        for a,b in ((1<<64,0),(0,1<<64),(0,-1),(-1,0)):
            with self.subTest(a=a,b=b), self.assertRaises(ValueError):
                kernel.evaluate(a,b)
        source = kernel.yul_source()
        self.assertTrue(source.startswith('function pcl(a, B) -> acc {\n'))
        self.assertEqual(source.count('mul('), 16)
        self.assertIn('shl(68, flags)', source)

    def test_packed_nibble_geometry_and_differential(self):
        result = kernel.packed_nibble_certificate()
        self.assertEqual(result['monomials'], 8192)
        self.assertEqual(result['max_main_coefficient'], 15)
        self.assertFalse(result['official_evm_equivalence'])
        self.assertEqual(kernel.differential(kernel.packed_nibble_evaluate), 12992)

    def test_packed_nibble_source_and_domain(self):
        source = kernel.packed_nibble_source()
        self.assertEqual(source.count('mul('), 20)
        self.assertIn('let low := and(a, 15)', source)
        self.assertEqual(kernel.packed_nibble_evaluate(15, kernel.LANES),
                         kernel.reference(15, kernel.LANES))
        with self.assertRaises(ValueError):
            kernel.packed_nibble_evaluate(0, 1 << 64)


if __name__ == '__main__':
    unittest.main()
