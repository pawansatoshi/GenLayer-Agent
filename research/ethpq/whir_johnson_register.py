"""Three independent WHIR experiments: static folds, fused radix, raw register kernel.
Public arithmetic equivalence research; official checker unchanged.
"""
import hashlib,json,random,re,sys
from pathlib import Path
try:
    from .whir_johnson_screen import P,frontier,screen,emit
    from .whir_johnson_kronecker import M,MASK,BIAS,pack,reference
    from .whir_johnson_kronecker_swar import generate,spread,encode32,split
except ImportError:
    from whir_johnson_screen import P,frontier,screen,emit
    from whir_johnson_kronecker import M,MASK,BIAS,pack,reference
    from whir_johnson_kronecker_swar import generate,spread,encode32,split
W=1<<256
WM=W-1
assert BIAS+pack([P-1]*5)<M
assert M+pack([P-1]*5)<W
assert (MASK<<16)+MASK<W

def fused(a,l,r):
    alo,ahi=split(a)
    d=M+pack(r)-pack(l)
    u=(alo*d+BIAS+pack(l))%M
    v=(ahi*d+BIAS)%M
    return [( ((u>>(51*k))&MASK)+(((v>>(51*k))&MASK)<<16))%P for k in range(5)]

def static_folds(src):
    for n in (4,2,1):
        old=(f'    for {{ let j := 0 }} lt(j,{n}) {{ j := add(j,1) }} {{\n'
             '      let addr := add(128,shl(6,j))\n'
             '      mstore(add(128,shl(5,j)),foldOne(alo,ahi,mload(addr),mload(add(addr,32))))\n'
             '    }')
        new='\n'.join(f'    mstore({128+32*j},foldOne(alo,ahi,mload({128+64*j}),mload({160+64*j})))' for j in range(n))
        assert src.count(old)==1
        src=src.replace(old,new)
    return src

def fused_source(src):
    # One spread per input; all intermediate words stay in radix 2^51.
    src,n=re.subn(r'(mstore\(add\(128,shl\(5,[^)]*\)\)),w\)',r'\1,spreadWord(w))',src)
    assert n in (1,8)
    src=src.replace('let folded := mload(128)','let folded := contractWord(mload(128))')
    start=src.index('  function foldOne(')
    lines=['  function contractWord(w) -> out {']
    for k in range(5):
        lines.append(f'    out := or(out,shl({32*k},and(shr({51*k},w),{MASK})))')
    lines+=['  }','  function foldOne(alo,ahi,lft,rgt) -> result {',
             f'    let d := sub(add({M},rgt),lft)',
             f'    let u := addmod(mulmod(alo,d,{M}),add({BIAS},lft),{M})',
             f'    let v := addmod(mulmod(ahi,d,{M}),{BIAS},{M})']
    for k in range(5):
        lines.append(f'    result := or(result,shl({51*k},mod(add(and(shr({51*k},u),{MASK}),shl(16,and(shr({51*k},v),{MASK}))),{P})))')
    return src[:start]+'\n'.join(lines+['  }','} }'])+'\n'

# Register allocator: named stack values and exact EVM operand ordering.
OPS={'add':1,'sub':3,'mod':6,'addmod':8,'mulmod':9,'and':22,'or':23,'shl':27,'shr':28}
def E(op,*args):return (op,*args)
class Assembler:
    def __init__(self,inputs):
        self.stack=list(inputs);self.code=bytearray();self.serial=0;self.peak=len(inputs)
    def tick(self):
        self.peak=max(self.peak,len(self.stack))
        assert len(self.stack)<=32
    def fresh(self):
        self.serial+=1;return f'#{self.serial}'
    def push(self,x):
        assert 0<=x<W
        if x==0:self.code.append(0x5f)
        else:
            b=x.to_bytes((x.bit_length()+7)//8,'big')
            self.code.append(0x5f+len(b));self.code.extend(b)
        self.stack.append(self.fresh());self.tick()
    def dup(self,x):
        depth=len(self.stack)-self.stack.index(x)
        assert 1<=depth<=16,(x,self.stack)
        self.code.append(0x7f+depth);self.stack.append(self.fresh());self.tick()
    def expr(self,e):
        if isinstance(e,int):self.push(e);return
        if isinstance(e,str):self.dup(e);return
        op,*args=e
        for a in reversed(args):self.expr(a)
        self.code.append(OPS[op]);del self.stack[-len(args):]
        self.stack.append(self.fresh());self.tick()
    def bind(self,name,e):
        assert name not in self.stack
        self.expr(e);self.stack[-1]=name
    def drop(self,name):
        i=self.stack.index(name);depth=len(self.stack)-i-1
        assert depth<=16
        if depth:
            self.code.append(0x8f+depth);self.stack[i],self.stack[-1]=self.stack[-1],self.stack[i]
        self.code.append(0x50);self.stack.pop()
    def update(self,name,e):
        self.expr(e);new=self.stack[-1];self.drop(name);self.stack[self.stack.index(new)]=name
    def finish(self,name):
        for x in list(self.stack):
            if x!=name:self.drop(x)
        assert self.stack==[name]
        return bytes(self.code),self.peak

def kernel(constants_on_stack=True):
    # Yul verbatim arguments use first argument at top of EVM stack.
    a=Assembler(['rgt','lft','ahi','alo'])
    if constants_on_stack:
        a.bind('mm',M);a.bind('bias',BIAS)
    m='mm' if constants_on_stack else M
    b='bias' if constants_on_stack else BIAS
    a.bind('d',E('sub',E('add',m,'rgt'),'lft'));a.drop('rgt')
    a.bind('u',E('addmod',E('mulmod','alo','d',m),E('add',b,'lft'),m))
    a.drop('alo');a.drop('lft')
    a.bind('v',E('addmod',E('mulmod','ahi','d',m),b,m))
    a.drop('ahi');a.drop('d')
    if constants_on_stack:
        a.drop('mm');a.drop('bias');a.bind('mask',MASK);a.bind('p',P)
    mask='mask' if constants_on_stack else MASK
    p='p' if constants_on_stack else P
    def digit(x,k):return E('and',E('shr',51*k,x) if k else x,mask)
    for k in range(5):
        term=E('mod',E('add',digit('u',k),E('shl',16,digit('v',k))),p)
        if k:a.update('out',E('or','out',E('shl',51*k,term)))
        else:a.bind('out',term)
    return a.finish('out')

def execute(code,inputs):
    # Independent small interpreter, including 512-bit MULMOD/ADDMOD.
    s=list(reversed(inputs));i=0
    while i<len(code):
        op=code[i];i+=1
        if op==0x5f:s.append(0)
        elif 0x60<=op<=0x7f:
            n=op-0x5f;s.append(int.from_bytes(code[i:i+n],'big'));i+=n
        elif 0x80<=op<=0x8f:s.append(s[-(op-0x7f)])
        elif 0x90<=op<=0x9f:
            n=op-0x8f;s[-1],s[-1-n]=s[-1-n],s[-1]
        elif op==0x50:s.pop()
        else:
            a,b=s.pop(),s.pop()
            if op in (8,9):
                m=s.pop();v=((a+b) if op==8 else a*b)%m if m else 0
            elif op==1:v=a+b
            elif op==3:v=a-b
            elif op==6:v=a%b if b else 0
            elif op==22:v=a&b
            elif op==23:v=a|b
            elif op==27:v=b<<a if a<256 else 0
            elif op==28:v=b>>a if a<256 else 0
            else:raise ValueError(op)
            s.append(v&WM)
    assert len(s)==1
    return s[0]

def direct(src,shared):
    code,peak=kernel(shared)
    start=src.index('  function foldOne(')
    return src[:start]+f'  function foldOne(alo,ahi,lft,rgt) -> result {{ result := verbatim_4i_1o(hex"{code.hex()}",alo,ahi,lft,rgt) }}\n}} }}\n'

def selfcheck():
    rng=random.Random(698)
    def elem():return [rng.randrange(P) for _ in range(5)]
    kernels=[kernel(x) for x in (True,False)]
    for i in range(8192):
        a,l,r=elem(),elem(),elem()
        expected=reference(a,l,r)
        assert fused(a,l,r)==expected
        assert spread(encode32(l))==pack(l)
        for code,_ in kernels:
            assert execute(code,[*split(a),pack(l),pack(r)])==pack(expected)
    for _ in range(1024):
        x=[elem() for _ in range(8)];y=x[:]
        for n in (4,2,1):
            a=elem()
            x=[fused(a,x[2*j],x[2*j+1]) for j in range(n)]
            y=[reference(a,y[2*j],y[2*j+1]) for j in range(n)]
            assert x==y
    for shared,(code,peak) in zip((True,False),kernels):
        emit(stage="direct_kernel_math",shared_constants=shared,runtime_bytes=len(code),peak_stack=peak,interpreter_checks=8192,sha256=hashlib.sha256(code).hexdigest())
    emit(stage="fused_math",fold_checks=8192,full_round_checks=1024,radix_persisted=True)
def prepare(path):
    selfcheck()
    f=frontier();emit(stage="frontier",**f)
    variants=[]
    base=generate(True,False)
    static=static_folds(base)
    fused_loop=fused_source(base)
    fused_static=static_folds(fused_loop)
    for name,src in [('static_folds',static),('fused_radix',fused_loop),('fused_static',fused_static),
                     ('direct_shared',direct(fused_loop,True)),('direct_literals',direct(fused_loop,False)),
                     ('direct_static',direct(fused_static,True))]:
        for opt in (True,False):
            variants.append(dict(name=name+('_opt' if opt else '_raw'),source=src,source_sha256=hashlib.sha256(src.encode()).hexdigest(),compiler=dict(language='Yul',optimize=opt,optimize_runs=200,via_ir=False)))
    path.write_text(json.dumps(dict(frontier=f,variants=variants),sort_keys=True))
if __name__=='__main__':
    if sys.argv[1]=='prepare':prepare(Path(sys.argv[2]))
    elif sys.argv[1]=='screen':screen(*map(Path,sys.argv[2:]))
    elif sys.argv[1]=='self-test':selfcheck()
    else:raise SystemExit('unknown mode')
