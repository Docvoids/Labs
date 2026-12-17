#include <assert.h>
#include <stdio.h>
#include "logic.h"
int main(void) {
    Debounce d = {0};
    assert(adc_mv(0)==0 && adc_mv(2050)==1652 && adc_mv(4095)==3300);
    assert(!debounce(&d,1,0));
    assert(!debounce(&d,1,29));
    assert(debounce(&d,1,30));
    assert(!debounce(&d,1,80));
    assert(!debounce(&d,0,90));
    assert(!debounce(&d,0,120) && !d.stable);
    puts("PASS: ADC and debounce");
    return 0;
}
