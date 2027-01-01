"""Диагностика: перечислить HID-интерфейсы 8BitDo, прочитать статус и снять бэкап.

Только чтение, ничего не пишет в геймпад.
Запуск: python tools/probe_hid.py [--no-backup]
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from u2control import config, macros, protocol  # noqa: E402
from u2control.device import Ultimate2Device, find_config_interfaces, is_config_interface  # noqa: E402
from u2control.hidwin import enumerate_hid  # noqa: E402


def main() -> int:
    print("== HID-интерфейсы 8BitDo (VID 2DC8) ==")
    all_hid = enumerate_hid()
    ours = [i for i in all_hid if i.vid == protocol.VID]
    if not ours:
        print("  не найдено")
    for i in ours:
        mark = "*" if is_config_interface(i) else " "
        print(f" {mark} {i.id} v{i.version:04x} page=0x{i.usage_page:04x} usage=0x{i.usage:02x} "
              f"in={i.input_len} out={i.output_len} feat={i.feature_len} product={i.product!r}")
        print(f"     {i.instance}")

    infos = find_config_interfaces()
    if not infos:
        print("Служебный интерфейс не найден — геймпад выключен или не подключён?")
        return 2
    print(f"\n== Подключение к {infos[0].instance} ==")
    with Ultimate2Device.connect(infos[0]) as dev:
        t0 = time.monotonic()
        info = dev.info()
        print("info:", info)
        print("edition:", dev.edition())
        print("pad_status:", dev.pad_status())
        print("theme:", dev.get_theme(), protocol.THEMES.get(dev.get_theme() or 0))
        print("current_slot:", dev.current_slot())
        raw = dev.read_config()
        print(f"config: {len(raw)} байт, crc в записи=0x{int.from_bytes(raw[12:16], 'little'):08x}, "
              f"расчётный crc16=0x{protocol.crc16(raw):04x}, {time.monotonic() - t0:.2f} с")
        doc = config.decode(raw)
        print("gamepad_mode:", doc["gamepad_mode"], "cur_slot:", doc["cur_slot"])
        for n, slot in enumerate(doc["slots"]):
            recs = slot["macros"]["records"]
            print(f"\n-- слот {n + 1}: flag={slot['flag']} name={slot['name']!r} "
                  f"rumble={slot['rumble']['left']}/{slot['rumble']['right']} "
                  f"sticks L{slot['sticks']['left_start']}-{slot['sticks']['left_end']} "
                  f"R{slot['sticks']['right_start']}-{slot['sticks']['right_end']} "
                  f"trig L{slot['triggers']['left_start']}-{slot['triggers']['left_end']} "
                  f"R{slot['triggers']['right_start']}-{slot['triggers']['right_end']}")
            print("   mapping:", " ".join(f"{b}={slot['mapping'][b]}" for b in config.BUTTONS))
            print("   features:", slot["special"]["features"], "gyro:", slot["sixaxis"]["flag"],
                  "led:", slot["led_dynamic"]["color"], slot["led_dynamic"]["bg_color"],
                  "macros_cnt:", slot["macros"]["total_cnt"])
            for i, m in enumerate(recs):
                if m["max_steps"]:
                    print(f"   macro{i}: name={m['name']!r} key={m['key_map']} steps={m['max_steps']} "
                          f"cycles={m['cycles_num']} interval={m['interval_ms']}")
        if "--no-backup" not in sys.argv:
            backup = dev.read_backup()
            bdir = ROOT / "backups"
            bdir.mkdir(exist_ok=True)
            path = bdir / time.strftime("backup_%Y%m%d_%H%M%S.json")
            data = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "device": infos[0].instance,
                    "status": dev.read_status(), **backup}
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"\nБэкап сохранён: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
