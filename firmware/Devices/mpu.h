#ifndef MPU_H
#define MPU_H
#include <stdint.h>
typedef enum { IO_OK, IO_NACK, IO_TIMEOUT, IO_BAD_ID, IO_ERROR } Io;
typedef Io (*ReadReg)(void *,uint8_t,uint8_t,uint8_t *,uint16_t);
typedef Io (*WriteReg)(void *,uint8_t,uint8_t,uint8_t);
typedef struct { void *ctx; ReadReg read; WriteReg write; } Bus;
typedef struct { int32_t x,y,z; } Accel;
Io mpu_init(Bus b);
Io mpu_read(Bus b,Accel *a);
Accel mpu_decode(const uint8_t raw[6]);
#endif
