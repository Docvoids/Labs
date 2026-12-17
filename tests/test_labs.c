#include <assert.h>
#include <stdio.h>
#include "product.h"
#include "commands.h"
static int reads,writes;static Io fail;static uint8_t id=0x68;
static Io rd(void *p,uint8_t a,uint8_t reg,uint8_t *out,uint16_t n) {
    (void)p;
    assert(a==0x68);
    ++reads;
    if(fail)return fail;
    if(reg==0x75) {
        assert(n==1);
        *out=id;
    }
    else {
        assert(reg==0x3b&&n==6);
        uint8_t b[]= {
            0,0,0xc0,0,0x40,0
        };
        memcpy(out,b,6);
    }
    return IO_OK;
}
static Io wr(void*p,uint8_t a,uint8_t r,uint8_t v) {
    (void)p;
    assert(a==0x68&&v==0);
    assert(r==(writes%2?0x1c:0x6b));
    ++writes;
    return fail;
}
int main(void) {
    Bus b= {
        0,rd,wr
    };
    assert(mpu_init(b)==IO_OK&&reads==1&&writes==2);
    Accel a;
    assert(mpu_read(b,&a)==IO_OK&&a.x==0&&a.y==-1000&&a.z==1000);
    id=0x69;
    assert(mpu_init(b)==IO_BAD_ID);
    fail=IO_NACK;
    assert(mpu_init(b)==IO_NACK);
    fail=IO_TIMEOUT;
    assert(mpu_read(b,&a)==IO_TIMEOUT);
    fail=IO_OK;
    assert(adc_mv(0)==0&&adc_mv(2048)==1650&&adc_mv(4095)==3300);
    Product p= {
        0
    };
    assert(!product_button(&p,1,0));
    assert(!product_button(&p,1,29));
    assert(product_button(&p,1,30)&&p.armed);
    assert(!product_button(&p,1,50));
    Sample s= {
        .accel= {
            0,0,3000
        }
        ,.mv=3000
    };
    assert(product_sample(&p,s)==3);
    assert(product_sample(&p,s)==0);
    s.imu=IO_TIMEOUT;
    s.adc=IO_TIMEOUT;
    assert(product_sample(&p,s)==0&&!p.shock&&!p.high);
    s.imu=s.adc=IO_OK;
    assert(product_sample(&p,s)==3);
    Stat st= {
        0
    };
    assert(stat_avg(st)==0);
    stat_add(&st,100);
    stat_add(&st,20);
    assert(st.min==20&&st.max==100&&stat_avg(st)==60);
    Parser q= {
        0
    };
    assert(parse_byte(&q,-1)==CMD_NONE);
    for(char *c="STATS";*c;c++)assert(parse_byte(&q,*c)==CMD_NONE);
    assert(parse_byte(&q,'\n')==CMD_STATS);
    assert(parse_byte(&q,'\r')==CMD_NONE);
    for(int i=0;i<30;i++)parse_byte(&q,'X');
    assert(parse_byte(&q,'\n')==CMD_UNKNOWN);
    puts("PASS: MPU protocol/decoding, NACK, timeout, ID, ADC, debounce, alarm, stats, CLI");
}
