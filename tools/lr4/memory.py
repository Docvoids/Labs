from pathlib import Path
import csv,re,subprocess as sp,sys
def read(elf):
    size=sp.check_output(['arm-none-eabi-size','-A',elf],text=True)
    sections={k:int(v) for k,v in re.findall(r'(?m)^(\.[^ ]+)\s+(\d+)\s+\d+',size)}
    s=elf.with_suffix('.map').read_text(errors='replace').split('Linker script and memory map')[-1].split('Cross Reference Table')[0]
    flash=elf.with_suffix('.bin').stat().st_size
    results={'flash_bin':flash,'data':sections['.data'],'bss':sections['.bss'],'data_bss':sections['.data']+sections['.bss'],'reserved_c_heap_msp':sections['._user_heap_stack']}
    for name in ['tasks','list','queue','port','portasm','heap_4','timers']:
        a=b=0
        for addr,n in re.findall(r'(?m)\b0x([a-f0-9]+)\s+0x([a-f0-9]+)\s+build/'+name+r'\.o\s*$',s):
            if 0x08000000<=int(addr,16)<0x08008000:a+=int(n,16)
            if 0x20000000<=int(addr,16)<0x20003000:b+=int(n,16)
        results[name+'_rom_sections']=a;results[name+'_ram_sections']=b
    return results
if __name__=='__main__':
    for path in sys.argv[1:]:
        print('FILE',path)
        for k,v in read(Path(path)).items():print(k,v)
