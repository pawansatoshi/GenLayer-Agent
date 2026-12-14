"""Concrete-only cross-review of eser07's Falcon corpus (no proof tactic)."""
import hashlib
import importlib.util
from pathlib import Path
import unittest

from ratchet import evm_miter

TARGET = "ethfalcon-normalize512-evm"
REFERENCE_SHA256 = "ee5bf43e8be8b0cb35d748a9b9d5fe4d48fdf477afb30b81e9d52209a3d945ef"
CANDIDATE_SHA256 = "b7a4c50d224a30eeef5d3a55336e3acb2f65efca65f0594fcdacaa96bb3090d0"
COMPILER = dict(language="Yul", optimize=False, optimize_runs=200, via_ir=False)

# Test file is the reviewed, unmodified tests-only diff by eser07:
# https://github.com/MuncleUscles/pnp.fun/issues/280#issuecomment-7679280565
spec = importlib.util.spec_from_file_location(
    "shared_falcon_corpus", "/trusted/tests/test_falcon_boundary_corpus.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
BaseTest = module.FalconNormalize512BoundaryTest

reference = evm_miter.load_target(TARGET)["reference"]
if hashlib.sha256(reference).hexdigest() != REFERENCE_SHA256:
    raise RuntimeError("Reference hash mismatch")
candidate = evm_miter.compile_source(Path("/research/diagonals.yul").read_text(), COMPILER)
if len(candidate) != 893 or hashlib.sha256(candidate).hexdigest() != CANDIDATE_SHA256:
    raise RuntimeError("Candidate identity mismatch")


class ReferenceBoundaryTest(BaseTest):
    """Count distinct, completed calls without changing the shared test file."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.reference != reference:
            raise RuntimeError("Unexpected test runtime")
        cls.completed = []

    def _expect(self, s1, s2, hashed, result):
        super()._expect(s1, s2, hashed, result)
        # Use the patch's actual packing for uniqueness, not method/subtest counts.
        payload = b"".join(module._pack(row) for row in (s1, s2, hashed))
        self.completed.append((hashlib.sha256(payload).digest(), result))


class CandidateBoundaryTest(ReferenceBoundaryTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reference = candidate

suite = unittest.TestSuite()
loader = unittest.TestLoader()
suite.addTests(loader.loadTestsFromTestCase(ReferenceBoundaryTest))
suite.addTests(loader.loadTestsFromTestCase(CandidateBoundaryTest))
if suite.countTestCases() != 4:
    raise RuntimeError("Unexpected regression suite size")
result = unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.testsRun != 4 or result.skipped or result.expectedFailures:
    raise SystemExit("Shared boundary suite incomplete or failed")
done = ReferenceBoundaryTest.completed
if (len(done) != 10 or len({digest for digest, _ in done}) != 10
        or CandidateBoundaryTest.completed != done):
    raise SystemExit("Shared concrete coverage changed")
print("CONCRETE_CALLS", "reference", len(done), "candidate", len(CandidateBoundaryTest.completed))
print("REFERENCE_SHA256", REFERENCE_SHA256)
print("CANDIDATE_SHA256", CANDIDATE_SHA256)
print("CONCRETE_REGRESSIONS_ONLY", result.wasSuccessful())
print("OFFICIAL_ACCEPTANCE", False)
