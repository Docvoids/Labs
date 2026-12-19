volatile unsigned sched_live;
#include "shared.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static I2C_TypeDef port={.ISR=1,.TXDR=256};
I2C_HandleTypeDef hi2c1={&port,0};
UART_HandleTypeDef huart2;
ADC_HandleTypeDef hadc1;
static uint32_t fake_ticks;
static int mode,fault_reg,selector,expected_reg,writes,starts,txcount,deinits,delays,samples;
static uint8_t regs[256];
static char uart[4096];
int HAL_I2C_GetState(I2C_HandleTypeDef*h){assert(h==&hi2c1);return mode==13?0:HAL_I2C_STATE_READY;}
uint32_t HAL_GetTick(void) {
 if(port.ICR){
  port.ISR &= ~port.ICR;
  port.ICR=0;
 }
 if(port.CR2 & I2C_CR2_STOP){
    port.CR2=0;port.ISR=1;port.TXDR=256;
 }
 if(port.CR2 & I2C_CR2_START){
   assert(port.CR2 == (I2C_CR2_START|I2C_CR2_AUTOEND|(2u<<16)|0xd0));
   assert(port.TXDR==256);
   port.CR2 &= ~I2C_CR2_START;
   starts++; txcount=0;expected_reg=selector;
   port.ISR=I2C_ISR_BUSY|I2C_ISR_TXE|I2C_ISR_TXIS;
   if(mode==6)port.ISR=I2C_ISR_BUSY|I2C_ISR_TXE;
   if(mode==8)port.ISR=I2C_ISR_ARLO|1;
   if(mode==9)port.ISR=I2C_ISR_BERR|I2C_ISR_BUSY|1;
   if(mode==10)port.ISR=I2C_ISR_NACKF|I2C_ISR_STOPF|1;
   if(mode==11)port.ISR=I2C_ISR_STOPF|1;
 }
 if(port.TXDR!=256) {
   assert(port.ISR&I2C_ISR_TXIS);
   if(txcount==0){
    assert(port.TXDR==(uint32_t)expected_reg);
    assert(expected_reg==0x6b||expected_reg==0x1c);
    if(mode==7||(mode==12&&starts==1))port.ISR=I2C_ISR_BUSY|1;
   }else{
    assert(txcount==1&&port.TXDR==0);
    if(mode!=5)regs[expected_reg]=port.TXDR;
    port.ISR=(mode==14?I2C_ISR_BUSY:I2C_ISR_STOPF)|1;
    writes++;
   }
   txcount++;port.TXDR=256;
 }
 return fake_ticks++;
}
HAL_StatusTypeDef HAL_I2C_Master_Transmit(I2C_HandleTypeDef*h,uint16_t a,uint8_t*d,uint16_t n,uint32_t tm) {
 assert(h==&hi2c1 && (a==0xd0||a==0xd2) && n==1 && (tm==10||tm==50));
 h->ErrorCode=0;
 selector=*d;
 if((mode==2 && selector==fault_reg) || (a==0xd2)) {h->ErrorCode=HAL_I2C_ERROR_AF;return HAL_ERROR;}
 return HAL_OK;
}
HAL_StatusTypeDef HAL_I2C_Master_Receive(I2C_HandleTypeDef*h,uint16_t a,uint8_t*d,uint16_t n,uint32_t tm) {
 assert(h==&hi2c1&&a==0xd0&&(tm==10||tm==50));
 if(mode==3&&selector==fault_reg){h->ErrorCode=32;return HAL_ERROR;}
 if(selector==0x3b){
  assert(n==6&&regs[0x6b]==0&&regs[0x1c]==0);
  samples++;
  memcpy(d,(uint8_t[]){0x40,0,0xc0,0,0x20,0},6);
 }else{
  assert(n==1);
  *d=regs[selector];
  if(selector==0x6b && mode==15)port.ISR=I2C_ISR_BUSY|1;
 }
 return HAL_OK;
}
HAL_StatusTypeDef HAL_I2C_DeInit(I2C_HandleTypeDef*h){assert(h==&hi2c1);deinits++;return HAL_OK;}
HAL_StatusTypeDef HAL_I2C_Init(I2C_HandleTypeDef*h){
 assert(h==&hi2c1);
 port.ISR=mode==15?I2C_ISR_BUSY|1:1;port.TXDR=256;port.CR2=0;port.ICR=0;return HAL_OK;
}
void HAL_Delay(uint32_t t){assert(t==2);delays++;}
int HAL_GPIO_ReadPin(int p,int v){assert(p==1&&(v==8||v==9));return 1;}
void HAL_GPIO_WritePin(int p,int pin,int x){assert(p==0&&pin==6&&(x==0||x==1));}
HAL_StatusTypeDef HAL_ADC_Start(ADC_HandleTypeDef*h){assert(h==&hadc1);return 0;}
HAL_StatusTypeDef HAL_ADC_PollForConversion(ADC_HandleTypeDef*h,uint32_t t){assert(h==&hadc1&&t==5);return 0;}
uint32_t HAL_ADC_GetValue(ADC_HandleTypeDef*h){assert(h==&hadc1);return 2048;}
HAL_StatusTypeDef HAL_ADC_Stop(ADC_HandleTypeDef*h){assert(h==&hadc1);return 0;}
HAL_StatusTypeDef HAL_UART_Transmit(UART_HandleTypeDef*h,uint8_t*d,uint16_t n,uint32_t t){
 assert(h==&huart2&&t==200&&n<160&&strlen(uart)+n<sizeof uart);
 memcpy(uart+strlen(uart),d,n);return HAL_OK;
}
int main(int argc,char**argv){
 assert(argc==3);mode=atoi(argv[1]);fault_reg=atoi(argv[2]);
 regs[0x75]=mode==4?0x35:0x68;
 regs[0x6b]=mode==1?0:0x40;
 regs[0x1c]=(mode==1||mode==16)?0:8;
 if(mode==17)fake_ticks=0xFFFFFFFEU;
 if(mode==18){
   uint8_t b=0;
   assert(board_bus().read(NULL,0x69,0x75,&b,1)==IO_NACK && deinits==0 && !writes);
   return 0;
 }
 uint8_t ready=0;
 Sample s=sample_sync(&ready);
 assert(s.adc==IO_OK&&s.mv==1650);
 if(mode==0||mode==1||mode==12||mode==16||mode==17) {
  assert(s.imu==IO_OK&&ready&&s.accel.x==1000&&s.accel.y==-1000&&s.accel.z==500);
  assert(writes==(mode==1?0:mode==16?1:2));
  assert(deinits==(mode==12));
  if(mode==1)assert(strstr(uart,"UNCHANGED"));
  else assert(strstr(uart,"VERIFIED"));
  int oldstarts=starts;
  for(int i=0;i<100;++i){s=sample_sync(&ready);assert(ready&&s.imu==IO_OK&&s.accel.y==-1000);}
  assert(starts==oldstarts&&samples==101);
 }else{
  assert(ready==0&&samples==0&&s.imu!=IO_OK);
  if(mode==2||mode==10)assert(s.imu==IO_NACK&&deinits==0);
  if(mode==3||mode==6||mode==7||mode==14||mode==15)assert(s.imu==IO_TIMEOUT&&deinits==1);
  if(mode==4)assert(s.imu==IO_BAD_ID&&starts==0);
  if(mode==5)assert(strstr(uart,"MISMATCH"));
  if(mode==6)assert(strstr(uart,"TX-REG"));
  if(mode==7)assert(strstr(uart,"TX-VALUE"));
  if(mode==14)assert(strstr(uart,"WAIT-STOP"));
  if(mode==15)assert(strstr(uart,"WAIT-IDLE"));
 }
 if(mode==16||mode==5)printf("%s",uart);
 return 0;
}
