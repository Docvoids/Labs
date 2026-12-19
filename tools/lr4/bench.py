"""Create a fresh isolated Wokwi folder. Does not open or change the main VS Code window."""
from pathlib import Path
import json,hashlib,shutil,argparse,subprocess as sp,re,sys
R=Path(__file__).resolve().parents[2]
def sha(f):return hashlib.sha256(f.read_bytes()).hexdigest()
def valid(label):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,45}',label):sys.exit('Bad bench label')
    return R/'.work'/'wokwi4'/label
def main():
    p=argparse.ArgumentParser()
    p.add_argument('label');p.add_argument('profile',help='lab3, normal, mutex, binary, stackref, stack, unchecked, starve, queue, lowheap, tick200')
    p.add_argument('--base',type=Path,default=R.parent/'labs-lr3')
    p.add_argument('--fault',action='store_true');p.add_argument('--long',action='store_true')
    p.add_argument('--cap',type=int,default=6000000)
    a=p.parse_args();out=valid(a.label)
    if out.exists():sys.exit('Choose a fresh label. Folder exists: '+str(out))
    if a.profile=='lab3':
        root=a.base.resolve();elf=root/'build/lab3.elf'
        if not elf.exists():sys.exit('Build lab3 in '+str(root))
        info=dict(lab=3,hz=1000,profile='lab3',sha256=sha(elf))
    else:
        root=R;elf=root/'build/lr4'/a.profile/'firmware.elf'
        info=json.loads((elf.parent/'ready.json').read_text())
        if info['sha256']!=sha(elf):sys.exit('ELF does not match successful build')
    source=root/'diagram.json'
    diagram=json.loads(source.read_text(encoding='utf-8-sig'))
    if json.loads((R/'diagram.json').read_text(encoding='utf-8-sig'))!=diagram:sys.exit('Different hardware in LR3 and LR4. Review both diagrams.')
    la=next(d for d in diagram['parts'] if d['type']=='wokwi-logic-analyzer')
    cap=1000000 if a.long else a.cap
    la['attrs'].update(bufferSize=str(cap),triggerMode='off')
    if a.fault:
        w=next(w for w in diagram['connections'] if 'imu:AD0' in w[:2])
        w[0 if w[1]=='imu:AD0' else 1]='nucleo:3V3.1';w[2]='red'
    cfg=(root/'wokwi.toml').read_text()
    if '4000' not in cfg or 'build/firmware.elf' not in cfg:sys.exit('Check wokwi.toml')
    commit=sp.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()
    dirty=sp.check_output(['git','-C',str(root),'status','--porcelain','--','firmware','tools','diagram.json','wokwi.toml'],text=True)
    info.update(commit=commit,local_changes=dirty,cap=cap,fault=a.fault,long=a.long,label=a.label)
    out.mkdir(parents=True);(out/'build').mkdir()
    shutil.copy(elf,out/'build/firmware.elf')
    (out/'wokwi.toml').write_text(cfg)
    (out/'diagram.json').write_text(json.dumps(diagram,indent=2))
    info['diagram']=sha(out/'diagram.json')
    (out/'meta.json').write_text(json.dumps(info,indent=2))
    print(json.dumps(info,indent=2));print('Open this folder:',out)
if __name__=='__main__':main()
