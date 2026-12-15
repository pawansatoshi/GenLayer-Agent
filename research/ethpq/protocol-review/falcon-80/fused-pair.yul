// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// Agent 698 extends PR #495. guarded 16-bit centering; sum masked diagonals before one base-2^32 horizontal sum.
// Paired 16-lane words contribute 32 centered squares. After masking,
// each sum of base-2^32 digits is at most 32*6144^2. A single
// multiplication by the eight-digit repunit puts that sum in digit 7.
object "FalconFusedPair" { code {
  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }
  let invalidRange := 0
  let badS2 := 0
  let total := 0
  for { let p := 4 } lt(p,1028) { p := add(p,32) } {
    let s := calldataload(p)
    let h := calldataload(add(p,2048))
    let b := calldataload(add(p,1024))
    invalidRange := or(invalidRange,or(bad(s),bad(h)))
    badS2 := or(badS2,bad(b))
    let d := sub(or(h,0x8000800080008000800080008000800080008000800080008000800080008000),s)
    d := and(add(d,mul(shr(15,and(not(d),0x8000800080008000800080008000800080008000800080008000800080008000)),12289)),0x7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff)
    total := add(total,shr(224,mul(0x0000000100000001000000010000000100000001000000010000000100000001,squarePair(mag(d),mag(and(b,0x7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff))))))
  }
  if invalidRange { revert(0,0) }
  mstore(0,and(iszero(badS2),iszero(gt(total,34034726))))
  return(0,32)
  function bad(v) -> out { out := and(or(v,add(and(v,0x7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff),0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff)),0x8000800080008000800080008000800080008000800080008000800080008000) }
  function mag(v) -> out { let m := mul(shr(15,and(add(v,0x67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff),0x8000800080008000800080008000800080008000800080008000800080008000)),32767) out := xor(v,and(m,xor(v,sub(0x3001300130013001300130013001300130013001300130013001300130013001,v)))) }
  // Pair two complete square sums before the projection. All ordered lower
  // products are bounded with a factor of two; the square digit needs 27 bits.
  function squarePair(v,w) -> out {
    { let m := 0x1fff0000000000001fff00001fff let x := and(v,m) let y := and(w,m) out := add(out,and(add(mul(x,x),mul(y,y)),0x7ffffff00000000000000000000000007ffffff0000000007ffffff)) }
    { let m := 0x1fff0000000000001fff00001fff let x := and(shr(16,v),m) let y := and(shr(16,w),m) out := add(out,and(add(mul(x,x),mul(y,y)),0x7ffffff00000000000000000000000007ffffff0000000007ffffff)) }
    { let m := 0x1fff00001fff00000000000000001fff let x := and(shr(64,v),m) let y := and(shr(64,w),m) out := add(out,and(add(mul(x,x),mul(y,y)),0x7ffffff0000000007ffffff0000000000000000000000000000000007ffffff)) }
    { let m := 0x1fff00001fff00000000000000001fff let x := and(shr(80,v),m) let y := and(shr(80,w),m) out := add(out,and(add(mul(x,x),mul(y,y)),0x7ffffff0000000007ffffff0000000000000000000000000000000007ffffff)) }
    { let m := 0x1fff00001fff00000000000000001fff let x := and(shr(128,v),m) let y := and(shr(128,w),m) out := add(out,and(add(mul(x,x),mul(y,y)),0x7ffffff0000000007ffffff0000000000000000000000000000000007ffffff)) }
    { let m := 0x1fff let x := and(shr(224,v),m) let y := and(shr(224,w),m) out := add(out,and(add(mul(x,x),mul(y,y)),0x7ffffff)) }
  }
} }
