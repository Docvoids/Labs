from pathlib import Path
import shutil,subprocess
r=Path(__file__).resolve().parents[1]
t=r/'.local'
t.mkdir(exist_ok=True)
# Export system headers from inside the compiler container. No local compiler required.
for name,src in [('gcc',Path(subprocess.check_output(['arm-none-eabi-gcc','-print-file-name=include'],text=True).strip())),('newlib',Path('/usr/lib/arm-none-eabi/include'))]:
    if not src.is_dir(): raise SystemExit('Missing: '+str(src))
    shutil.copytree(src,t/name,dirs_exist_ok=True)
for f in ('gcc/stddef.h','newlib/stdio.h'):
    if not (t/f).is_file():raise SystemExit('Missing: '+f)
print('Headers exported to .local for VS Code')
