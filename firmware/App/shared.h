#ifndef SHARED_H
#define SHARED_H
#include "board.h"
#include "commands.h"
static inline Sample sample_sync(uint8_t *ready) {
    Sample s= {
        0
    };
    Bus b=board_bus();
    uint32_t t=board_ms();
    if(!*ready) {
        s.imu=mpu_init(b);
        *ready=s.imu==IO_OK;
    }
    if(*ready) {
        s.imu=mpu_read(b,&s.accel);
        if(s.imu!=IO_OK)*ready=0;
    }
    s.adc=board_adc(&s.mv);
    (void)t;
    return s;
}
static inline void print_sample(Sample s) {
    board_log("SAMPLE t=%lu imu=%u x=%ld y=%ld z=%ld adc=%u mv=%lu\r\n",(unsigned long)board_ms(),(unsigned)s.imu,(long)s.accel.x,(long)s.accel.y,(long)s.accel.z,(unsigned)s.adc,(unsigned long)s.mv);
}
static inline void print_stat(const char *name,Stat s) {
    board_log("STAT name=%s n=%lu min_us=%lu avg_us=%lu max_us=%lu\r\n",name,(unsigned long)s.n,(unsigned long)s.min,(unsigned long)stat_avg(s),(unsigned long)s.max);
}
#endif
