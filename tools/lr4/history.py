from pathlib import Path
import json,csv,re,sys,hashlib
from check import parse_stats,require
from vcd import scan
r=Path(__file__).resolve().parents[2]/'docs'
def main():
    p=Path(sys.argv[1]);p.mkdir(parents=True,exist_ok=False)
    with (p/'history.csv').open('w',newline='') as g:
        w=csv.writer(g);w.writerow('id group tick_span_ms n sample_max_us jitter_max_us loop_max_us dump_max_us dump_n missed ore err buttons mv_min mv_max high_alarms'.split())
        for id in ['S1_20261217_170400','S2_20261217_172159','S3_20261217_171348','S3_20261217_192310']:
            base='lab3_'+id
            a=r/'metrics'/(base+'.log');b=a.with_suffix('.csv');c=a.with_name(base+'-run.txt');v=r/'captures'/(base+'.vcd')
            s=a.read_text(errors='replace');t=c.read_text(errors='replace')
            require('SCENARIO '+id[:2] in s,'wrong ACK')
            x=parse_stats(s,3);k=x['stats']
            with b.open(encoding='utf-8-sig') as f:
                tab=list(csv.DictReader(f))
                require(len(tab)==4,'CSV incomplete')
                for z in tab:require(z['source']==a.name and k[z['metric']]=={h:int(z[h]) for h in ['n','min_us','avg_us','max_us']},'CSV mismatch')
            span=int(re.search(r'(?:firmware=|tick span=)(\d+)\s*ms',t)[1])
            mv=list(map(int,re.findall(r' mv=(\d+)',s)))
            require('MISSED' in t and span>=60000,'partial metadata')
            w.writerow([base,'demo' if id.endswith('192310') else 'baseline',span,k['sample']['n'],*[k[q]['max_us'] for q in ('sample','jitter','loop','dump')],k['dump']['n'],x['missed'],x['ore'],s.count('ERR command'),s.count('BUTTON mode='),min(mv,default=''),max(mv,default=''),s.count('ALARM mask=2')])
            out=p/id[-6:];scan(v,out)
            (out/'sha256.txt').write_text(''.join(hashlib.sha256(f.read_bytes()).hexdigest()+'  '+f.name+'\n' for f in [a,b,c,v]))
if __name__=='__main__':main()
