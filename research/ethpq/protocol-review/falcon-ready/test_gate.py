from pathlib import Path
import json
from gate import assess

here = Path(__file__).resolve().parent
ledger = json.loads((here/'ledger.json').read_text())
control = json.loads((here/'0.json').read_text())
report = ledger['control_proof']
row = ledger['measurements'][0]
assert assess(control, report, row, 72404) == ['qualification']
assert not assess(control, report, row, 73441)
assert assess(control, report, row, 73440) == ['qualification']
for item in ledger['measurements'][1:]:
    other = json.loads((here/item['file']).read_text())
    failed = assess(other, report, item, 72404)
    assert {'runtime','source','gas'} <= set(failed)
assert 'coverage' in assess(control,report,dict(row,cases=[20,37,142]),73441)
assert 'gas' in assess(control,report,dict(row,replay=1),73441)
print('Qualification boundaries, 6 proof mismatches, coverage and replay checks passed')

# Synthetic boundary checks exercise only the decision function.
from copy import deepcopy
for gas, expected in [(3999,False),(4000,True),(69404,True),(69405,False)]:
    sample = deepcopy(report)
    sample['metric_value'] = gas
    sample['report']['candidate_worst_case'].update(gas=gas,revm_gas=gas)
    result = assess(control,sample,dict(row,replay=gas,gas=gas),72404)
    assert (result == []) == expected
print('Hard floor and live cutoff boundaries passed')
