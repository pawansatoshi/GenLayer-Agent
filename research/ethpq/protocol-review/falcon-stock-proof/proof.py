from ratchet import evm_miter as V,evm_gas
from pathlib import Path
import faulthandler,sys,resource,json,time
t=time.monotonic()
try:
    with evm_gas.Anvil(evm_gas.binary_path()) as anvil:
        result=V.verify_bytes(Path(sys.argv[1]).read_bytes(),anvil)
        print(json.dumps(result))
finally:
    print('time_s',round(time.monotonic()-t,1),'peak_kib',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,file=sys.stderr)
