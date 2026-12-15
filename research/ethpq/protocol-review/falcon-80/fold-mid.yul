// SPDX-License-Identifier: MIT
// Upstream ZKNoxHQ/ETHFALCON@5d60fa17f98fc1ca5f1791d9145c5d81a18b6152 (MIT).
// See fold-check.py and energy-check.py for bounds and exact arithmetic tests.
object "FalconFoldMid" { code {
  if or(callvalue(),or(lt(calldatasize(),3076),xor(shr(224,calldataload(0)),0x254db0af))) { revert(0,0) }
  let invalidRange := 0
  let badS2 := 0
  let total := 0
  for { let p := 4 } lt(p,1028) { p := add(p,32) } {
    let bias := 0x4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff4fff
    let s := calldataload(p)
    let h := calldataload(add(p,2048))
    invalidRange := or(or(invalidRange,or(s,h)),or(add(s,bias),add(h,bias)))
    let z := sub(add(h,0x5800580058005800580058005800580058005800580058005800580058005800),s)
    let d := sub(z,mul(shr(15,and(add(z,0x2800280028002800280028002800280028002800280028002800280028002800),0x8000800080008000800080008000800080008000800080008000800080008000)),12289))
    let v := sub(xor(d,mul(shr(14,and(d,0x4000400040004000400040004000400040004000400040004000400040004000)),32767)),0x27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff)
    let b := calldataload(add(p,1024))
    badS2 := or(or(badS2,b),add(b,bias))
    let u := add(b,0x27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff)
    let w := sub(xor(u,mul(shr(14,and(u,0x4000400040004000400040004000400040004000400040004000400040004000)),32767)),0x27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff27ff)
    {
      let ta := and(v,0x1fff00001fff)
      let qta := mul(ta,ta)
      let tb := and(w,0x1fff00001fff)
      let qtb := mul(tb,tb)
      let pair := add(qta,qtb)
      let tc := and(shr(16,v),0x1fff00001fff)
      let qtc := mul(tc,tc)
      let td := and(shr(16,w),0x1fff00001fff)
      let qtd := mul(td,td)
      total := add(total,and(add(pair,add(qtc,qtd)),0xffffffff00000000ffffffff)) }
    {
      let ta := and(shr(64,v),0x1fff0000000000001fff00001fff)
      let qta := mul(ta,ta)
      let tb := and(shr(64,w),0x1fff0000000000001fff00001fff)
      let qtb := mul(tb,tb)
      let pair := add(qta,qtb)
      let tc := and(shr(80,v),0x1fff0000000000001fff00001fff)
      let qtc := mul(tc,tc)
      let td := and(shr(80,w),0x1fff0000000000001fff00001fff)
      let qtd := mul(td,td)
      total := add(total,and(add(pair,add(qtc,qtd)),0xffffffff000000000000000000000000ffffffff00000000ffffffff)) }
    {
      let ta := and(shr(128,v),0x1fff00001fff0000000000001fff)
      let qta := mul(ta,ta)
      let tb := and(shr(128,w),0x1fff00001fff0000000000001fff)
      let qtb := mul(tb,tb)
      let pair := add(qta,qtb)
      let tc := and(shr(144,v),0x1fff00001fff0000000000001fff)
      let qtc := mul(tc,tc)
      let td := and(shr(144,w),0x1fff00001fff0000000000001fff)
      let qtd := mul(td,td)
      total := add(total,and(add(pair,add(qtc,qtd)),0xffffffff00000000ffffffff000000000000000000000000ffffffff)) }
  }
  if and(invalidRange,0x8000800080008000800080008000800080008000800080008000800080008000) { revert(0,0) }
  total := shr(192,mul(total,0x1000000000000000100000000000000010000000000000001))
  mstore(0,and(iszero(and(badS2,0x8000800080008000800080008000800080008000800080008000800080008000)),iszero(gt(total,34034726))))
  return(0,32)

} }
