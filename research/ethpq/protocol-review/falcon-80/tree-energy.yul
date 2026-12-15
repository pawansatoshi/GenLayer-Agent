// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// See energy-check.py for bounds and exact arithmetic tests.
object "FalconTreeEnergy" { code {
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
  function squarePair(v,w) -> out {
    { let m := 0x1fff00001fff
      let a := and(v,m)
      let b := and(w,m)
      let c := and(shr(16,v),m)
      let d := and(shr(16,w),m)
      out := and(add(add(mul(a,a),mul(b,b)),add(mul(c,c),mul(d,d))),0xffffffff00000000ffffffff) }
    { let m := 0x1fff0000000000001fff00001fff
      let a := and(shr(64,v),m)
      let b := and(shr(64,w),m)
      let c := and(shr(80,v),m)
      let d := and(shr(80,w),m)
      out := add(out,and(add(add(mul(a,a),mul(b,b)),add(mul(c,c),mul(d,d))),0xffffffff000000000000000000000000ffffffff00000000ffffffff)) }
    { let m := 0x1fff00001fff0000000000001fff
      let a := and(shr(128,v),m)
      let b := and(shr(128,w),m)
      let c := and(shr(144,v),m)
      let d := and(shr(144,w),m)
      out := add(out,and(add(add(mul(a,a),mul(b,b)),add(mul(c,c),mul(d,d))),0xffffffff00000000ffffffff000000000000000000000000ffffffff)) }
  }
} }
