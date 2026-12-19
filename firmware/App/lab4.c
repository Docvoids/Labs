#include "shared.h"
#include "FreeRTOS.h"
#include "task.h"
#include "semphr.h"
#include <string.h>
#define U(x) ((unsigned long)(x))
#define MS(x) pdMS_TO_TICKS(x)
enum { INV=EXP==1||EXP==2, QLEN=EXP==7?2:12 };
typedef struct {uint32_t at; uint8_t type,value;} Event;
typedef struct {Stat sample,jitter,wait,dump,irq,react,sw,ctrl; uint32_t missed;} Metrics;
static QueueHandle_t events,samples;
static SemaphoreHandle_t bus;
static TaskHandle_t ctrl;
static Sample latest;
static uint8_t ready;
static volatile uint32_t lost,sample_lost,irq_at,irq_n,irq_seen,notify_at,probe;
static volatile uint32_t invert,medium,block_us,stress;
static Metrics m;
static uint32_t statuses;
extern volatile uint32_t tick_n,tick_sum,tick_max,ring_lost,tx_errors,i2c_errors,i2c_recovered;
extern void rx_start(void);
extern uint32_t _sstack,_estack;
static uint32_t *paint_end;
static void paint(void) {
    taskENTER_CRITICAL();
    paint_end=(uint32_t*)__get_MSP();
    for(uint32_t *p=&_sstack;p<paint_end;p++)*p=0x5AA55AA5;
    taskEXIT_CRITICAL();
}
static unsigned free_msp(void) {
    uint32_t *p=&_sstack;
    while(p<paint_end && *p==0x5AA55AA5)++p;
    return (uintptr_t)p-(uintptr_t)&_sstack;
}
void EXTI4_15_IRQHandler(void) {
    uint32_t a=board_us();
    if(__HAL_GPIO_EXTI_GET_FALLING_IT(GPIO_PIN_4)) {
        __HAL_GPIO_EXTI_CLEAR_FALLING_IT(GPIO_PIN_4);
        BaseType_t wake=pdFALSE;
        if(irq_n==irq_seen) irq_at=a;
        ++irq_n;
        vTaskNotifyGiveFromISR(ctrl,&wake);
        portYIELD_FROM_ISR(wake);
    }
}
static void post(unsigned type,unsigned value) {
    Event e={board_ms(),type,value};
    if(xQueueSend(events,&e,0)!=pdPASS) {
        taskENTER_CRITICAL();++lost;taskEXIT_CRITICAL();
    }
}
static void sensor(void *arg) {
    (void)arg;
    TickType_t last=xTaskGetTickCount();
    uint32_t prev=board_ms();
    for(;;) {
        xTaskDelayUntil(&last,MS(20));
        uint32_t now=board_ms(),dt=now-prev,t=board_us();
        prev=now;
        if(dt>=40)last=xTaskGetTickCount(); /* discard backlog */
        if(INV && invert==1) {
            invert=2;medium=1;
            xSemaphoreTake(bus,portMAX_DELAY);
            block_us=board_us()-t;invert=3;
            xSemaphoreGive(bus);
        }
        Sample s={0};
        BaseType_t ok=xSemaphoreTake(bus,MS(50));
        uint32_t w=board_us()-t;
        if(ok) {
            s=sample_sync(&ready);
            xSemaphoreGive(bus);
        } else s.imu=s.adc=IO_TIMEOUT;
        uint32_t dur=board_us()-t;
        taskENTER_CRITICAL();
        stat_add(&m.sample,dur);
        stat_add(&m.wait,w);
        stat_add(&m.jitter,(dt>20?dt-20:0)*1000u);
        if(dt>=40)m.missed+=dt/20-1;
        latest=s;
        taskEXIT_CRITICAL();
        if(xQueueSend(samples,&s,0)!=pdPASS)++sample_lost;
    }
}
#if EXP==3 || EXP==4 || EXP==9
static StaticTask_t testTCB;
static StackType_t reserve[256+CTRL_WORDS] __attribute__((aligned(8)));
__attribute__((noinline)) static void load_stack(void) {
    volatile uint32_t pad[96];
    for(unsigned i=0;i<96;i++)pad[i]=i;
    vTaskDelay(2);
    stress=pad[95];
}
#endif
static void controller(void *arg) {
    (void)arg;
    Product product={0};
    GPIO_InitTypeDef pin={.Pin=GPIO_PIN_4,.Mode=GPIO_MODE_IT_FALLING,.Pull=GPIO_PULLUP};
    HAL_GPIO_Init(GPIOA,&pin);
    __HAL_GPIO_EXTI_CLEAR_FALLING_IT(GPIO_PIN_4);
    HAL_NVIC_SetPriority(EXTI4_15_IRQn,2,0);
    HAL_NVIC_EnableIRQ(EXTI4_15_IRQn);
    uint32_t pressed_at=0;
    for(;;) {
        ulTaskNotifyTake(pdTRUE,1);
        uint32_t t=board_us();
        taskENTER_CRITICAL();
        if(irq_seen!=irq_n) {
            if((int32_t)(t-irq_at)>=0) {
                stat_add(&m.irq,t-irq_at);
                if(!pressed_at)pressed_at=irq_at;
                irq_seen=irq_n;
            }
        }
        if(probe) {stat_add(&m.sw,t-notify_at);probe=0;}
        taskEXIT_CRITICAL();
        if(INV && medium) {
            medium=0;
            uint32_t a=board_ms();
            while(board_ms()-a<80)__NOP();
        }
        if(EXP==5 && stress==1) {
            uint32_t a=board_ms();
            while(board_ms()-a<2000)__NOP();
            stress=2;
        }
#if EXP==3 || EXP==4 || EXP==9
        if(stress==1) load_stack();
#endif
        uint8_t down=board_button();
        uint32_t ms=board_ms();
        if(product_button(&product,down,ms)) {
            board_led(product.armed);
            if(pressed_at)stat_add(&m.react,board_us()-pressed_at);
            post(1,product.armed);
        }
        if(!down && ms-product.button.changed_at>=30)pressed_at=0;
        Sample s;
        if(xQueueReceive(samples,&s,0)==pdPASS) {
            unsigned a=product_sample(&product,s);
            if(a)post(2,a);
        }
        stat_add(&m.ctrl,board_us()-t);
    }
}
static Sample snapshot(void) {
    taskENTER_CRITICAL(); Sample s=latest; taskEXIT_CRITICAL(); return s;
}
static void long_op(void) {
    uint32_t t=board_us();unsigned failed=0;
    for(unsigned i=0;i<8;i++) {
        uint8_t id=0;
        if(xSemaphoreTake(bus,MS(50))) {
            if(board_bus().read(0,0x68,0x75,&id,1)!=IO_OK || id!=0x68)++failed;
            xSemaphoreGive(bus);
        } else ++failed;
        vTaskDelay(MS(5));
    }
    board_dump();
    stat_add(&m.dump,board_us()-t);
    if(failed)board_log("DUMP errors=%u\r\n",failed);
}
static TaskStatus_t ts[4];
static uint32_t base[5];
static unsigned slot(const char *n) {
    return *n=='S'?0:*n=='I'?1:n[3]=='t'?2:3;
}
static void tasks(unsigned reset) {
    uint32_t total=0;
    unsigned n=uxTaskGetSystemState(ts,4,&total);
    configASSERT(n==4);
    if(reset)base[4]=total;
    else board_log("TASKS BEGIN\r\n");
    for(unsigned i=0;i<n;i++) {
        TaskStatus_t *p=ts+i;
        unsigned k=slot(p->pcTaskName);
        if(reset)base[k]=p->ulRunTimeCounter;
        else board_log("TASK name=%s run_us=%lu stack_free=%lu\r\n",p->pcTaskName,
                       U(p->ulRunTimeCounter-base[k]),U(p->usStackHighWaterMark*4u));
    }
    if(!reset) {
        board_log("CPU total_us=%lu\r\n",U(total-base[4]));
        board_log("HEAP free=%lu min_ever_free=%lu total=%lu\r\n",U(xPortGetFreeHeapSize()),
                  U(xPortGetMinimumEverFreeHeapSize()),U(configTOTAL_HEAP_SIZE));
        board_log("MSP free_min=%u total=%u\r\n",free_msp(),(unsigned)((uintptr_t)&_estack-(uintptr_t)&_sstack));
        board_log("TASKS END\r\n");
    }
}
static void stats(void) {
    static Metrics v;
    taskENTER_CRITICAL();
    v=m;uint32_t n=tick_n,sum=tick_sum,mx=tick_max,a=lost+sample_lost;
    taskEXIT_CRITICAL();
    print_stat("sample",v.sample);print_stat("jitter",v.jitter);
    print_stat("bus_wait",v.wait);print_stat("dump",v.dump);
    print_stat("irq_task",v.irq);print_stat("reaction",v.react);
    print_stat("switch",v.sw);print_stat("controller",v.ctrl);
    board_log("TICK hz=%u n=%lu avg_cycles=%lu max_cycles=%lu\r\n",LABS_HZ,U(n),U(n?sum/n:0),U(mx));
    board_log("MISSED n=%lu LOST n=%lu RX_OVERRUN n=%lu\r\n",U(v.missed),U(a),U(board_rx_lost()));
}
static void reset(void) {
    tasks(1);
    taskENTER_CRITICAL();
    memset(&m,0,sizeof m);statuses=lost=sample_lost=tick_n=tick_sum=tick_max=0;
    taskEXIT_CRITICAL();
    board_log("RESET OK\r\n");
}
static void experiment(void) {
    board_log("TEST exp=%u words=%u\r\n",EXP,CTRL_WORDS);
    if(INV) {
        xSemaphoreTake(bus,portMAX_DELAY);
        invert=1;
        while(invert==1)__NOP();
        for(volatile unsigned i=0;i<30000;i++)__NOP();
        xSemaphoreGive(bus);
        while(invert!=3)vTaskDelay(1);
        board_log("INV wait_us=%lu\r\n",U(block_us));
    } else if(EXP==7) {
        for(unsigned i=0;i<100;i++)post(3,i);
        board_log("QUEUE_TEST offered=100 lost=%lu\r\n",U(lost));
    } else if(EXP==5 || EXP==3 || EXP==4 || EXP==9) {
        tasks(1);stress=1;
        while(stress==1)vTaskDelay(1);
        tasks(0);
    } else {
        for(unsigned i=0;i<32;i++) {
            taskENTER_CRITICAL();notify_at=board_us();probe=1;
            xTaskNotifyGive(ctrl);taskEXIT_CRITICAL();
            vTaskDelay(1);
        }
        print_stat("switch",m.sw);
    }
    board_log("TEST END\r\n");
}
static void console(void *arg) {
    (void)arg;paint();rx_start();tasks(1);
    Parser parser={0};
    uint32_t beat=board_ms(),ld=beat,tick=0;
    unsigned scenario=1;
    for(;;) {
        Event e;
        while(xQueueReceive(events,&e,0)==pdPASS) {
            if(e.type<3)board_log(e.type==1?"BUTTON mode=%u t=%lu\r\n":"ALARM mask=%u t=%lu\r\n",(unsigned)e.value,U(e.at));
        }
        uint32_t now=board_ms();
        if(now-beat>=1000) {
            beat=now;
            board_log("tick %lu t=%lu\r\n",U(++tick),U(now));
            Sample s=snapshot();
            if(s.imu||s.adc)board_log("ERROR imu=%u adc=%u\r\n",(unsigned)s.imu,(unsigned)s.adc);
            if(scenario>=2)print_sample(s);
        }
        if(scenario==3 && now-ld>=1000) {ld=now;long_op();}
        for(unsigned i=0;i<96;i++) {
            int b=board_rx(); if(b<0)break;
            Cmd c=parse_byte(&parser,b);
            if(!c)continue;
            if(c==CMD_STATUS){++statuses;print_sample(snapshot());}
            else if(c==CMD_INFO)board_log("BUILD lab=4 hz=%u exp=%u sys=%lu\r\n",LABS_HZ,EXP,U(SystemCoreClock));
            else if(c==CMD_STATS)stats();
            else if(c==CMD_RESET)reset();
            else if(c==CMD_TASKS)tasks(0);
            else if(c==CMD_QSTAT) {
                board_log("QUEUE logs_free=%lu samples_free=%lu lost=%lu sample_lost=%lu ring_lost=%lu tx_errors=%lu\r\n",
                    U(uxQueueSpacesAvailable(events)),U(uxQueueSpacesAvailable(samples)),U(lost),U(sample_lost),U(ring_lost),U(tx_errors));
                board_log("BUS errors=%lu recovered=%lu status=%lu\r\n",U(i2c_errors),U(i2c_recovered),U(statuses));
                board_log("QSTAT END\r\n");
            } else if(c>=CMD_S1 && c<=CMD_S3) {
                scenario=c-CMD_S1+1;
                board_log("SCENARIO S%u\r\n",scenario);
            } else if(c==CMD_NACK) {
                uint8_t id;Io r=IO_TIMEOUT;
                if(xSemaphoreTake(bus,MS(50))) {
                    r=board_bus().read(0,0x69,0x75,&id,1);xSemaphoreGive(bus);
                }
                board_log("NACK status=%u\r\n",(unsigned)r);
            } else if(c==CMD_HELP)board_log("HELP STATUS STATS RESET DUMP S1 S2 S3 TASKS QSTAT NACK TEST INFO\r\n");
            else if(c==CMD_DUMP)long_op();
            else if(c==CMD_TEST)experiment();
            else board_log("ERR command\r\n");
            break;
        }
        vTaskDelay(1);
    }
}
void Lab_Run(void) {
    board_log("hello from STM32 LAB4\r\n");
    latest=sample_sync(&ready);
    board_log("SELF imu=%u adc=%u\r\n",(unsigned)latest.imu,(unsigned)latest.adc);
    print_sample(latest);
    board_log("BUILD lab=4 hz=%u exp=%u sys=%lu\r\n",LABS_HZ,EXP,U(SystemCoreClock));
    samples=xQueueCreate(4,sizeof(Sample));
    events=xQueueCreate(QLEN,sizeof(Event));
    if(EXP==2){bus=xSemaphoreCreateBinary();configASSERT(bus);xSemaphoreGive(bus);}
    else bus=xSemaphoreCreateMutex();
    configASSERT(samples && events && bus);
    configASSERT(xTaskCreate(sensor,"Sensor",304,0,INV?4:3,0)==pdPASS);
#if EXP==3 || EXP==4 || EXP==9
    ctrl=xTaskCreateStatic(controller,"Controller",CTRL_WORDS,0,4,reserve+256,&testTCB);
    configASSERT(ctrl);
#else
    configASSERT(xTaskCreate(controller,"Controller",CTRL_WORDS,0,INV?3:4,&ctrl)==pdPASS);
#endif
    configASSERT(xTaskCreate(console,"Console",480,0,2,0)==pdPASS);
    vTaskStartScheduler();lab_fatal(3);
}
