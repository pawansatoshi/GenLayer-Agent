"""Minimize rearrangements needed to consume the last four operands."""
from collections import deque
from batch_square import M,U
from deferred_square import generate

def route():
    queue=deque([('axxxx',4,[])])
    visited=set()
    while queue:
        s,n,path=queue.popleft()
        if (s,n) in visited:
            continue
        visited.add((s,n))
        if s=='a' and n==0:
            return path
        if n:
            queue.append(('u'+s,n-1,path+['u']))
        if s.startswith('xu'):
            queue.append(('a'+s[2:],n,path+['sq']))
        if s.startswith('aa'):
            queue.append((s[1:],n,path+['add']))
        for i in range(1,len(s)):
            if s[i]!=s[0]:
                queue.append((s[i]+s[1:i]+s[0]+s[i+1:],n,path+['s'+str(i)]))
    raise AssertionError('no schedule')

def transform(s):
    path=route()
    assert sum(t.startswith('s') and t!='sq' for t in path)==4
    old=' '.join([f'{U} s1 s2 {M} mask d1 modmul add']*4)
    assert s.count(old)==1
    new=' '.join({'u':str(U),'sq':f'{M} mask d1 modmul'}.get(t,t) for t in path)
    return s.replace(old,new)

if __name__=='__main__':
    print(route())
    generate(transform)
