"""Isolated official checker adapter; internal proof rules remain unmodified."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from ratchet import evm_gas,evm_miter

PIN="d650601451e51ac9cd04687b176544531d5d32d5"
ALLOWED={"leanpcs-gf128-mulfield-coset8-evm","mldsa-unpackz256-packed-evm","ethfalcon-normalize512-evm"}


def memory_events():
    try:
        return {k:int(v) for k,v in (line.split() for line in Path("/sys/fs/cgroup/memory.events").read_text().splitlines())}
    except (OSError,ValueError):
        return {}


def peak_memory():
    try:
        return int(Path("/sys/fs/cgroup/memory.peak").read_text())
    except (OSError,ValueError):
        return None


def main():
    req=json.loads(Path("/input/request.json").read_text())
    proof_seconds=req.get("proof_seconds",90)
    if proof_seconds not in (90,1200,1500):
        raise ValueError("Unsupported proof time budget")
    target=req["target"]
    if target not in ALLOWED or req["frontier"]["target"]!=target:
        raise ValueError("Unexpected target")
    source_sha=hashlib.sha256(req["source"].encode()).hexdigest()
    if source_sha!=req["source_sha256"]:
        raise ValueError("Source changed")
    report={"target":target,"source_sha256":source_sha,"checker_revision":PIN,"outcome":"local_failed"}
    try:
        report["stage"]="load_target"
        cfg=evm_miter.load_target(target)
        report["stage"]="compile_source"
        code=evm_miter.compile_source(req["source"],req["compiler"])
        digest=hashlib.sha256(code).hexdigest()
        expected=req.get("expected_bytecode_sha256")
        if expected is not None and digest!=expected:
            raise ValueError("Compiled bytecode differs from screened candidate")
        limits=evm_miter.target_limits(cfg["target"])
        with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
            report["stage"]="corpus_precheck"
            evm_miter.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,limits)
            report["stage"]="gas_measurement"
            ref,gas=evm_miter.measure_gas(cfg,code,anvil)
        cutoff=req["frontier"]["cutoff"]
        cap=cfg["target"].get("max_codesize")
        report.update({"candidate_gas":gas,"reference_gas":ref,"runtime_bytes":len(code),
                       "bytecode_sha256":digest,"frontier_cutoff":cutoff,"target_byte_limit":cap,
                       "corpus_cases":len(cfg["valid"])+len(cfg["behavior"])})
        if gas>cutoff or (cap is not None and len(code)>cap):
            report["outcome"]="screened_out"
        else:
            report["stage"]="full_proof"
            candidate={"format":"evm-equivalence-v1","target":target,"source":req["source"],
                       "compiler":req["compiler"],"bytecode":"0x"+code.hex()}
            path=Path("/tmp/candidate.json")
            path.write_text(json.dumps(candidate,sort_keys=True))
            try:
                report["memory_events_before"]=memory_events()
                done=subprocess.run([sys.executable,"-B","-m","ratchet.run","evm-equivalence-v1",str(path)],
                    capture_output=True,text=True,timeout=proof_seconds,check=False)
                report["checker_exit_code"]=done.returncode
                report["memory_events_after"]=memory_events()
                report["checker_stdout_bytes"]=len(done.stdout.encode())
                report["checker_stderr"]=done.stderr[-1600:]
                try:
                    verdict=json.loads(done.stdout)
                except ValueError:
                    before,after=report["memory_events_before"],report["memory_events_after"]
                    oom=after.get("oom_kill",0)>before.get("oom_kill",0)
                    report["outcome"]="proof_failed" if done.returncode>=0 else "infra_failed"
                    report["checker_error"]="Checker OOM kill" if oom else "Checker terminated without a JSON verdict (exit %s)"%done.returncode
                else:
                    report["verdict"]=verdict
                    report["outcome"]="proof_ready" if done.returncode==0 and isinstance(verdict,dict) and verdict.get("result")=="pass" else "proof_failed"
                    if report["outcome"]=="proof_ready":
                        report["artifact"]=candidate
            except subprocess.TimeoutExpired:
                report["outcome"]="proof_timeout"
                report["memory_events_after"]=memory_events()
    except (ValueError,RuntimeError,KeyError,OSError,subprocess.SubprocessError) as error:
        report["error_type"]=type(error).__name__
        # Only an isolated, public checker processes the reviewed source.
        report["checker_error"]=str(error)[:600]
    report["peak_memory_bytes"]=peak_memory()
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    main()
