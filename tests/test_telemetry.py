import json
import os
import struct
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from busroute import telemetry as T  # noqa: E402


def _block(payload, magic=T.BUS_MAGIC, length=None):
    raw = payload if isinstance(payload, bytes) else payload.encode("utf-8")
    ln = len(raw) if length is None else length
    head = struct.pack("<IIqII", magic, 1, 42, ln, 0)
    return head + raw + b"\xee" * (T.BUS_SIZE - T.BUS_HEADER - len(raw))


def _payload(**over):
    data = {
        "schema": "ets2-busser-telemetry/1",
        "plugin": "ETS2 Busser Telemetry",
        "gameConnected": True,
        "paused": False,
        "jobActive": True,
        "sourceCity": "Lisboa",
        "destinationCity": "Porto",
        "sourceCompany": "Rodoviária",
        "destinationCompany": "Campanhã",
        "world": {"x": 1.5, "y": 2.0, "z": -3.25},
        "truck": {"speedKph": 90.0, "speedMps": 25.0, "gear": 8, "fuel": 200.0,
                  "fuelCapacity": 400.0, "parkBrake": False, "blinkerLeft": True},
        "navigation": {"distanceKm": 120.5, "timeSec": 5400.0, "speedLimitKph": 90.0},
        "events": {},
    }
    data.update(over)
    return json.dumps(data)


class ParseBlock(unittest.TestCase):
    def test_valid_block(self):
        data = T.parse_busser_block(_block(_payload()))
        self.assertIsNotNone(data)
        self.assertEqual(data["sourceCity"], "Lisboa")

    def test_bad_magic(self):
        self.assertIsNone(T.parse_busser_block(_block(_payload(), magic=0x1234)))

    def test_torn_write_is_none(self):
        raw = _payload().encode()
        self.assertIsNone(T.parse_busser_block(_block(raw, length=len(raw) // 2)))

    def test_length_beyond_buffer(self):
        self.assertIsNone(T.parse_busser_block(_block(_payload(), length=65536)))

    def test_empty_and_short_buffers(self):
        self.assertIsNone(T.parse_busser_block(None))
        self.assertIsNone(T.parse_busser_block(b"\x00" * 8))

    def test_huge_length_rejected(self):
        head = struct.pack("<IIqII", T.BUS_MAGIC, 1, 1, 999999, 0)
        self.assertIsNone(T.parse_busser_block(head + b"{}"))


class Convert(unittest.TestCase):
    def test_active_conversion(self):
        snap = T._busser_to_snapshot(json.loads(_payload()), "busser")
        self.assertTrue(snap["active"])
        self.assertAlmostEqual(snap["speed"], 25.0)
        self.assertAlmostEqual(snap["speed_limit"], 25.0, places=3)
        self.assertAlmostEqual(snap["route_distance"], 120500.0, places=1)
        self.assertTrue(snap["on_job"])
        self.assertTrue(snap["blinker_left"])
        self.assertEqual(snap["city_src"], "Lisboa")
        self.assertEqual(snap["city_dst"], "Porto")
        self.assertEqual(snap["coord"], [1.5, 2.0, -3.25])

    def test_paused_is_not_active(self):
        snap = T._busser_to_snapshot(json.loads(_payload(paused=True)), "busser")
        self.assertFalse(snap["active"])
        self.assertTrue(snap["paused"])

    def test_disconnected_is_not_active(self):
        snap = T._busser_to_snapshot(json.loads(_payload(gameConnected=False)), "busser")
        self.assertFalse(snap["active"])

    def test_no_numbers_crash(self):
        empty = {"schema": "ets2-busser-telemetry/1", "truck": {}, "navigation": {}, "world": {}}
        snap = T._busser_to_snapshot(empty, "busser-http")
        self.assertEqual(snap["speed"], 0.0)
        self.assertFalse(snap["on_job"])


class Fallback(unittest.TestCase):
    def test_busser_wins(self):
        with mock.patch.object(T, "_read_mapping", side_effect=lambda name, size:
                               _block(_payload()) if name == T.BUS_Name else None):
            snap, present = T.read_raw()
        self.assertTrue(present)
        self.assertEqual(snap["source"], "busser")

    def test_scs_fallback(self):
        buf = bytearray(T.STRUCT_SIZE)
        buf[T.OFF["sdk_active"]] = 1
        struct.pack_into("<f", buf, T.OFF["speed"], 20.0)
        struct.pack_into("<i", buf, T.OFF["gear"], 7)
        with mock.patch.object(T, "_read_mapping", side_effect=lambda name, size:
                               None if name == T.BUS_Name else bytes(buf)):
            snap, present = T.read_raw()
        self.assertTrue(present)
        self.assertEqual(snap["source"], "scs")
        self.assertEqual(snap["gear"], 7)
        self.assertAlmostEqual(snap["speed"], 20.0, places=3)

    def test_scs_present_but_inactive(self):
        buf = bytes(T.STRUCT_SIZE)
        with mock.patch.object(T, "_read_mapping", side_effect=lambda name, size:
                               None if name == T.BUS_Name else buf):
            snap, present = T.read_raw()
        self.assertTrue(present)
        self.assertIsNone(snap)

    def test_http_last_resort(self):
        with mock.patch.object(T, "_read_mapping", return_value=None), \
                mock.patch.object(T, "_read_busser_http", return_value=json.loads(_payload())), \
                mock.patch.object(T, "_http_ok", {"ok": False}), \
                mock.patch.object(T, "_http_at", {"at": 0.0}):
            snap, present = T.read_raw()
        self.assertTrue(present)
        self.assertEqual(snap["source"], "busser-http")

    def test_nothing_present(self):
        with mock.patch.object(T, "_read_mapping", return_value=None), \
                mock.patch.object(T, "_read_busser_http", return_value=None), \
                mock.patch.object(T, "_http_ok", {"ok": False}), \
                mock.patch.object(T, "_http_at", {"at": 0.0}):
            snap, present = T.read_raw()
        self.assertFalse(present)
        self.assertIsNone(snap)


class Snapshot(unittest.TestCase):
    def _snap(self, sideless, game=True):
        with mock.patch.object(T, "read_raw", return_value=sideless), \
                mock.patch.object(T, "_process_running", return_value=game), \
                mock.patch.object(T, "find_game_dirs", return_value=[r"C:\G\ETS2"]):
            return T.snapshot()

    def test_missing_plugin_is_neutral(self):
        snap = self._snap((None, False))
        self.assertFalse(snap["plugin"])
        self.assertNotIn("ausente", snap["message"].lower())
        self.assertNotIn("erro", snap["message"].lower())
        self.assertTrue(snap["setup"]["game_found"])
        self.assertTrue(snap["setup"]["dll_dst"].endswith(T.BUS_DLL))

    def test_active_paused_game(self):
        snap = self._snap(({"source": "busser", "active": False, "paused": True}, True))
        self.assertTrue(snap["plugin"])
        self.assertFalse(snap["active"])
        self.assertEqual(snap["message"], "Jogo em pausa")

    def test_active_live(self):
        snap = self._snap(({"source": "busser", "active": True, "speed": 3.0}, True))
        self.assertTrue(snap["active"])
        self.assertEqual(snap["message"], "Conectado")


class Install(unittest.TestCase):
    def test_bundled_dll_exists(self):
        path = T.bundled_dll()
        self.assertIsNotNone(path)
        self.assertTrue(path.endswith(T.BUS_DLL))
        self.assertGreater(os.path.getsize(path), 4096)

    def test_install_copies_when_missing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            game = os.path.join(tmp, "ETS2")
            os.makedirs(game)
            with mock.patch.object(T, "find_game_dirs", return_value=[game]):
                dst = T.install()
                self.assertTrue(dst and os.path.isfile(dst))
                with open(dst, "rb") as a, open(T.bundled_dll(), "rb") as b:
                    self.assertEqual(a.read(), b.read())
                self.assertEqual(T.installed_dlls(), [dst])

    def test_install_is_idempotent(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            game = os.path.join(tmp, "ETS2")
            os.makedirs(game)
            with mock.patch.object(T, "find_game_dirs", return_value=[game]):
                first = T.install()
                stamp = os.path.getmtime(first)
                second = T.install()
                self.assertEqual(first, second)
                self.assertEqual(stamp, os.path.getmtime(second))

    def test_install_without_game(self):
        with mock.patch.object(T, "find_game_dirs", return_value=[]):
            self.assertIsNone(T.install())

    def test_plugins_dir(self):
        self.assertEqual(T.plugins_dir(r"C:\G"), os.path.join(r"C:\G", "bin", "win_x64", "plugins"))


if __name__ == "__main__":
    unittest.main()
