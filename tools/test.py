from pathlib import Path
import subprocess as s
R=Path(__file__).resolve().parents[1]
out=R/'build'/'host_tests'
out.mkdir(parents=True,exist_ok=True)
for name in ('headers','logic','txrx'):
    exe=out/name
    s.run(['gcc','-std=c11','-Wall','-Werror','-I'+str(R/'firmware'),str(R/'tests'/('test_'+name+'.c')),'-o',str(exe)],check=True)
    s.run([str(exe)],check=True)
import subprocess as s
from pathlib import Path
import re, json
R=Path(__file__).resolve().parents[1];out=R/'build'/'host_tests';out.mkdir(parents=True,exist_ok=True)
# Pure product, driver and CLI must not include HAL or FreeRTOS.
for f in [R/'firmware/Devices/mpu.c',R/'firmware/Devices/mpu.h',R/'firmware/App/product.c',R/'firmware/App/product.h',R/'firmware/App/commands.h']:
 assert not re.search(r'#include\s*["<](?:main\.h|.*hal.*|FreeRTOS\.h|qpc\.h)',f.read_text()),f
for f in out.glob('test_labs-*.gcda'): f.unlink()
cmd=['gcc','-std=c11','-Wall','-Wextra','-Werror','--coverage','-g','-I'+str(R/'firmware/Devices'),'-I'+str(R/'firmware/App'),'-I'+str(R/'firmware'),str(R/'tests/test_labs.c'),str(R/'firmware/Devices/mpu.c'),str(R/'firmware/App/product.c'),'-o','test_labs']
s.run(cmd,cwd=out,check=True);s.run([str(out/'test_labs')],cwd=out,check=True)
s.run(['gcov','-b','test_labs-mpu.gcno','test_labs-product.gcno'],cwd=out,check=True)
print('PASS: pure-module dependency check; diagram JSON:',len(json.loads((R/'diagram.json').read_text())['connections']),'connections')
