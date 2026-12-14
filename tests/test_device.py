import unittest

from tracebench.device import Device, brightness, explain, replay


class ReplayTest(unittest.TestCase):
    def test_states(self):
        for line, expected in [
            ("SET 26 59", 0),
            ("SET 27 59", 1),
            ("SET 26 60", 2),
            ("SET 27 60", 3),
        ]:
            with self.subTest(command=line):
                dev = Device()
                self.assertEqual(dev.step(line)["beeps"], expected)
                self.assertEqual(dev.step(line)["beeps"], 0)

    def test_transition_records(self):
        data = replay("SET 28 10\nWAIT 5\nSET 28 65\nWAIT 1.5\nSET 23 56")
        self.assertEqual([e["kind"] for e in data["events"]], ["START", "END", "START", "END"])
        self.assertEqual([e["duration"] for e in data["events"] if e["kind"] == "END"], [5, 1.5])

    def test_invalid_atomic(self):
        dev = Device()
        dev.step("SET 30 42")
        for value in ("SET 24 101", "SET -1 55", "SET 61 0", "SET nan 22", "set 23"):
            row = dev.step(value)
            self.assertEqual(row["reading"], (30, 42))
            self.assertFalse(row["valid"])
            self.assertEqual(len(dev.events), 1)

    def test_light_mode(self):
        data = replay("SET 21 44\nLIGHT 512\nLIGHT 1024\nADC ERR\nLIGHT AUTO\nAUTO")
        self.assertEqual([v["brightness"] for v in data["steps"]], [3, 5, 5, 5, 3, 3])
        self.assertEqual(data["steps"][-2]["reading"], (21, 44))
        self.assertIsNone(data["steps"][-1]["reading"])

    def test_all_adc_inputs(self):
        values = [brightness(n) for n in range(1024)]
        self.assertEqual(values, sorted(values))
        self.assertEqual((values[0], values[-1]), (1, 10))
        self.assertEqual(brightness(None), 3)

    def test_stale_data(self):
        steps = replay("LOG\nSAMPLE 27 99\nWAIT 6.5\nWAIT 0.001\nSAMPLE 21 36")["steps"]
        self.assertEqual([r["display"] for r in steps], ["--", "LIVE", "LIVE", "OLD", "LIVE"])
        self.assertEqual(steps[-2]["colors"], ["yellow", "yellow"])

    def test_ring_snapshot(self):
        data = replay("SET 29 25\nLOG\n" + "SET 10 25\nSET 30 22\n" * 10)
        self.assertEqual(len(data["events"]), 16)
        self.assertEqual(len(data["steps"][1]["snapshot"]), 1)

    def test_limits(self):
        for log in ["", "# ignored", "LOG\n" * 201, "x" * 121]:
            with self.assertRaises(ValueError):
                replay(log)

    def test_chinese_command_boundaries(self):
        self.assertEqual(explain("输入SET 25 61后，哪组灯红？")[2]["colors"], ["green", "red"])
        self.assertIsNone(explain("RESET 25 61"))
        self.assertIn("不变", explain("SET 30 70报警吗")[0])
        self.assertIn("仍为", explain("SET 21 42，再 SET 99 22")[0])
        self.assertIn("尚未", explain("6.5 秒没更新就失效吗")[0])
