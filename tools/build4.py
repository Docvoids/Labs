"""Run in Linux/GNU Arm. Never changes Cube files, LR3 source or build/firmware.elf."""
from pathlib import Path
import argparse,sys,hashlib,subprocess as sp,re,shutil,json,tempfile
R=Path(__file__).resolve().parents[1]
base=R/'firmware'
profiles=['normal','mutex','binary','stack','unchecked','starve','lowheap','queue','tick200','stackref']

p=argparse.ArgumentParser()
p.add_argument('profile',choices=profiles,nargs='?',default='normal')
p.add_argument('--words',type=int)
a=p.parse_args()
exp=profiles.index(a.profile)
hz=200 if exp==8 else 1000
words=208 if exp not in (3,4) else (a.words or 112)
if not 96<=words<=208 or (a.words and exp not in (3,4)):sys.exit('Use --words 96..208 for stack or unchecked only')
def check(x,msg):
    if not x:sys.exit('STOP: '+msg)
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
K='Middlewares/FreeRTOS'
for row in (R/'tools/lr4/kernel.sha256').read_text().splitlines():
    sig,name=row.split()
    f=base/K/name
    check(f.is_file() and hashlib.sha256(f.read_bytes().replace(b'\r\n',b'\n')).hexdigest()==sig,'FreeRTOS mismatch '+name)
dest=R/'build'/'lr4'/a.profile
dest.mkdir(exist_ok=True,parents=True)
(dest/'ready.json').unlink(missing_ok=True)
tmp=R/'.work'
tmp.mkdir(exist_ok=True)
w=Path(tempfile.mkdtemp(dir=tmp,prefix='lr4-'))
print('TEMP',w,flush=True)
shutil.copytree(base,w,dirs_exist_ok=True,ignore=shutil.ignore_patterns('build','.git'))
shutil.copy(w/'logic.h',w/'App')
main=w/'Core/Src/main.c'
s=main.read_text()
for token in ('MX_GPIO_Init();','MX_I2C1_Init();','MX_USART2_UART_Init();','MX_ADC1_Init();','115200','GPIO_PIN_4'):
    check(token in s,'verify CubeMX '+token)
for k,v in [('0','void Lab_Run(void);'),('2','  Lab_Run();')]:
    s,n=re.subn(r'(/\* USER CODE BEGIN '+k+r' \*/).*?(/\* USER CODE END '+k+r' \*/)',lambda m:m[1]+'\n'+v+'\n  '+m[2],s,flags=re.S)
    check(n==1,'CubeMX block '+k)
main.write_text(s)
irq=w/'Core/Src/stm32c0xx_it.c'
s=irq.read_text()
for name in ['SysTick_Handler','PendSV_Handler','SVC_Handler','USART2_IRQHandler','EXTI4_15_IRQHandler','I2C1_IRQHandler']:
    m=re.search(r'void\s+'+name+r'\s*\(void\)\s*\{',s)
    if not m:continue
    i=m.end();depth=1
    while depth and i<len(s):
        depth+=(s[i]=='{')-(s[i]=='}');i+=1
    check(not depth,name)
    s=s[:m.start()]+s[i:]
irq.write_text(s)
# HAL uses polling; do not enable I2C interrupts with a default handler.
msp=w/'Core/Src/stm32c0xx_hal_msp.c'
msp.write_text(re.sub(r'HAL_NVIC_EnableIRQ\(I2C1_IRQn\);','',msp.read_text()))
cmd=w/'App/commands.h'
s=cmd.read_text().replace('CMD_NACK,CMD_UNKNOWN','CMD_NACK,CMD_TEST,CMD_INFO,CMD_UNKNOWN').replace('"QSTAT","NACK"','"QSTAT","NACK","TEST","INFO"')
check('CMD_TEST' in s and '"TEST"' in s,'unexpected commands.h')
cmd.write_text(s)
src=['Platform/board4.c','Platform/rtos_hooks.c','Devices/mpu.c','App/product.c','App/lab4.c']
src+=[K+'/'+i for i in ('tasks.c','list.c','queue.c','portable/GCC/ARM_CM0/port.c','portable/GCC/ARM_CM0/portasm.c','portable/MemMang/heap_4.c')]
mk=w/'Makefile';s=mk.read_text()
m=re.search('(?m)^CFLAGS\\s*[:+]?=',s)
check(m,'CubeMX Makefile flags')
inc=' '.join('-I'+x for x in ('.','App','Platform','Devices',K+'/include',K+'/portable/GCC/ARM_CM0'))
s=s[:m.start()]+f"""
C_SOURCES += {' '.join(src)}
C_INCLUDES += {inc}
C_DEFS += -DLAB=4 -DLABS_HZ={hz} -DEXP={exp} -DCTRL_WORDS={words}
# Only the kernel's port.c gets this alias. Cube's vector remains SysTick_Handler.
build/port.o: CFLAGS += -DSysTick_Handler=KernelTick
"""+s[m.start():]
# Adding a target ahead of 'all' is OK, explicitly invoke 'all'.
mk.write_text(s+'\nCFLAGS += -fstack-usage -Werror=implicit-function-declaration\nLDFLAGS += -Wl,--print-memory-usage\n')
sp.run(['make','-s','-j3','-C',str(w),'all','OPT=-Os'],check=True)
elf=w/'build/firmware.elf'
nm=sp.check_output(['arm-none-eabi-nm',str(elf)],text=True)
for name in ('SVC_Handler','PendSV_Handler','SysTick_Handler','KernelTick','USART2_IRQHandler','EXTI4_15_IRQHandler','vPortSetupTimerInterrupt'):
    check(len(re.findall('(?m)^[0-9a-f]+ T '+name+'$',nm))==1,name+' missing or weak')
for ext in ('map','elf','bin','hex'):shutil.copy(elf.with_suffix('.'+ext),dest)
size=sp.check_output(['arm-none-eabi-size','-A',str(elf)],text=True)
(dest/'size.txt').write_text(size)
(dest/'stack.txt').write_text(''.join(f.read_text() for f in sorted((w/'build').glob('*.su'))))
info=dict(lab=4,profile=a.profile,hz=hz,exp=exp,ctrl_words=words,sha256=sha(elf),compiler=sp.check_output(['arm-none-eabi-gcc','-dumpversion'],text=True).strip())
(dest/'ready.json').write_text(json.dumps(info,indent=2))
print('PASS',info,flush=True)
shutil.rmtree(w)
