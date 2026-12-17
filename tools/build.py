from pathlib import Path
import argparse, shutil, subprocess, re, os
R=Path(__file__).resolve().parents[1]
p=argparse.ArgumentParser();p.add_argument('lab',type=int,choices=range(1,3));p.add_argument('--hz',type=int,choices=[1000,200],default=1000);a=p.parse_args();n=a.lab
base=R/'firmware'; work=R/'.work'/f'lab{n}'; out=R/'build';
if not (base/'Core/Src/main.c').is_file() or not (base/'Makefile').is_file():raise SystemExit('Generate CubeMX Makefile project into firmware/ first (see README.md).')
out.mkdir(exist_ok=True)
# Do not leave a stale simulator image when the next compile fails.
(out/'firmware.elf').unlink(missing_ok=True)
if work.exists():shutil.rmtree(work)
shutil.copytree(base,work,ignore=shutil.ignore_patterns('build','.git','Middlewares'))
main=work/'Core/Src/main.c';s=main.read_text();
for token in ('UART_HandleTypeDef huart2','I2C_HandleTypeDef hi2c1','ADC_HandleTypeDef hadc1','MX_GPIO_Init();','MX_USART2_UART_Init();','MX_I2C1_Init();','MX_ADC1_Init();'):
 if token not in s:raise SystemExit('Missing CubeMX setting: '+token)
def block(s,k,v):
 pattern=r'(/\* USER CODE BEGIN '+k+r' \*/).*?(/\* USER CODE END '+k+r' \*/)'
 s,count=re.subn(pattern,lambda m:m[1]+'\n'+v+'\n  '+m[2],s,flags=re.S)
 if count!=1:raise SystemExit('Missing USER CODE '+k)
 return s
src=[];incs=[]
if n==1:
 for f in ('lab_impl.h','logic.h'):
  if (base/f).exists(): shutil.copy(base/f,work/'Core/Inc'/f)
 s=block(s,'0','#include "lab_impl.h"')
else:
 shutil.copy(base/'logic.h',work/'App/logic.h')
 src=['Platform/board.c','Devices/mpu.c','App/product.c','App/'+(f'lab{n}.c')];incs=['Platform','Devices','App'];s=block(s,'0','void Lab_Run(void);')
s=block(s,'2','  Lab_Run();');main.write_text(s)
make=work/'Makefile';m=make.read_text();idx=m.find('# list of objects')
if idx<0:
 match=re.search(r'(?m)^OBJECTS\s*[:+]?=',m)
 if match:idx=match.start()
if idx<0:raise SystemExit('Unrecognized CubeMX Makefile. Insert labs additions before object lists manually.')
extra='\n# LABS additions\nC_SOURCES += '+' '.join(src)+'\nC_INCLUDES += '+' '.join('-I'+i for i in incs)+'\nC_DEFS += -DLAB='+str(n)+' -DLABS_HZ='+str(a.hz)+'\nCFLAGS += -Wextra -fstack-usage\nLDFLAGS += -Wl,--print-memory-usage\n'
# Put flags before any immediate-variable definitions that consume C_DEFS.
flags=re.search(r'(?m)^CFLAGS\s*[:]?=',m)
if flags and flags.start()<idx:
 cut=extra.index('CFLAGS +=')
 start=flags.start()
 m=m[:start]+extra[:cut]+m[start:idx]+extra[cut:]+m[idx:]
else:
 m=m[:idx]+extra+m[idx:]
make.write_text(m)
subprocess.run(['make','-C',str(work),'all','OPT=-Os'],check=True)
out.mkdir(exist_ok=True)
for ext in ('map','bin','hex','elf'):
 f=work/'build'/('firmware.'+ext)
 if not f.exists():raise SystemExit('Missing '+str(f)+'; CubeMX project name must be firmware')
 shutil.copy(f,out/f'firmware.{ext}')
 shutil.copy(f,out/f'lab{n}.{ext}')
subprocess.run(['arm-none-eabi-size','-A',str(out/'firmware.elf')],check=True)
with (out/f'lab{n}-symbols.txt').open('w') as f:subprocess.run(['arm-none-eabi-nm','--print-size','--size-sort','--radix=d',str(out/'firmware.elf')],stdout=f,check=True)
print(f'LAB{n} compiled: build/firmware.elf (and lab{n}.elf).')
