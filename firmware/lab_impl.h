#ifndef LAB_IMPL_H
#define LAB_IMPL_H
#include <stdio.h>
#include <stdarg.h>
#include "logic.h"
/* Included inside generated main.c after HAL handles are declared. */
static void log_uart(const char *fmt, ...) {
    char msg[160];
    va_list args;
    va_start(args, fmt);
    int n = vsnprintf(msg, sizeof msg, fmt, args);
    va_end(args);
    if (n > 0) {
        uint16_t len = (uint16_t)((n < (int)sizeof msg) ? n : (int)sizeof msg - 1);
        (void)HAL_UART_Transmit(&huart2, (uint8_t *)msg, len, 100);
    }
}
/* newlib generated syscalls.c normally forwards printf here. */
int __io_putchar(int ch) {
    uint8_t c = (uint8_t)ch;
    return HAL_UART_Transmit(&huart2, &c, 1, 100) == HAL_OK ? ch : EOF;
}
static HAL_StatusTypeDef sample_adc(uint32_t *raw) {
    HAL_StatusTypeDef status = HAL_ADC_Start(&hadc1);
    if (status != HAL_OK) return status;
    status = HAL_ADC_PollForConversion(&hadc1, 50);
    if (status == HAL_OK) *raw = HAL_ADC_GetValue(&hadc1);
    HAL_StatusTypeDef stop = HAL_ADC_Stop(&hadc1);
    return status == HAL_OK ? stop : status;
}
static void Lab_Run(void) {
    uint32_t tick = 0, last = HAL_GetTick();
    Debounce button = {0, 0, last};
    uint8_t armed = 0;
    log_uart("hello from STM32\r\n");
    log_uart("LAB1 ADC + BUTTON\r\n");
    log_uart("LAB1: UART2 115200 8N1; ADC1; GPIO\r\n");
    log_uart("HAL init completed; SYSCLK=%lu Hz\r\n", (unsigned long)HAL_RCC_GetSysClockFreq());

    for (;;) {
        uint32_t now = HAL_GetTick();
        uint8_t pressed = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_4) == GPIO_PIN_RESET;
        if (debounce(&button, pressed, now)) {
            armed ^= 1u;
            HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, armed ? GPIO_PIN_SET : GPIO_PIN_RESET);
            log_uart("BUTTON: mode=%s\r\n", armed ? "ARMED" : "DISARMED");
        }
        if ((uint32_t)(now - last) >= 1000u) {
            last += 1000u;
            log_uart("tick %lu (ms=%lu)\r\n", (unsigned long)++tick, (unsigned long)now);
            uint32_t raw = 0;
            HAL_StatusTypeDef status = sample_adc(&raw);
            if (status == HAL_OK) log_uart("ADC: raw=%lu voltage=%lu mV\r\n", (unsigned long)raw, (unsigned long)adc_mv(raw));
            else log_uart("ADC: ERROR %d\r\n", (int)status);

            log_uart("GPIO: button=%u mode=%s\r\n", (unsigned)button.stable, armed ? "ARMED" : "DISARMED");
        }
        HAL_Delay(5);
    }
}
#endif

