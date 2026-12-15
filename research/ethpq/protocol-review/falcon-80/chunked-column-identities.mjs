// Chunked exact sparse-square accumulation: Node.js; no dependencies.
const A=[{"g":[0,2],"s":[0,1]},{"g":[0,2,6],"s":[4,5]}],B=[{"g":[0,4,6],"s":[8,9]}],H=6144n,U=(1n<<256n)-1n;
const mask=(g,step,bits)=>g.reduce((v,x)=>v|(((1n<<BigInt(bits))-1n)<<BigInt(step*x)),0n);
const MA=mask([0,2,6],32,32),MB=mask([0,4,6],32,32),REP=mask([0,1,2,3],64,1);
const pack=a=>a.reduceRight((v,x)=>(v<<16n)|BigInt(x),0n);
let proofWindows=0;
for(const [shapes,positions] of [[A,[0,2,6]],[B,[0,4,6]]])for(const x of positions){const p=32*x;let lower=0n,diag=0n;for(const {g,s} of shapes)for(const a of g)for(const b of g){const k=16*(a+b),bound=H*H*BigInt(s.length*2*4);if(k===p&&a===b&&a===x){diag+=bound;continue;}if(k<p)lower+=bound<<BigInt(k);else if(k<p+32)throw Error("collision");}if(lower>=(1n<<BigInt(p))||diag+(lower>>BigInt(p))>=1n<<32n)throw Error("carry");proofWindows++;}
function raw(shapes,v,w){let sum=0n;for(const {g,s} of shapes){const m=mask(g,16,13);for(const j of s)for(const z of [v,w]){const x=(z>>BigInt(16*j))&m;sum=(sum+x*x)&U;}}return sum;}
let seed=0x3460c4;const rng=()=>seed=(Math.imul(seed,1664525)+1013904223)>>>0;
let pairs=0;
for(let i=0;i<2048;i++){let total=0n,expected=0n;for(let chunk=0;chunk<8;chunk++){let a=0n,b=0n;for(let j=0;j<4;j++){let v=Array.from({length:16},(_,k)=>i===0?6144:i===1?0:i===2?(k%2?6144:0):rng()%6145),w=Array.from({length:16},(_,k)=>i===0?6144:i===1?0:i===2?(k%2?0:6144):rng()%6145);a=(a+raw(A,pack(v),pack(w)))&U;b=(b+raw(B,pack(v),pack(w)))&U;expected+=BigInt([...v,...w].reduce((s,x)=>s+x*x,0));pairs++;}total+=(a&MA)+(b&MB);}if(((total*REP)&U)>>192n!==expected)throw Error("total mismatch");}
const result={proof_windows:proofWindows,full_input_cases:2048,word_pairs:pairs,result:"passed"};
console.log(JSON.stringify(result));
