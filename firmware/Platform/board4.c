#include "board.h"
#include <stdio.h>
#include <stdarg.h>
static Io cv(HAL_StatusTypeDef s)  {
    if (s == HAL_OK) return IO_OK;
    if (s == HAL_TIMEOUT || (hi2c1.ErrorCode & HAL_I2C_ERROR_TIMEOUT)) return IO_TIMEOUT;
    if (hi2c1.ErrorCode & HAL_I2C_ERROR_AF) return IO_NACK;
    return IO_ERROR;
}
extern volatile unsigned sched_live;
volatile uint32_t i2c_errors, i2c_recovered;
/* LAB4: one polling master, no concurrent I2C interrupts or DMA.
 * Start a two-byte AUTOEND transaction before loading either TX byte.
 * Do not split the register and its value into two STOP-delimited writes. */
static HAL_StatusTypeDef bus_write2(uint8_t addr, const uint8_t frame[2],
                                    uint32_t limit, const char **stage) {
    I2C_TypeDef *const port = hi2c1.Instance;
    const uint32_t start = HAL_GetTick();
    *stage = "WAIT-IDLE";
    if (HAL_I2C_GetState(&hi2c1) != HAL_I2C_STATE_READY) return HAL_BUSY;
    hi2c1.ErrorCode = HAL_I2C_ERROR_NONE;
    while ((port->ISR & I2C_ISR_BUSY) != 0u) {
        if ((uint32_t)(HAL_GetTick()-start) >= limit) {
            hi2c1.ErrorCode = HAL_I2C_ERROR_TIMEOUT;
            return HAL_TIMEOUT;
        }
    }
    port->ICR = I2C_ICR_STOPCF | I2C_ICR_NACKCF | I2C_ICR_BERRCF | I2C_ICR_ARLOCF;
    if ((port->ISR & I2C_ISR_TXE) == 0u) port->ISR = I2C_ISR_TXE;
    unsigned sent = 0;
    *stage = "TX-REG";
    port->CR2 = ((uint32_t)addr << 1u) | (2u << I2C_CR2_NBYTES_Pos)
              | I2C_CR2_AUTOEND | I2C_CR2_START;
    for (;;) {
        const uint32_t now = HAL_GetTick();
        const uint32_t flags = port->ISR;
        if ((flags & (I2C_ISR_ARLO | I2C_ISR_BERR | I2C_ISR_NACKF)) != 0u) {
            if (flags & I2C_ISR_ARLO) hi2c1.ErrorCode |= HAL_I2C_ERROR_ARLO;
            if (flags & I2C_ISR_BERR) hi2c1.ErrorCode |= HAL_I2C_ERROR_BERR;
            if (flags & I2C_ISR_NACKF) hi2c1.ErrorCode |= HAL_I2C_ERROR_AF;
            port->ICR = I2C_ICR_NACKCF | I2C_ICR_BERRCF | I2C_ICR_ARLOCF | I2C_ICR_STOPCF;
            if ((flags & I2C_ISR_BUSY) && !(flags & (I2C_ISR_ARLO | I2C_ISR_NACKF)))
                port->CR2 |= I2C_CR2_STOP;
            return HAL_ERROR;
        }
        if (flags & I2C_ISR_STOPF) {
            port->ICR = I2C_ICR_STOPCF;
            port->CR2 = 0u;
            if (sent == 2u) return HAL_OK;
            hi2c1.ErrorCode = HAL_I2C_ERROR_BERR;
            return HAL_ERROR;
        }
        if ((uint32_t)(now-start) >= limit) {
            hi2c1.ErrorCode = HAL_I2C_ERROR_TIMEOUT;
            if (flags & I2C_ISR_BUSY) port->CR2 |= I2C_CR2_STOP;
            return HAL_TIMEOUT;
        }
        if ((flags & I2C_ISR_TXIS) && sent < 2u) {
            port->TXDR = frame[sent++];
            *stage = sent == 1u ? "TX-VALUE" : "WAIT-STOP";
        }
    }
}

/* LAB4 serializes I2C with bus. Keep the original timeout on the normal path.
 * Retry a failed MPU transaction once. Never replace a sample with test data. */
static Io bus_transfer(uint8_t a, uint8_t reg, uint8_t *buf, uint16_t len,
                        uint8_t writing) {
    static unsigned reports_left = 6u;
    uint8_t frame[2] = { reg, 0 };
    if (writing) frame[1] = *buf;
    for (unsigned attempt = 0; attempt < 2u; ++attempt) {
        const uint32_t wait_ms = attempt ? 50u : 10u;
        const char *stage = writing ? "WRITE" : "SELECT";
        HAL_StatusTypeDef st;
        if (writing)
            st = bus_write2(a,frame,wait_ms,&stage);
        else
            st = HAL_I2C_Master_Transmit(&hi2c1,(uint16_t)(a << 1),frame,1u,wait_ms);
        if (st == HAL_OK && !writing) {
            stage = "READ";
            st = HAL_I2C_Master_Receive(
                &hi2c1, (uint16_t)(a << 1), buf, len, wait_ms);
        }
        if (st == HAL_OK) {
            if (attempt) ++i2c_recovered;
            if (attempt && reports_left) {
                if (!sched_live) board_log("I2C recovered reg=0x%02X\r\n", (unsigned)reg);
                --reports_left;
            }
            return IO_OK;
        }
        const Io result = cv(st);
        ++i2c_errors;
        if (a != 0x68u) return result; /* Keep the NACK experiment separate. */
        if (reports_left) {
            const uint32_t err = hi2c1.ErrorCode;
            const uint32_t isr = hi2c1.Instance->ISR;
            const int scl = HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_8);
            const int sda = HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_9);
            if (!sched_live) board_log("I2C %s reg=0x%02X try=%u hal=%u err=0x%08lX ISR=0x%08lX SCL=%d SDA=%d\r\n",
                      stage, (unsigned)reg, attempt + 1u, (unsigned)st,
                      (unsigned long)err, (unsigned long)isr, scl, sda);
            --reports_left;
        }
        if (attempt || (result != IO_TIMEOUT && st != HAL_BUSY)) return result;
        const char *reset_stage = "DEINIT";
        st = HAL_I2C_DeInit(&hi2c1);
        if (st == HAL_OK) {
            reset_stage = "INIT";
            st = HAL_I2C_Init(&hi2c1);
        }
        if (st != HAL_OK) {
            if (reports_left) {
                if (!sched_live) board_log("I2C %s hal=%u err=0x%08lX\r\n", reset_stage,
                          (unsigned)st, (unsigned long)hi2c1.ErrorCode);
                --reports_left;
            }
            return cv(st);
        }
        HAL_Delay(2u);
    }
    return IO_ERROR;
}
static Io rd(void *ctx,uint8_t a,uint8_t r,uint8_t *b,uint16_t n) {
    (void)ctx;
    return bus_transfer(a,r,b,n,0);
}
static Io wr(void *ctx,uint8_t a,uint8_t r,uint8_t v) {
    (void)ctx;
    /* Only the two static setup registers may be left unchanged.
     * A failed read must never count as a successful configuration. */
    if (a != 0x68u || (r != 0x6Bu && r != 0x1Cu) || v != 0u)
        return bus_transfer(a,r,&v,1,1);
    uint8_t actual = 0xFFu;
    Io rc = bus_transfer(a,r,&actual,1,0);
    if (rc != IO_OK) return rc;
    const uint8_t before = actual;
    if (before != v) {
        rc = bus_transfer(a,r,&v,1,1);
        if (rc != IO_OK) return rc;
        if (r == 0x6Bu) HAL_Delay(2u);
        actual = 0xFFu;
        rc = bus_transfer(a,r,&actual,1,0);
        if (rc != IO_OK) return rc;
    }
    static unsigned cfg_lines = 0;
    if (cfg_lines < 4u) {
        if (!sched_live) board_log("I2C CFG reg=0x%02X before=0x%02X now=0x%02X %s\r\n",
                  (unsigned)r, (unsigned)before, (unsigned)actual,
                  actual != v ? "MISMATCH" : (before == v ? "UNCHANGED" : "VERIFIED"));
        ++cfg_lines;
    }
    return actual == v ? IO_OK : IO_ERROR;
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
/* Console owns TX after boot. Small integer-only formatter for the 32 KiB flash. */
volatile uint32_t tx_errors, ring_lost;
static void send_bytes(uint8_t *b,unsigned n) {
    if (HAL_UART_Transmit(&huart2,b,n,200)!=HAL_OK) ++tx_errors;
}
void board_log(const char *fmt,...) {
    char b[160],d[12];
    unsigned n=0;
    va_list args;
    va_start(args,fmt);
    while(*fmt && n<sizeof b) {
        if (*fmt!='%') { b[n++]=*fmt++; continue; }
        ++fmt;
        unsigned width=0;
        while(*fmt>='0' && *fmt<='9') width=width*10+*fmt++-'0';
        int lng=*fmt=='l'; fmt+=lng;
        char t=*fmt++;
        if (t=='s') {
            const char *s=va_arg(args,const char*);
            while(*s && n<sizeof b)b[n++]=*s++;
            continue;
        }
        unsigned v;
        if (t=='d') {
            int32_t x=lng?va_arg(args,long):va_arg(args,int);
            v=x;
            if(x<0) { b[n++]='-'; v=0u-v; }
        } else v=lng?va_arg(args,unsigned long):va_arg(args,unsigned);
        unsigned base=t=='X'?16:10,i=0;
        do {d[i++]="0123456789ABCDEF"[v%base]; v/=base;} while(v);
        while(i<width && i<sizeof d)d[i++]='0';
        while(i && n<sizeof b)b[n++]=d[--i];
    }
    va_end(args);
    if (*fmt) ++tx_errors;
    send_bytes((uint8_t*)b,n);
}
static volatile uint8_t ring[256],head,tail;
void USART2_IRQHandler(void) {
    if(__HAL_UART_GET_FLAG(&huart2,UART_FLAG_ORE)) {
        ++rx_lost;
        __HAL_UART_CLEAR_FLAG(&huart2,UART_CLEAR_OREF);
    }
    if(__HAL_UART_GET_FLAG(&huart2,UART_FLAG_RXNE)) {
        uint8_t c=huart2.Instance->RDR,next=head+1u;
        if(next==tail) ++ring_lost;
        else {ring[head]=c;head=next;}
    }
}
void rx_start(void) {
    HAL_NVIC_SetPriority(USART2_IRQn,2,0);
    HAL_NVIC_EnableIRQ(USART2_IRQn);
    __HAL_UART_ENABLE_IT(&huart2,UART_IT_RXNE);
}
int board_rx(void) {
    if(tail==head) {
        __disable_irq();
        USART2_IRQHandler(); /* poll fallback for simulators */
        __enable_irq();
    }
    if(tail==head) return -1;
    int v=ring[tail]; ++tail; return v;
}
void board_dump(void) {
    uint8_t b[64];
    for(unsigned i=0;i<sizeof b;i++)b[i]='A'+i%26;
    for(unsigned i=0;i<16;i++)send_bytes(b,sizeof b);
    board_log("\r\nDUMP DONE\r\n");
}
