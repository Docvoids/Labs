"""Capture actual Wokwi UART bytes; only firmware timestamps are used for timing."""
import argparse,time,sys
from pathlib import Path
import serial
p=argparse.ArgumentParser();p.add_argument('--lab',type=int,choices=[2,3,4,5],required=True);p.add_argument('--scenario',choices=['S1','S2','S3'],required=True);p.add_argument('--seconds',type=float,default=60);p.add_argument('--flood',action='store_true');p.add_argument('--output');a=p.parse_args()
out=Path(a.output or f'docs/metrics/lab{a.lab}_{a.scenario}.log');out.parent.mkdir(parents=True,exist_ok=True)
if out.exists():raise SystemExit(f'{out} exists: choose --output to preserve earlier run')
with serial.serial_for_url('rfc2217://localhost:4000',baudrate=115200,timeout=.05) as ser, out.open('wb') as f:
 def send(cmd):
  for c in (cmd+'\n').encode():ser.write(bytes([c]));time.sleep(.012)
 def drain(sec):
  end=time.monotonic()+sec
  while time.monotonic()<end:
   b=ser.read(ser.in_waiting or 1)
   if b:f.write(b);f.flush();sys.stdout.buffer.write(b);sys.stdout.buffer.flush()
 send('RESET');drain(.25);send(a.scenario);drain(1)
 end=time.monotonic()+a.seconds;next_cmd=time.monotonic()+1
 while time.monotonic()<end:
  drain(.1)
  if a.scenario!='S1' and time.monotonic()>=next_cmd:
   if a.flood:ser.write(b'STATUS\n'*8)
   else:send('STATUS')
   next_cmd=time.monotonic()+(.1 if a.flood else 5)
 drain(.25);send('STATS');drain(2)
 if a.lab>=4:send('TASKS');drain(1);send('QSTAT');drain(1)
 send('S1');drain(.5)
print('\nSaved',out)
