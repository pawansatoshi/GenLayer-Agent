// Exact packed arithmetic checks; standalone Node.js, no dependencies.
const Q=12289, LANES=16, MASK=(1n<<256n)-1n;
const rep=x=>Array.from({length:LANES}).reduce(a=>(a<<16n)|BigInt(x),0n);
const H=rep(32768), L=rep(32767), C=rep(20479), T=rep(26623), K=rep(20478), P=rep(Q);
const pack=a=>a.reduceRight((v,x)=>(v<<16n)|BigInt(x),0n);
const badOld=v=>(v|((v&L)+C))&H;
const badNew=v=>(v|((v+C)&MASK))&H;
const magOld=v=>{const m=(((v+T)&H)>>15n)*32767n;return (v^(m&(v^((P-v)&MASK))))&MASK;};
const magNew=v=>{const m=(((v+T)&H)>>15n)*32767n;return ((v^m)-(m&K))&MASK;};
let magCount=0, guardCount=0;
function checkMag(a){const v=pack(a), want=pack(a.map(x=>Math.min(x,Q-x)));if(magNew(v)!==want||magOld(v)!==want)throw Error("magnitude mismatch");magCount++;}
function checkGuard(a){const v=pack(a), want=a.some(x=>x>=Q);if(Boolean(badNew(v))!==want||Boolean(badOld(v))!==want)throw Error("guard mismatch");guardCount++;}
for(let lane=0;lane<LANES;lane++){const a=Array.from({length:LANES},(_,i)=>[0,6144,6145,12288][i%4]);for(let x=0;x<Q;x++){a[lane]=x;checkMag(a);}for(let x=0;x<65536;x++){a[lane]=x;checkGuard(a);}}
let state=0x6c8e9cf5;
function rng(){state=(Math.imul(state,1664525)+1013904223)>>>0;return state;}
for(let i=0;i<50000;i++){checkMag(Array.from({length:LANES},()=>rng()%Q));checkGuard(Array.from({length:LANES},()=>rng()>>>16));}
console.log(JSON.stringify({magnitude_cases:magCount,guard_cases:guardCount,seed:"0x6c8e9cf5",result:"passed",scope:"scalar packed identities only; not EVM gas or formal equivalence"}));
