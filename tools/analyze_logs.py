"""Extract measured STAT fields; never synthesize missing metrics."""
import re,csv,argparse
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('logs',nargs='*');p.add_argument('--output',default='docs/metrics/stats.csv');a=p.parse_args();paths=[Path(s) for s in a.logs] or sorted(Path('docs/metrics').glob('*.log'));rows=[]
for path in paths:
 for m in re.finditer(r'STAT name=(\S+)\s+n=(\d+)\s+min_us=(\d+)\s+avg_us=(\d+)\s+max_us=(\d+)',path.read_text(errors='replace')):
  rows.append([path.name,*m.groups()])
if not rows:raise SystemExit('No measured STAT lines. Run Wokwi/capture_serial.py first.')
out=Path(a.output);out.parent.mkdir(parents=True,exist_ok=True)
with out.open('w',newline='',encoding='utf-8') as f:w=csv.writer(f);w.writerow(['source','metric','n','min_us','avg_us','max_us']);w.writerows(rows)
print(len(rows),'actual STAT rows ->',out)
