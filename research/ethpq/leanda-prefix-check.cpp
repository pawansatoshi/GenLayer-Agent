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
