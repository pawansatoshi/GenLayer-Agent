"""Exact direct-sparse candidate verification, independent research only.

MIT. No stock checker changes. Basis and carry bounds certify the
abstract polynomial construction, not compiled whole-program equivalence.
"""
import hashlib
import json
import random
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from paired_residue import M,M128,W,R,P,PAR,TARGET,DESCRIPTOR,RAW_HASH,cl,red,oracle,emit
from hybrid_diagonal import make_source

EXPECTED="02968e46083daa70037d6d22a4ac02d7446f2e6df41db2f72028cff46fa2f8dc"

def sparse(a,b):
    u=[(a>>i)&(R^1) for i in range(4)]
    v=[(b>>i)&P for i in range(4)]
    out=0
    for k in range(7):
        p=0
        for i in range(4):
            if 0<=k-i<4:
                p ^= u[i]*v[k-i]
        out ^= (p&PAR)<<k
    for i in range(4):
        out ^= (a&15)*(v[i]<<i)
    return out&W

def mulfield(a,b):
    packed=(a&M)|((a>>64)<<128)
    x=sparse(b&M,packed)
    y=sparse(b>>64,packed)
    p1=y>>128
    mid=(x>>128)^(y&M128)
    return red((x&M128)^p1)|(red(mid^(p1<<1))<<64)

def algebra():
    # Every coefficient of each sparse integer convolution is a sum of
    # at most 15 bit products, so base-16 digits cannot carry. Enumerate
    # coefficient occupancy including both packed lanes, and verify that
    # the lane supports never overlap. Low-nibble correction is separate.
    left=range(1,16)
    right=list(range(16))+list(range(32,48))
    counts=[sum(i+j==k for i in left for j in right) for k in range(64)]
    assert max(counts)==15
    assert not any(counts[31:33])
    # Each correction uses a four-bit coefficient multiplied by a single
    # bit per nibble; no overlapping integer digits, all coefficients <=15.
    for low in range(16):
        for j in range(16):
            for v in (1<<(4*j),1<<(128+4*j)):
                assert low*v == cl(low,v)
    # Exhaustively certify the binary basis map over the abstract field.
    for i in range(128):
        for j in range(128):
            assert mulfield(1<<i,1<<j)==oracle(1<<i,1<<j)
    rng=random.Random(698429)
    for _ in range(4096):
        a,b,c=(rng.getrandbits(128) for _ in range(3))
        assert mulfield(a,b)==oracle(a,b)
        assert mulfield(a,c^mulfield(a,b))==oracle(a,c^oracle(a,b))
    emit(stage="abstract_certificate",basis=16384,random_two_product_rounds=4096,correction_cases=512,coefficient_bound=15,scope="source arithmetic only")

def main(output,frontier):
    sys.path.insert(0,"/trusted")
    from ratchet import evm_miter as V,evm_gas
    cfg=V.load_target(TARGET)
    f=json.loads(frontier.read_text())
    assert V.reference_hash(cfg)==DESCRIPTOR==f["ledger_record"]["reference_hash"]
    assert hashlib.sha256(cfg["reference"]).hexdigest()==RAW_HASH
    assert f["scope"]=="latest-final"
    algebra()
    src=make_source("direct","sparse")
    compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
    code=V.compile_source(src,compiler)
    assert len(code)==869 and hashlib.sha256(code).hexdigest()==EXPECTED
    assert V.compile_source(src,compiler)==code
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        V.corpus_precheck(cfg["reference"],code,cfg["valid"]+cfg["behavior"],anvil,V.target_limits(cfg["target"]))
        rg,cg=V.measure_gas(cfg,code,anvil)
    assert cg==19429 and rg==276027
    artifact={"format":"evm-equivalence-v1","target":TARGET,"source":src,"compiler":compiler,"bytecode":"0x"+code.hex()}
    (output/"best.json").write_text(json.dumps(artifact,indent=2)+"\n")
    emit(stage="exact_rebuild",sha256=EXPECTED,runtime_bytes=len(code),corpus_gas=cg,corpus_cases=len(cfg["valid"])+len(cfg["behavior"]),cutoff=f["cutoff"],official_equivalence=False,submission_ready=False)
    assert 3500<=cg<=f["cutoff"],"Superseded candidate"

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
