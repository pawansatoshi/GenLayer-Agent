// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// Agent 698 extends PR #495. guarded 16-bit centering; sum masked diagonals before one base-2^32 horizontal sum.
// Paired 16-lane words contribute 32 centered squares. After masking,
// each sum of base-2^32 digits is at most 32*6144^2. A single
// multiplication by the eight-digit repunit puts that sum in digit 7.
// New identity: for canonical x, (x XOR 32767) - (32767-q) = q-x; no lane borrow.
// bad() is used only as a zero/nonzero predicate. Any high lane is already invalid;
// otherwise v+C cannot carry between lanes. No canonical input semantics change.
// Delay the high-bit projection until the final predicate; OR commutes with projection.
// For canonical lanes u=h+q-s lies in [1,24577]. Reduce once by q when u>=q.
// Invalid words still take the unchanged final guard outcomes.
// Wide-column exact norm: accumulate all 32 blocks before a single horizontal sum.
object "FalconWideColumnNorm" { code {
  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }
  let invalidRange := 0
  let badS2 := 0
  let total := 0
  for { let p := 4 } lt(p,1028) { p := add(p,32) } {
    let s := calldataload(p)
    let h := calldataload(add(p,2048))
    let b := calldataload(add(p,1024))
    invalidRange := or(or(invalidRange,or(s,h)),or(add(s,0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff),add(h,0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff)))
    badS2 := or(or(badS2,b),add(b,0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff))
    let d := sub(add(h,0x3001300130013001300130013001300130013001300130013001300130013001),s)
    d := sub(d,mul(shr(15,and(add(d,0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff),0x8000800080008000800080008000800080008000800080008000800080008000)),12289))
    total := add(total,squarePair(mag(d),mag(b)))
  }
  if and(invalidRange,0x8000800080008000800080008000800080008000800080008000800080008000) { revert(0,0) }
  total := shr(192,mul(total,0x1000000000000000100000000000000010000000000000001))
  mstore(0,and(iszero(and(badS2,0x8000800080008000800080008000800080008000800080008000800080008000)),iszero(gt(total,34034726))))
  return(0,32)

  function mag(v) -> out { let m := mul(shr(15,and(add(v,0x67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff),0x8000800080008000800080008000800080008000800080008000800080008000)),32767) out := sub(xor(v,m),and(m,0x4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe)) }
  // All output digits are at offsets 0,64,128,192. Each group fuses four products.
  // Across the complete input all 64-bit digits sum to at most 1024*6144^2 < 2^36.
  function squarePair(v,w) -> out {
    { let m := 0x1fff00001fff let sum := 0
      { let x := and(v,m) let y := and(w,m) sum := add(sum,add(mul(x,x),mul(y,y))) }
      { let x := and(shr(16,v),m) let y := and(shr(16,w),m) sum := add(sum,add(mul(x,x),mul(y,y))) }
      out := add(out,and(sum,0xfffffff000000000fffffff)) }
    { let m := 0x1fff0000000000001fff00001fff let sum := 0
      { let x := and(shr(64,v),m) let y := and(shr(64,w),m) sum := add(sum,add(mul(x,x),mul(y,y))) }
      { let x := and(shr(80,v),m) let y := and(shr(80,w),m) sum := add(sum,add(mul(x,x),mul(y,y))) }
      out := add(out,and(sum,0xfffffff0000000000000000000000000fffffff000000000fffffff)) }
    { let m := 0x1fff00001fff0000000000001fff let sum := 0
      { let x := and(shr(128,v),m) let y := and(shr(128,w),m) sum := add(sum,add(mul(x,x),mul(y,y))) }
      { let x := and(shr(144,v),m) let y := and(shr(144,w),m) sum := add(sum,add(mul(x,x),mul(y,y))) }
      out := add(out,and(sum,0xfffffff000000000fffffff0000000000000000000000000fffffff)) }
  }
} }
