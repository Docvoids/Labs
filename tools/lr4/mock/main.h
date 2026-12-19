#ifndef SIM_MAIN_H
#define SIM_MAIN_H
#include <stdint.h>
typedef enum {HAL_OK,HAL_ERROR,HAL_BUSY,HAL_TIMEOUT} HAL_StatusTypeDef;
typedef struct { volatile uint32_t ISR, ICR, CR2, TXDR; } I2C_TypeDef;
typedef struct { I2C_TypeDef *Instance; uint32_t ErrorCode; } I2C_HandleTypeDef;
typedef struct { uint32_t RDR,TDR; } SimUart;
typedef struct { SimUart *Instance; } UART_HandleTypeDef;
typedef struct { int dummy; } ADC_HandleTypeDef;
typedef struct { uint32_t LOAD,VAL; } SimTimer;
extern SimTimer *SysTick;
extern uint32_t SystemCoreClock;
enum { HAL_I2C_ERROR_TIMEOUT=32, HAL_I2C_ERROR_AF=4,GPIOA=0,GPIOB=1,GPIO_PIN_4=4,GPIO_PIN_5=5,GPIO_PIN_6=6,GPIO_PIN_8=8,GPIO_PIN_9=9,GPIO_PIN_RESET=0,GPIO_PIN_SET=1};
#define __HAL_UART_GET_FLAG(p,x) (0)
#define __HAL_UART_CLEAR_FLAG(p,x) ((void)0)
HAL_StatusTypeDef HAL_I2C_Master_Transmit(I2C_HandleTypeDef*,uint16_t,uint8_t*,uint16_t,uint32_t);
HAL_StatusTypeDef HAL_I2C_Master_Receive(I2C_HandleTypeDef*,uint16_t,uint8_t*,uint16_t,uint32_t);
HAL_StatusTypeDef HAL_I2C_DeInit(I2C_HandleTypeDef*);
HAL_StatusTypeDef HAL_I2C_Init(I2C_HandleTypeDef*);
HAL_StatusTypeDef HAL_UART_Transmit(UART_HandleTypeDef*,uint8_t*,uint16_t,uint32_t);
HAL_StatusTypeDef HAL_ADC_Start(ADC_HandleTypeDef*);
HAL_StatusTypeDef HAL_ADC_PollForConversion(ADC_HandleTypeDef*,uint32_t);
uint32_t HAL_ADC_GetValue(ADC_HandleTypeDef*);
HAL_StatusTypeDef HAL_ADC_Stop(ADC_HandleTypeDef*);
int HAL_GPIO_ReadPin(int,int);
void HAL_GPIO_WritePin(int,int,int);
uint32_t HAL_GetTick(void);
void HAL_Delay(uint32_t);
enum { I2C_ISR_TXE=1,I2C_ISR_TXIS=2,I2C_ISR_NACKF=16,I2C_ISR_STOPF=32,
I2C_ISR_BERR=256,I2C_ISR_ARLO=512,I2C_ISR_BUSY=32768, I2C_ICR_STOPCF=32,I2C_ICR_NACKCF=16,
I2C_ICR_BERRCF=256,I2C_ICR_ARLOCF=512,I2C_CR2_NBYTES_Pos=16,I2C_CR2_AUTOEND=0x2000000,
I2C_CR2_START=8192,I2C_CR2_STOP=16384,HAL_I2C_ERROR_NONE=0,HAL_I2C_ERROR_ARLO=2,HAL_I2C_ERROR_BERR=1,
HAL_I2C_STATE_READY=32};
int HAL_I2C_GetState(I2C_HandleTypeDef*);
#endif
#define HAL_NVIC_SetPriority(...) ((void)0)
#define HAL_NVIC_EnableIRQ(...) ((void)0)
#define __HAL_UART_ENABLE_IT(...) ((void)0)
#define __disable_irq() ((void)0)
#define __enable_irq() ((void)0)
