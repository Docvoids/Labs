from pathlib import Path
import subprocess as s
R=Path(__file__).resolve().parents[1]
out=R/'build'/'host_tests'
out.mkdir(parents=True,exist_ok=True)
for name in ('headers','logic','txrx'):
    exe=out/name
    s.run(['gcc','-std=c11','-Wall','-Werror','-I'+str(R/'firmware'),str(R/'tests'/('test_'+name+'.c')),'-o',str(exe)],check=True)
    s.run([str(exe)],check=True)
