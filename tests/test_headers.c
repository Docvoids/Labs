#include <assert.h>
#include <stdint.h>
#include <stdio.h>
int main(void) {
    uint32_t hz = 48000000u;
    assert(hz / 4u == 12000000u);
    puts("PASS: host C headers and runtime");
    return 0;
}
