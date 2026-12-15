// Exact submitted kernel regression; no checker modification or official verdict.
// Artifact: https://github.com/pawansatoshi/pq-ratchets/blob/fe8331b051dfc1b027136e5e1410af9c7b9e707c/research/artifacts/agent698-gf128-sparse-karatsuba-9687.json
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
function validateKernel(artifact) {
  const hex=artifact.bytecode.replace(/^0x/,"");
  if(!/^[0-9a-f]+$/i.test(hex)||hex.length!==1918||artifact.target!=="leanpcs-gf128-mulfield-coset8-evm") throw Error("Unexpected artifact");
  const code=Array.from({length:hex.length/2},(_,i)=>parseInt(hex.slice(i*2,i*2+2),16));
  const W=(1n<<256n)-1n,M=(1n<<64n)-1n,entry=584;
  if(code[entry]!==0x5b||code[code.length-1]!==0x56) throw Error("Unexpected kernel boundary");
  function run(a,b,c) {
    const ret=1n, sentinel=0xabcdefn, stack=[sentinel,ret,(b<<64n)|(c<<192n),a];
    const pop=()=>{if(!stack.length)throw Error("underflow");return stack.pop();};
    let pc=entry, steps=0;
    while(pc<code.length) {
      const op=code[pc++];steps++;
      if(op===0x5b)continue;
      if(op===0x5f){stack.push(0n);continue;}
      if(op>=0x60&&op<=0x7f){let v=0n;for(let i=0;i<op-0x5f;i++)v=(v<<8n)|BigInt(code[pc++]);stack.push(v);continue;}
      if(op>=0x80&&op<=0x8f){let v=stack[stack.length-(op-0x7f)];if(v===undefined)throw Error("dup underflow");stack.push(v);continue;}
      if(op>=0x90&&op<=0x9f){let i=stack.length-1,j=i-(op-0x8f);if(j<0)throw Error("swap underflow");[stack[i],stack[j]]=[stack[j],stack[i]];continue;}
      if(op===0x50){pop();continue;}
      if(op===0x56){if(pc!==code.length||pop()!==ret||stack.length!==2||stack[0]!==sentinel||steps!==196)throw Error("Invalid return stack");return stack[1];}
      const x=pop(),y=pop();let v;
      switch(op){case 0x02:v=x*y;break;case 0x16:v=x&y;break;case 0x17:v=x|y;break;case 0x18:v=x^y;break;case 0x1b:v=x>=256n?0n:y<<x;break;case 0x1c:v=x>=256n?0n:y>>x;break;default:throw Error("Unsupported opcode "+op);}
      stack.push(v&W);
    }
    throw Error("No return");
  }
  function clmul(a,b){let p=0n;while(a){if(a&1n)p^=b;a>>=1n;b<<=1n;}return p;}
  function check(a,b,c){const expected=clmul(a,b)|(clmul(a,c)<<128n);if(run(a,b,c)!==expected)throw Error("Mismatch on canonical input");}
  let basis=0;for(let i=0;i<64;i++)for(let j=0;j<64;j++){check(1n<<BigInt(i),1n<<BigInt(j),0n);check(1n<<BigInt(i),0n,1n<<BigInt(j));basis+=2;}
  const edge=[0n,1n,15n,16n,1n<<63n,M,0x5555555555555555n,0xaaaaaaaaaaaaaaaan];
  let boundaries=0;for(const x of edge)for(const y of edge)for(const z of edge){check(x,y,z);boundaries++;}
  let seed=0x698522n;function random64(){seed^=(seed<<13n)&M;seed^=seed>>7n;seed^=(seed<<17n)&M;return seed&M;}
  for(let i=0;i<2048;i++)check(random64(),random64(),random64());
  return {runtime_bytes:code.length,kernel_entry:entry,kernel_instructions:196,basis,boundaries,random:2048,total:basis+boundaries+2048,official_equivalence:false,scope:"Concrete kernel regression only, not proof of whole-program equivalence"};
}
const artifact=JSON.parse(readFileSync(process.argv[2],'utf8'));
const sha=createHash('sha256').update(Buffer.from(artifact.bytecode.replace(/^0x/,''),'hex')).digest('hex');
if(sha!=='8c50b8d36f30bd7d0ad1abff5917545d3e5e689e983a61aed01e216d308c757a')throw Error('Wrong bytecode digest');
console.log(JSON.stringify({...validateKernel(artifact),bytecode_sha256:sha},null,2));
