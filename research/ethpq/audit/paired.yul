// SPDX-License-Identifier: MIT
// Upstream: leanEthereum/leanPCS@38432076ad4b8154f427f4e0eb851e8f799d8dc3 eip-draft-mulfield.md (MIT).
// foldCoset8(uint256[8],uint256[3],uint256), selector 0xebfa1a74: one enrolled k = 3 fold over the binary tower
// K = GF(2)[Y]/(Y^64+Y^4+Y^3+Y+1), E = K[X]/(X^2+YX+1), elements a0 | a1 << 64, same results and reverts as the
// pq-ratchets Reference.sol of leanpcs-gf128-mulfield-coset8-evm.
// Agent 698 extension of banse's MIT fold scaffold (pq-ratchets, 5356e453)
// and paired layout from PR #69. Sparse Karatsuba kernel from our PR #522.
// Keep the two limbs separate up to the final tower reduction. Use the same
// linear reduction on both lanes. The scalar last round occupies lane zero.
object "LeanPcsGf128Coset8" {
  code {
    if lt(calldatasize(), 388) { revert(0, 0) }
    let w1 := calldataload(36)
    let w5 := calldataload(164)
    let w6 := calldataload(196)
    let w7 := calldataload(228)
    let w11 := calldataload(356)
    if or(shr(128, or(w11, or(calldataload(324), or(calldataload(292), or(calldataload(260), or(w7, or(w6, or(w5, or(calldataload(132), or(calldataload(100), or(calldataload(68), or(w1, calldataload(4))))))))))))), xor(shr(224, calldataload(0)), 0xebfa1a74)) { revert(0, 0) }
    mstore(32, eq(xor(xor(xor(xor(xor(xor(xor(calldataload(4), w1), calldataload(68)), calldataload(100)), calldataload(132)), w5), w6), w7), w11))
    let k128 := shr(128, not(0))
    let k64 := shr(64, k128)
    let klm := or(k64, shl(128, k64))
    let n02 := xor(mulpk(calldataload(260), or(and(calldataload(4), k128), shl(128, calldataload(132))), k64, klm), or(and(w1, k128), shl(128, w5)))
    let n13 := xor(mulpk(calldataload(260), or(and(calldataload(68), k128), shl(128, w6)), k64, klm), or(and(calldataload(100), k128), shl(128, w7)))
    let f := xor(mulpk(calldataload(292), n02, k64, klm), n13)
    mstore(0, xor(shr(128,f), mulpk(calldataload(324), and(f,k128), k64, klm)))
    return(0,64)
    function mulpk(ch, E, m, lm) -> r {
      let a0 := and(ch, m)
      let a1 := and(shr(64, ch), m)
      let B0 := shl(64, and(E, lm))
      let B1 := and(E, shl(64, lm))
      let P1 := pcl(a1, B1)
      let X0 := xor(pcl(a0, B0), P1)
      let X1 := xor(xor(pcl(xor(a0, a1), xor(B0, B1)), X0), shl(1, P1))
      let h0 := and(shr(64,X0),lm)
      let v0 := and(xor(h0,xor(shr(63,h0),xor(shr(61,h0),shr(60,h0)))),lm)
      let u0 := xor(v0,shl(1,v0))
      let c0 := and(xor(X0,xor(u0,shl(3,u0))),lm)
      let h1 := and(shr(64,X1),lm)
      let v1 := and(xor(h1,xor(shr(63,h1),xor(shr(61,h1),shr(60,h1)))),lm)
      let u1 := xor(v1,shl(1,v1))
      let c1 := and(xor(X1,xor(u1,shl(3,u1))),lm)
      r := or(c0,shl(64,c1))
    }
    // For each residue omit the bottom bit so every digit has at most 15 terms.
    // Recover the missing four rows by multiplying b by a single selected bit.
    function pcl(a, B) -> acc {
      let b := shr(64,B)
      acc := xor(xor(mul(and(a,1),b),mul(and(a,2),b)),xor(mul(and(a,4),b),mul(and(a,8),b)))
      let b0 := and(b,0x111111111111111100000000000000001111111111111111)
      let b1 := and(shr(1,b),0x111111111111111100000000000000001111111111111111)
      let b2 := and(shr(2,b),0x111111111111111100000000000000001111111111111111)
      let b3 := and(shr(3,b),0x111111111111111100000000000000001111111111111111)
      let a0 := and(a,0x1111111111111110)
      let a1 := and(shr(1,a),0x1111111111111110)
      let a2 := and(shr(2,a),0x1111111111111110)
      let a3 := and(shr(3,a),0x1111111111111110)
      let x
      {
        let p := and(mul(a0,b0),0x1111111111111111111111111111111111111111111111111111111111111111)
        let q := and(mul(a1,b1),0x1111111111111111111111111111111111111111111111111111111111111111)
        let r := and(mul(xor(a0,a1),xor(b0,b1)),0x1111111111111111111111111111111111111111111111111111111111111111)
        x := xor(p,xor(shl(1,xor(p,xor(q,r))),shl(2,q)))
      }
      let y
      {
        let p := and(mul(a2,b2),0x1111111111111111111111111111111111111111111111111111111111111111)
        let q := and(mul(a3,b3),0x1111111111111111111111111111111111111111111111111111111111111111)
        let r := and(mul(xor(a2,a3),xor(b2,b3)),0x1111111111111111111111111111111111111111111111111111111111111111)
        y := xor(p,xor(shl(1,xor(p,xor(q,r))),shl(2,q)))
      }
      let z
      {
        let p := and(mul(xor(a0,a2),xor(b0,b2)),0x1111111111111111111111111111111111111111111111111111111111111111)
        let q := and(mul(xor(a1,a3),xor(b1,b3)),0x1111111111111111111111111111111111111111111111111111111111111111)
        let r := and(mul(xor(xor(a0,a2),xor(a1,a3)),xor(xor(b0,b2),xor(b1,b3))),0x1111111111111111111111111111111111111111111111111111111111111111)
        z := xor(p,xor(shl(1,xor(p,xor(q,r))),shl(2,q)))
      }
      acc := xor(acc,xor(x,xor(shl(2,xor(x,xor(y,z))),shl(4,y))))
    }
  }
}
