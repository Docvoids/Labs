#include "product.h"
uint8_t product_sample(Product *p,Sample s)  {
    int64_t x=s.accel.x,y=s.accel.y,z=s.accel.z;
    uint8_t shock=s.imu==IO_OK && p->armed && x*x+y*y+z*z>=4000000LL;
    uint8_t high=s.adc==IO_OK && s.mv>=2500u;
    uint8_t alarm=(shock&&!p->shock?ALARM_SHOCK:0)|(high&&!p->high?ALARM_HIGH:0);
    p->shock=shock; p->high=high; if(alarm)++p->count; return alarm;
}
uint8_t product_button(Product *p,uint8_t pressed,uint32_t now)  {
    if(!debounce(&p->button,pressed,now))return 0;
    p->armed^=1u;
    return 1;
}
void stat_add(Stat *s,uint32_t us)  {
    if(!s->n||us<s->min)s->min=us;
    if(us>s->max)s->max=us;
    ++s->n;
    s->sum+=us;
}
uint32_t stat_avg(Stat s) { return s.n?(uint32_t)(s.sum/s.n):0; }
