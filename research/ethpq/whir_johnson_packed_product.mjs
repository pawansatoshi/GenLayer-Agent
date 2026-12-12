// SPDX-License-Identifier: MIT
// Independent WHIR Johnson-128 KoalaBear^5 arithmetic model.
// Reference: MuncleUscles/pq-ratchets baselines/whir-johnson128-coset8-evm/Reference.sol.
// No claim of measured EVM gas, official equivalence, or ledger eligibility.
const P=2130706433n,B=1n<<64n,M=(1n<<256n)-1n;
const mod=x=>(x%P+P)%P;
const pack=a=>a.reduce((s,x,i)=>s+(x<<BigInt(64*i)),0n);
const unpack=(w,n)=>Array.from({length:n},(_,i)=>(w>>BigInt(64*i))&(B-1n));
function reduce(t){
  t=t.slice();
  for(let k=8;k>=5;k--){t[k-5]+=t[k];t[k-3]-=t[k]}
  return t.slice(0,5).map(mod);
}
function check(a){if(a.length!==5||a.some(x=>x<0n||x>=P))throw Error("noncanonical field element")}
function reference(a,b){
  check(a);check(b);let t=Array(9).fill(0n);
  for(let i=0;i<5;i++)for(let j=0;j<5;j++)t[i+j]+=a[i]*b[j];
  return reduce(t);
}
function candidate(a,b){
  check(a);check(b);
  // Degree 2 low and degree 1 high pieces. Each packed digit
  // receives at most three products, hence 3(P-1)^2 < 2^64.
  // Low-low degree four exceeds word width: recover that coefficient
  // separately; the four lower digits of the wrapping product are exact.
  const al=a.slice(0,3),ah=a.slice(3),bl=b.slice(0,3),bh=b.slice(3);
  const low=[...unpack(pack(al)*pack(bl)&M,4),al[2]*bl[2]];
  const high=unpack(pack(ah)*pack(bh)&M,3);
  const c0=unpack(pack(al)*pack(bh)&M,4),c1=unpack(pack(ah)*pack(bl)&M,4);
  const t=Array(9).fill(0n);
  low.forEach((x,i)=>t[i]+=x);
  c0.forEach((x,i)=>t[i+3]+=x+c1[i]);
  high.forEach((x,i)=>t[i+6]+=x);
  return reduce(t);
}
function fold(layer,alpha,mul){
  for(const a of [...layer,...alpha])check(a);
  layer=layer.slice();
  for(let r=0;r<3;r++){
    const next=[];
    for(let i=0;i<layer.length;i+=2){
      const a=layer[i],b=layer[i+1],d=b.map((x,k)=>mod(x-a[k]));
      next.push(mul(alpha[r],d).map((x,k)=>mod(x+a[k])));
    }
    layer=next;
  }
  return layer[0];
}
if(3n*(P-1n)**2n>=B)throw Error("carry bound");
let seed=698;
function rand(){seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return BigInt(seed>>>0)%P}
const element=()=>Array.from({length:5},rand);
const vectors=[Array(5).fill(0n),Array(5).fill(P-1n),...Array.from({length:5},(_,i)=>Array.from({length:5},(_,j)=>i===j?P-1n:0n))];
let mulChecks=0,foldChecks=0;
function compare(a,b){if(String(reference(a,b))!==String(candidate(a,b)))throw Error("product mismatch");mulChecks++}
for(let a of vectors)for(let b of vectors)compare(a,b);
for(let i=0;i<16384;i++)compare(element(),element());
for(let i=0;i<1024;i++){
  const a=Array.from({length:8},element),alpha=Array.from({length:3},element);
  if(String(fold(a,alpha,reference))!==String(fold(a,alpha,candidate)))throw Error("fold mismatch");
  foldChecks++;
}
// Negative control: dropping the degree-four recovery is incorrect.
const x=[0n,0n,1n,0n,0n];
if(reference(x,x)[4]!==1n||unpack(pack(x.slice(0,3))**2n&M,4).some(v=>v!==0n))throw Error("negative control");
let rejected=false;try{candidate([P,0n,0n,0n,0n],x)}catch{rejected=true}if(!rejected)throw Error("range guard");
console.log(JSON.stringify({target:"whir-johnson128-coset8-evm",multiply_cases:mulChecks,fold_cases:foldChecks,
  packed_products:4,scalar_products:1,carry_bound:String(3n*(P-1n)**2n),radix:String(B),negative_controls:2,
  gas_measured:false,official_equivalence:false,limitation:"Fold tests use supplied canonical challenges, not transcript or ABI. Packing and extraction overhead not measured. Published 3811-gas frontier is not a fresh finalized ledger read."}));
