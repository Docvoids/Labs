#ifndef PRODUCT_H
#define PRODUCT_H
#include <stdint.h>
#include "mpu.h"
#include "logic.h"
typedef struct { Accel accel; uint32_t mv; Io imu,adc; } Sample;
typedef struct { Debounce button; uint8_t armed,shock,high; uint32_t count; } Product;
enum { ALARM_SHOCK=1,ALARM_HIGH=2 };
uint8_t product_sample(Product *p,Sample s);
uint8_t product_button(Product *p,uint8_t pressed,uint32_t now);
typedef struct { uint32_t n,min,max; uint64_t sum; } Stat;
void stat_add(Stat *s,uint32_t us);
uint32_t stat_avg(Stat s);
#endif
