"""Read VCD binary transitions for independent button->LED latency, SCL period and ADC markers."""
import argparse,re,statistics
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('file');p.add_argument('--button',default='Button');p.add_argument('--led',default='LED');p.add_argument('--scl',default='SCL');p.add_argument('--adc',default='ADC');a=p.parse_args();s=Path(a.file).read_text(errors='replace');m=re.search(r'\$timescale\s+(\d+)\s*(s|ms|us|ns|ps|fs)\s*\$end',s);assert m,'missing VCD timescale';factor=int(m[1])*{'s':1e6,'ms':1e3,'us':1,'ns':.001,'ps':1e-6,'fs':1e-9}[m[2]];ids={};events={};t=0
for line in s.splitlines():
 line=line.strip();m=re.match(r'\$var\s+\S+\s+1\s+(\S+)\s+(\S+)',line)
 if m:ids[m[1]]=m[2];events[m[2]]=[]
 elif line.startswith('#'):t=int(line[1:])*factor
 elif line and line[0] in '01' and line[1:] in ids:
  e=events[ids[line[1:]]];v=int(line[0]);
  if not e or e[-1][1]!=v:e.append((t,v))
def get(name):
 if name not in events:raise SystemExit('Signal '+name+' missing. Available: '+', '.join(events))
 return events[name]
def report(name,v):
 if v:print(f'{name}: n={len(v)} min_us={min(v):.2f} avg_us={statistics.mean(v):.2f} max_us={max(v):.2f}')
 else:print(name+': no samples')
btn=[t for t,v in get(a.button)[1:] if v==0];led=[t for t,v in get(a.led)[1:]];delays=[];j=0
for b in btn:
 while j<len(led) and led[j]<b:j+=1
 if j<len(led) and led[j]-b<=500000:delays.append(led[j]-b);j+=1
report('button_to_LED (includes debounce; inspect unmatched/bounce manually)',delays)
rises=[t for t,v in get(a.scl) if v==1];report('SCL periods (only 5–20 us candidates)',[b-a for a,b in zip(rises,rises[1:]) if 5<=b-a<=20]);adc=get(a.adc);report('ADC marker high',[b-a for (a,v),(b,w) in zip(adc,adc[1:]) if v==1 and w==0])
