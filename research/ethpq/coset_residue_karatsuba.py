"""Research-only paired carryless multiplication using two-level Karatsuba.

The low nibble is excluded from each normalized left residue, giving at most
15 binary coefficients per radix-16 digit. XOR combinations preserve this
bound. Each ordinary product can therefore be projected to its carryless
parity without carries. No claim of compiled EVM equivalence is made.
"""
import argparse
import json
from pathlib import Path
from coset_radix16_carry import differential, M64, LANES, WORD

R = 0x1111111111111111
P = R | (R << 128)
PARITY = sum(1 << i for i in range(0,256,4))


def pair(a,b,c,d):
    x = (a*c) & PARITY
    y = (b*d) & PARITY
    z = ((a^b)*(c^d)) & PARITY
    return x ^ ((x^y^z)<<1) ^ (y<<2)


def evaluate(a,b):
    if not 0 <= a <= M64 or b < 0 or b & ~LANES:
        raise ValueError("Input outside paired kernel domain")
    u = [(a>>i)&(R^1) for i in range(4)]
    v = [(b>>i)&P for i in range(4)]
    x = pair(u[0],u[1],v[0],v[1])
    y = pair(u[2],u[3],v[2],v[3])
    z = pair(u[0]^u[2],u[1]^u[3],v[0]^v[2],v[1]^v[3])
    out = x ^ ((x^y^z)<<2) ^ (y<<4)
    for i in range(4):
        out ^= (b<<i) & -((a>>i)&1)
    return out & WORD


def source():
    lines = ["function pcl(a, B) -> acc {", "    let b := shr(64,B)"]
    for i in range(4):
        lines.extend([f"    let a{i} := and(shr({i},a),{R^1:#x})",
                      f"    let b{i} := and(shr({i},b),{P:#x})"])
    lines.extend([
        "    let x := residuePair(a0,a1,b0,b1)",
        "    let y := residuePair(a2,a3,b2,b3)",
        "    let z := residuePair(xor(a0,a2),xor(a1,a3),xor(b0,b2),xor(b1,b3))",
        "    acc := xor(x,xor(shl(2,xor(x,xor(y,z))),shl(4,y)))",
    ])
    for i in range(4):
        lines.append(f"    acc := xor(acc,and(shl({i},b),sub(0,and(shr({i},a),1))))")
    lines.extend(["}",
        "function residuePair(a,b,c,d) -> out {",
        f"    let x := and(mul(a,c),{PARITY:#x})",
        f"    let y := and(mul(b,d),{PARITY:#x})",
        f"    let z := and(mul(xor(a,b),xor(c,d)),{PARITY:#x})",
        "    out := xor(x,xor(shl(1,xor(x,xor(y,z))),shl(2,y)))",
        "}"])
    return "\n".join(lines)+"\n"


def inline_source():
    # Identical algebra to evaluate(); move the correction before the
    # eight residue locals and avoid the three helper calls.
    lines = ["function pcl(a, B) -> acc {", "    let b := shr(64,B)"]
    for i in range(4):
        lines.append(f"    acc := xor(acc,and(shl({i},b),sub(0,and(shr({i},a),1))))")
    for i in range(4):
        lines.extend([f"    let a{i} := and(shr({i},a),{R^1:#x})",
                      f"    let b{i} := and(shr({i},b),{P:#x})"])
    pairs = [
        ("x","a0","a1","b0","b1"),
        ("y","a2","a3","b2","b3"),
        ("z","xor(a0,a2)","xor(a1,a3)","xor(b0,b2)","xor(b1,b3)"),
    ]
    for name,u,v,s,t in pairs:
        lines += [f"    let {name}", "    {",
                  f"      let p := and(mul({u},{s}),{PARITY:#x})",
                  f"      let q := and(mul({v},{t}),{PARITY:#x})",
                  f"      let r := and(mul(xor({u},{v}),xor({s},{t})),{PARITY:#x})",
                  f"      {name} := xor(p,xor(shl(1,xor(p,xor(q,r))),shl(2,q)))",
                  "    }"]
    lines += ["    acc := xor(acc,xor(x,xor(shl(2,xor(x,xor(y,z))),shl(4,y))))", "}"]
    return "\n".join(lines)+"\n"


def sparse_correction_source():
    # low is four bits; each sparse right factor has one bit per nibble.
    # Ordinary multiplication replicates low without any overlapping digits.
    lines = inline_source().splitlines()
    lines = [line for line in lines if "sub(0,and(shr(" not in line]
    index = next(i for i,line in enumerate(lines) if "let x" in line)
    terms = [f"mul(low,shl({i},b{i}))" for i in range(4)]
    lines[index:index] = ["    let low := and(a,15)",
                          f"    acc := xor(xor({terms[0]},{terms[1]}),xor({terms[2]},{terms[3]}))"]
    return "\n".join(lines)+"\n"


def evaluate_sparse(a,b):
    low = a & 15
    # Compare the alternative correction to the independently tested bitwise form.
    sparse = 0
    bitwise = 0
    for i in range(4):
        sparse ^= low * (b & (P << i))
        bitwise ^= (b << i) & -((low >> i)&1)
    if (sparse ^ bitwise) & WORD:
        raise ValueError("Sparse correction differs")
    return evaluate(a,b)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("--yul",type=Path,required=True)
    p.add_argument("--inline",action="store_true")
    p.add_argument("--sparse-correction",action="store_true")
    args=p.parse_args()
    cases=differential(evaluate_sparse if args.sparse_correction else evaluate)
    args.yul.write_text(sparse_correction_source() if args.sparse_correction else inline_source() if args.inline else source())
    print(json.dumps({"scope":"source_model_only","differential_cases":cases,
                      "main_variable_products":9,"low_nibble_variable_products":4 if args.sparse_correction else 0,
                      "coefficient_bound":15,"official_equivalence":False},sort_keys=True))


if __name__=="__main__":
    main()
