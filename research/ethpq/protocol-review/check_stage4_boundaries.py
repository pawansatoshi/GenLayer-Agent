"""Additional full-runtime differential cases for pair alignment and guard priority."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'falcon-80'))
import audit_stage3 as vm


def verify(data):
    vm.CODE = data
    count = 0
    def case(s, b, h):
        nonlocal count
        def sq(x):
            return min(x % 12289, (-x) % 12289)**2
        norm = sum(sq(x-y) for x, y in zip(h,s)) + sum(map(sq,b))
        expected = None if max(s+h) >= 12289 else int(max(b) < 12289 and norm <= vm.LIMIT)
        calldata = vm.SELECTOR + b''.join(x.to_bytes(2, 'big') for x in s+b+h)
        assert vm.execute(calldata)[0] == expected
        count += 1

    # The nonzero lanes move over all 32 phases of an unrolled pair.
    # Independently exercise both signs on both sides of the exact threshold.
    import math
    for shift in range(32):
        for target in [vm.LIMIT-1, vm.LIMIT, vm.LIMIT+1]:
            for sign in [-1,1]:
                s = [12288]*512
                h = s.copy()
                b = [0]*512
                i = shift
                residue = target
                while residue:
                    x = math.isqrt(residue)
                    residue -= x*x
                    if i % 2:
                        h[i] = (s[i]+sign*x)%12289
                    else:
                        b[i] = (sign*x)%12289
                    i += 1
                case(s,b,h)
    # An early b failure may never suppress a late h/s revert.
    for block in range(32):
        for edge in (0,15):
            j = 16*block + edge
            for value in (12289,32768,65535):
                s,h,b = [0]*512,[0]*512,[0]*512
                b[j] = value
                case(s,b,h)
                b[j] = 0
                b[0] = 65535
                h[j] = value
                case(s,b,h)
                h[j] = 0
                s[j] = value
                case(s,b,h)
    print(count, 'alignment and invalid-guard cases passed')


if __name__ == '__main__':
    verify(bytes.fromhex((ROOT/'stage4-runtime.hex').read_text()))
