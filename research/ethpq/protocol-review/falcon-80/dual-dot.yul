// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// See energy-check.py for bounds and exact arithmetic tests.
object "FalconDualDot" { code {
  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }
  let invalidRange := 0
  let badS2 := 0
  let total := 0
  for { let p := 4 } lt(p,1028) { p := add(p,32) } {
    let bias := 0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff
    let high := 0x8000800080008000800080008000800080008000800080008000800080008000
    let mid := 0x67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff
    let delta := 0x4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe
    let s := calldataload(p)
    let h := calldataload(add(p,2048))
    let b := calldataload(add(p,1024))
    invalidRange := or(or(invalidRange,or(s,h)),or(add(s,bias),add(h,bias)))
    badS2 := or(or(badS2,b),add(b,bias))
    let d := sub(add(h,0x3001300130013001300130013001300130013001300130013001300130013001),s)
    d := sub(d,mul(shr(15,and(add(d,bias),high)),12289))
    let signv := mul(shr(15,and(add(d,mid),high)),32767)
    let v := sub(xor(d,signv),and(signv,delta))
    let signw := mul(shr(15,and(add(b,mid),high)),32767)
    let w := sub(xor(b,signw),and(signw,delta))
    total := add(total,shr(224,add(dual(v),dual(w))))
  }
  if and(invalidRange,0x8000800080008000800080008000800080008000800080008000800080008000) { revert(0,0) }
  mstore(0,and(iszero(and(badS2,0x8000800080008000800080008000800080008000800080008000800080008000)),iszero(gt(total,34034726))))
  return(0,32)

  function dual(v) -> out {
    let r := v
    let m := 0x00000000ffffffff00000000ffffffff00000000ffffffff00000000ffffffff
    r := or(shl(32,and(r,m)),and(shr(32,r),m))
    m := 0x0000000000000000ffffffffffffffff0000000000000000ffffffffffffffff
    r := or(shl(64,and(r,m)),and(shr(64,r),m))
    r := or(shl(128,r),shr(128,r))
    m := 0xffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff
    out := add(mul(and(v,m),and(r,m)),mul(and(shr(16,v),m),and(shr(16,r),m)))
  }
} }
