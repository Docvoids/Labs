#include "shared.h"

void Lab_Run(void) {
    Product p={0};
    Parser parser={0};
    uint8_t ready=0;
    uint32_t last=board_ms(), beat=last, tick=0;
    board_log("hello from STM32 LAB2\r\n");
    Sample s=sample_sync(&ready);
    board_log("SELF imu=%u adc=%u\r\n",(unsigned)s.imu,(unsigned)s.adc);
    print_sample(s);
    for (;;) {
        uint32_t now=board_ms();
        if (product_button(&p, board_button(), now)) {
            board_led(p.armed);
            board_log("BUTTON mode=%u t=%lu\r\n",p.armed,(unsigned long)now);
        }
        if (now-last>=250u) {
            last=now;
            HAL_GPIO_WritePin(GPIOA, GPIO_PIN_8, GPIO_PIN_SET);
            s=sample_sync(&ready);
            HAL_GPIO_WritePin(GPIOA, GPIO_PIN_8, GPIO_PIN_RESET);
            uint8_t alarm=product_sample(&p,s);
            if (alarm) board_log("ALARM mask=%u\r\n",alarm);
            print_sample(s);
        }
        if (now-beat>=1000u) {
            beat=now;
            board_log("tick %lu t=%lu\r\n",(unsigned long)++tick,(unsigned long)now);
        }
        Cmd c=parse_byte(&parser,board_rx());
        if (c==CMD_STATUS) print_sample(s);
        else if (c==CMD_NACK) {
            uint8_t b;
            Io result=board_bus().read(0,0x69,0x75,&b,1);
            board_log("NACK status=%u\r\n",(unsigned)result);
        } else if (c!=CMD_NONE) board_log("HELP STATUS NACK\r\n");
        HAL_Delay(1);
    }
}
