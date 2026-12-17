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
/* LR1: use the actual identity read as the presence test. No separate
 * address-only transfer. Preserve the first failure before any recovery. */
static void lr1_i2c_error(const char *stage, HAL_StatusTypeDef status) {
    uint32_t err = hi2c1.ErrorCode;
    uint32_t isr = hi2c1.Instance->ISR;
    int scl = (int)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_8);
    int sda = (int)HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9);
    const char *reason = status == HAL_BUSY ? "HAL_BUSY" :
                         status == HAL_TIMEOUT ? "HAL_TIMEOUT" : "HAL_ERROR";
    log_uart("I2C: %s %s err=0x%08lX ISR=0x%08lX SCL=%d SDA=%d\r\n",
             stage, reason, (unsigned long)err, (unsigned long)isr, scl, sda);
}

static HAL_StatusTypeDef probe_mpu(void) {
    const uint16_t addr = (uint16_t)(0x68u << 1);
    uint8_t reg = 0x75u, id = 0;
    HAL_StatusTypeDef status;
    /* First try a combined transaction with repeated START. */
    status = HAL_I2C_Mem_Read(&hi2c1, addr, reg, I2C_MEMADD_SIZE_8BIT,
                              &id, 1, 50);
    if (status != HAL_OK) {
        lr1_i2c_error("MEM", status);
        /* LR1 uses blocking I2C only. Reset the peripheral once, then try
         * a register write and a separate read, each with its own STOP. */
        status = HAL_I2C_DeInit(&hi2c1);
        if (status != HAL_OK) { lr1_i2c_error("DEINIT", status); return status; }
        status = HAL_I2C_Init(&hi2c1);
        if (status != HAL_OK) { lr1_i2c_error("INIT", status); return status; }
        HAL_Delay(2);
        status = HAL_I2C_Master_Transmit(&hi2c1, addr, &reg, 1, 50);
        if (status != HAL_OK) { lr1_i2c_error("TX", status); return status; }
        status = HAL_I2C_Master_Receive(&hi2c1, addr, &id, 1, 50);
        if (status != HAL_OK) { lr1_i2c_error("RX", status); return status; }
        log_uart("I2C: fallback TX/RX completed\r\n");
    }
    log_uart("I2C: ACK 0x68 WHO_AM_I=0x%02X %s\r\n",
             (unsigned)id, id == 0x68u ? "OK" : "BAD ID");
    return id == 0x68u ? HAL_OK : HAL_ERROR;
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
    log_uart("LAB1 I2C diagnostic v1\r\n");
    log_uart("LAB1: UART2 115200 8N1; I2C1; ADC1; GPIO\r\n");
    log_uart("HAL init completed; SYSCLK=%lu Hz\r\n", (unsigned long)HAL_RCC_GetSysClockFreq());
    (void)probe_mpu();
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
            (void)probe_mpu();
            log_uart("GPIO: button=%u mode=%s\r\n", (unsigned)button.stable, armed ? "ARMED" : "DISARMED");
        }
        HAL_Delay(5);
    }
}
#endif
