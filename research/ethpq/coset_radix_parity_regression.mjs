// Independent small-instance regression for the radix parity lemma.
// This is NOT an official verifier or an acceptance path.
function verifyGeometry() {
  const rows=[];
  const offsets=(n,s)=>Array.from({length:n},(_,i)=>i*s);
  function spread(x,positions){return positions.reduce((v,p,i)=>v|(((x>>BigInt(i))&1n)<<BigInt(p)),0n)}
  function cl(a,b){let v=0n;for(let i=0n;b>>i;i++)if((b>>i)&1n)v^=a<<i;return v}
  for(const [stride,n,m] of [[2,3,3],[3,5,5],[4,6,5]]){
    const a=offsets(n,stride),b=offsets(m,stride),mask=offsets(n+m-1,stride).reduce((v,i)=>v|(1n<<BigInt(i)),0n);
    let cases=0;
    for(let x=0;x<2**n;x++)for(let y=0;y<2**m;y++){
      const u=spread(BigInt(x),a),v=spread(BigInt(y),b);
      if(((u*v)&mask)!==cl(u,v))throw Error("Unexpected mismatch");
      cases++;
    }
    rows.push({stride,n,m,cases});
  }
  const u=0b01010101n, mask=offsets(7,2).reduce((v,i)=>v|(1n<<BigInt(i)),0n);
  if(((u*u)&mask)===cl(u,u))throw Error("Overflow negative control failed");
  return {rows,total:rows.reduce((s,r)=>s+r.cases,0),overflow_negative_control:"detected",scope:"small-instance regression only"};
}
console.log(JSON.stringify(verifyGeometry(),null,2));
