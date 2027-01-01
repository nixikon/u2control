"""Аккуратная проверка записи: вернуть те же байты, затем изменить одно поле LED и вернуть обратно.

Перед запуском снимается бэкап. При любой ошибке — попытка восстановить исходную запись.
Запуск: python tools/smoke_write.py
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from u2control import config  # noqa: E402
from u2control.device import Ultimate2Device  # noqa: E402


def main() -> int:
    with Ultimate2Device.connect() as dev:
        original = dev.read_config()
        doc0 = config.decode(original)
        theme0 = dev.get_theme()
        print(f"исходно: тема={theme0}, слот1 LED={doc0['slots'][0]['led_dynamic']['color']}, "
              f"имя={doc0['slots'][0]['name']!r}")
        try:
            # 1. Полная запись тех же байтов (проверка канала записи и commit).
            t0 = time.monotonic()
            dev.write_config(original, 0, len(original))
            back = dev.read_config()
            print(f"полная запись без изменений: {'OK' if back == original else 'ОТЛИЧИЕ'}, "
                  f"{time.monotonic() - t0:.2f} с")
            if back != original:
                raise RuntimeError("после полной записи запись отличается")

            # 2. Частичная запись одного поля и проверка.
            doc = config.decode(original)
            old_color = doc["slots"][0]["led_dynamic"]["color"]
            new_color = "#be00fc" if old_color != "#be00fc" else "#be00fd"
            doc["slots"][0]["led_dynamic"]["color"] = new_color
            edited, changed = config.encode(doc, original)
            span = config.changed_span(original, edited)
            print("изменённые поля:", changed, "диапазон:", span)
            t0 = time.monotonic()
            dev.write_config(edited, *span)
            back = dev.read_config()
            got = config.decode(back)["slots"][0]["led_dynamic"]["color"]
            ok = config.same(edited, back, span) and got == new_color
            print(f"частичная запись LED {old_color}->{new_color}: {'OK' if ok else 'ОШИБКА'} "
                  f"(прочитано {got}), {time.monotonic() - t0:.2f} с")
            if not ok:
                raise RuntimeError("частичная запись не подтвердилась")

            # 3. Вернуть исходную запись целиком.
            dev.write_config(original, 0, len(original))
            back = dev.read_config()
            print("восстановление исходной записи:", "OK" if back == original else "ОТЛИЧИЕ")
            assert back == original
        except Exception as err:
            print("ОШИБКА:", err, "— восстанавливаю исходную запись")
            try:
                dev.write_config(original, 0, len(original))
                print("восстановлено:", dev.read_config() == original)
            except Exception as err2:
                print("не удалось восстановить:", err2)
            return 1
        # 4. Тема подсветки: переключить и вернуть.
        try:
            if theme0 in (2, 3, 4, 5):
                probe = 2 if theme0 != 2 else 5
                dev.set_theme(probe)
                got = dev.get_theme()
                dev.set_theme(theme0)
                print(f"тема: {theme0} -> {probe} (прочитано {got}) -> {dev.get_theme()}")
        except Exception as err:
            print("тема не переключилась:", err)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
