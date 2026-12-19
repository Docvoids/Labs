#ifndef LABS_RTOS_CFG_H
#define LABS_RTOS_CFG_H
#include <stdint.h>
extern uint32_t SystemCoreClock;
void lab_fatal(unsigned n);
uint32_t board_us(void);
void mark_task(char a,char b,char c,char d);
#define configASSERT(x) do { if (!(x)) lab_fatal(3); } while(0)
#define configENABLE_MPU 0
#define configCPU_CLOCK_HZ SystemCoreClock
#define configTICK_RATE_HZ LABS_HZ
#define configUSE_PREEMPTION 1
#define configUSE_TIME_SLICING 1
#define configMAX_PRIORITIES 6
#define configMINIMAL_STACK_SIZE 128
#define configMAX_TASK_NAME_LEN 12
#define configUSE_16_BIT_TICKS 0
#define configUSE_MUTEXES 1
#define configUSE_TASK_NOTIFICATIONS 1
#define configUSE_TIMERS 0
#define configTIMER_TASK_STACK_DEPTH 128
#define configSUPPORT_STATIC_ALLOCATION (EXP==3 || EXP==4 || EXP==9)
#define configKERNEL_PROVIDED_STATIC_MEMORY 1
#define configSUPPORT_DYNAMIC_ALLOCATION 1
#define configTOTAL_HEAP_SIZE ((EXP==6)?1000:(configSUPPORT_STATIC_ALLOCATION?5888:7104))
#define configCHECK_FOR_STACK_OVERFLOW ((EXP==4)?0:2)
#define configUSE_MALLOC_FAILED_HOOK 1
#define configUSE_IDLE_HOOK 0
#define configUSE_TICK_HOOK 0
#define configUSE_TRACE_FACILITY 1
#define configGENERATE_RUN_TIME_STATS 1
#define configUSE_STATS_FORMATTING_FUNCTIONS 0
#define portCONFIGURE_TIMER_FOR_RUN_TIME_STATS() ((void)0)
#define portGET_RUN_TIME_COUNTER_VALUE() board_us()
#define traceTASK_SWITCHED_IN() mark_task(pxCurrentTCB->pcTaskName[0],pxCurrentTCB->pcTaskName[1],pxCurrentTCB->pcTaskName[2],pxCurrentTCB->pcTaskName[3])
#define INCLUDE_vTaskDelay 1
#define INCLUDE_xTaskDelayUntil 1
#define INCLUDE_xTaskGetSchedulerState 1
#define INCLUDE_uxTaskGetStackHighWaterMark 1
#define INCLUDE_xTaskGetCurrentTaskHandle 1
#define INCLUDE_vTaskSuspend 1
#endif
