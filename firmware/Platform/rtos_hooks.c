#include "board.h"
#include "FreeRTOS.h"
#include "task.h"
volatile unsigned sched_live, fault;
volatile uint32_t tick_n,tick_sum,tick_max;
extern void KernelTick(void);
/* No reload change. Cube already configured a 1 kHz interrupt. */
void vPortSetupTimerInterrupt(void) { sched_live=1; }
void SysTick_Handler(void) {
    static unsigned divider;
    HAL_IncTick();
    if(sched_live && ++divider==1000u/LABS_HZ) {
        divider=0;
        uint32_t a=SysTick->VAL;
        KernelTick();
        uint32_t b=SysTick->VAL;
        uint32_t d=a>=b?a-b:a+SysTick->LOAD+1-b;
        ++tick_n;tick_sum+=d;
        if(d>tick_max)tick_max=d;
    }
}
void mark_task(char a,char b,char c,char d) {
    (void)b;(void)c;
    uint32_t x=(a=='C' && d=='t')?GPIO_PIN_7:((uint32_t)GPIO_PIN_7<<16);
    GPIOA->BSRR=x | ((a=='S')?GPIO_PIN_8:((uint32_t)GPIO_PIN_8<<16));
}
/* No allocation, formatting, HAL timeouts or scheduler use on the failure path. */
void lab_fatal(unsigned n) {
    fault=n; __disable_irq();
    GPIOA->BSRR=GPIO_PIN_5;
    const char *p=n==1?"\r\nFATAL stack\r\n":n==2?"\r\nFATAL malloc\r\n":"\r\nFATAL assert\r\n";
    for(;;) {
        if(*p && (USART2->ISR & UART_FLAG_TXE)) USART2->TDR=*p++;
    }
}
void vApplicationStackOverflowHook(TaskHandle_t task,char *name) {
    (void)task;(void)name;lab_fatal(1);
}
void vApplicationMallocFailedHook(void) {lab_fatal(2);}
