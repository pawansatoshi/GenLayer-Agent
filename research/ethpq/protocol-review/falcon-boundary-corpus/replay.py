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

class CandidateBoundaryTest(BaseTest):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reference = candidate

suite = unittest.TestSuite()
loader = unittest.TestLoader()
suite.addTests(loader.loadTestsFromTestCase(BaseTest))
suite.addTests(loader.loadTestsFromTestCase(CandidateBoundaryTest))
if suite.countTestCases() != 4:
    raise RuntimeError("Unexpected regression suite size")
result = unittest.TextTestRunner(verbosity=2).run(suite)
print("REFERENCE_SHA256", REFERENCE_SHA256)
print("CANDIDATE_SHA256", CANDIDATE_SHA256)
print("CONCRETE_REGRESSIONS_ONLY", result.wasSuccessful())
print("OFFICIAL_ACCEPTANCE", False)
raise SystemExit(0 if result.wasSuccessful() else 1)
