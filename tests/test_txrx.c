#include <stdio.h>
#include <stdint.h>
#include <assert.h>
typedef enum { HAL_OK, HAL_ERROR, HAL_BUSY, HAL_TIMEOUT } HAL_StatusTypeDef;
struct regs {uint32_t ISR;} regs;
typedef struct {uint32_t ErrorCode; struct regs *Instance;} I2C_HandleTypeDef;
I2C_HandleTypeDef hi2c1={0,&regs};
int huart2,hadc1;
enum  {
    GPIOA=0,GPIOB,GPIO_PIN_4=16,GPIO_PIN_5=32,GPIO_PIN_8=256,GPIO_PIN_9=512,GPIO_PIN_RESET=0,GPIO_PIN_SET=1,I2C_MEMADD_SIZE_8BIT=1
};
static int mode,tries;
HAL_StatusTypeDef HAL_UART_Transmit(int*p,uint8_t *b,uint16_t n,int t) {
    fwrite(b,1,n,stdout);
    return HAL_OK;
}
int HAL_GPIO_ReadPin(int p,int v){return 1;}
void HAL_GPIO_WritePin(int p,int v,int l){}
void HAL_Delay(int n){}
uint32_t HAL_GetTick(void){return 0;}
int HAL_ADC_Start(int*p) {
    return 0;
}
int HAL_ADC_Stop(int*p) {
    return 0;
}
int HAL_ADC_GetValue(int*p) {
    return 0;
}
int HAL_ADC_PollForConversion(int*p,int t) {
    return 0;
}

int nt,nr;
HAL_StatusTypeDef HAL_I2C_DeInit(I2C_HandleTypeDef*p){tries++;return mode==6?HAL_ERROR:HAL_OK;}
HAL_StatusTypeDef HAL_I2C_Init(I2C_HandleTypeDef*p){return mode==7?HAL_ERROR:HAL_OK;}
HAL_StatusTypeDef HAL_I2C_Master_Transmit(I2C_HandleTypeDef*p,uint16_t a,uint8_t*b,uint16_t n,uint32_t t) {
 assert(*b==0x75 && a==0xD0 && n==1 && t==50 && p==&hi2c1);nt++;
 if(mode==4)return HAL_BUSY;
 if(mode==2 && nt==1)return HAL_ERROR;
 if(mode==6 || mode==7)return HAL_TIMEOUT;
 return HAL_OK;
}
HAL_StatusTypeDef HAL_I2C_Master_Receive(I2C_HandleTypeDef*p,uint16_t a,uint8_t*b,uint16_t n,uint32_t t) {
 assert(a==0xD0 && n==1 && t==50 && p==&hi2c1 && nt>nr);nr++;
 if(mode==5 || ((mode==3||mode==8) && nr==1)) return HAL_TIMEOUT;
 *b=(mode==1||mode==8)?0x42:0x68;return HAL_OK;
}
uint32_t HAL_RCC_GetSysClockFreq(void){return 48000000;}
#include "lab_impl.h"
int main(void) {
 (void)&Lab_Run;
    HAL_StatusTypeDef expected[]= {
        HAL_OK,HAL_ERROR,HAL_OK,HAL_OK,HAL_BUSY,HAL_TIMEOUT,HAL_ERROR,HAL_ERROR,HAL_ERROR
    };
 int txs[]={1,1,2,2,2,2,1,1,2};
 int rxs[]={1,1,1,2,0,2,0,0,2};
    for(mode=0;mode<9;mode++) {
  tries=nt=nr=0;
  assert(probe_mpu()==expected[mode]);
  assert(tries==(mode>=2) && nt==txs[mode] && nr==rxs[mode]);
    }
 puts("9/9 OK");
}
