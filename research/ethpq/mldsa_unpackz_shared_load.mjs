// SPDX-License-Identifier: MIT
// Arithmetic model of the accepted ZKNOX ML-DSA-44 reference and PR #224.
// Prior art: https://github.com/MuncleUscles/pq-ratchets/pull/224
// Independent feasibility checks, not an official verifier or a submitted rung.
function screen() {
  const Q=8380417n, F=(1n<<18n)-1n, N=(1n<<234n)-1n;
  const M3=(1n<<30n)|(1n<<108n)|(1n<<186n);
  const D=0x303fffc000000000f0ff3f0000000003f3fc3c000000000ffff03n;
  const mask72=(1n<<72n)-1n;
  const mask256=(1n<<256n)-1n;
  let norm=0, valid=0;
  for(let f=0n;f<=F;f++){
    const z=131072n-f,w=(1n<<31n)+z;
    const p=(w-((w>>18n)&8191n))&((1n<<23n)-1n);
    const expected=(z+Q)%Q;
    const ok=f>=79n&&f<=262065n;
    const flag=((( ((1n<<31n)+131072n+78n-w)&F)+((1n<<31n)-157n))>>31n)===1n;
    if(p!==expected||ok!==flag)throw Error("scalar mismatch");
    norm++;if(ok)valid++;
  }
  function load(bytes,off){let v=0n;for(let i=0;i<32;i++)v=(v<<8n)|BigInt(bytes[off+i]||0);return v}
  function gather(l,h){return ((l*(M3>>5n)%N)&D)|((h*(M3<<32n)%(N<<22n))&(D<<32n))}
  let count=0;let seed=0x12fa9283;
  function randomByte(){seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;return seed&255}
  function check(bytes,off){
    const word=load(bytes,off);
    const old=gather(word>>179n,load(bytes,off+9)>>184n);
    const shared=gather(word>>179n,(word>>112n)&mask72);
    if(old!==shared)throw Error("shared gather mismatch");
    const swapped=(shared ^ ((((shared>>16n)^shared)&0x3fc000003fc00000ff000000ff000003fc000003fc00000ff000000ffn)*0x10001n))&mask256;
    let raw=0n;for(let i=0;i<18;i++)raw|=BigInt(bytes[off+i]||0)<<BigInt(8*i);
    let expected=0n;
    for(let lane=0;lane<4;lane++){
      expected|=((raw>>BigInt(18*lane))&F)<<BigInt(64*lane);
      expected|=((raw>>BigInt(18*(lane+4)))&F)<<BigInt(64*lane+32);
    }
    if(swapped!==expected)throw Error("lane layout mismatch");
    count++;
  }
  check(new Array(32).fill(0),0);
  check(new Array(32).fill(255),0);
  for(let b=0;b<256;b++){let v=new Array(32).fill(0);v[b>>3]=1<<(b&7);check(v,0)}
  for(let i=0;i<4096;i++)check(Array.from({length:32},randomByte),0);
  return {scalar_inputs:norm,strict_norm_accepted:valid,strict_norm_rejected:norm-valid,gather_checks:count,shared_load_equivalence:"tested",estimated_gas:"not_measured",official_equivalence:false};
}
console.log(JSON.stringify(screen(),null,2));
