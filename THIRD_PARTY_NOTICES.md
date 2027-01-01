# Сторонние материалы

## 8bitdo-ultimate2-linux (MIT)

- Источник: https://github.com/MiguelSanzBr/8bitdo-ultimate2-linux
- Автор: Copyright (c) 2026 Miguel Sanz
- Лицензия: MIT (текст ниже)

На основе документации и кода этого проекта (протокол восстановлен его автором по официальному приложению
8BitDo Ultimate Software V2 и проверен на реальном Ultimate 2 Wireless):

- `src/u2control/protocol.py` — формат кадров 0x81/0x02, CRC-16/MODBUS, команды и запросы.
- `src/u2control/config.py` — раскладка записи `custom_config_record_t_u2` (1592 байта), декодирование/кодирование,
  значения по умолчанию нового профиля.
- `src/u2control/macros.py` — формат шага макроса `record_content_t` (10 байт), правила планирования макросов.
- `src/u2control/ui/gamepad_widget.py` — точки контура корпуса и расположение кнопок/колец (перерисованы под QPainter).
- `src/u2control/device.py`, `worker.py` — последовательность команд чтения/записи/сохранения и работа с макросами
  (портировано на Windows HID).

### Текст лицензии MIT

```
MIT License

Copyright (c) 2026 Miguel Sanz

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Изображения геймпада

- `src/u2control/assets/ultimate2_black.png` (вид спереди) — подготовленный снимок официального вида 8BitDo Ultimate 2
  Wireless (чёрный) из карточки товара Amazon (ASIN B0GWV1GJ8T, файл `61m83xtpgsL._SL1500_.jpg`): вырезан только
  геймпад, без донгла, фона и логотипов; голубые LED-кольца приглушены.
- `src/u2control/assets/ultimate2_black_back.png` (вид сзади) — снимок с белым фоном из карточки товара магазина
  8bitdo.com.pk (`https://8bitdo.com.pk/wp-content/uploads/2026/07/8BitDo-Ultimate-2-Wireless-3-8bitdo.com_.pk_.webp`):
  вырезан геймпад, убран белый фон, изображение вписано в ту же рамку 1172x864.

Обработка обоих снимков воспроизводится скриптом `tools/prepare_gamepad_asset.py`. Изображения используются как
иллюстрации реального устройства; права на внешний вид и товарные знаки принадлежат 8BitDo.

## 8BitDo Ultimate Software V2

Официальное приложение не распространяется вместе с этим проектом и не требуется для его работы.
«8BitDo» и «Ultimate 2» — товарные знаки их владельца.
