import csv
import tempfile
import unittest
from pathlib import Path

from data_model import MOD, currents, parse_packet, resistance
from recorder import HEADER
from serial_receiver import Receiver


class ProtocolTests(unittest.TestCase):
    def test_packet(self):
        self.assertEqual(parse_packet(b"120,6000000,1.500000\r\n"), (120, 6000000, 1.5))

    def test_malformed(self):
        for line in (b"", b"1,2", b"1,2,3,4", b"x,1,2", b"-1,1,2", b"1,-1,2",
                     b"1,4294967296,1", b"1,1,nan", b"1,1,inf", b"1,1,\xff"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                parse_packet(line)

    def test_resistance_and_current(self):
        for unit, scale in zip(("Ω", "kΩ", "MΩ", "GΩ"), (1, 1e3, 1e6, 1e9)):
            self.assertEqual(resistance("15", unit), 15 * scale)
        for val in ("nan", "inf", "bad", 0, -1, "1e308"):
            with self.assertRaises(ValueError):
                resistance(val, "MΩ")
        self.assertEqual(currents(1.5, 15e6), (1e-7, 100))

    def test_chunks_and_recovery(self):
        rx = Receiver()
        rx.feed(b"1,20,1.2\n2,")
        rx.feed(b"30,2\n" + b"x" * 600)
        rx.feed(b"\n3,40,3\r\n")
        self.assertEqual((rx.total, rx.malformed), (3, 1))

    def test_boundaries_rollover_gaps_and_csv(self):
        rx = Receiver()
        rx.connected = True
        rx.feed(f"{MOD-3},{MOD-200},1\n".encode())
        before = rx.begin(15e6)
        rx.feed(f"{MOD-1},{MOD-50},1.5\n0,10,2.25\n".encode())
        after = rx.finish()
        rx.feed(b"1,20,2\n")
        self.assertEqual((after - before, rx.total, rx.missing), (2, 4, 1))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "data.csv"
            rx.rec.export(path)
            with path.open(newline="") as stream:
                rows = list(csv.reader(stream))
            self.assertEqual(tuple(rows[0]), HEADER)
            self.assertEqual(list(map(float, rows[1])), [0., 1.5, 1e-7, 100., 15e6, MOD-1, MOD-50])
            self.assertEqual(list(map(float, rows[2])), [.00006, 2.25, 1.5e-7, 150., 15e6, 0, 10])
            self.assertEqual(len(rows), 3)

    def test_reset_and_failed_save_preserve_session(self):
        rx = Receiver()
        rx.connected = True
        rx.begin(15e6)
        rx.feed(b"50,5000000,1\n51,5050000,1.2\n0,0,1\n1,10000,1\n")
        self.assertFalse(rx.rec.active)
        self.assertEqual(rx.events.get_nowait()[0], "reset")
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(OSError):
            rx.rec.export(Path(directory) / "missing" / "data.csv")
        with self.assertRaises(ValueError):
            rx.begin(15e6)
        self.assertTrue(rx.rec.unsaved)
        self.assertEqual([s.sequence for s in rx.rec.samples], [50, 51])
