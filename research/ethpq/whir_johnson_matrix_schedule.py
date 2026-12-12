"""Exact accepted-WHIR cross-matrix scheduling, research only.

Search the output order and coefficient reuse in each of three existing
matrix blocks. Retain the original block unless an independently verified
replacement reduces static EVM gas. Preserve all live stack words and the
single static branch. No changes to the official verifier or protocol.
"""
import hashlib,itertools,json,re,sys
from collections import Counter
from pathlib import Path
try:
    from .whir_johnson_screen import frontier,screen,emit
except ImportError:
    from whir_johnson_screen import frontier,screen,emit
MOD=1<<256
PIN_HASH="0e96cf60faaf6ff97c9769a4a92ffb519c0d329fd79fa5aec34495bd2ecfe2c9"
CONTROL=Path(".accepted-control/research/artifacts/whir-johnson128-coset8-overlapping-packed-3811.json")
GROUPS=((3,8),(10,15),(17,22))
INPUTS=tuple("s"+str(i) for i in reversed(range(24)))
def gas(code):
    return sum(5 if o==2 else 2 if o==80 else 3 for o in code)
def expr(op,a,b):
    return (op,a,b)
def symbolic(code,stack):
    s=list(stack)
    for o in code:
        if 128<=o<=143:s.append(s[-(o-127)])
        elif 144<=o<=159:
            n=o-143;s[-1],s[-1-n]=s[-1-n],s[-1]
        elif o==80:s.pop()
        elif o in (1,2,3):
            a,b=s.pop(),s.pop()
            s.append(expr({1:"+",2:"*",3:"-"}[o],a,b))
        else:raise ValueError(o)
    return s
def poly(e):
    if isinstance(e,str):return {(e,):1}
    op,a,b=e;a,b=poly(a),poly(b)
    out=dict(a) if op!="*" else {}
    if op=="*":
        for x,u in a.items():
            for y,v in b.items():
                k=tuple(sorted(x+y));out[k]=(out.get(k,0)+u*v)%MOD
    else:
        for k,v in b.items():out[k]=(out.get(k,0)+(v if op=="+" else -v))%MOD
    return {k:v for k,v in out.items() if v}
def same(a,b):
    return len(a)==len(b) and all(poly(x)==poly(y) for x,y in zip(a,b))
def flatten(e):
    if isinstance(e,tuple) and e[0]=="+":return flatten(e[1])+flatten(e[2])
    return [e]
def extract(chunks,start,end):
    st=list(INPUTS);rows=[]
    for n in range(start,end):
        st=symbolic(chunks[n],st)
        ast=st[-1];terms=flatten(ast)
        # Coefficient sums are nested inside products. Exactly one L term.
        leaves=[x for x in terms if isinstance(x,str)]
        assert len(leaves)==1 and len(terms)==6
        base=leaves[0];products=[x for x in terms if x!=base]
        assert all(x[0]=="*" for x in products)
        name="r"+str(n-start)
        rows.append((name,base,products,ast))
        st[-1]=name
    target=symbolic(chunks[end],st)
    assert all(isinstance(x,str) for x in target)
    return rows,target
def sw(st,code,index):
    d=len(st)-1-index
    if not 0<=d<=16:raise ValueError("swap depth")
    if d:
        code.append(143+d);st[-1],st[index]=st[index],st[-1]
def dup(st,code,name):
    i=max(i for i,x in enumerate(st) if x==name)
    d=len(st)-i
    if not 1<=d<=16:raise ValueError("dup depth")
    code.append(127+d);st.append(name)
def eval_ast(st,code,e,caches):
    if e in caches:
        dup(st,code,caches[e]);return
    if isinstance(e,str):
        dup(st,code,e);return
    op,a,b=e
    # Try the two operand evaluation orders for commutative operators.
    # Noncommutative SUB keeps the EVM top-first semantics.
    orders=[(b,a)] if op=="-" else [(b,a),(a,b)]
    best=None
    for left,right in orders:
        ss=st[:];cc=bytearray()
        try:
            eval_ast(ss,cc,left,caches);eval_ast(ss,cc,right,caches)
        except ValueError:continue
        cc.append({"+":1,"*":2,"-":3}[op]);ss[-2:]=[e]
        if best is None or (gas(cc),len(cc))<(gas(best[1]),len(best[1])):best=ss,cc
    if best is None:raise ValueError("expression depth")
    st[:]=best[0];code.extend(best[1])
def cleanup(st,code,target,mode):
    need=Counter(target)
    # Remove dead slots. A swap/pop does not disturb any earlier prefix
    # beyond the maximum EVM accessible depth.
    while Counter(st)-need:
        c=Counter(st)
        dead=[i for i,x in enumerate(st) if c[x]>need[x]]
        if mode==0:i=dead[-1]
        elif mode==1:i=dead[0]
        else:
            i=min(dead,key=lambda j:(st[j]==target[j] if j<len(target) else False, -j))
        sw(st,code,i);code.append(80);st.pop()
    for name,n in need.items():
        while st.count(name)<n:dup(st,code,name)
    assert Counter(st)==need
    for i,name in enumerate(target):
        if st[i]==name:continue
        j=max(k for k in range(i+1,len(st)) if st[k]==name)
        sw(st,code,j);sw(st,code,i)
    assert st==target
def candidates(rows,target,cache_exprs,allow_cache):
    choices=[()] 
    if allow_cache:
        choices += [(x,) for x in cache_exprs]
        choices += list(itertools.combinations(cache_exprs,2))
    for cache_set in choices:
        for order in itertools.permutations(rows):
            st=list(INPUTS);code=bytearray();caches={}
            try:
                for j,e in enumerate(cache_set):
                    eval_ast(st,code,e,{})
                    name="c"+str(j);st[-1]=name;caches[e]=name
                for name,base,terms,_ in order:
                    sw(st,code,st.index(base))
                    # All products are independent; choose a legal order.
                    for term in terms:
                        eval_ast(st,code,term,caches)
                        code.append(1);st[-2:]=[base]
                    st[-1]=name
                for mode in range(3):
                    ss=st[:];cc=bytearray(code)
                    try:cleanup(ss,cc,target,mode)
                    except ValueError:continue
                    yield bytes(cc),len(cache_set)
            except ValueError:continue
def optimize(chunks,start,end):
    old=b"".join(chunks[start:end+1])
    rows,target=extract(chunks,start,end)
    cache_count=Counter()
    for _,_,terms,_ in rows:
        for t in terms:
            for e in t[1:]:
                if isinstance(e,tuple):cache_count[e]+=1
    repeated=[e for e,n in cache_count.items() if n>=2]
    baseline=symbolic(old,INPUTS)
    result=[]
    for mode in ("order","cache"):
        best=old;tested=0;cache_used=0
        for cand,ncache in candidates(rows,target,repeated,mode=="cache"):
            tested+=1
            if (gas(cand),len(cand))<(gas(best),len(best)):
                assert same(symbolic(cand,INPUTS),baseline), "non-equivalent replacement"
                best=cand;cache_used=ncache
        # Recheck chosen replacement using independent polynomial expansion.
        assert same(symbolic(best,INPUTS),baseline)
        emit(stage="matrix_schedule",block=start,mode=mode,legal_schedules=tested,
             repeated_coefficients=len(repeated),cached_coefficients=cache_used,
             before_gas=gas(old),after_gas=gas(best),saved_gas=gas(old)-gas(best),
             before_bytes=len(old),after_bytes=len(best),symbolic_equivalence=True)
        result.append(best)
    return result
def build(chunks,blocks):
    out=[];i=0
    while i<len(chunks):
        match=next(((s,e) for s,e in GROUPS if s==i),None)
        if match:
            s,e=match;out.append(blocks[s]);i=e+1
        else:out.append(chunks[i]);i+=1
    raw=b"".join(out)
    assert chunks[0].endswith(bytes.fromhex("61079757"))
    assert raw[-4:]==bytes.fromhex("5b5f5ffd")
    # Relocate the one known static invalid-input branch.
    dest=len(raw)-4
    offset=len(chunks[0])-4
    assert raw[offset:offset+4]==bytes.fromhex("61079757")
    return raw[:offset+1]+dest.to_bytes(2,"big")+raw[offset+3:]
def prepare(path):
    art=json.loads(CONTROL.read_text())
    orig=bytes.fromhex(art["bytecode"].removeprefix("0x"))
    assert hashlib.sha256(orig).hexdigest()==PIN_HASH
    chunks=[bytes.fromhex(x) for x in re.findall(r'verbatim_0i_0o\(hex"([0-9a-f]+)"\)',art["source"])]
    assert b"".join(chunks)==orig and len(chunks)==26
    # Negative control: SUB is not commutative.
    assert not same(symbolic(bytes([128,130,3]),INPUTS),symbolic(bytes([130,129,3]),INPUTS))
    f=frontier();emit(stage="frontier",**f)
    blocks={s:optimize(chunks,s,e) for s,e in GROUPS}
    variants=[];seen={orig}
    for mode in (0,1):
        selected={s:blocks[s][mode] for s,e in GROUPS}
        code=build(chunks,selected)
        if code in seen:continue
        seen.add(code)
        name="accepted_matrix_order" if mode==0 else "accepted_matrix_cache"
        src='// SPDX-License-Identifier: MIT\n// Derived from MuncleUscles/pq-ratchets PR #292 (MIT); exact independently checked matrix rescheduling.\nobject "WhirMatrixSchedule" { code { verbatim_0i_0o(hex"'+code.hex()+'") } }\n'
        variants.append(dict(name=name,source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=art["compiler"]))
        emit(stage="candidate_generated",variant=name,runtime_bytes=len(code),sha256=hashlib.sha256(code).hexdigest(),static_gas_saving=sum(gas(b"".join(chunks[s:e+1]))-gas(selected[s]) for s,e in GROUPS))
    emit(stage="schedule_summary",new_candidates=len(variants),control_preserved=True)
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=="__main__":
    if sys.argv[1]=="prepare":prepare(Path(sys.argv[2]))
    elif sys.argv[1]=="screen":screen(*map(Path,sys.argv[2:]))
    else:raise SystemExit("unknown mode")
