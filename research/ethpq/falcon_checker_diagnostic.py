"""Read-only resource diagnosis of the stock Falcon checker.
No changes to solver options, proof results, target or candidate.
Profiling is diagnostic only; never used for official acceptance.
"""
import hashlib,json,os,resource,runpy,sys,time
from pathlib import Path
def emit(**kw): print(json.dumps(kw,sort_keys=True),flush=True)
def mem():
    out={"rss_peak_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}
    for key in ("memory.current","memory.peak","memory.events"):
        try:out[key]=Path("/sys/fs/cgroup/"+key).read_text().strip()
        except OSError:pass
    return out
def main():
    p=Path(sys.argv[1]); raw=p.read_bytes(); a=json.loads(raw)
    assert a["target"]=="ethfalcon-normalize512-evm"
    assert hashlib.sha256(bytes.fromhex(a["bytecode"][2:])).hexdigest()=="847d3ffd86ed75d97e296ae9e07f98e3f611011be45c1f78236214d215c6c51b"
    emit(stage="diagnostic_start",artifact_sha256=hashlib.sha256(raw).hexdigest(),official_acceptance=False,**mem())
    names={"verify_artifact","check_source","corpus_precheck","prove_equivalent","_slices_unsat","_sample","_sparse_mul_fastpath","_bitlevel_pair","_bitlevel_unflattened","worst_case_gas","measure_gas"}
    t=time.monotonic()
    def profile(frame,event,arg):
        if event not in ("call","return"):return
        mod=frame.f_globals.get("__name__","")
        name=frame.f_code.co_name
        chosen=(mod=="ratchet.evm_miter" and name in names) or (mod=="ratchet.symbolic_evm" and name in ("execute","decide")) or (mod=="z3.z3" and name=="check")
        if chosen:
            emit(stage="trace",event=event,function=mod+"."+name,elapsed=round(time.monotonic()-t,3),**mem())
    sys.argv=["ratchet.run","evm-equivalence-v1",str(p)]
    sys.setprofile(profile)
    try:runpy.run_module("ratchet.run",run_name="__main__")
    finally:sys.setprofile(None)
if __name__=="__main__":main()
