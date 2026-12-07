# LeanDA membership weights: shared high-bit prefix evaluation

Status: candidate research note; not an accepted ETHPQ contribution. Do not claim GLP from this file.

## Scope and pinned sources

EIP-8479 draft, ethereum/EIPs PR #12604, head 6884a13b7afebc2fab68d6354964f06df53b80f4, EIPS/eip-8479.md: https://github.com/ethereum/EIPs/blob/6884a13b7afebc2fab68d6354964f06df53b80f4/EIPS/eip-8479.md (Guest Validation, Reed–Solomon Field and Challenge Derivation). Target: verified-ethereum Frontier #6. The draft defines fixed 262144-byte blobs, k=8192, 2k=16384 symbols, and two ordered field challenges shared across all blobs in a batch. This note studies the exact membership weight evaluation; it does not alter the guest predicate or claim an implementation refinement.

Related work: verified-ethereum PR #32 proves shared-challenge acceptance via batch syndrome rank; PR #217 audits the pinned EIP-8479/EIP-8288 interface and changes of parameters. Neither PR's description claims the prefix-sharing arithmetic count derived here. A search of open and historical PRs for LeanDA membership weights/precompute, membership vector, prefix reuse, and Reed Solomon product tree found no matching title or description. This is provisional novelty screening, not proof of novelty; compare full credited artifacts and open PRs before submitting. Do not duplicate a related result.

## Exact identity and proof

Let K be the specified GF(2^64) and F the specified quadratic extension. For 0 <= i < 2^14 let x_i=K(i). Let S_j be the F2-span of 1,t,...,t^(j-1); c_j=s_j(t^j), where s_0(X)=X and s_(j+1)(X)=s_j(X)(s_j(X)+c_j). Each s_j is additive by induction in characteristic two: the recurrence is s_j^2+c_j*s_j, a sum of additive maps. Its roots are exactly S_j, since the two cosets S_j and t^j+S_j give 2^(j+1) distinct roots of the monic polynomial of degree 2^(j+1). In particular c_j!=0.

For fixed challenge q in F define f_j(i)=1+q^(2^j)*s_j(x_i)/c_j, j=0,...,12. If i and i' have the same high bits (floor(i/2^j)=floor(i'/2^j)), x_i+x_i' lies in S_j. Additivity and vanishing imply f_j(i)=f_j(i'). Therefore one factor per high-bit prefix suffices.

Set A_12[p]=f_12(p*2^12), p=0,...,3. Descend j=11,...,0 with A_j[p]=A_(j+1)[floor(p/2)]*f_j(p*2^j), for p=0,...,2^(14-j)-1. By induction A_j[floor(i/2^j)] equals product of f_l(i) for l=j,...,12. In particular A_0[i] is exactly the reference membership weight for every i and every q. Thus for each blob, dotting its symbols with A_0 produces exactly the original residual. Retain both challenge tables and evaluate each blob/challenge residual independently; no aggregation of residuals or change to acceptance/soundness assumptions is proposed.

## Exact arithmetic counts

Count only extension-field multiplications combining the already computed factors, not squarings, factor generation, base-field inverses, scalar multiplications, memory, dot products, or Keccak. The reference product can skip multiplying its first factor by 1: 16384*12=196608 products per challenge. The shared tree uses 8+16+...+16384=32760 products, with 4 initial factors copied. Reduction: 83.3374% (163848 fewer) per challenge. There are 32764 unique factors versus 212992 reference factor instances. Since the EIP derives the same pair of challenges from the entire ordered commitment list, cache only within that batch and never across unrelated seeds. For six blobs, two challenges, naive independent reference weight evaluation takes 2*6*196608=2359296 factor-combining products; shared evaluation needs 65520. Dot products still require 2*6*16384=196608 symbol-weight multiplications. These are analytical counts, not measured prover cycles, gas or end-to-end speedups. For fairness, if reference already caches per-batch weights, the comparable factor-product reduction remains 83.3374%, not the six-blob comparison. Memory tradeoff and factor generation optimizations are outside the claimed count.

## Reproduction

Save the C++17 block below to check.cpp and compile without NDEBUG: g++ -O2 -std=c++17 check.cpp -o /tmp/leanda-prefix-check && /tmp/leanda-prefix-check

The exact GF(2^64) modulus reduction uses 0x1b; Y^2=tY+1 in characteristic two. It computes constants, checks inversion and compares every reference weight with every prefix weight for four deterministic challenges (zero, one and two nontrivial extension elements). Local execution returned four PASS lines, each covering 16384 weights and asserting 32760 shared products; 65536 equality checks total. Tests are corroboration; the universal identity is the mathematical induction above, not the finite test. Not a Lean six-checker verified theorem, not a measured gas/proving-cost benchmark, not a full production Rust refinement, not a new soundness theorem. Further source pin validation, official PNP record formatting and preflight, novelty assessment and a signed research PR are required before seeking credit.


```cpp
#include <cstdint>
#include <array>
#include <vector>
#include <cassert>
#include <iostream>
using U=uint64_t;
U mul(U a,U b){U r=0;while(b){if(b&1)r^=a;b>>=1;bool hi=a>>63;a<<=1;if(hi)a^=0x1b;}return r;}
U inv(U a){assert(a); U r=1; for(int i=63;i>=0;--i){r=mul(r,r);if(i!=0)r=mul(r,a);}assert(mul(a,r)==1);return r;}
struct F{U lo,hi;bool operator==(const F&b)const{return lo==b.lo&&hi==b.hi;}};
F add(F a,F b){return {a.lo^b.lo,a.hi^b.hi};}
F scale(F a,U b){return {mul(a.lo,b),mul(a.hi,b)};}
F times(F a,F b){U ac=mul(a.lo,b.lo),bd=mul(a.hi,b.hi);return {ac^bd,mul(a.lo^a.hi,b.lo^b.hi)^ac^bd^mul(bd,2)};}
int main(){
 constexpr unsigned n=16384,m=13;
 std::array<U,m> c{},ic{};
 for(unsigned j=0;j<m;j++){
  U v=U(1)<<j;
  for(unsigned h=0;h<j;h++)v=mul(v,v^c[h]);
  c[j]=v;ic[j]=inv(v);
 }
 for(F q:std::array<F,4>{{{0,0},{1,0},{0x123456789abcdef0ULL,0xfedcba9876543210ULL},{0xffffffffffffffffULL,0x88aacc55dd772211ULL}}}){
  std::array<F,m> pow{};pow[0]=q;
  for(unsigned j=1;j<m;j++)pow[j]=times(pow[j-1],pow[j-1]);
  std::array<std::vector<F>,m> factors;
  for(unsigned j=0;j<m;j++){
   for(unsigned p=0;p<(n>>j);p++){
    U v=U(p)<<j;
    for(unsigned h=0;h<j;h++)v=mul(v,v^c[h]);
    factors[j].push_back(add({1,0},scale(pow[j],mul(v,ic[j]))));
   }
  }
  std::vector<F> prefix=factors[m-1];unsigned products=0;
  for(int j=m-2;j>=0;j--){
   std::vector<F> next;
   for(unsigned p=0;p<factors[j].size();p++){
    next.push_back(times(prefix[p>>1],factors[j][p]));products++;
   }
   prefix=std::move(next);
  }
  assert(products==32760);
  for(unsigned i=0;i<n;i++){
   U v=i;F ref{1,0};
   for(unsigned j=0;j<m;j++){
    ref=times(ref,add({1,0},scale(pow[j],mul(v,ic[j]))));
    v=mul(v,v^c[j]);
   }
   assert(ref==prefix[i]);
  }
  std::cout<<"PASS: 16384 weights, "<<products<<" shared products\n";
 }
}

```
