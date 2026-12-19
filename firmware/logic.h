#ifndef LAB_LOGIC_H
#define LAB_LOGIC_H
#include <stdint.h>

typedef struct { uint8_t stable, candidate; uint32_t changed_at; } Debounce;
/* Return 1 only on a stable transition into the pressed state. */
static inline int debounce(Debounce *d, uint8_t pressed, uint32_t now) {
    if (pressed != d->candidate) { d->candidate = pressed; d->changed_at = now; }
    if (d->candidate != d->stable && (uint32_t)(now-d->changed_at) >= 30u) {
        d->stable = d->candidate;
        return d->stable != 0;
    }
    return 0;
}
static inline uint32_t adc_mv(uint32_t raw) { return (raw * 3300u + 2047u) / 4095u; }
#endif
