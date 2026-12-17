# labs

Монітор стану вантажу на платі NUCLEO-C031C6.

Лабораторні роботи №1–5. Форма B, симуляція у Wokwi, мова C, бібліотека HAL.

## Порядок роботи
Основна гілка — main. Для кожної роботи передбачено окрему гілку work/lrN і Pull Request до main.

## Збірка у Windows PowerShell
Запусти Docker Desktop у режимі Linux. Відкрий корінь проєкту з доданим firmware/ та всіма підключеними підмодулями.

```powershell
git submodule update --init
docker build -t labs docker
docker run --rm -v "$($PWD.Path):/workspace" -w /workspace labs python3 tools/test.py
docker run --rm -v "$($PWD.Path):/workspace" -w /workspace labs python3 tools/build.py 1
```