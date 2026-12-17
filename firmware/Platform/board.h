#ifndef BOARD_H
#define BOARD_H
#include "product.h"
#include "main.h"
extern UART_HandleTypeDef huart2;
extern I2C_HandleTypeDef hi2c1;
extern ADC_HandleTypeDef hadc1;
Bus board_bus(void);
Io board_adc(uint32_t *mv);
uint8_t board_button(void);
void board_led(uint8_t v);
uint32_t board_ms(void);
uint32_t board_us(void);
uint32_t board_rx_lost(void);
void board_mark(uint8_t v);
void board_log(const char *fmt,...);
int board_rx(void);
int board_tx(uint8_t c);
void board_dump(void);
#if LAB>=4
typedef void (*TaskLine)(void *ctx,const char *line);
void labs_task_stats(TaskLine emit,void *ctx);
#endif
#endif
