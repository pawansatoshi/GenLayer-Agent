"""Isolated official checker adapter; internal proof rules remain unmodified."""
import hashlib
import json
import os
import time
import subprocess
import sys
from pathlib import Path
from ratchet import evm_gas,evm_miter

PIN="2721681181c33ead8a4f251b5c167d7055a16a0c"
ALLOWED={"ethdilithium-bitunpack-evm","leanpcs-gf128-mulfield-coset8-evm","mldsa-unpackz256-packed-evm","ethfalcon-normalize512-evm"}


def main():
    req=json.loads(Path("/input/request.json").read_text())
    target=req["target"]
    if target not in ALLOWED or req["frontier"]["target"]!=target:
        raise ValueError("Unexpected target")
    source_sha=hashlib.sha256(req["source"].encode()).hexdigest()
    if source_sha!=req["source_sha256"]:
        raise ValueError("Source changed")
    report={"target":target,"source_sha256":source_sha,"checker_revision":PIN,"outcome":"local_failed"}
    stage="compile"
    try:
        with Path(os.environ["RATCHET_SOLC"]).open("rb") as binary:
            report["compiler_binary_sha256"]=hashlib.file_digest(binary,"sha256").hexdigest()
        cfg=evm_miter.load_target(target)
        code=evm_miter.compile_source(req["source"],req["compiler"])
        digest=hashlib.sha256(code).hexdigest()
        limits=evm_miter.target_limits(cfg["target"])
        stage="differential"
        with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
            evm_miter.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,limits)
            ref,gas=evm_miter.measure_gas(cfg,code,anvil)
        cutoff=req["frontier"]["cutoff"]
        cap=cfg["target"].get("max_codesize")
        report.update({"candidate_gas":gas,"reference_gas":ref,"runtime_bytes":len(code),
                       "bytecode_sha256":digest,"frontier_cutoff":cutoff,"target_byte_limit":cap,
                       "corpus_cases":len(cfg["valid"])+len(cfg["behavior"])})
        if gas>cutoff or (cap is not None and len(code)>cap):
            report["outcome"]="screened_out"
            report["failure"]="bytecode_limit" if cap is not None and len(code)>cap else "gas_above_frontier"
        else:
            candidate={"format":"evm-equivalence-v1","target":target,"source":req["source"],
                       "compiler":req["compiler"],"bytecode":"0x"+code.hex()}
            path=Path("/tmp/candidate.json")
            path.write_text(json.dumps(candidate,sort_keys=True))
            stage="official_verifier"
            started=time.monotonic()
            try:
                done=subprocess.run([sys.executable,"-B","-m","ratchet.run","evm-equivalence-v1",str(path)],
                    capture_output=True,text=True,timeout=90,check=False)
                verdict=json.loads(done.stdout)
                report["verdict"]=verdict
                report["verifier_exit"]=done.returncode
                report["outcome"]="proof_ready" if done.returncode==0 and verdict.get("result")=="pass" else "proof_failed"
                if report["outcome"]=="proof_ready":
                    report["artifact"]=candidate
            except subprocess.TimeoutExpired:
                report["outcome"]="proof_timeout"
                report["failure"]="solver_timeout"
            finally:
                report["verifier_ms"]=round((time.monotonic()-started)*1000)
    except (ValueError,RuntimeError,KeyError,OSError,subprocess.SubprocessError) as error:
        report["error_type"]=type(error).__name__
        report["failure"]=stage+"_error"
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    main()
