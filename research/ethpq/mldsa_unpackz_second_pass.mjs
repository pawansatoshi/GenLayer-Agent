// SPDX-License-Identifier: MIT
// Research-only independent arithmetic tests. Prior art: ZKNOX and pq-ratchets #224.
// Four carry-guarded ordinary-product gathers, followed by the existing delta swap.
function regression(){
const terms=[
[120,143,0x1n,0xffff03n],
[50,127,0x4000000000000000000100n,0xf0ff3f0000000003f3fc3c000000000000000n],
[16,95,0x400000000000000000000000000000001n,0x303fffc00000000000000000000000000000000ffff0300000000n],
[0,55,0x4000000000000000000100000000000000000004000000000000000n,0x303fffc000000000f0ff3f0000000003f3fc3c00000000000000000000000n]];
const DM=0x3fc000003fc00000ff000000ff000003fc000003fc00000ff000000ffn,F=(1n<<18n)-1n,W=(1n<<256n)-1n;
const mask=n=>(1n<<BigInt(n))-1n;
function check(x){
 let y=0n;
 for(const [lo,hi,m,d] of terms)y|=(((x>>BigInt(lo))&mask(hi-lo+1))*m&W)&d;
 const v=(y^((((y>>16n)^y)&DM)*0x10001n))&W;
 let raw=0n;for(let i=0;i<18;i++)raw|=((x>>BigInt(8*(17-i)))&255n)<<BigInt(8*i);
 let expected=0n;
 for(let i=0;i<8;i++)expected|=((raw>>BigInt(18*i))&F)<<BigInt(64*(i%4)+32*Math.floor(i/4));
 if(v!==expected)throw Error("direct gather mismatch");
}
check(0n);check(mask(144));for(let i=0;i<144;i++)check(1n<<BigInt(i));
let seed=69803;for(let j=0;j<4096;j++){let x=0n;for(let i=0;i<18;i++){seed^=seed<<13;seed^=seed>>>17;seed^=seed<<5;x=(x<<8n)|BigInt(seed&255)}check(x)}
for(let f=0n;f<=F;f++){
 const z=131072n-f,w=(1n<<31n)+z;
 const dual=((w+130993n)^(w-130994n))>>31n&1n;
 if((dual===1n)!==(f>=79n&&f<=262065n))throw Error("norm mismatch");
}
return {direct_gather_checks:4242,dual_bound_scalar_checks:262144,official_equivalence:false};
}
console.log(JSON.stringify(regression(),null,2));
