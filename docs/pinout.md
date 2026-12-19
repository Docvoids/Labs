# Pinout / живлення — ЛР2
| MCU | AF / режим | Компонент | Лінія | Джерело |
|---|---|---|---|---|
| PB8 | AF6 I2C1_SCL OD | MPU6050 SCL | 3V3, pull-up 4.7k | DS STM32C031x4/x6 таблиця AF PB; RM0490 I2C; UM2953 morpho |
| PB9 | AF6 I2C1_SDA OD | MPU6050 SDA | 3V3, pull-up 4.7k | ті самі документи |
| PA2 | USART2_TX (AF у CubeMX) | serial RX | 3V3 | DS AF PA; UM2953 VCP |
| PA3 | USART2_RX (AF у CubeMX) | serial TX | 3V3 | DS AF PA; UM2953 VCP |
| PA0 | ADC1_IN0 analog | Pot SIG | 0–3.3V | DS pin definitions; RM0490 ADC |
| PA4 | GPIO input PU | Button 1 | 0/3.3V | RM0490 GPIO |
| PA5 | GPIO output PP | LD4 | active high | UM2953 board LED |
| PA6 | GPIO output PP | LA D5 | ADC marker | RM0490 GPIO |
| PA7 | GPIO output PP | LA D6 | Controller trace | RM0490 GPIO |
| PA8 | GPIO output PP | LA D7 | Sensor/Bus trace | RM0490 GPIO |
| 3V3/GND | power | MPU/Pot, AD0=GND | common ground | UM2953; MPU datasheet |

Адреса MPU 0x68, WHO_AM_I 0x75=0x68; AD0 high → 0x69. PWR_MGMT_1 0x6B=0; ACCEL_CONFIG 0x1C=0 (±2g); ACCEL_XOUT_H 0x3B, 6 байтів, big-endian. Для shock 2g на одній осі ±2g шкала насичується; перевір багатовісне прискорення (наприклад 1.5g на X і Z, модуль 2.12g), або узгодь зміну full scale до ±4g з перерахунком. Не використовуй 3g на одній осі як доказ без перевірки моделі.

Живлення: MCU board окремо; MPU6050 приблизно 3.9 mA при accel+gyro (типове значення datasheet, не пік); потенціометр 10 kΩ: 0.33 mA при 3.3V; два pull-ups по 0.70 mA при low; разом орієнтовно 5.63 mA без бортового LED/власного споживання плати та кнопки. Піки/запас регулятора підтвердити за UM2953 та конкретним модулем, у симуляторі струми не вимірюються. Відхилені варіанти: PA2/PA3 як GPIO конфліктують з VCP; PA5 як ADC/trace конфліктує з LED; альтернативна I2C PA9/PA10 залишена для USART1/інших потреб. DMA вимкнено. Всі сигнали мають унікальні піни, одна шина I2C, ADC окремий. SWD PA13/PA14 не зачеплено. На фізичному стенді перевірити рівні, підйом фронтів, підтяжки, реальний споживаний струм.

SYSCLK 48 MHz; UART 115200: ідеальний біт 8.6806 мкс; I2C 100 kHz: 10 мкс, TIMINGR з CubeMX [вставити фактичний]; ADC 12 bit 4096 codes (0–4095), 0.806 mV/LSB приблизно. Підключення на Wokwi — diagram.json; значення AF UART, назви Arduino/morpho роз'ємів та номери сторінок DS/UM підтвердити у своїй версії документів. Фізична перевірка цих параметрів потребує плати.
