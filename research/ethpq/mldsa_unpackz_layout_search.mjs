// SPDX-License-Identifier: MIT
// ML-DSA unpackz research, bounded structural screen; prior art pq-ratchets #224.
// No claim of universal impossibility or official verification.
// All carry checks deliberately overapproximate simultaneous input bits.
function carrySafe(w,width,n,k,shifts,cyclic){
  const count=new Uint8Array(n),owner=new Int16Array(n).fill(-1),incoming=new Uint8Array(n);
  for(const s of shifts)for(let i=0;i<width;i++){
    let t=i+s;
    if(cyclic)t%=n;else if(t>=n)break;
    count[t]++;owner[t]=i;
  }
  if(w.some(([i,o])=>count[o-k]!==1||owner[o-k]!==i))return false;
  let carry=cyclic?shifts.length:0;
  for(let round=0;round<(cyclic?4:1);round++)for(let p=0;p<n;p++){
    incoming[p]=carry;carry=(carry+count[p])>>1;
  }
  if(w.some(([i,o])=>incoming[o-k]))return false;
  return !cyclic||count.some((v,i)=>v+incoming[i]===0);
}
function chunkSearch(){
  const out=Array.from({length:144},(_,b)=>{const f=Math.floor(b/18);return 64*(f%4)+32*(f>>2)+b%18});
  const table=new Map();let tested=0;
  for(let start=0;start<18;start++)for(let end=start+1;end<=18;end++){
    const w=[];for(let b=start*8;b<end*8;b++)w.push([(end-1-(b>>3))*8+(b&7),out[b]]);
    const width=8*(end-start),mi=Math.min(...w.map(x=>x[1])),ma=Math.max(...w.map(x=>x[1]));
    let best=null,s=[...new Set(w.map(([i,o])=>o-i))];tested++;
    if(s.every(x=>x>=0)&&carrySafe(w,width,256,0,s,false))best={kind:"mul",s,k:0,n:256};
    if(!best){outer:for(let k=0;k<=mi;k++)for(let n=Math.max(width+1,ma-k+1);n<=256-k;n++){
      s=[...new Set(w.map(([i,o])=>((o-k-i)%n+n)%n))];tested++;
      if(carrySafe(w,width,n,k,s,true)){best={kind:"mulmod",s,k,n};break outer;}
    }}
    if(best)table.set(start+":"+end,best);
  }
  const dp=Array(19).fill(null);dp[0]={cost:0,parts:[]};
  for(let j=1;j<=18;j++)for(let i=0;i<j;i++){
    const p=table.get(i+":"+j);if(!p||!dp[i])continue;
    const cost=dp[i].cost+(p.kind==="mul"?26:32)+(i?3:0);
    if(!dp[j]||cost<dp[j].cost)dp[j]={cost,parts:[...dp[i].parts,{start:i,end:j,...p}]};
  }
  return {tested,admitted_intervals:table.size,max_chunk_bytes:Math.max(...[...table.keys()].map(k=>{const [a,b]=k.split(":").map(Number);return b-a})),best_structural_partition:dp[18],cost_is_heuristic_not_measured:true};
}
function forwardMultiplySearch(){
  const g=[];for(let b=0;b<72;b++)g.push({i:(8-(b>>3))*8+(b&7),o:64*Math.floor(b/18)+b%18});
  let cases=0,nodes=0,found=0;
  for(let d=1;d<=96;d++)for(let n=Math.max(73,210-d);n<=256;n++){
    const opts=g.map(({i,o})=>[o,o-d].filter(p=>p>=0&&p<n).map(p=>(p-i+n)%n));
    if(opts.some(x=>!x.length))continue;
    const seen=new Set();let solutions=0;cases++;
    function dfs(s){
      if(solutions>=6||s.length>6)return;
      const key=s.slice().sort((a,b)=>a-b).join(",");if(seen.has(key))return;seen.add(key);nodes++;
      const missing=opts.filter(x=>!x.some(k=>s.includes(k)));
      if(missing.length){if(s.length===6)return;missing.sort((a,b)=>a.length-b.length);for(const k of missing[0])dfs([...s,k]);return;}
      const c=new Uint8Array(n),owner=new Int16Array(n).fill(-1),inc=new Uint8Array(n);
      for(const k of s)for(let i=0;i<72;i++){const t=(i+k)%n;c[t]++;owner[t]=i;}
      let carry=s.length;for(let r=0;r<4;r++)for(let p=0;p<n;p++){inc[p]=carry;carry=(carry+c[p])>>1;}
      if(!c.some((v,i)=>v+inc[i]===0))return;
      const ps=g.map(({i,o})=>[o,o-d].filter(p=>p>=0&&p<n&&c[p]===1&&inc[p]===0&&owner[p]===i));
      if(ps.some(x=>!x.length))return;
      solutions++;found++;
    }
    dfs([]);
  }
  return {cases,nodes,admitted_first_half:found,scope:"72-bit first half; cyclic modulus 2^n-1; up to six shift terms; post-multiply shifts 0,d; 1<=d<=96"};
}
function reciprocalNorm(){
  // Check the exact inclusive interval with a scalar affine bit test.
  // This model does not establish packed-lane independence.
  const L=261987,hits=[];
  for(let n=18;n<=36;n++){
    const P=2**n,min=Math.floor((P-1)/(L+1))+1,max=Math.floor((P-1)/(L-1));
    for(let m=min;m<=max;m++){
      const lo=Math.max(P-79*m,-78*m+P-m+1,2*P-262066*m);
      const hi=Math.min(P-1-78*m,2*P-1-262065*m);
      if(lo<=hi)hits.push({n,m,lo,hi});
    }
  }
  let scalarChecks=0;
  for(const {n,m,lo} of hits)for(let f=0;f<262144;f++){
    const actual=Math.floor((m*f+lo)/2**n)%2===1;
    if(actual!==(f>=79&&f<=262065))throw Error("reciprocal threshold mismatch");
    scalarChecks++;
  }
  return {hits,scalar_checks:scalarChecks,packed_32_bit_lane_compatible:false};
}
const result={direct_chunks:chunkSearch(),forward_multiply:forwardMultiplySearch(),reciprocal_norm:reciprocalNorm(),official_equivalence:false,qualifying_candidate:false};
if(result.direct_chunks.max_chunk_bytes!==2||result.forward_multiply.admitted_first_half!==0||result.reciprocal_norm.hits[0]?.n!==35)throw Error("Unexpected search result: inspect revised hypotheses");
console.log(JSON.stringify(result,null,2));
