import hashlib
import unittest
from unittest.mock import patch

from research.ethpq import coset_certificate as proof


def radix_fixture():
    def mask(bits):
        return hex(sum(1 << bit for bit in bits))

    lines = ['let b := shr(64, B)']
    for residue in range(4):
        lines.append(f'let a{residue} := and(a, {mask(range(residue, 60, 4))})')
        lines.append(f'let b{residue} := and(b, {mask(bit for bit in proof.PACKED if bit % 4 == residue)})')
    for residue in range(4):
        a, b, c, d = (f'mul(a{i}, b{(residue - i) % 4})' for i in range(4))
        group = f'and(xor(xor({a}, {b}), xor({c}, {d})), {mask(range(residue, 256, 4))})'
        lines.append(f'acc := {group}' if residue == 0 else f'acc := xor(acc, {group})')
    for bit in range(60, 64):
        lines.append(f'acc := xor(acc, and(shl({bit}, b), sub(0, and(shr({bit}, a), 1))))')
    return lines


class CosetCertificateTests(unittest.TestCase):
    def test_exact_two_lane_product_and_degree_limit(self):
        polynomial, coefficient = proof.candidate_polynomial(radix_fixture())
        expected = {(a, b + lane, a + b + lane) for lane in (0, 128) for a in range(64) for b in range(64)}
        self.assertEqual(polynomial, expected)
        self.assertEqual(coefficient, 15)
        self.assertEqual(max(out for _, _, out in polynomial), 254)

    def test_rejects_extra_coefficient_bit_even_when_all_required_bits_are_present(self):
        kernel = radix_fixture()
        old_mask = sum(1 << bit for bit in range(0, 256, 4))
        extra_bit = (old_mask ^ (1 << 252)) | 2
        kernel[9] = kernel[9].replace(hex(old_mask), hex(extra_bit))
        with self.assertRaisesRegex(ValueError, 'selects a carry bit'):
            proof.candidate_polynomial(kernel)

    def test_binds_both_source_and_runtime_and_shared_caller_context(self):
        source = 'function pcl(a, B) -> acc {\n body \n}\n caller()'
        artifact = {'source': source, 'bytecode': '0x10', 'target': proof.TARGET,
                    'format': 'evm-equivalence-v1', 'compiler': proof.COMPILER}
        hashes = hashlib.sha256(source.encode()).hexdigest(), hashlib.sha256(b'\x10').hexdigest()
        with patch.object(proof, 'CONTEXT', hashlib.sha256(b'caller()').hexdigest()):
            self.assertEqual(proof.bind(artifact, hashes), ('body',))
            for changed in ({'bytecode': '0x11'}, {'source': source + ' changed'}, {'target': 'another'}):
                with self.subTest(changed=changed), self.assertRaises(ValueError):
                    proof.bind({**artifact, **changed}, hashes)
        with self.assertRaisesRegex(ValueError, 'caller context changed'):
            proof.bind(artifact, hashes)
