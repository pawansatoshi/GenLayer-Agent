// Wide-column norm certificate checks (standalone Node.js).
const groups=[{"g":[0,2],"s":[0,1]},{"g":[0,2,6],"s":[4,5]},{"g":[0,4,6],"s":[8,9]}],H=6144n,M=(1n<<256n)-1n,P=(1n<<28n)-1n;
const rep=(v,step,n)=>Array.from({length:n},(_,i)=>v<<BigInt(step*i)).reduce((a,b)=>a|b,0n);
const lanes=groups.flatMap(({g,s})=>s.flatMap(a=>g.map(x=>a+x))).sort((a,b)=>a-b);
if(lanes.join(",")!==Array.from({length:16},(_,i)=>i).join(","))throw Error("not partition");
let checks=0;
for(const {g} of groups)for(const x of g){const p=32*x;let lower=0n;for(const a of g)for(const b of g){if(a===x&&b===x)continue;let k=16*(a+b);if(k<p)lower+=H*H<<BigInt(k);else if(k<p+28)throw Error("collision");}if(lower*4n>=(1n<<BigInt(p))||p+28>256)throw Error("carry");checks++;}
const pack=a=>a.reduceRight((v,x)=>(v<<16n)|BigInt(x),0n);
function pair(v,w){let result=0n;for(const {g,s} of groups){const m=g.reduce((a,x)=>a|(8191n<<BigInt(16*x)),0n),o=g.reduce((a,x)=>a|(P<<BigInt(32*x)),0n);let sum=0n;for(const shift of s)for(const z of [v,w]){let x=(z>>BigInt(16*shift))&m;sum=(sum+x*x)&M;}result+=sum&o;}return result;}
let seed=0x346064;const rnd=()=>seed=(Math.imul(seed,1664525)+1013904223)>>>0;
let blocks=0;for(let i=0;i<2048;i++){let acc=0n,expected=0n;for(let j=0;j<32;j++){let a=Array.from({length:16},(_,k)=>i===0?6144:i===1?0:i===2?(k%2?6144:0):rnd()%6145),b=Array.from({length:16},(_,k)=>i===0?6144:i===1?0:i===2?(k%2?0:6144):rnd()%6145);let out=pair(pack(a),pack(b));if(out&(rep(0xffffffffn,64,4)<<32n))throw Error("upper lane bits");acc+=out;expected+=BigInt([...a,...b].reduce((s,x)=>s+x*x,0));blocks++;}if(((acc*rep(1n,64,4))&M)>>192n!==expected)throw Error("packed total");}
const result={proof_windows:checks,full_input_cases:2048,word_pairs:blocks,max_total:Number(1024n*H*H),result:"passed"};
console.log(JSON.stringify(result));
