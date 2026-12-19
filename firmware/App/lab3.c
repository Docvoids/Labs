#include "shared.h"
#ifndef LAB
#define LAB 3
#endif
void Lab_Run(void) {
    Product p= {
        0
    };
    Parser parser= {
        0
    };
    Stat sample= {
        0
    }
    ,jitter= {
        0
    }
    ,loop= {
        0
    }
    ,dump= {
        0
    };
    uint8_t ready=0,scenario=1;
    uint32_t last=board_ms(),beat=last,prev=board_us(),ld=last,missed=0,tick=0;
    Sample s= {
        0
    };
    board_log("hello from STM32 LAB%d\r\n",LAB);
    s=sample_sync(&ready);
    board_log("SELF imu=%u adc=%u\r\n",(unsigned)s.imu,(unsigned)s.adc);
    print_sample(s);
    for(;;) {
        uint32_t now=board_ms(),begin=board_us();
        if(product_button(&p,board_button(),now)) {
            board_led(p.armed);
            board_log("BUTTON mode=%u t=%lu\r\n",p.armed,(unsigned long)now);
        }
        uint32_t period=20u;
        if(now-last>=period) {
            uint32_t elapsed=now-last;
            missed+=elapsed/period-1;
            last=now;
            stat_add(&jitter,(elapsed-period)*1000u);
            HAL_GPIO_WritePin(GPIOA,GPIO_PIN_8,GPIO_PIN_SET);
            uint32_t su=board_us();
            s=sample_sync(&ready);
            stat_add(&sample,board_us()-su);
            HAL_GPIO_WritePin(GPIOA,GPIO_PIN_8,GPIO_PIN_RESET);
            uint8_t a=product_sample(&p,s);
            if(a)board_log("ALARM mask=%u t=%lu\r\n",a,(unsigned long)board_ms());
            if(s.imu||s.adc)board_log("ERROR imu=%u adc=%u\r\n",s.imu,s.adc);
        }
        if(now-beat>=1000u) {
            beat=now;
            board_log("tick %lu t=%lu\r\n",(unsigned long)++tick,(unsigned long)now);
            if(scenario>=2)print_sample(s);
        }
        Cmd c=parse_byte(&parser,board_rx());
        if(c==CMD_STATUS)print_sample(s);
        else if(c==CMD_STATS) {
            print_stat("sample",sample);
            print_stat("jitter",jitter);
            print_stat("loop",loop);
            print_stat("dump",dump);
            board_log("MISSED n=%lu RX_OVERRUN n=%lu\r\n",(unsigned long)missed,(unsigned long)board_rx_lost());
        }
        else if(c==CMD_RESET) {
            sample=jitter=loop=dump=(Stat) {
                0
            };
            missed=0;
        }
        else if(c==CMD_S1||c==CMD_S2||c==CMD_S3) {
            scenario=(uint8_t)(c-CMD_S1+1);
            board_log("SCENARIO S%u\r\n",scenario);
        }
        else if(c==CMD_NACK) {
            uint8_t b;
            board_log("NACK status=%u\r\n",board_bus().read(0,0x69,0x75,&b,1));
        }
        else if(c==CMD_HELP)board_log("HELP STATUS STATS RESET DUMP S1 S2 S3 TASKS QSTAT NACK\r\n");
        else if(c==CMD_TASKS||c==CMD_QSTAT)board_log("N/A bare metal\r\n");
        else if(c==CMD_UNKNOWN)board_log("ERR command\r\n");
        if(c==CMD_DUMP||(scenario==3&&now-ld>=1000u)) {
            ld=now;
            uint32_t t=board_us();
            for(unsigned j=0;j<8;j++) {
                uint8_t id;
                board_bus().read(0,0x68,0x75,&id,1);
                HAL_Delay(5);
            }
            board_dump();
            stat_add(&dump,board_us()-t);
        }
        stat_add(&loop,begin-prev);
        prev=begin;
        (void)begin;
        HAL_Delay(1);
    }
}
