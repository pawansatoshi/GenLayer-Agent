// Research-only polynomial certificate for the abstract sparse Karatsuba paired kernel.
// Each map represents a polynomial over GF(2), with XOR as symmetric difference.
// Main radix-16 products have at most 15 Boolean terms per coefficient.
// Correction products have no digit overlap. Hence parity projection is exact.
// This proves the abstract kernel, NOT compilation, ABI behavior or official EVM equivalence.
// Research context: https://arxiv.org/abs/1611.05101
// Candidate gas screen: https://github.com/pawansatoshi/GenLayer-Agent/actions/runs/48841415035
function certificate(){
  const WORD=256;
  const xor=(...maps)=>{const out=new Map();for(const m of maps)for(const [k,s] of m){let t=out.get(k);if(!t){t=new Set();out.set(k,t)}for(const v of s){if(t.has(v))t.delete(v);else t.add(v)}if(!t.size)out.delete(k)}return out};
  const shift=(m,d)=>new Map([...m].filter(([k])=>k+d<WORD).map(([k,s])=>[k+d,new Set(s)]));
  const residues=(side,r,low=false)=>{let out=new Map();if(side==="a"){for(let i=low? r:4+r;i<(low?4:64);i+=4)out.set(low?i:i-r,new Set([i]))}else{for(const lane of [0,128])for(let i=r;i<64;i+=4)out.set(lane+i-r,new Set([lane+i]))}return out};
  const counts=[];const multiply=(a,b,kind)=>{const out=new Map(), coeff=new Map();for(const [i,aa] of a)for(const [j,bb] of b){const k=i+j;if(k>=WORD)throw Error("Unexpected truncation");coeff.set(k,(coeff.get(k)||0)+1);let s=out.get(k);if(!s){s=new Set();out.set(k,s)}for(const x of aa)for(const y of bb){const id=x*256+y;if(s.has(id))s.delete(id);else s.add(id)}if(!s.size)out.delete(k)}const max=Math.max(0,...coeff.values());if(max>(kind==="main"?15:1))throw Error("Carry bound violated");if(kind==="main"&&[...coeff.keys()].some(k=>k%4!==0))throw Error("Unaligned radix");counts.push({kind,max});return out};
  const pair=(a,b,c,d)=>{const x=multiply(a,c,"main"),y=multiply(b,d,"main"),z=multiply(xor(a,b),xor(c,d),"main");return xor(x,shift(xor(x,y,z),1),shift(y,2))};
  const a=Array.from({length:4},(_,i)=>residues("a",i)),b=Array.from({length:4},(_,i)=>residues("b",i));
  const x=pair(a[0],a[1],b[0],b[1]),y=pair(a[2],a[3],b[2],b[3]),z=pair(xor(a[0],a[2]),xor(a[1],a[3]),xor(b[0],b[2]),xor(b[1],b[3]));
  const main=xor(x,shift(xor(x,y,z),2),shift(y,4));
  const low=xor(...Array.from({length:4},(_,i)=>residues("a",i,true)));
  const correction=xor(...b.map((m,i)=>multiply(low,shift(m,i),"correction")));
  const candidate=xor(main,correction);
  const ref=new Map();for(let i=0;i<64;i++)for(const lane of [0,128])for(let j=0;j<64;j++){const k=i+lane+j;let t=ref.get(k);if(!t){t=new Set();ref.set(k,t)}t.add(i*256+lane+j)}
  const size=m=>[...m.values()].reduce((a,s)=>a+s.size,0);
  const delta=xor(candidate,ref),negative=xor(main,ref);
  if(size(delta)!==0||size(negative)!==512||size(ref)!==8192)throw Error("Certificate or negative control failed");
  return {scope:"abstract_paired_kernel_polynomial_certificate",official_evm_equivalence:false,main_products:counts.filter(x=>x.kind==="main").length,correction_products:counts.filter(x=>x.kind==="correction").length,max_main_digit_coefficient:Math.max(...counts.filter(x=>x.kind==="main").map(x=>x.max)),max_correction_coefficient:Math.max(...counts.filter(x=>x.kind==="correction").map(x=>x.max)),reference_monomials:size(ref),candidate_monomials:size(candidate),residual_monomials:size(delta),negative_control_residual_monomials:size(negative),output_bit_positions:ref.size};
}
console.log(JSON.stringify(certificate(), null, 2));
