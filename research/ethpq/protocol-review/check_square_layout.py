"""Exhaust the unshifted 16-lane square model with 32-bit isolation."""
from itertools import combinations
from math import comb

def safe(group, targets):
    # A cross product starts on a 16-bit boundary. Its 32-bit window
    # must avoid all diagonal windows, including around the ring.
    return all((i+j-2*k)%16 not in (0,1,15)
               for i,j in combinations(group,2) for k in targets)

groups = [g for g in combinations(range(16),4) if safe(g,g)]
assert len(groups)==32
assert not any(safe(g,g) for g in combinations(range(16),5))
# Every larger admissible group would have an admissible subset of five.
assert not any(set(a).isdisjoint(b) and safe(a,b) and safe(b,a)
               for a,b in combinations(groups,2))
assert sum(len({x%2 for x in g})==2 for g in groups)==8
print(comb(16,4)+comb(16,5),'subsets, 32 quartets, zero compatible disjoint pairs')

import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent/'falcon-80'))
from shared_square import sequence
from stage4_bounds import cost
from guard_groups import RESIDUE, END, grouped, U
dot=RESIDUE[RESIDUE.index('d1 '+str(U//(2**32+1))):]
outer=cost(' '.join(grouped()))-4*cost(dot)-cost(END)
assert outer==423
assert cost(sequence())==944
print('Restricted subtotal',16*(outer+16*(8+3+6+3)))
