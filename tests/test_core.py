"""Модульные тесты ядра: протокол, запись конфигурации, макросы, движок ремапа."""
from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from u2control import config, macros, protocol  # noqa: E402
from u2control.live import LiveState  # noqa: E402
from u2control.remap.engine import RemapEngine, default_config, normalize_config  # noqa: E402


class ProtocolTests(unittest.TestCase):
    def test_crc16_modbus(self):
        self.assertEqual(protocol.crc16(b"123456789"), 0x4B37)

    def test_build_request_layout(self):
        pkt = protocol.build_request(protocol.CMD_READ, 0, total=1592, offset=45, length=45)
        self.assertEqual(len(pkt), 64)
        self.assertEqual(pkt[:2], b"\x81\x04")
        cmd, sub, ln, crc, total, offset = __import__("struct").unpack_from("<HHHHII", pkt, 2)
        self.assertEqual((cmd, sub, ln, total, offset), (2, 0, 45, 1592, 45))
        self.assertEqual(crc, protocol.crc16(b"\0" * 45))

    def test_parse_reply(self):
        rep = bytearray(64)
        rep[0:2] = b"\x02\x04"
        __import__("struct").pack_into("<HHHHII", rep, 2, 4, 2, 3, 0, 10, 0)
        rep[18:21] = b"abc"
        self.assertEqual(protocol.parse_reply(bytes(rep), 2), (3, b"abc"))
        self.assertIsNone(protocol.parse_reply(bytes(rep), 1))

    def test_parse_info(self):
        rep = bytearray(64)
        rep[18], rep[19], rep[20] = 0x6E, 0x00, 0
        rep[22], rep[23] = 0x13, 0x60
        self.assertEqual(protocol.parse_info(bytes(rep)), {"firmware": 110, "beta": 0, "device_pid": 0x6013})


def _sample_record() -> bytes:
    """Реальная запись из бэкапа, если он есть, иначе — запись по умолчанию."""
    backups = sorted((ROOT / "backups").glob("backup_*.json"))
    for b in backups:
        try:
            data = json.loads(b.read_text(encoding="utf-8"))
            raw = bytes.fromhex(data["raw_hex"])
            if len(raw) == protocol.CFG_SIZE:
                return raw
        except Exception:
            continue
    raw = bytes(protocol.CFG_SIZE)
    doc = config.decode(raw)
    doc["gamepad_mode"] = 3
    config.default_slot(doc, 0, "Профиль 1")
    return config.encode(doc, raw)[0]


class ConfigTests(unittest.TestCase):
    def setUp(self):
        self.raw = _sample_record()
        self.doc = config.decode(self.raw)

    def test_roundtrip_no_changes(self):
        data, changed = config.encode(copy.deepcopy(self.doc), self.raw)
        self.assertEqual(changed, [])
        self.assertIsNone(config.changed_span(self.raw, data))

    def test_partial_edit_span(self):
        doc = copy.deepcopy(self.doc)
        doc["slots"][0]["mapping"]["P1"] = "A"
        data, changed = config.encode(doc, self.raw)
        self.assertIn("slots/0/mapping/P1", changed)
        span = config.changed_span(self.raw, data)
        self.assertIsNotNone(span)
        # меняются только 4 байта кода P1 (offset 224+4+4*18 = 300)
        self.assertEqual(span, (301, 302))
        self.assertTrue(config.same(data, data, span))
        back = config.decode(data)
        self.assertEqual(back["slots"][0]["mapping"]["P1"], "A")

    def test_combo_code(self):
        doc = copy.deepcopy(self.doc)
        doc["slots"][0]["mapping"]["P2"] = "A+B"
        data, _ = config.encode(doc, self.raw)
        self.assertEqual(config.decode(data)["slots"][0]["mapping"]["P2"], "A+B")
        self.assertEqual(config.combo_name(config.combo_code(["A", "B"])), "A+B")

    def test_unknown_bits_preserved(self):
        doc = copy.deepcopy(self.doc)
        s = doc["slots"][0]
        s["special"]["features"] = ["0x2000"] if isinstance(s["special"]["features"], list) else s["special"]["features"]
        data, _ = config.encode(doc, self.raw)
        self.assertIn("0x00002000", config.decode(data)["slots"][0]["special"]["features"])

    def test_name_roundtrip(self):
        doc = copy.deepcopy(self.doc)
        doc["slots"][0]["name"] = "Игровой"
        data, _ = config.encode(doc, self.raw)
        self.assertEqual(config.decode(data)["slots"][0]["name"], "Игровой")

    def test_default_slot(self):
        doc = copy.deepcopy(self.doc)
        config.default_slot(doc, 1, "Профиль 2")
        data, _ = config.encode(doc, self.raw)
        back = config.decode(data)
        self.assertEqual(back["slots"][1]["flag"], "enabled")
        self.assertEqual(back["slots"][1]["name"], "Профиль 2")
        self.assertEqual(back["slots"][1]["mapping"]["A"], "A")
        self.assertEqual(back["slots"][1]["mapping"]["P1"], "None")
        self.assertEqual(back["slots"][1]["rumble"]["left"], 1.0)


class MacroTests(unittest.TestCase):
    def test_steps_roundtrip(self):
        steps = [
            {"ms": 40, "buttons": ["A"], "ls": [127, 127], "rs": [127, 127]},
            {"ms": 25, "buttons": [], "ls": [0, 255], "rs": [255, 0]},
            {"ms": 10, "buttons": ["LT", "Up"], "ls": [127, 127], "rs": [127, 127]},
        ]
        data = macros.encode_steps(steps)
        self.assertEqual(len(data), 30)
        back = macros.decode_steps(data)
        self.assertEqual(back[0]["buttons"], ["A"])
        self.assertEqual(back[1]["ls"], [0, 255])
        self.assertEqual(set(back[2]["buttons"]), {"LT", "Up"})
        self.assertEqual(set(back[0]), {"ms", "buttons", "ls", "rs"})

    def test_plan_and_present(self):
        doc = config.decode(_sample_record())
        config.default_slot(doc, 0, "Тест")
        entries = [{"slot": 0, "macro": 1, "name": "Комбо", "trigger": "P1", "cycles": "loop",
                    "interval_ms": 100, "steps": [{"ms": 30, "buttons": ["B"], "ls": [127, 127], "rs": [127, 127]}]}]
        jobs = macros.plan(doc, entries)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0][:2], (0, 1))
        self.assertEqual(doc["slots"][0]["macros"]["total_cnt"], 2)
        self.assertEqual(doc["slots"][0]["macros"]["records"][1]["cycles_num"], macros.LOOP)
        self.assertEqual(macros.present(doc)[0][:2], (0, 1))
        # два макроса на одной кнопке — ошибка
        with self.assertRaises(ValueError):
            macros.plan(doc, [{"slot": 0, "macro": 2, "trigger": "P1", "steps": [{"ms": 10, "buttons": ["A"]}]}])
        # удаление макроса
        jobs = macros.plan(doc, [{"slot": 0, "macro": 1, "steps": []}])
        self.assertEqual(jobs[0][2], b"")
        self.assertEqual(doc["slots"][0]["macros"]["total_cnt"], 0)

    def test_step_validation(self):
        with self.assertRaises(ValueError):
            macros.encode_steps([{"ms": -1, "buttons": []}])
        with self.assertRaises(ValueError):
            macros.encode_steps([{"ms": 10, "buttons": ["Menu"]}])


class LightingTests(unittest.TestCase):
    def test_mix_and_hsv(self):
        from u2control import lighting
        self.assertEqual(lighting.mix("#000000", "#ffffff", 0.5), "#808080")
        self.assertEqual(lighting.mix("#ff0000", "#0000ff", 0.0), "#ff0000")
        self.assertEqual(lighting.mix("#ff0000", "#0000ff", 1.0), "#0000ff")
        self.assertTrue(lighting.HEX_RE.match(lighting.hsv_hex(0.33)))
        self.assertEqual(lighting._rgb("#abc"), (0xaa, 0xbb, 0xcc))

    def test_all_patterns_valid(self):
        from u2control import lighting
        for key, _title, _needs, _desc in lighting.CUSTOM_PATTERNS:
            cols = lighting.custom_pattern(key, "#7c5cff", "#22d3ee", "#f472b6")
            self.assertEqual(len(cols), 24, key)
            self.assertTrue(all(lighting.HEX_RE.match(c) for c in cols), key)
        solid = lighting.custom_pattern("solid", "#112233", "#445566", "#778899")
        self.assertEqual(set(solid), {"#112233"})
        rings = lighting.custom_pattern("rings", "#112233", "#445566", "#778899")
        self.assertEqual(rings[:12], ["#112233"] * 12)
        self.assertEqual(rings[12:], ["#445566"] * 12)
        grad = lighting.custom_pattern("ring_grad", "#ff0000", "#0000ff", "#000000")
        self.assertEqual((grad[0], grad[11]), ("#ff0000", "#0000ff"))
        self.assertEqual(grad[:12], grad[12:])
        span = lighting.custom_pattern("span_grad", "#ff0000", "#0000ff", "#000000")
        self.assertEqual((span[0], span[23]), ("#ff0000", "#0000ff"))
        rain = lighting.custom_pattern("rainbow", "", "", "")
        self.assertEqual(len(set(rain)), 24)
        rr = lighting.custom_pattern("rainbow_ring", "", "", "")
        self.assertEqual(rr[:12], rr[12:])
        self.assertEqual(len(set(rr[:12])), 12)
        alt = lighting.custom_pattern("alternate", "#111111", "#222222", "")
        self.assertEqual((alt[0], alt[1], alt[12], alt[13]), ("#111111", "#222222", "#222222", "#111111"))
        halves = lighting.custom_pattern("halves", "#111111", "#222222", "")
        self.assertEqual(halves[:6], ["#111111"] * 6)
        self.assertEqual(halves[6:12], ["#222222"] * 6)
        thirds = lighting.custom_pattern("thirds", "#111111", "#222222", "#333333")
        self.assertEqual(thirds[:3], ["#111111", "#222222", "#333333"])
        comet = lighting.custom_pattern("comet", "#ffffff", "", "")
        self.assertEqual((comet[0], comet[18]), ("#ffffff", "#ffffff"))     # головы комет на обоих кольцах
        self.assertEqual((comet[6], comet[11]), ("#05060a", "#05060a"))     # хвост в конце кольца
        with self.assertRaises(KeyError):
            lighting.custom_pattern("nope", "#000000", "#000000", "#000000")

    def test_effect_list_and_normalize(self):
        from u2control import lighting
        self.assertEqual(set(lighting.EFFECT_KEYS), {"breathe", "wave", "rainbow", "pulse", "candle"})
        keys = [k for k, _t, _d in lighting.EFFECTS]
        self.assertEqual(len(keys), len(set(keys)))
        for key, title, desc in lighting.EFFECTS:
            self.assertTrue(key and title and desc)
        self.assertEqual(lighting.normalize_effect(None), lighting.DEFAULT_EFFECT)
        self.assertIsNot(lighting.normalize_effect(None)["rainbow_colors"], lighting.DEFAULT_EFFECT["rainbow_colors"])
        self.assertEqual(len(lighting.DEFAULT_EFFECT["rainbow_colors"]), 5)
        cfg = lighting.normalize_effect({
            "effect": "wave", "left_main": "#FF0000", "left_alt": "bad", "right_main": "#00ff00",
            "right_alt": "#0000FF", "speed": 99, "brightness": 1, "enabled": True, "slot": 2,
            "rainbow_colors": ["#FF0000", "bad", "#00ff00"],
        })
        self.assertEqual(cfg["effect"], "wave")
        self.assertEqual(cfg["left_main"], "#ff0000")
        self.assertEqual(cfg["left_alt"], lighting.DEFAULT_EFFECT["left_alt"])
        self.assertEqual(cfg["right_alt"], "#0000ff")
        self.assertEqual(cfg["rainbow_colors"], [
            "#ff0000", lighting.DEFAULT_RAINBOW_COLORS[1], "#00ff00",
            lighting.DEFAULT_RAINBOW_COLORS[3], lighting.DEFAULT_RAINBOW_COLORS[4],
        ])
        self.assertEqual(cfg["speed"], 15)
        self.assertEqual(cfg["brightness"], 5)
        self.assertTrue(cfg["enabled"])
        self.assertEqual(cfg["slot"], 2)
        bad = lighting.normalize_effect({"effect": "fade", "speed": "x", "brightness": None, "slot": 9})
        self.assertEqual(bad["effect"], lighting.DEFAULT_EFFECT["effect"])
        self.assertEqual(bad["speed"], lighting.DEFAULT_EFFECT["speed"])
        self.assertEqual(bad["brightness"], lighting.DEFAULT_EFFECT["brightness"])
        self.assertEqual(bad["slot"], lighting.DEFAULT_EFFECT["slot"])
        self.assertFalse(bad["enabled"])

    def test_render_effects(self):
        from u2control import lighting
        cfg = lighting.normalize_effect({
            "left_main": "#ff0000", "left_alt": "#00ff00",
            "right_main": "#0000ff", "right_alt": "#00ffff",
            "brightness": 100,
        })
        for key in lighting.EFFECT_KEYS:
            frames = []
            for phase in (0.0, 0.2, 0.5, 0.9):
                cols = lighting.render_effect(key, phase, cfg)
                self.assertEqual(len(cols), 24, key)
                self.assertTrue(all(lighting.HEX_RE.match(c) for c in cols), key)
                frames.append(tuple(cols))
            self.assertGreaterEqual(len(set(frames)), 2, f"эффект {key} не меняется со временем")
            # цвета левого и правого кольца различаются
            self.assertNotEqual(frames[1][:12], frames[1][12:], f"эффект {key}: кольца должны отличаться цветами")
        # «Дыхание» использует основной цвет каждого кольца
        breathe = lighting.render_effect("breathe", 0.5, cfg)
        self.assertEqual(breathe[:12], ["#ff0000"] * 12)
        self.assertEqual(breathe[12:], ["#0000ff"] * 12)
        # «Пульс»: фаза 0 — вторые цвета, фаза 0.08 (пик) — основные
        pulse0 = lighting.render_effect("pulse", 0.0, cfg)
        self.assertEqual(pulse0[:12], ["#00ff00"] * 12)
        self.assertEqual(pulse0[12:], ["#00ffff"] * 12)
        pulse_peak = lighting.render_effect("pulse", 0.08, cfg)
        self.assertEqual(pulse_peak[:12], ["#ff0000"] * 12)
        self.assertEqual(pulse_peak[12:], ["#0000ff"] * 12)
        # яркость 50% затемняет вдвое
        dim = lighting.normalize_effect({**cfg, "brightness": 50})
        pulse_dim = lighting.render_effect("pulse", 0.08, dim)
        self.assertEqual(pulse_dim[:12], ["#800000"] * 12)
        self.assertEqual(pulse_dim[12:], ["#000080"] * 12)
        # «Радуга» строится из настраиваемых цветов палитры
        red = lighting.normalize_effect({**cfg, "rainbow_colors": ["#ff0000"] * 5})
        blue = lighting.normalize_effect({**cfg, "rainbow_colors": ["#0000ff"] * 5})
        self.assertEqual(lighting.render_effect("rainbow", 0.3, red), ["#ff0000"] * 24)
        self.assertEqual(lighting.render_effect("rainbow", 0.3, blue), ["#0000ff"] * 24)
        palette_cfg = lighting.normalize_effect({
            **cfg, "rainbow_colors": ["#000000", "#ffffff", "#ff0000", "#00ff00", "#0000ff"],
        })
        rb = lighting.render_effect("rainbow", 0.0, palette_cfg)
        self.assertEqual(rb[0], "#000000")            # первый LED левого кольца — первый цвет палитры
        self.assertNotEqual(rb[:12], rb[12:])         # правое кольцо со сдвигом
        self.assertNotEqual(lighting.render_effect("rainbow", 0.2, palette_cfg)[:12],
                            lighting.render_effect("rainbow", 0.0, palette_cfg)[:12])
        rb_dim = lighting.render_effect("rainbow", 0.0, {**palette_cfg, "brightness": 50})
        self.assertEqual(max(int(c[k:k + 2], 16) for c in rb_dim for k in (1, 3, 5)), 128)
        # частота растёт со скоростью
        rates = [lighting.effect_rate(v) for v in range(1, 16)]
        self.assertTrue(all(b > a for a, b in zip(rates, rates[1:])))
        with self.assertRaises(KeyError):
            lighting.render_effect("nope", 0.0, cfg)
        for removed in ("fade", "chase", "blink", "alternate"):
            with self.assertRaises(KeyError):
                lighting.render_effect(removed, 0.0, cfg)

    def test_encode_led_colors(self):
        from u2control.device import encode_led_colors
        payload = encode_led_colors(["#010203"] * 24)
        self.assertEqual(len(payload), 96)
        self.assertEqual(payload[:4], bytes([0x03, 0x02, 0x01, 0x00]))
        with self.assertRaises(ValueError):
            encode_led_colors(["#010203"] * 23)
        with self.assertRaises(ValueError):
            encode_led_colors(["bad"] * 24)

    def test_scope_colors(self):
        from u2control import lighting
        pattern = [f"#0000{i:02x}" for i in range(24)]
        existing = [f"#1100{i:02x}" for i in range(24)]
        both = lighting.apply_scope_colors(pattern, existing, "both")
        self.assertEqual(both, pattern)
        left = lighting.apply_scope_colors(pattern, existing, "left")
        self.assertEqual(left[:12], pattern[:12])
        self.assertEqual(left[12:], existing[12:])
        right = lighting.apply_scope_colors(pattern, existing, "right")
        self.assertEqual(right[:12], existing[:12])
        self.assertEqual(right[12:], pattern[12:])
        # исходные списки не мутируются
        self.assertEqual(existing[:12], [f"#1100{i:02x}" for i in range(12)])
        fill_both = lighting.fill_scope_colors("#abcdef", existing, "both")
        self.assertEqual(fill_both, ["#abcdef"] * 24)
        fill_left = lighting.fill_scope_colors("#abcdef", existing, "left")
        self.assertEqual(fill_left[:12], ["#abcdef"] * 12)
        self.assertEqual(fill_left[12:], existing[12:])
        fill_right = lighting.fill_scope_colors("#abcdef", existing, "right")
        self.assertEqual(fill_right[:12], existing[:12])
        self.assertEqual(fill_right[12:], ["#abcdef"] * 12)
        with self.assertRaises(ValueError):
            lighting.apply_scope_colors(pattern[:12], existing, "both")
        with self.assertRaises(ValueError):
            lighting.fill_scope_colors("#abcdef", existing[:23], "both")


class UpdaterTests(unittest.TestCase):
    def test_versions(self):
        from u2control.updater import display_version, is_newer, parse_version
        self.assertEqual(parse_version("v0.0.1"), (0, 0, 1))
        self.assertEqual(parse_version("U2Control 0.10.2"), (0, 10, 2))
        self.assertEqual(display_version("v0.0.1"), "0.0.1")
        self.assertTrue(is_newer("v0.0.1", "0.0.0"))
        self.assertFalse(is_newer("v0.0.1", "0.0.1"))
        self.assertFalse(is_newer("0.0.2", "0.0.10"))
        self.assertTrue(is_newer("v0.10.0", "0.9.9"))
        self.assertTrue(is_newer("v1.0.0", "0.9.9"))

    def test_parse_release_and_asset(self):
        from u2control.updater import parse_release
        rel = parse_release({
            "tag_name": "v0.0.2", "name": "U2 Control 0.0.2", "body": "notes", "html_url": "https://example.invalid/rel",
            "assets": [
                {"name": "source.tar.gz", "browser_download_url": "https://example.invalid/src", "size": 5},
                {"name": "U2Control-0.0.2-win64.zip", "browser_download_url": "https://example.invalid/a.zip", "size": 10},
            ]})
        self.assertEqual(rel.version, "0.0.2")
        self.assertEqual(rel.notes, "notes")
        self.assertEqual(rel.asset_for_update()["name"], "U2Control-0.0.2-win64.zip")
        self.assertIsNone(parse_release({"tag_name": "v0.0.3", "assets": []}).asset_for_update())

    def test_fallback_helpers(self):
        from u2control.updater import _extract_tag_from_url, _notes_from_page
        self.assertEqual(_extract_tag_from_url("https://github.com/nixikon/u2control/releases/tag/v0.0.1"), "v0.0.1")
        self.assertEqual(_extract_tag_from_url("https://github.com/nixikon/u2control/releases/tag/v0.0.2?x=1"), "v0.0.2")
        self.assertIsNone(_extract_tag_from_url("https://github.com/nixikon/u2control/releases"))
        page = '<html><head><meta property="og:description" content="Список &quot;изменений&quot; &amp; всё"/></head></html>'
        self.assertEqual(_notes_from_page(page), 'Список "изменений" & всё')
        self.assertEqual(_notes_from_page("<html></html>"), "")

    def test_extract_update_and_zip_slip(self):
        import tempfile
        import zipfile
        from pathlib import Path
        from u2control import updater
        with tempfile.TemporaryDirectory() as td:
            z = Path(td) / "u.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("U2Control/U2Control.exe", b"MZ")
                zf.writestr("U2Control/_internal/data.txt", "new")
            _work, root = updater.extract_update(z, Path(td) / "work")
            self.assertEqual(root.name, "U2Control")
            self.assertTrue((root / "_internal" / "data.txt").is_file())

            bad = Path(td) / "bad.zip"
            with zipfile.ZipFile(bad, "w") as zf:
                zf.writestr("../evil.txt", "x")
            with self.assertRaises(ValueError):
                updater.extract_update(bad, Path(td) / "work2")

            noexe = Path(td) / "noexe.zip"
            with zipfile.ZipFile(noexe, "w") as zf:
                zf.writestr("readme.txt", "x")
            with self.assertRaises(ValueError):
                updater.extract_update(noexe, Path(td) / "work3")


class ExtraActiveTests(unittest.TestCase):
    def test_infer_extra_active(self):
        from u2control.live import infer_extra_active
        mapping = {"P1": "A", "P2": "A+B", "P3": "RS_Up", "P4": "None"}
        st = LiveState(connected=True, buttons=frozenset({"A"}), rs=(0.0, 0.9))
        self.assertEqual(infer_extra_active(mapping, st), {"P1", "P3"})
        st = LiveState(connected=True, buttons=frozenset({"A", "B"}), rs=(0.0, -0.8))
        self.assertEqual(infer_extra_active(mapping, st), {"P1", "P2"})
        # неизвестные в XInput функции (Menu, Star, P5, Turbo) не подсвечиваются
        mapping2 = {"P1": "Menu", "P2": "P5", "P3": "TurboAuto", "P4": "Home"}
        st = LiveState(connected=True, buttons=frozenset({"A", "B", "Start", "Up"}))
        self.assertEqual(infer_extra_active(mapping2, st), set())
        # комбинация с направлением стика
        mapping3 = {"P1": "RS_Right+LB"}
        st = LiveState(connected=True, buttons=frozenset({"LB"}), rs=(0.8, 0.1))
        self.assertEqual(infer_extra_active(mapping3, st), {"P1"})
        self.assertEqual(infer_extra_active(None, st), set())
        self.assertEqual(infer_extra_active(mapping, LiveState()), set())


class MacroRecordTests(unittest.TestCase):
    def test_axis_byte_bounds(self):
        try:
            from u2control.ui.pages.macros import _axis_byte, _step_from_live
        except Exception as exc:  # PySide6 недоступен — пропускаем
            self.skipTest(f"UI-модуль недоступен: {exc}")
        for v in (-1.0, -0.5, -0.08, 0.0, 0.05, 0.5, 1.0):
            self.assertTrue(0 <= _axis_byte(v) <= 252, v)
        self.assertEqual(_axis_byte(0.0), 127)
        self.assertEqual(_axis_byte(0.05), 127)
        st = LiveState(connected=True, buttons=frozenset({"A"}), ls=(1.0, 1.0), rs=(-1.0, -1.0))
        step = _step_from_live(st)
        self.assertEqual(step["buttons"], ["A"])
        self.assertEqual(step["ls"], [252, 2])      # X вправо, Y вверх -> 0..2
        self.assertEqual(step["rs"], [0, 254])      # X влево (0), Y вниз (254)
        self.assertTrue(all(0 <= v <= 255 for v in step["ls"] + step["rs"]))


class EngineTests(unittest.TestCase):
    def _cfg(self):
        cfg = default_config()
        return cfg

    def _press(self, engine, buttons, t, **kw):
        state = LiveState(connected=True, buttons=frozenset(buttons), **kw)
        return engine.update(state, t)

    def test_hold_key(self):
        cfg = self._cfg()
        cfg["rules"]["A"] = {"type": "key", "vk": 67, "mode": "hold"}
        eng = RemapEngine(cfg)
        self.assertEqual(self._press(eng, ["A"], 0), [("key_down", 67)])
        self.assertEqual(self._press(eng, ["A"], 10), [])
        self.assertEqual(self._press(eng, [], 20), [("key_up", 67)])
        self.assertEqual(self._press(eng, [], 30), [])

    def test_toggle_and_release_all(self):
        cfg = self._cfg()
        cfg["rules"]["B"] = {"type": "key", "vk": 68, "mode": "toggle"}
        eng = RemapEngine(cfg)
        self.assertEqual(self._press(eng, ["B"], 0), [("key_down", 68)])
        self.assertEqual(self._press(eng, [], 10), [])
        self.assertEqual(self._press(eng, ["B"], 20), [("key_up", 68)])
        self.assertEqual(self._press(eng, [], 30), [])
        self.assertEqual(self._press(eng, ["B"], 40), [("key_down", 68)])
        self.assertEqual(eng.release_all(), [("key_up", 68)])
        self.assertEqual(eng.release_all(), [])

    def test_turbo(self):
        cfg = self._cfg()
        cfg["rules"]["X"] = {"type": "key", "vk": 69, "mode": "turbo", "rate_hz": 20}
        eng = RemapEngine(cfg)
        self.assertEqual(self._press(eng, ["X"], 0), [("key_down", 69)])
        self.assertEqual(self._press(eng, ["X"], 24), [])
        self.assertEqual(self._press(eng, ["X"], 25), [("key_up", 69)])
        self.assertEqual(self._press(eng, ["X"], 49), [])
        self.assertEqual(self._press(eng, ["X"], 50), [("key_down", 69)])
        self.assertEqual(self._press(eng, ["X"], 75), [("key_up", 69)])
        self.assertEqual(self._press(eng, [], 90), [])

    def test_wheel(self):
        cfg = self._cfg()
        cfg["rules"]["Y"] = {"type": "wheel", "delta": -1, "rate_hz": 10}
        eng = RemapEngine(cfg)
        self.assertEqual(self._press(eng, ["Y"], 0), [("wheel", -1)])
        self.assertEqual(self._press(eng, ["Y"], 50), [])
        self.assertEqual(self._press(eng, ["Y"], 100), [("wheel", -1)])

    def test_macro(self):
        cfg = self._cfg()
        cfg["rules"]["A"] = {"type": "macro", "steps": [
            {"type": "key", "vk": 0x0D, "hold_ms": 40},
            {"type": "delay", "ms": 60},
            {"type": "mouse_button", "button": "left", "hold_ms": 20},
        ]}
        eng = RemapEngine(cfg)
        self.assertEqual(self._press(eng, ["A"], 100), [("key_down", 13)])
        self.assertEqual(self._press(eng, [], 120), [])
        self.assertEqual(self._press(eng, [], 140), [("key_up", 13)])
        self.assertEqual(self._press(eng, [], 199), [])
        self.assertEqual(self._press(eng, [], 200), [("mouse_down", "left")])
        self.assertEqual(self._press(eng, [], 220), [("mouse_up", "left")])

    def test_stick_mouse_and_deadzone(self):
        cfg = self._cfg()
        cfg["stick_mouse"]["ls"] = {"enabled": True, "deadzone": 0.2, "max_speed": 1000, "exponent": 1.0}
        eng = RemapEngine(cfg)
        ev = eng.update(LiveState(connected=True, ls=(1.0, 0.0)), 0)
        self.assertEqual(ev, [("move", (4, 0))])      # 1000 px/с * 4 мс = 4 px
        ev = eng.update(LiveState(connected=True, ls=(0.2, 0.0)), 4)
        self.assertEqual(ev, [])
        ev = eng.update(LiveState(connected=True, ls=(0.0, 1.0)), 8)   # вверх = отрицательный dy
        self.assertEqual(ev, [("move", (0, -4))])

    def test_disconnect_releases(self):
        cfg = self._cfg()
        cfg["rules"]["A"] = {"type": "mouse_button", "button": "left", "mode": "hold"}
        eng = RemapEngine(cfg)
        self.assertEqual(self._press(eng, ["A"], 0), [("mouse_down", "left")])
        self.assertEqual(eng.update(LiveState(connected=False), 10), [("mouse_up", "left")])

    def test_normalize_config_garbage(self):
        cfg = normalize_config({"rules": {"A": {"type": "key", "vk": 9999}, "B": "junk", "ZZZ": {}},
                                "stick_mouse": {"ls": {"enabled": True, "deadzone": 99, "max_speed": "x"}}})
        self.assertEqual(cfg["rules"]["A"]["type"], "none")
        self.assertEqual(cfg["rules"]["B"]["type"], "none")
        self.assertEqual(cfg["stick_mouse"]["ls"]["deadzone"], 0.8)
        self.assertEqual(cfg["stick_mouse"]["ls"]["max_speed"], 700)


if __name__ == "__main__":
    unittest.main(verbosity=1)
