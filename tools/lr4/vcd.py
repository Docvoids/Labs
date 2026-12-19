"""Streaming Wokwi VCD. One edge cluster per physical transition. No cross-press matching."""
from pathlib import Path
import re,gzip,json,csv,statistics as st,sys
from bisect import bisect_left
from array import array
NAMES='SCL SDA UART Button LED ADC Controller Sensor'.split()
def scan(path,out,cap=1000000):
    path=Path(path);out=Path(out)
    op=gzip.open if path.suffix=='.gz' else open
    ts=0;count=0;unit=None;ids={};scl=[];groups=[];led=[];adc=[];tr=[]
    tx=bytearray();starts=array('Q');uart_t=-1;bad=0;level=0;d3high=False
    ch=[-1]*8;u=1e9/115200
    with op(path,'rb') as stream:
        for row in stream:
            if row.startswith(b'$timescale'):
                m=re.search(rb'(\d+)\s*(ns|us|ps)',row)
                if m:unit=int(m[1])*{b'ns':1,b'us':1000,b'ps':.001}[m[2]]
            elif row.startswith(b'$var'):
                a=row.split();name=a[4].decode()
                if name in NAMES:ids[a[3]]=NAMES.index(name)
                elif re.fullmatch(r'D[0-7]',name):ids[a[3]]=int(name[1])
            elif row.startswith(b'$enddefinitions'):break
        if len(ids)!=8 or not unit:raise ValueError('Expected Wokwi D0..D7 + single-line timescale')
        for row in stream:
            if row[0]==35:ts=round(int(row[1:])*unit);continue
            if row[0] not in (48,49):continue
            count+=1;i=ids.get(row[1:].strip())
            if i is None:continue
            val=row[0]-48;prev=ch[i];ch[i]=val
            if prev==val:continue
            if i==0:
                if not scl or ts-scl[-1][1]>95000:scl.append([ts,ts,1])
                else:scl[-1][1]=ts;scl[-1][2]+=1
            if i==2:
                if uart_t>=0:
                    while bit<=8 and ts>=uart_t+(bit+1.5)*u:
                        if bit<8:byte|=level<<bit
                        else:
                            if not level:bad+=1
                            tx.append(byte);starts.append(uart_t)
                        bit+=1
                if val==0 and prev==1 and (uart_t<0 or ts>=uart_t+9.5*u):
                    uart_t=ts;bit=0;byte=0
                level=val
            if i==3:
                if not d3high:d3high=bool(val);continue
                if not groups or ts-groups[-1][1]>5000000:groups.append([ts,ts,val])
                else:groups[-1][1:]=[ts,val]
            if i==4 and prev!=-1:led.append(ts)
            if i==5 and val==1:adc.append(ts)
            if i in (6,7) and prev!=-1:tr.append((ts,i,val))
    if uart_t>=0 and bit==8 and level and ts-uart_t>=u*9.5:tx.append(byte);starts.append(uart_t)
    if not tx or not adc:raise ValueError('No D2 or D5 activity')
    ranges=[];sc=[x[0] for x in scl]
    for match in re.finditer(rb'[A-Z]{1024}\r\nDUMP DONE\r\n',tx):
        x=starts[match.start()];y=starts[match.end()-1]+round(10*u)
        # 8 WHO_AM_I reads before TX. In LR4 other transfers may occur between them.
        rr=[r for r in scl[bisect_left(sc,x-65000000):bisect_left(sc,x)] if 72<=r[2]<=80]
        ranges.append((x,y,rr[-8][0] if len(rr)>=8 else None))
    events=[];start=None;used=set()
    for t,end,v in groups:
        if not v and start is None:start=t
        if v and start is not None:
            events.append((start,t));start=None
    rows=[]
    for ix,(a,b) in enumerate(events):
        z=events[ix+1][0] if ix+1<len(events) else (start or ts+1)
        hold=[t for t in led if a<=t<b]
        later=[t for t in led if b<=t<z]
        used.update(hold)
        effect=hold[0] if hold else None
        phase='-'
        for x,y,q in ranges:
            if x<=a<=y:phase='TX';break
            if q is not None and q<=a<x:phase='I2C?';break
        rows.append(dict(id=ix+1,d3_s=f'{a/1e9:.9f}',up_s=f'{b/1e9:.9f}',held_ms=(b-a)/1e6,
                  eligible=int(b-a>=100000000),d4_s=f'{effect/1e9:.9f}' if effect else '',
                  delay_ms=(effect-a)/1e6 if effect else '',changes=len(hold),after_release=len(later),during=phase))
    sel=[x for x in rows if x['eligible']]
    lat=[x['delay_ms'] for x in sel if x['changes']==1]
    # D7 goes low and D6 high in one BSRR, then returns directly to D7.
    runs=[];c=s=0
    for t,i,v in tr:
        if i==6:c=v
        else:s=v
        if runs and runs[-1][0]==t:runs[-1]=(t,c,s)
        else:runs.append((t,c,s))
    pre=[]
    for i in range(1,len(runs)-1):
        t,c,s=runs[i];b=runs[i+1][0]
        if (c,s)==(1,0) and runs[i-1][1:]==runs[i+1][1:]==(0,1):
            phase=any(x<t<y for x,y,q in ranges)
            pre.append((t/1e9,b/1e9,(b-t)/1e3,int(phase)))
    result=dict(source=path.name,changes=count,end_s=ts/1e9,at_limit=count>=cap or count==1000000,
        uart_bad=bad,adc=len(adc),presses=len(rows),led_edges=len(led),unpaired_led=len(set(led)-used),
        incomplete_press=int(start is not None),eligible=len(sel),missing=sum(x['changes']==0 for x in sel),
        multi=sum(x['changes']>1 for x in sel),late=sum(v>100 for v in lat),
        min_ms=min(lat,default=None),avg_ms=round(st.mean(lat),6) if lat else None,max_ms=max(lat,default=None),
        tx_presses=sum(x['during']=='TX' for x in sel),dump_blocks=len(ranges),preempt_candidates=len(pre),
        tick_last=(re.findall(rb'tick \d+ t=(\d+)',tx) or [b''])[ -1].decode(),
        stats_tail=b'MISSED n=' in tx, tasks_tail=b'TASKS END' in tx,q_tail=b'QSTAT END' in tx,
        startup=bytes(tx[:420]).decode('ascii','replace').splitlines()[:9])
    out.mkdir(exist_ok=True,parents=True)
    with (out/'button.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames='id d3_s up_s held_ms eligible d4_s delay_ms changes after_release during'.split())
        w.writeheader();w.writerows(rows)
    for name,head,data in [('trace','start_s,end_s,duration_us,in_TX',pre),('dump','tx_start_s,tx_end_s,read_start_candidate_s',[(a/1e9,b/1e9,c/1e9 if c else '') for a,b,c in ranges])]:
        with (out/(name+'.csv')).open('w',newline='') as f:
            w=csv.writer(f);w.writerow(head.split(','));w.writerows(data)
    (out/'vcd.json').write_text(json.dumps(result,indent=2))
    (out/'uart-d2.txt').write_bytes(tx)
    print(json.dumps({k:v for k,v in result.items() if k!='startup'}))
    if result['at_limit'] or not result['stats_tail']:print('PARTIAL VCD: check capture limit and UART ending')
    return result
if __name__=='__main__':scan(sys.argv[1],sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 1000000)
