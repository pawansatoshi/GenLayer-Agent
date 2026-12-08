// SPDX-License-Identifier: MIT
// Reference ABI and layout: ZKNOX ETHDILITHIUM, MIT (2026 ZKNOX).
pragma solidity 0.8.37;

contract DilatedBitUnpack {
    function bitUnpack18(bytes32[18] calldata) external pure returns (uint256[32] memory) {
        assembly ("memory-safe") {
            function swap(word, width, mask) -> value {
                value := or(shl(width, and(word, mask)), and(shr(width, word), mask))
            }
            function dilate(word, delta, mask) -> value {
                let upper := and(word, mask)
                value := xor(xor(word, upper), shl(delta, upper))
            }
            let output := mload(0x40)
            for { let group := 0 } lt(group, 32) { group := add(group, 1) } {
                let word := calldataload(add(4, mul(group, 18)))
                // Reverse the byte order before projecting down to the low 144 bits.
                word := swap(word, 8, 0x00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff00ff)
                word := swap(word, 16, 0x0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff0000ffff)
                word := swap(word, 32, 0x00000000ffffffff00000000ffffffff00000000ffffffff00000000ffffffff)
                word := swap(word, 64, 0x0000000000000000ffffffffffffffff0000000000000000ffffffffffffffff)
                word := and(or(shr(128, word), shl(128, word)), 0xffffffffffffffffffffffffffffffffffff)
                // Split eight packed fields into two, four, then eight lane groups.
                word := dilate(word, 56, 0xffffffffffffffffff000000000000000000)
                word := dilate(word, 28, 0xfffffffff00000000000000000000000fffffffff000000000)
                word := dilate(word, 14, 0xffffc00000000000ffffc00000000000ffffc00000000000ffffc0000)
                mstore(add(output, shl(5, group)), word)
            }
            return(output, 0x400)
        }
    }
}
