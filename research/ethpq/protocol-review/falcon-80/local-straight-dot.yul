// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// See dual-check.py for bounds and exact arithmetic tests.
object "FalconLocalStraightDot" { code {
  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }
  let invalidRange := 0
  let badS2 := 0
  let total := 0
  for { let p := 4 } lt(p,1028) { p := add(p,32) } {
    let bias := 0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff
    let s := calldataload(p)
    let h := calldataload(add(p,2048))
    invalidRange := or(or(invalidRange,or(s,h)),or(add(s,bias),add(h,bias)))
    let d := sub(add(h,0x3001300130013001300130013001300130013001300130013001300130013001),s)
    d := sub(d,mul(shr(15,and(add(d,bias),0x8000800080008000800080008000800080008000800080008000800080008000)),12289))
    let signv := mul(shr(15,and(add(d,0x67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff),0x8000800080008000800080008000800080008000800080008000800080008000)),32767)
    let v := sub(xor(d,signv),and(signv,0x4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe))
    let low := 0xffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff
    let ma := 0xffffffff00000000ffffffff00000000ffffffff00000000ffffffff
    let mb := 0xffffffffffffffff0000000000000000ffffffffffffffff
    let av := or(shl(32,and(v,ma)),and(shr(32,v),ma))
    let cv := or(shl(64,and(av,mb)),and(shr(64,av),mb))
    let rv := or(shl(128,cv),shr(128,cv))
    let ev := add(mul(and(v,low),and(rv,low)),mul(and(shr(16,v),low),and(shr(16,rv),low)))
    let b := calldataload(add(p,1024))
    badS2 := or(or(badS2,b),add(b,bias))
    let signw := mul(shr(15,and(add(b,0x67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff67ff),0x8000800080008000800080008000800080008000800080008000800080008000)),32767)
    let w := sub(xor(b,signw),and(signw,0x4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe4ffe))
    let aw := or(shl(32,and(w,ma)),and(shr(32,w),ma))
    let cw := or(shl(64,and(aw,mb)),and(shr(64,aw),mb))
    let rw := or(shl(128,cw),shr(128,cw))
    let ew := add(mul(and(w,low),and(rw,low)),mul(and(shr(16,w),low),and(shr(16,rw),low)))
    total := add(total,shr(224,add(ev,ew)))
  }
  if and(invalidRange,0x8000800080008000800080008000800080008000800080008000800080008000) { revert(0,0) }
  mstore(0,and(iszero(and(badS2,0x8000800080008000800080008000800080008000800080008000800080008000)),iszero(gt(total,34034726))))
  return(0,32)

} }
