"""Bounded reassociation of existing validated nonnegative square sums."""
from pathlib import Path
import re
root=Path(__file__).resolve().parent
base=(root/'local-stream-energy.yul').read_text()
for name,remat,chain in [('chain',False,True),('literal',True,False),('literal-chain',True,True)]:
    s=base.replace('FalconLocalStreamEnergy','Falcon'+name.title().replace('-',''))
    if chain:
        s=s.replace('      let td :=','      let three := add(qtc,pair)\n      let td :=')
        s=s.replace('add(pair,add(qtc,qtd))','add(qtd,three)')
        s=s.replace('add(qta,qtb)','add(qtb,qta)')
    if remat:
        def expand(m):
            return '    {\n'+m[2].replace(',m)',','+m[1]+')')+' }'
        s=re.sub(r'    \{ let m := (0x[0-9a-f]+)\n(.*?) \}',expand,s,flags=re.S)
        assert 'let m :=' not in s and ',m)' not in s
    (root/(name+'.yul')).write_text(s)
