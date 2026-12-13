"""Independent staged compositional proof, research only, MIT.

Prove exact candidate/reference field kernels using the existing polynomial
certificate. Model each chronological hash/field result by a shared fresh
symbol, then discharge input equality obligations in order. This is a
relational induction: substituting a common output is sound only after
the corresponding input equality has been proved. No official verdict.
"""
import hashlib
import json
import sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parent))
import compositional_certificate as C
from paired_residue import M128,W,P,TARGET,DESCRIPTOR,RAW_HASH,emit
from direct_sparse_exact import EXPECTED
from hybrid_diagonal import make_source

def compose(code,ref,cfg,cert_c,cert_r):
    import z3
    from ratchet import symbolic_evm as S,evm_miter as V
    cd=S.Calldata()
    limits=V.target_limits(cfg["target"])
    # Fresh results overapproximate concrete operations, including repeated
    # identical inputs. No collision-resistance assumption is needed.
    schedule=["hash"]+["hash","field","field"]*6+["hash"]
    symbols=[z3.BitVec("stage_%02d_%s"%(i,k),256 if k=="hash" else 128)
             for i,k in enumerate(schedule)]

    def decide(formulas):
        solver=z3.Solver()
        solver.set(timeout=30000,rlimit=80000000)
        solver.add(*formulas)
        result=solver.check()
        return str(result),solver.reason_unknown() if result==z3.unknown else None

    def run(program,cert,candidate):
        entry,layout=cert
        label="candidate" if candidate else "reference"
        events=[]
        domains=[]
        def event(kind,inputs,path=None):
            i=len(events)
            if i>=len(schedule) or schedule[i]!=kind:
                raise ValueError("Unexpected chronological operation")
            events.append((kind,inputs,path))
            return symbols[i]
        class TraceShared(S.Shared):
            def keccak(self,entries):
                return event("hash",[S.byte_term(e) for e in entries])
        shared=TraceShared(cd)
        class Machine(S.Machine):
            def jump(self,st,dest):
                dest=super().jump(st,dest)
                if dest!=entry:return dest
                n=len(layout)
                if len(st.stack)<n:raise ValueError("Short call stack")
                args=dict(zip(layout,st.stack[-n:]))
                ret=args["ret"];b=S.bv(args["b"])
                invalid=[(b&(W^M128))!=0]
                if candidate:
                    v=[S.bv(args[f"v{i}"]) for i in range(4)]
                    invalid += [(x&(W^P))!=0 for x in v]
                    packed=v[0]|(v[1]<<1)|(v[2]<<2)|(v[3]<<3)
                    a=(packed&((1<<64)-1))|((z3.LShR(packed,128)&((1<<64)-1))<<64)
                else:
                    a=S.bv(args["a"])
                    invalid += [(a&(W^M128))!=0]
                bad=z3.simplify(z3.Or(invalid))
                result,reason=("unsat",None) if z3.is_false(bad) else decide(list(st.path)+[bad])
                emit(stage="staged_domain",program=label,call=len(domains)+1,result=result,reason=reason)
                if result!="unsat":raise ValueError("Unproved field domain")
                if not isinstance(ret,int) or ret not in self.jumpdests:raise ValueError("Invalid continuation")
                domains.append(result)
                out=event("field",[z3.Extract(127,0,a),z3.Extract(127,0,b)],list(st.path))
                del st.stack[-n:]
                st.stack.append(z3.ZeroExt(128,out))
                return ret
        outcomes=Machine(program,shared,label,limits).run()
        if len(domains)!=12 or len(events)!=20 or sum(o.ok for o in outcomes)!=1:
            raise ValueError("Unexpected success path or operation count")
        # Require all branch conditions to depend only on original input,
        # not on the abstracted hash or field results. This ensures the
        # unique successful path contains all recorded chronological events,
        # and no hidden failing branch after an abstraction.
        abstract_ids={v.get_id() for v in symbols}
        for o in outcomes:
            todo=list(o.path);seen=set()
            while todo:
                term=todo.pop()
                if not z3.is_expr(term):continue
                key=term.get_id()
                if key in seen:continue
                seen.add(key)
                if key in abstract_ids:raise ValueError("Branch depends on abstract operation")
                todo.extend(term.children())
        emit(stage="staged_inventory",program=label,paths=len(outcomes),events=len(events),domains=len(domains),branch_independence=True)
        return outcomes,events

    def unequal(a,b,width):
        a=z3.BitVecVal(a,width) if isinstance(a,int) else a
        b=z3.BitVecVal(b,width) if isinstance(b,int) else b
        return z3.BoolVal(False) if a.eq(b) else a!=b

    def prove(label,formulas,bad,**meta):
        bad=z3.simplify(bad)
        result,reason=("unsat",None) if z3.is_false(bad) else decide(formulas+[bad])
        emit(stage=label,result=result,reason=reason,**meta)
        return result

    with S.unflattened():
        rr,re=run(ref,cert_r,False)
        cc,ce=run(code,cert_c,True)
        r=next(x for x in rr if x.ok)
        c=next(x for x in cc if x.ok)
        valid=list(r.path)+list(c.path)
        feasible,reason=decide(valid)
        emit(stage="success_path_feasibility",result=feasible,reason=reason)
        if feasible!="sat":raise ValueError("Success path not established feasible")

        # For all outcome pairs except the joint success pair, preserve
        # the standard mismatch predicate. Guards were proved independent
        # of all introduced operation symbols.
        guard_results=[]
        for i,x in enumerate(rr):
            for j,y in enumerate(cc):
                if x.ok and y.ok:continue
                mm=V.mismatch(x,y)
                result=prove("guard_path_pair",list(x.path)+list(y.path),
                             z3.BoolVal(False) if mm is None else mm,reference=i,candidate=j)
                guard_results.append(result)
        if any(x!="unsat" for x in guard_results):
            raise ValueError("Observable guard mismatch unresolved")

        # Induction over the exact chronological operation schedule.
        # Each next input comparison is over arbitrary previous common
        # outputs, which is stronger than equality for actual outputs.
        event_results=[]
        for i,((rk,ra,rp),(ck,ca,cp)) in enumerate(zip(re,ce)):
            if rk!=ck or rk!=schedule[i]:raise ValueError("Operation mismatch")
            if rk=="hash":
                if len(ra)!=len(ca):raise ValueError("Transcript length mismatch")
                diffs=[unequal(a,b,8) for a,b in zip(ra,ca)]
                # Split preimages into 32-byte words, including every byte.
                subs=[]
                for off in range(0,len(diffs),32):
                    subs.append(prove("transcript_word",valid,z3.Or(diffs[off:off+32]),event=i,word=off//32))
                result="unsat" if all(x=="unsat" for x in subs) else "unknown"
            else:
                # Both field implementations have the exact same
                # polynomial certificate; multiplication is commutative.
                direct=z3.Or(unequal(ra[0],ca[0],128),unequal(ra[1],ca[1],128))
                swapped=z3.Or(unequal(ra[0],ca[1],128),unequal(ra[1],ca[0],128))
                result=prove("field_input_pair",valid,z3.And(direct,swapped),event=i)
            emit(stage="operation_induction",event=i,operation=rk,result=result)
            event_results.append(result)
            if result!="unsat":raise ValueError("Unproved operation input equality; later induction not attempted")

        if len(r.ret)!=64 or len(c.ret)!=64:raise ValueError("Unexpected ABI return length")
        chunks_r=S.chunk_terms(r.ret);chunks_c=S.chunk_terms(c.ret)
        if [w for w,_ in chunks_r]!=[256,256] or [w for w,_ in chunks_c]!=[256,256]:
            raise ValueError("Unexpected ABI return shape")
        returns=[]
        for i,((width,a),(_,b)) in enumerate(zip(chunks_r,chunks_c)):
            returns.append(prove("return_word",valid,unequal(a,b,width),word=i,meaning=["pcs_claim","ok"][i]))
        # Negative control tests the checker, not the real candidate:
        # deliberately alter the abstract PCS claim and require detection.
        width,a=chunks_r[0];_,b=chunks_c[0]
        b=z3.BitVecVal(b,width) if isinstance(b,int) else b
        neg,reason=decide(valid+[unequal(a,b^1,width)])
        emit(stage="negative_return_control",result=neg,reason=reason)
        ok=all(x=="unsat" for x in returns) and neg=="sat"
        emit(stage="staged_final",field_domains=24,guard_pairs=len(guard_results),
             operation_pairs=len(event_results),hash_calls=8,field_calls=12,
             return_words=len(returns),return_results=returns,
             independent_equivalence="proved" if ok else "not_proved",
             official_equivalence=False,
             scope="conditional exact-kernel composition; observable return behavior; not gas or official acceptance")
        if not ok:raise SystemExit("Staged proof unresolved")

def main(output,frontier):
    sys.path.insert(0,"/trusted")
    from ratchet import evm_miter as V
    cfg=V.load_target(TARGET)
    f=json.loads(frontier.read_text())
    assert f["scope"]=="latest-final" and V.reference_hash(cfg)==DESCRIPTOR==f["ledger_record"]["reference_hash"]
    assert hashlib.sha256(cfg["reference"]).hexdigest()==RAW_HASH
    compiler={"language":"Yul","optimize":False,"optimize_runs":200,"via_ir":False}
    src=make_source("direct","sparse")
    code=V.compile_source(src,compiler)
    assert len(code)==869 and hashlib.sha256(code).hexdigest()==EXPECTED
    assert V.compile_source(src,compiler)==code
    (output/"candidate.json").write_text(json.dumps({"format":"evm-equivalence-v1","target":TARGET,"source":src,"compiler":compiler,"bytecode":"0x"+code.hex()},indent=2)+"\n")
    expected=C.expected_poly()
    cert_c=C.certify(code,True,expected)
    cert_r=C.certify(cfg["reference"],False,expected)
    compose(code,cfg["reference"],cfg,cert_c,cert_r)

if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
