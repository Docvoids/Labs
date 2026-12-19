"""Optional diagnostic variant of lab3. Run in Linux. Keep tag lab3 untouched."""
from pathlib import Path
import sys,subprocess as sp,shutil,tempfile,json,hashlib
from bench import R
src=Path(sys.argv[1]).resolve()
if not (src/'firmware/App/lab3.c').exists():sys.exit('Provide the lab3 root, e.g. /lr3')
with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    shutil.copytree(src/'firmware',root/'firmware',ignore=shutil.ignore_patterns('build','.git','Middlewares'))
    (root/'tools').mkdir()
    shutil.copy(src/'tools/build.py',root/'tools/build.py')
    f=root/'firmware/App/lab3.c'
    s=f.read_text()
    for key,new in [
        ('    for(;;) {','''    extern uint32_t _sstack,_estack;
    uint32_t *paint=(uint32_t*)(__get_MSP()-64u);
    __disable_irq();
    for(uint32_t *q=&_sstack;q<paint;q++)*q=0x5AA55AA5;
    __enable_irq();
    uint32_t epoch=board_us(),wait_us=0;
    for(;;) {'''),
        ('            print_stat("sample",sample);','''            uint32_t *low=&_sstack;
            while(low<paint && *low==0x5AA55AA5)++low;
            board_log("PROBE total_us=%lu outer_delay_us=%lu msp_free=%lu msp_total=%lu\\r\\n",
              (unsigned long)(board_us()-epoch),(unsigned long)wait_us,
              (unsigned long)((uintptr_t)low-(uintptr_t)&_sstack),
              (unsigned long)((uintptr_t)&_estack-(uintptr_t)&_sstack));
            print_stat("sample",sample);'''),
        ('            missed=0;', '            missed=0;epoch=board_us();wait_us=0;'),
        ('        HAL_Delay(1);','        uint32_t td=board_us(); HAL_Delay(1); wait_us+=board_us()-td;')]:
        if s.count(key)!=1:sys.exit('Unexpected lab3 content, cannot instrument '+key)
        s=s.replace(key,new)
    f.write_text(s)
    sp.run([sys.executable,root/'tools/build.py','3'],check=True)
    dest=R/'build/lr4/probe3';dest.mkdir(parents=True,exist_ok=True)
    for ext in ['elf','map','bin']:shutil.copy(root/('build/firmware.'+ext),dest)
    (dest/'ready.json').write_text(json.dumps(dict(lab=3,hz=1000,profile='probe3',sha256=hashlib.sha256((dest/'firmware.elf').read_bytes()).hexdigest())))
