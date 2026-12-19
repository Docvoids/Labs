from pathlib import Path
import subprocess as sp,tempfile,sys
from check import parse_tasks,parse_stats,parse_q
R=Path(__file__).resolve().parents[2]
f=R/'firmware';d=Path(__file__).parent/'mock'
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/'lab4'
    sp.run(['gcc','-std=c11','-Wall','-Wextra','-Werror','-DLAB=4','-Os','-Wl,--gc-sections','-ffunction-sections',
         *['-I'+str(i) for i in (d,f/'Platform',f/'Devices',f/'App',f)],f/'Platform/board4.c',f/'Devices/mpu.c',d/'test.c','-o',exe],check=True)
    cases=[(m,0) for m in range(19) if m not in (2,3)]+[(m,r) for m in (2,3) for r in (117,107,28,59)]
    for m,r in cases:sp.run([exe,str(m),str(r)],timeout=3,check=True)
    print('PASS',len(cases),'LAB4 mock I2C cases')
for fun,s in [(parse_q,'QUEUE logs_free=12 samples_free=4\n'),(parse_tasks,'TASKS BEGIN\nCPU total_us=1\nTASKS END\n'),(lambda x:parse_stats(x,4),'MISSED n=0 LOST n=0 RX_OVERRUN n=0\n')]:
    try:fun(s)
    except ValueError:pass
    else:raise AssertionError('partial reply accepted')
print('PASS: reject missing STAT, TASK and QSTAT fields')
