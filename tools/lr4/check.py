"""Strict parser. No combining fragments of STATS or TASKS from multiple attempts."""
import re,json,csv,sys
from pathlib import Path
def require(v,reason):
    if not v:raise ValueError(reason)
    return v
def kv(s):
    return {k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',s)}
def pick(s,rx):
    return require(re.search('(?m)^'+rx+'$',s),'missing '+rx).group()
def parse_stats(text,lab):
    lines=text.replace('\r','').splitlines()
    rows={}
    for x in lines:
        if x.startswith('STAT name=sample '):rows={}
        if x.startswith('STAT '):
            f=re.fullmatch(r'STAT name=(\w+) n=(\d+) min_us=(\d+) avg_us=(\d+) max_us=(\d+)',x)
            if not f:raise ValueError('broken STAT row')
            rows[f[1]]=kv(x)
        if x.startswith('MISSED '):
            target=['sample','jitter','loop','dump'] if lab==3 else ['sample','jitter','bus_wait','dump','irq_task','reaction','switch','controller']
            require(list(rows)==target,'incomplete STAT block')
            match=require(re.fullmatch(r'MISSED n=(\d+) '+(r'LOST n=(\d+) ' if lab==4 else '')+r'RX_OVERRUN n=(\d+)',x),'broken counters')
            for k,t in rows.items():require(t['min_us']<=t['avg_us']<=t['max_us'],'invalid ranges '+k)
            require(rows['sample']['n']==rows['jitter']['n']>0,'no samples or inconsistent n')
            return dict(stats=rows,missed=int(match[1]),lost=int(match[2]) if lab==4 else None,ore=int(match[3 if lab==4 else 2]),tick=kv(pick(text,r'TICK hz=\d+ n=\d+ avg_cycles=\d+ max_cycles=\d+')) if lab==4 else {})
    raise ValueError('missing MISSED')
def parse_tasks(s):
    s=s.replace('\r','')
    seg=require(re.search(r'(?ms)^TASKS BEGIN\n(.*?)^TASKS END$',s),'incomplete TASKS')[1]
    total=kv(pick(seg,r'CPU total_us=\d+'))['total_us']
    require(total,'zero runtime')
    tasks={}
    for name,run,free in re.findall(r'(?m)^TASK name=(\w+) run_us=(\d+) stack_free=(\d+)$',seg):
        tasks[name]=dict(run_us=int(run),cpu_pct=round(100*int(run)/total,3),free_bytes=int(free))
    require(set(tasks)=={'Console','Sensor','Controller','IDLE'},'missing task')
    heap=kv(pick(seg,r'HEAP free=\d+ min_ever_free=\d+ total=\d+'))
    require(heap['min_ever_free']<=heap['free']<=heap['total'],'invalid heap data')
    return dict(tasks=tasks,total_us=total,heap=heap,heap_used=heap['total']-heap['min_ever_free'],msp=kv(pick(seg,r'MSP free_min=\d+ total=\d+')))
def parse_q(s):
    s=s.replace('\r','')
    pick(s,'QSTAT END')
    return dict(queues=kv(pick(s,r'QUEUE logs_free=\d+ samples_free=\d+ lost=\d+ sample_lost=\d+ ring_lost=\d+ tx_errors=\d+')),bus=kv(pick(s,r'BUS errors=\d+ recovered=\d+ status=\d+')))
def save_stats(res,out):
    with (out/'stats.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(['source','metric','n','min_us','avg_us','max_us'])
        for name,m in res['stats'].items():w.writerow(['uart.log',name,*[m[k] for k in ('n','min_us','avg_us','max_us')]])
def audit(out):
    p=Path(out)
    r=json.loads((p/'run.json').read_text())
    require(r.get('finished'),'No final response set. Keep partial evidence and repeat.')
    s=(p/'uart.log').read_bytes().decode('ascii','replace').replace('\r','')
    l=r['lab'];mode=r['mode'];warnings=[]
    require('SCENARIO S1\n' in s,'missing handshake')
    require('SCENARIO '+mode+'\n' in s,'scenario mismatch')
    if l==4:require('RESET OK\n' in s,'no RESET OK')
    r.update(parse_stats((p/'stats.txt').read_text(),l))
    if l==4:
        r.update(parse_tasks((p/'tasks.txt').read_text()),**parse_q((p/'qstat.txt').read_text()))
        require(r['tick']['hz']==r['hz'],'tick hz')
        if r['queues']['ring_lost'] or r['queues']['tx_errors'] or r['lost']:warnings.append('QUEUE/RING/TX LOSS')
        if r['bus']['status']!=r['sent']:warnings.append('STATUS count differs')
        if mode=='S3' and not r['stats']['irq_task']['n']:warnings.append('EXTI not observed, check D3 and polling')
        if min(v['free_bytes'] for v in r['tasks'].values())<96:warnings.append('LOW STACK')
    require(r['span_ms']>=1000*r['seconds'],'short run')
    require((r['stats']['dump']['n']>0)==(mode=='S3'),'unexpected dump count')
    r.update(errors=s.count('ERR command'),dumps=s.count('DUMP DONE'),buttons=s.count('BUTTON mode='),alarms=len(re.findall('ALARM mask=[23]',s)),samples=len(re.findall('(?m)^SAMPLE ',s)))
    mv=[int(x) for x in re.findall(r'(?m)^SAMPLE .* adc=0 mv=(\d+)$',s)]
    if mv:r.update(mv_min=min(mv),mv_max=max(mv))
    if r['errors'] or r['ore']:warnings.append('command errors or ORE')
    if 'ERROR imu=' in s or re.search(r'SAMPLE .* (?:imu|adc)=[1-9]',s):warnings.append('sensor errors')
    if mode=='S2' and (not mv or min(mv)>100 or max(mv)<3150 or not r['alarms']):warnings.append('check pot and ALARM')
    if mode=='S3' and not r['buttons']:warnings.append('no BUTTON')
    if mode=='S3' and abs(r['dumps']-r['stats']['dump']['n'])>1:warnings.append('check lost DUMP DONE')
    if r['missed']:warnings.append('missed sample periods')
    if r.get('local_changes'):warnings.append('uncommitted sources')
    if (p/'vcd.json').exists():
        v=json.loads((p/'vcd.json').read_text())
        if v['at_limit'] or not v['stats_tail'] or (l==4 and not (v['tasks_tail'] and v['q_tail'])):warnings.append('partial VCD')
        if v['uart_bad']:warnings.append('D2 framing anomalies')
        raw=(p/'uart-d2.txt').read_bytes().decode('ascii','replace').replace('\r','')
        if 'hello from STM32 LAB'+str(l) not in raw:warnings.append('missing LAB banner on D2')
        for name in ['stats.txt']+(['tasks.txt','qstat.txt'] if l==4 else []):
            for line in (p/name).read_text().splitlines():
                if line.startswith(('STAT ','MISSED ','TASK ','HEAP ','CPU ','MSP ','QUEUE ','BUS ','TICK ')) and line+'\n' not in raw:
                    warnings.append('D2 mismatch '+name);break
        if mode=='S3' and v['dump_blocks']!=r['dumps']:warnings.append('DUMP payload count differs between UART and VCD, check start/end')
        if v['unpaired_led'] or v['incomplete_press']:warnings.append('check extra edges or unfinished button')
        if mode=='S3' and (not v['eligible'] or v['late'] or v['missing'] or v['multi']):warnings.append('check D3/D4')
        if mode=='S3' and not v['tx_presses']:warnings.append('no eligible press during TX')
        if mode=='S3' and l==4 and not v['preempt_candidates']:warnings.append('check D6/D7 manually')
    else:warnings.append('no VCD')
    r['review']=warnings
    (p/'summary.json').write_text(json.dumps(r,indent=2))
    save_stats(r,p)
    print('LOG COMPLETE | review:',warnings)
    for k,v in r['stats'].items():print(k,*v.values())
    print('MISSED',r['missed'],'ORE',r['ore'],'ERR',r['errors'],'STATUS sent',r['sent'],'BUTTON',r['buttons'])
    if l==4:
        for k in ['tasks','heap','msp','queues','bus','tick']:print(k,r[k])
    return r
if __name__=='__main__':audit(Path(sys.argv[1]))
