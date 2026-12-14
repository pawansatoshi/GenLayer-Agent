// Exact lane identities for deferred guard and biased reduction; no dependencies.
const N=16,Q=12289,MOD=(1n<<256n)-1n;
const rep=x=>Array.from({length:N}).reduce(v=>(v<<16n)|BigInt(x),0n);
const H=rep(32768),C=rep(20479),R=rep(Q),L=rep(32767),T=rep(26623),K=rep(20478);
const pack=a=>a.reduceRight((v,x)=>(v<<16n)|BigInt(x),0n);
const word=x=>x&MOD;
const oldBad=v=>(v|word(v+C))&H;
const newBad=v=>v|word(v+C);
const oldD=(h,s)=>{let d=word((h|H)-s);return word(d+((((~d)&H)>>15n)*BigInt(Q)))&L;};
const newD=(h,s)=>{let d=word(h+R-s);return word(d-(((word(d+C)&H)>>15n)*BigInt(Q)));};
const mag=v=>{let m=((word(v+T)&H)>>15n)*32767n;return word((v^m)-(m&K));};
let dc=0,gc=0,seed=0x34601214;
function rnd(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed;}
function checkD(h,s,b){let hw=pack(h),sw=pack(s),bw=pack(b);let expected=h.map((x,i)=>(x-s[i]+Q)%Q);let d=newD(hw,sw);if(d!==pack(expected)||d!==oldD(hw,sw)||mag(d)!==pack(expected.map(x=>Math.min(x,Q-x)))||mag(bw)!==mag(bw&L))throw Error("canonical reduction mismatch");dc++;}
function checkG(a,b,c){const x=pack(a),y=pack(b),z=pack(c);if(((newBad(x)|newBad(y))&H)!==(oldBad(x)|oldBad(y))||Boolean((newBad(x)|newBad(y))&H)!==[...a,...b].some(x=>x>=Q)||Boolean(newBad(z)&H)!==c.some(x=>x>=Q))throw Error("guard mismatch");gc++;}
for(let t=-(Q-1);t<Q;t++){let h=Array.from({length:N},(_,i)=>i%2?Math.max(0,t):Math.max(0,-t)),s=Array.from({length:N},(_,i)=>i%2?Math.max(0,-t):Math.max(0,t));checkD(h,s,Array(N).fill(Math.abs(t)));}
for(let i=0;i<50000;i++){let a=Array.from({length:N},()=>rnd()%Q),b=Array.from({length:N},()=>rnd()%Q),c=Array.from({length:N},()=>rnd()%Q);checkD(a,b,c);checkG(a,b,c);let x=Array.from({length:N},()=>rnd()>>>16),y=Array.from({length:N},()=>rnd()>>>16),z=Array.from({length:N},()=>rnd()>>>16);checkG(x,y,z);}
const result={canonical_reduction_cases:dc,guard_cases:gc,total:dc+gc,result:"passed",scope:"scalar word identities only"};
console.log(JSON.stringify(result));
