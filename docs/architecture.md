# Структура програми

У firmware/Core та Drivers працює HAL. Platform/board.c надає операції з платою. Devices/mpu.c викликає функції шини через таблицю Bus. App/product.c обробляє значення незалежно від HAL. У tests/test_labs.c плату замінює програмна модель.
Для кожної роботи скрипт tools/build.py вибирає окрему точку входу. Основний цикл ЛР2 міститься у firmware/App/lab2.c.
Діаграма залежностей — statecharts/components.mmd.
