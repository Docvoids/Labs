"""Extract a lossless time window from a 1 ns Wokwi capture for PulseView."""
import sys,gzip,re
from pathlib import Path
from decimal import Decimal
def crop(source,target,start,end):
    x,y=[int(Decimal(v)*10**9) for v in [start,end]]
    if not 0<=x<y:raise ValueError('seconds: start < end')
    op=gzip.open if str(source).endswith('.gz') else open
    with op(source,'rb') as f:
        h=[]
        for line in f:
            h.append(line)
            if b'$enddefinitions' in line:break
        if not re.search(rb'\$timescale\s+1\s*ns\s+\$end',b''.join(h)):raise ValueError('requires Wokwi 1ns')
        states={};t=0;stream=[];opened=False
        for line in f:
            if line.startswith(b'#'):
                t=int(line[1:])
                if t>=x and not opened:
                    opened=True
                    stream=[b'#0\n',*states.values()]
                if t>y:break
                if opened:stream.append(b'#%d\n'%(t-x))
            elif line[:1] in (b'0',b'1'):
                if opened:stream.append(line)
                else:states[line[1:].strip()]=line
        if not opened or t<y:raise ValueError('window exceeds captured time')
        with open(target,'xb') as g:g.writelines(h+stream+[b'#%d\n'%(y-x)])
        print('Relative time zero =',start,'s in source. Keep the original VCD.')
if __name__=='__main__':crop(*sys.argv[1:])
