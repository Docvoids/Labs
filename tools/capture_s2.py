"""labs / LAB3 S2. Inspect the latest UART log or collect a fresh, confirmed run.
    py -3 tools/capture_s2.py --check
    py -3 tools/capture_s2.py
During S2, use the potentiometer and watch the SAMPLE mv value. Leave the
button and MPU6050 alone. Wait for STOP WOKWI NOW before stopping Wokwi.
No simulator commands are sent in --check mode. No files are overwritten.
"""
import argparse
import csv
from datetime import datetime
import io
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

METRICS = Path('docs/metrics')
CAPTURES = Path('docs/captures')
NAMES = ('sample','jitter','loop','dump')
TICK = re.compile(r'tick (\d+) t=(\d+)')
STAT = re.compile(r'STAT +name=(\w+) +n=(\d+) +min_us=(\d+) +avg_us=(\d+) +max_us=(\d+)')
COUNTS = re.compile(r'MISSED +n=(\d+) +RX_OVERRUN +n=(\d+)')

SAMPLE = re.compile(r'SAMPLE t=(\d+) imu=(\d+) x=-?\d+ y=-?\d+ z=-?\d+ adc=(\d+) mv=(\d+)')
HIGH = re.compile(r'ALARM mask=(\d+) t=(\d+)')


class BadRun(Exception):
    pass


def snapshot(lines):
    """Only accept four consecutive rows and counters from a single STATS reply."""
    for i in range(len(lines)-5, -1, -1):
        counters = COUNTS.fullmatch(lines[i+4])
        if not counters:
            continue
        matches = [STAT.fullmatch(line) for line in lines[i:i+4]]
        if all(matches) and tuple(m[1] for m in matches) == NAMES:
            return [m.groups() for m in matches], counters.groups(), i
    return None


def export(path, rows):
    dest = path.with_suffix('.csv')
    buf = io.StringIO(newline='')
    writer = csv.writer(buf)
    writer.writerow(['source','metric','n','min_us','avg_us','max_us'])
    for row in rows:
        writer.writerow([path.name, *row])
    body = buf.getvalue().encode('utf-8')
    if dest.exists():
        if dest.read_bytes().replace(b'\r\n', b'\n') == body.replace(b'\r\n', b'\n'):
            return dest
        dest = path.with_name(path.stem+'_checked_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.csv')
    with dest.open('xb') as f:
        f.write(body)
    return dest


def check(path, note=print, min_span=0):
    note('LOG: '+str(path))
    data = path.read_bytes()
    if not data:
        raise BadRun('Empty UART log. Start Wokwi LAB3 and record S2 again.')
    encoding = 'utf-16' if data.startswith((b'\xff\xfe',b'\xfe\xff')) else 'utf-8-sig'
    lines = [s.strip() for s in data.decode(encoding,errors='replace').splitlines() if s.strip()]
    info = snapshot(lines)
    errors = lines.count('ERR command')
    note('STAT lines={}  ERR command={}'.format(sum(s.startswith('STAT name=') for s in lines),errors))
    if not info:
        note('Last UART lines:')
        for s in lines[-10:]:
            note(s[:125].encode('ascii','replace').decode())
        raise BadRun('No complete STAT reply (sample, jitter, loop, dump and MISSED).')
    rows, counts, i = info
    prefix = lines[:i]
    if 'SCENARIO S2' not in prefix:
        raise BadRun('No SCENARIO S2 before statistics. Check the input file or repeat S2.')
    start = prefix.index('SCENARIO S2')
    part = prefix[start:]
    if any(s.startswith(('SCENARIO S1','SCENARIO S3','DUMP DONE','BUTTON mode=', 'ERROR imu=', 'hello from STM32')) for s in part):
        raise BadRun('Restart, sensor error or activity inconsistent with S2. Inspect the raw log.')
    if any(int(row[1]) == 0 for row in rows[:3]) or int(rows[3][1]) != 0:
        raise BadRun('Unexpected sample counts for S2. Expected sample/jitter/loop > 0 and dump=0.')
    ticks = [int(m[2]) for s in part if (m:=TICK.fullmatch(s))]
    if len(ticks) < 2 or any(b <= a for a,b in zip(ticks,ticks[1:])):
        raise BadRun('Missing ticks or clock reset. Inspect the raw log.')
    readings = [m for s in part if (m:=SAMPLE.fullmatch(s))]
    if len(readings) < 2:
        raise BadRun('Missing S2 telemetry. Inspect the SAMPLE lines in the log.')
    if any(int(m[2]) or int(m[3]) for m in readings):
        raise BadRun('Nonzero imu or adc status. Check the affected SAMPLE lines.')
    mv = [int(m[4]) for m in readings]
    alarms = sum(1 for s in part if (m:=HIGH.fullmatch(s)) and int(m[1]) & 2)
    note('SAMPLE rows={}  mv first={} min={} max={} last={}  high alarms={}'.format(
        len(mv),mv[0],min(mv),max(mv),mv[-1],alarms))
    if len(set(mv)) == 1:
        note('CHECK POT: no voltage change visible. Move the potentiometer for several ticks.')
    if min(mv) < 2500 <= max(mv) and not alarms:
        note('CHECK ALARM: inspect the trace for a rising threshold crossing and ALARM mask=2.')
    span = ticks[-1]-ticks[0]
    note('Visible tick span={} ms. MISSED={} RX_OVERRUN={}'.format(span,*counts))
    if span < min_span:
        raise BadRun('Too little recorded firmware time.')
    if span < 60000:
        note('CHECK DURATION: less than 60 s between visible ticks. Check the required interval.')
    if errors:
        note('WARNING: ERR command occurred. Check command timing in the raw log.')
    dest = export(path,rows)
    for row in rows:
        note('{} n={} min_us={} avg_us={} max_us={}'.format(*row))
    note('CSV READY: '+str(dest))
    return dest


class Link:
    def __init__(self, port):
        self.port = port
        self.raw = None
        self.buf = b''
        self.lines = []
        self.tick = None
        self.monitor = False
        self.show = False

    def poll(self):
        size = self.port.in_waiting
        if not size:
            time.sleep(0.004)
            return
        b = self.port.read(min(4096,size))
        if self.raw is not None:
            self.raw.write(b)
            self.raw.flush()
        parts = (self.buf+b).split(b'\n')
        self.buf = parts.pop()
        if len(self.buf)>65536:
            raise BadRun('No line endings in UART stream.')
        for line in parts:
            s = line.decode('ascii', errors='replace').strip()
            if not s:
                continue
            self.lines.append(s)
            if self.show and s.startswith(('SAMPLE ', 'ALARM ', 'ERR command')):
                print(s,flush=True)
            if self.monitor and s.startswith(('hello from STM32','ERROR imu=','SCENARIO S1','SCENARIO S3','BUTTON mode=','DUMP DONE')):
                raise BadRun('Unexpected during S2: '+s)
            m = TICK.fullmatch(s)
            if m:
                t = int(m[2])
                if self.monitor and self.tick is not None and t <= self.tick:
                    raise BadRun('Simulation restarted during S2.')
                self.tick = t

    def wait(self,sec,condition=None):
        end = time.monotonic()+sec
        while time.monotonic()<end:
            self.poll()
            if condition and condition():
                return True
        return bool(condition and condition())

    def send(self,command,gap):
        for c in ('\n'+command+'\n').encode('ascii'):
            self.port.write(bytes([c]))
            self.wait(gap)

    def request(self,cmd,condition):
        for gap in (0.035,0.060,0.095,0.045):
            start = len(self.lines)
            self.send(cmd,gap)
            if self.wait(1.7,lambda:condition(self.lines[start:])):
                return True
        return False

    def select_s2(self):
        if not self.request('S2',lambda lines:'SCENARIO S2' in lines):
            raise BadRun('No SCENARIO S2. Check port 4000 and close other serial clients.')

    def run(self,f,seconds,note):
        if not self.wait(9,lambda:self.tick is not None):
            raise BadRun('No tick. Start LAB3 in Wokwi and check the RFC2217 port.')
        if not self.request('S1',lambda lines:'SCENARIO S1' in lines):
            raise BadRun('No S1 handshake. Check Wokwi and close other serial clients.')
        if not self.request('STATS',snapshot):
            raise BadRun('STATS probe failed before measurement. Check UART RX and LAB3 firmware.')
        note('S1 + STATS probe OK. Resetting counters before S2.')
        # A separate probe is never written into the final log. RESET has no
        # acknowledgement in LAB3. Keep attempted commands out of UART data.
        self.wait(0.15)
        self.monitor=True
        i = len(self.lines)
        self.send('RESET',0.05)
        self.wait(0.15)
        if 'ERR command' in self.lines[i:]:
            raise BadRun('RESET command error. Restart Wokwi and repeat.')
        self.buf = b''
        self.raw=f
        self.show=True
        self.select_s2()
        self.tick=None
        if not self.wait(8,lambda:self.tick is not None):
            raise BadRun('No tick after S2 selection.')
        start = self.tick
        real = time.monotonic()
        note('SCENARIO S2 confirmed. Move the potentiometer, watch mv, then return it to the middle.')
        note('STATUS at ~5 s host intervals. No DUMP and no button presses.')
        next_status = real+1.0
        sent = 0
        progress = 10
        while self.tick-start < seconds*1000:
            self.poll()
            if self.tick-start < seconds*1000 and time.monotonic() >= next_status:
                next_status = time.monotonic()+5.0
                self.send('STATUS',0.035)
                sent += 1
            if time.monotonic()-real > seconds*5+15:
                raise BadRun('Simulation clock stopped or advanced too slowly.')
            if self.tick-start >= progress*1000:
                note('S2: {} / {} s'.format((self.tick-start)//1000,seconds))
                progress += 10
        self.show=False
        note('STATUS requests sent={} (periodic SAMPLE also runs independently)'.format(sent))
        note('Host duration={:.2f}s  tick span={}ms'.format(time.monotonic()-real,self.tick-start))
        self.wait(0.15)
        if not self.request('STATS',snapshot):
            raise BadRun('Incomplete STATS after four attempts. Inspect the UART log.')
        self.wait(0.1)


def stamp(p):
    try:
        st = p.stat()
        return (st.st_mtime_ns, st.st_size)
    except FileNotFoundError:
        return None


def save_vcd(source, dst, before_stop, note):
    note("STOP WOKWI NOW. Waiting up to 120 s for a fresh wokwi.vcd ...")
    end = time.monotonic() + 120
    while time.monotonic() < end:
        time.sleep(0.5)
        state = stamp(source)
        if not state or state == before_stop or not state[1]:
            continue
        time.sleep(0.8)
        if stamp(source) != state:
            continue
        try:
            with source.open("rb") as src:
                if b"$timescale" not in src.read(65536):
                    continue
                src.seek(0)
                with dst.open("xb") as target:
                    shutil.copyfileobj(src, target)
        except PermissionError:
            if dst.exists():
                raise
            continue
        if stamp(source) != state or dst.stat().st_size != state[1]:
            raise BadRun("VCD changed while copying. Inspect the files before using them.")
        note("VCD copied: " + str(dst))
        return
    raise BadRun("VCD not refreshed. Check your analyzer and copy the correct file manually.")


def analyze_vcd(path, target, note):
    tool = Path("tools/analyze_vcd.py")
    if not tool.is_file():
        note("No analyzer from step 22. Inspect your VCD in PulseView.")
        return
    cmd = [sys.executable, str(tool), str(path)]
    with path.open("rb") as src:
        header = src.read(65536).split(b"$enddefinitions")[0]
    if b"Button" not in header and b"D3" in header:
        cmd += ["--button","D3","--led","D4","--scl","D0","--adc","D5"]
    result = subprocess.run([sys.executable, '-X', 'utf8', *cmd[1:]], capture_output=True)
    if result.returncode != 0:
        note("VCD saved. Check channels in PulseView. " +
             result.stderr.decode("ascii", "replace")[-240:].strip())
        return
    with target.open("xb") as f:
        f.write(result.stdout)
    note(result.stdout.decode('utf-8', 'replace').encode('ascii','replace').decode().strip())
    note("In S2, button_to_LED: no samples is expected.")


def main():
    parser=argparse.ArgumentParser(description='labs LAB3: check or capture S2 only.')
    parser.add_argument('--check',nargs='?',const='latest',metavar='LOG',help='check newest S2 log or a specific file, without Wokwi')
    parser.add_argument('--seconds',type=int,default=60,help='minimum firmware tick span in seconds (default 60)')
    parser.add_argument('--no-vcd',action='store_true',help='stop Wokwi and copy VCD yourself')
    args=parser.parse_args()
    if args.check:
        if args.check=='latest':
            choices=list(METRICS.glob('lab3_S2*.log'))
            if not choices:
                raise BadRun('No docs/metrics/lab3_S2*.log in this project. Check the folder or capture S2.')
            path=max(choices,key=lambda p:p.stat().st_mtime_ns)
        else:
            path=Path(args.check)
        check(path)
        vcd=CAPTURES/(path.stem+'.vcd')
        print('VCD found: '+str(vcd) if vcd.is_file() and vcd.stat().st_size else 'Check VCD separately: '+str(vcd))
        return 0
    if not Path('wokwi.toml').is_file() or args.seconds<3:
        parser.error('Run in the labs project root. Minimum duration: 3 seconds.')
    try:
        import serial
    except ImportError:
        parser.error('Install pyserial: py -3 -m pip install -r tools/requirements.txt')
    if not hasattr(serial,'serial_for_url'):
        parser.error('pyserial is required. Check py -3 -m pip show pyserial')
    METRICS.mkdir(exist_ok=True, parents=True)
    CAPTURES.mkdir(exist_ok=True, parents=True)
    tag = 'lab3_S2_'+datetime.now().strftime('%Y%m%d_%H%M%S')
    raw = METRICS/(tag+'.log')
    info = METRICS/(tag+'-run.txt')
    vcd = CAPTURES/(tag+'.vcd')
    summary = METRICS/(tag+'-vcd.txt')
    if any(p.exists() for p in (raw,info,raw.with_suffix('.csv'),vcd,summary)):
        raise BadRun('This name already exists. Try again with a new timestamp.')
    with info.open('x',encoding='utf-8') as out:
        def note(msg):
            print(msg,flush=True)
            print(msg,file=out,flush=True)
        note('LAB3 S2: '+tag+' | RESET has no ACK in this firmware.')
        try:
            result=subprocess.run(['git','rev-parse','HEAD'],capture_output=True,text=True)
            if result.returncode==0:
                note('Git HEAD: '+result.stdout.strip())
        except OSError:
            pass
        try:
            with serial.serial_for_url('rfc2217://localhost:4000',baudrate=115200,timeout=0.05) as port:
                link=Link(port)
                with raw.open('xb') as target:
                    link.run(target,args.seconds,note)
            before=stamp(Path('wokwi.vcd'))
            check(raw,note,args.seconds*1000)
            if args.no_vcd:
                note('Stop Wokwi and copy the new VCD manually to '+str(vcd))
            else:
                save_vcd(Path('wokwi.vcd'),vcd,before,note)
                analyze_vcd(vcd,summary,note)
            note('DONE: '+tag)
        except (OSError,BadRun,serial.SerialException) as exc:
            if 'link' in locals():
                note('Last UART lines: '+repr(link.lines[-8:]))
            note('STOP: '+str(exc))
            return 1
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,BadRun) as exc:
        print('STOP: '+str(exc))
        sys.exit(1)
    except KeyboardInterrupt:
        print('Interrupted. Keep the partial log separate.')
        sys.exit(130)
