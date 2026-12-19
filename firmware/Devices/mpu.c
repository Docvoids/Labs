#include "mpu.h"
static int32_t mg(const uint8_t *p)  {
    uint32_t u=(uint32_t)p[0]*256u+p[1];
    int32_t s=(int32_t)u-(u>=32768u?65536:0);
    return s*1000/16384;
}
Accel mpu_decode(const uint8_t b[6]) { return (Accel){mg(b),mg(b+2),mg(b+4)}; }
Io mpu_init(Bus b)  {
    uint8_t id=0;
    Io s=b.read(b.ctx,0x68,0x75,&id,1);
    if(s!=IO_OK)return s;
    if(id!=0x68)return IO_BAD_ID;
    s=b.write(b.ctx,0x68,0x6b,0);
    if(s!=IO_OK)return s;
    return b.write(b.ctx,0x68,0x1c,0);
}
Io mpu_read(Bus b,Accel *a)  {
    uint8_t raw[6];
    Io s=b.read(b.ctx,0x68,0x3b,raw,6);
    if(s==IO_OK)*a=mpu_decode(raw);
    return s;
}
