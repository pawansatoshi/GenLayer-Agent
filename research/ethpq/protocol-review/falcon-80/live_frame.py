"""Compare explicit post-loop cleanup with declared terminal Yul outputs."""
from guard_groups import grouped
from stage4 import build,keys,ROOT
from stage3 import assemble

def generate():
    s=' '.join(grouped())
    _,k=min((len(build(ks,s,1)),ks) for ks in keys(s))
    n=len(k)
    src=(ROOT/'joint-guard.yul').read_text()
    original=build(k,s,1)
    cleanup=bytes.fromhex(assemble(f's{n+4} pop pop s{n+1} pop s{n-1} '+'pop '*(n-1)))
    assert original.endswith(cleanup) and original.hex() in src
    block=original[:-len(cleanup)]
    assert block[-1]==0x57
    names=['destination']+['constant'+str(i) for i in reversed(range(n))]+['badS2','invalidRange','cursor','total']
    assert len(names)==n+5
    src=src.replace('JointGuard','LiveFrame').replace('guard_groups.py','live_frame.py')
    src=src.replace('declared stack effect +3','all terminal stack entries declared')
    src=src.replace('total, invalidRange, badS2 := verbatim_0i_3o',', '.join(names)+f' := verbatim_0i_{len(names)}o')
    src=src.replace(original.hex(),block.hex())
    (ROOT/'live-frame.yul').write_text(src)
    print(len(names),'terminal outputs, including 3 live results')
if __name__=='__main__':generate()
