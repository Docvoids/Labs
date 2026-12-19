"""One invocation per simulation. Keep the Wokwi window and PowerShell side by side."""
import argparse,time,datetime,sys,json,re,os,gzip,shutil,hashlib
from pathlib import Path
from bench import valid,sha,R
from check import parse_stats,parse_tasks,parse_q,audit,require
from vcd import scan
clock=time.monotonic
class Session:
    def __init__(self,port,p,info):
        self.port=port;self.p=p;self.info=info;self.partial=b'';self.lines=[];self.tick=None
        self.t=clock();self.notes=(p/'actions.txt').open('x',encoding='utf8');self.raw=(p/'uart.log').open('xb')
    def close(self):self.raw.close();self.notes.close()
    def note(self,msg):
        print(msg,flush=True);print('%.3f'%(clock()-self.t),msg,file=self.notes,flush=True)
    def pump(self):
        b=self.port.read(max(1,min(8192,self.port.in_waiting)))
        if not b:return
        self.raw.write(b);self.raw.flush()
        a=(self.partial+b).split(b'\n');self.partial=a.pop()
        for x in a:
            line=x.rstrip(b'\r').decode('ascii','replace')
            self.lines.append(line)
            m=re.fullmatch(r'tick (\d+) t=(\d+)',line)
            if m:
                y=int(m[2])
                if self.tick is not None and y<=self.tick:raise ValueError('restarted or non-monotonic tick')
                self.tick=y
            if line.startswith(('SCENARIO','ALARM','BUTTON','FATAL','BUILD','INV ','TEST ','QUEUE_TEST','ERROR imu','DUMP errors','STAT ','MISSED','TASK','CPU','HEAP','MSP','QUEUE ','BUS ','QSTAT','TICK ')):
                print(line,flush=True)
    def wait(self,d,done=lambda:False):
        end=clock()+d
        while not done() and clock()<end:self.pump()
        return done()
    def send(self,cmd,gap):
        self.note('TX '+cmd)
        for b in ('\n'+cmd+'\n').encode('ascii'):
            self.port.write(bytes([b]));self.wait(gap)
    def request(self,cmd,last,verify=None,file=None,align=False):
        for gap in (.030,.055,.090,.040):
            if align:
                j=len(self.lines)
                require(self.wait(6,lambda:'DUMP DONE' in self.lines[j:]),'No next DUMP DONE before '+cmd)
            i=len(self.lines);self.send(cmd,gap)
            if self.wait(2.5,lambda:any(re.fullmatch(last,x) for x in self.lines[i:])):
                data='\n'.join(self.lines[i:])+'\n'
                try:
                    if verify:verify(data)
                except ValueError as e:self.note(str(e));continue
                if file:(self.p/file).write_text(data,encoding='ascii',errors='replace')
                return data
            self.note('RETRY '+cmd)
        raise ValueError('No complete '+cmd+' reply. Raw bytes preserved.')
    def run(self):
        z=self.info;l=z['lab'];mode=z['mode'];dur=z['seconds'];gap=z['interval'];batch=z['batch']
        require(self.wait(10,lambda:self.tick is not None),'No tick. Check Wokwi, port 4000, firmware.')
        self.request('S1','SCENARIO S1')
        if l==4:
            self.request('INFO',f"BUILD lab=4 hz={z['hz']} exp={z['exp']} sys=48000000")
        else:self.request('HELP',r'HELP .*NACK')
        if mode=='TEST':
            require(l==4,'TEST is for LAB4')
            self.request('RESET','RESET OK')
            i=len(self.lines);self.send('TEST',.04)
            require(self.wait(8,lambda:any(x in ('FATAL stack','TEST END','FATAL malloc','FATAL assert') for x in self.lines[i:])), 'No TEST end or fault. Inspect LED, UART and VCD.')
            if 'TEST END' in self.lines[i:]:
                self.request('STATS',r'MISSED .*',lambda s:parse_stats(s,l),'stats.txt')
                self.request('TASKS','TASKS END',parse_tasks,'tasks.txt')
                self.request('QSTAT','QSTAT END',parse_q,'qstat.txt')
            return
        if mode=='PING':
            # S1 has no periodic SAMPLE. One STATUS outstanding. Separate from burst S3.
            results=[]
            for k in range(z['batch']):
                i=len(self.lines)
                if k%2:
                    self.send('DUMP',.030)
                if z.get('paced'):
                    for b in b'STATUS':self.port.write(bytes([b]));self.wait(.025)
                    start=clock();self.port.write(b'\n')
                else:
                    start=clock();self.port.write(b'STATUS\n')
                ok=self.wait(1.5,lambda:any(x.startswith('SAMPLE ') for x in self.lines[i:]))
                results.append(round(1000*(clock()-start),2) if ok else None)
                self.note('PING '+str(k)+' ms='+str(results[-1]))
                self.port.write(b'\n');self.wait(.15)
            z['host_rtt_ms']=results;return
        if l==4:
            if z.get('long'):self.request('TASKS','TASKS END',parse_tasks,'initial-tasks.txt')
            self.request('RESET','RESET OK')
        else:self.send('RESET',.045);self.wait(.16)
        j=len(self.lines);prior=self.tick
        self.request(mode,'SCENARIO '+mode)
        require(self.wait(10,lambda:self.tick!=prior and (mode!='S3' or 'DUMP DONE' in self.lines[j:])), 'No tick or DUMP after ACK')
        t0=self.tick;begin=clock();due=begin if mode=='S3' else begin+1;progress=5
        sent=0;bursts=0;dumps=len(self.lines)
        self.note('LOAD START '+mode+' | 0 s')
        while self.tick-t0<1000*dur:
            now=clock();elapsed=(self.tick-t0)/1000
            if now-begin>dur*5+20:raise TimeoutError('firmware clock stalled')
            if mode!='S1' and now>=due and (mode!='S2' or sent<(dur+4)//5):
                amount=batch if mode=='S3' else 1
                if mode=='S3':self.port.write(b'STATUS\n'*amount)
                else:
                    for b in b'STATUS\n':self.port.write(bytes([b]));self.wait(.025)
                sent+=amount;bursts+=1;due=now+(gap/1000 if mode=='S3' else 5)
            self.pump()
            if elapsed>=progress:
                self.note(f'{mode} {elapsed:.1f}/{dur}s sent={sent} DUMP={self.lines.count("DUMP DONE")} ERR={self.lines.count("ERR command")}')
                progress+=5 if dur<300 else 60
        z.update(span_ms=self.tick-t0,host_s=round(clock()-begin,3),sent=sent,bursts=bursts)
        self.note('LOAD END '+str(z['span_ms'])+'ms; waiting for reports')
        if mode=='S3':require('DUMP DONE' in self.lines[dumps:],'No DUMP during load')
        self.wait(.30)
        self.request('STATS','MISSED .*',lambda s:parse_stats(s,l),'stats.txt',mode=='S3')
        if l==4:
            self.request('TASKS','TASKS END',parse_tasks,'tasks.txt')
            self.request('QSTAT','QSTAT END',parse_q,'qstat.txt')
        self.wait(.2)
def collect(w,p,z):
    print('STOP WOKWI NOW | waiting for new VCD in',w,flush=True)
    until=clock()+150;prev=None
    while clock()<until:
        for f in w.glob('*.vcd'):
            v=(str(f),f.stat().st_size,f.stat().st_mtime_ns)
            if v[1]>150 and v==prev:
                dest=R/'docs/captures'/(p.name+'.vcd.gz')
                dest.parent.mkdir(exist_ok=True,parents=True)
                with f.open('rb') as a,gzip.open(dest,'xb',compresslevel=3) as b:shutil.copyfileobj(a,b)
                require((str(f),f.stat().st_size,f.stat().st_mtime_ns)==v,'VCD changed during copy. Re-check original.')
                print('VCD saved:',dest);scan(dest,p,z['cap']);return True
            prev=v
        time.sleep(2)
    print('Missing VCD. Use vcd.py with the exact file for this run.');return False
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('label');ap.add_argument('mode',choices=['S1','S2','S3','TEST','PING'])
    ap.add_argument('--seconds',type=int,default=60)
    ap.add_argument('--batch',type=int,default=8);ap.add_argument('--interval',type=int,default=100)
    ap.add_argument('--paced',action='store_true');ap.add_argument('--no-vcd',action='store_true');a=ap.parse_args()
    require(1<=a.batch<=64 and a.interval>=10 and 5<=a.seconds<=3800,'invalid load')
    w=valid(a.label);z=json.loads((w/'meta.json').read_text())
    require(sha(w/'build/firmware.elf')==z['sha256'] and sha(w/'diagram.json')==z['diagram'],'Bench changed, rebuild it')
    require(not list(w.glob('*.vcd')),'Old VCD in bench. Use a fresh label.')
    require(z['profile']!='lowheap','Observe boot FATAL malloc in Wokwi, save VCD separately.')
    import serial
    require(hasattr(serial,'serial_for_url'),'Install pyserial')
    stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    p=R/'docs/metrics'/(f"L{z['lab']}_{a.mode}_{a.label}_{stamp}")
    p.mkdir(exist_ok=False,parents=True)
    z.update(mode=a.mode,seconds=a.seconds,interval=a.interval,batch=a.batch,paced=a.paced,finished=False,started=stamp)
    print('RUN',p,flush=True)
    def save():(p/'run.json').write_text(json.dumps(z,indent=2))
    save()
    with serial.serial_for_url('rfc2217://localhost:4000',baudrate=115200,timeout=.01) as port:
        s=Session(port,p,z)
        try:s.run();z['finished']=True
        finally:s.close();save()
    if not a.no_vcd:collect(w,p,z)
    else:print('STOP WOKWI. UART-only mode.')
    if a.mode.startswith('S'):audit(p)
    print('RUN',p)
if __name__=='__main__':main()
