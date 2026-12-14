// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// Agent 698 independent direct-energy dot-product experiment. Retains all
// ABI, canonical-range and centering guards of our diagonals baseline.
object "FalconReversedDot" { code {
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
    total := add(total,shr(224,add(dot(mag(d)),dot(mag(and(b,0x7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff))))))
  }
  if invalidRange { revert(0,0) }
  mstore(0,and(iszero(badS2),iszero(gt(total,34034726))))
  return(0,32)
  function bad(v) -> out { out := and(or(v,add(and(v,0x7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff7fff),0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff)),0x8000800080008000800080008000800080008000800080008000800080008000) }
  function mag(v) -> out { let m := mul(shr(15,and(add(v,0x67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff),0x8000800080008000800080008000800080008000800080008000800080008000)),32767) out := xor(v,and(m,xor(v,sub(0x3001300130013001300130013001300130013001300130013001300130013001,v)))) }
  // Split the 16 magnitude lanes into two base-2^32 vectors.
  // Reverse each vector, then multiply. Digit 7 is its exact self-dot product.
  // Across four products all coefficients are at most 32*6144^2 < 2^32.
  function reverse(v) -> out {
    let m := 0x00000000ffffffff00000000ffffffff00000000ffffffff00000000ffffffff
    v := or(shl(32,and(v,m)),and(shr(32,v),m))
    m := 0x0000000000000000ffffffffffffffff0000000000000000ffffffffffffffff
    v := or(shl(64,and(v,m)),and(shr(64,v),m))
    out := or(shl(128,v),shr(128,v))
  }
  function dot(v) -> out {
    let m := 0x0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff
    let e := and(v,m)
    let o := and(shr(16,v),m)
    out := add(mul(e,reverse(e)),mul(o,reverse(o)))
  }
} }
