#include "board.h"
#include <stdio.h>
#include <stdarg.h>
static Io cv(HAL_StatusTypeDef s)  {
    if (s == HAL_OK) return IO_OK;
    if (s == HAL_TIMEOUT || (hi2c1.ErrorCode & HAL_I2C_ERROR_TIMEOUT)) return IO_TIMEOUT;
    if (hi2c1.ErrorCode & HAL_I2C_ERROR_AF) return IO_NACK;
    return IO_ERROR;
}
/* Single caller in LAB2/3. LAB4 holds the same mutex across both calls. */
static Io rd(void *ctx,uint8_t a,uint8_t r,uint8_t *b,uint16_t n)  {
    (void)ctx;
    HAL_StatusTypeDef st = HAL_I2C_Master_Transmit(&hi2c1,a<<1,&r,1,10);
    if (st != HAL_OK) return cv(st);
    return cv(HAL_I2C_Master_Receive(&hi2c1,a<<1,b,n,10));
}
static Io wr(void *ctx,uint8_t a,uint8_t r,uint8_t v)  {
    (void)ctx;
    uint8_t data[2]={r,v};
    return cv(HAL_I2C_Master_Transmit(&hi2c1,a<<1,data,2,10));
}
Bus board_bus(void) { return (Bus){0,rd,wr}; }
Io board_adc(uint32_t *mv)  {
    board_mark(1);
    HAL_StatusTypeDef s=HAL_ADC_Start(&hadc1);
    if(s==HAL_OK) {
        s=HAL_ADC_PollForConversion(&hadc1,5);
        if(s==HAL_OK)*mv=adc_mv(HAL_ADC_GetValue(&hadc1));
        HAL_ADC_Stop(&hadc1);
    }
    board_mark(0);
    return s==HAL_OK?IO_OK:s==HAL_TIMEOUT?IO_TIMEOUT:IO_ERROR;
}
uint8_t board_button(void){return HAL_GPIO_ReadPin(GPIOA,GPIO_PIN_4)==GPIO_PIN_RESET;}
void board_led(uint8_t v){HAL_GPIO_WritePin(GPIOA,GPIO_PIN_5,v?GPIO_PIN_SET:GPIO_PIN_RESET);}
uint32_t board_ms(void){return HAL_GetTick();}
/* SysTick phase + HAL millisecond counter. Simulator timing, not a DWT measurement. */
uint32_t board_us(void) {
    uint32_t a,b,v,load;
    do {
        a=HAL_GetTick();
        load=SysTick->LOAD+1u;
        v=SysTick->VAL;
        b=HAL_GetTick();
    }
    while(a!=b);
    return a*1000u+(load-1u-v)/(SystemCoreClock/1000000u);
}
static uint32_t rx_lost;
uint32_t board_rx_lost(void){return rx_lost;}
void board_mark(uint8_t v){HAL_GPIO_WritePin(GPIOA,GPIO_PIN_6,v?GPIO_PIN_SET:GPIO_PIN_RESET);}
void board_log(const char *fmt,...) {
    char b[128];
    va_list ap;
    va_start(ap,fmt);
    int n=vsnprintf(b,sizeof b,fmt,ap);
    va_end(ap);
    if(n>0)HAL_UART_Transmit(&huart2,(uint8_t*)b,(uint16_t)(n<(int)sizeof b?n:(int)sizeof b-1),100);
}
int board_rx(void) {
    if(__HAL_UART_GET_FLAG(&huart2,UART_FLAG_ORE)) {
        ++rx_lost;
        __HAL_UART_CLEAR_FLAG(&huart2,UART_CLEAR_OREF);
    }
    if(!__HAL_UART_GET_FLAG(&huart2,UART_FLAG_RXNE))return -1;
    return (int)(huart2.Instance->RDR&255u);
}
int board_tx(uint8_t c) {
    if(!__HAL_UART_GET_FLAG(&huart2,UART_FLAG_TXE))return 0;
    huart2.Instance->TDR=c;
    return 1;
}
void board_dump(void) {
    uint8_t b[64];
    for(unsigned i=0;i<sizeof b;i++)b[i]='A'+i%26;
    for(unsigned i=0;i<16;i++)HAL_UART_Transmit(&huart2,b,sizeof b,100);
    board_log("\r\nDUMP DONE\r\n");
}
