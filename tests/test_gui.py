"""Exercise the actual Tk event loop, serial worker, rendered canvas and CSV writer."""
import csv
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import patch

from gui import App, SIM_RATES


class GuiTests(unittest.TestCase):
    def test_simulated_recordings(self):
        root = tk.Tk()
        errors = []
        root.report_callback_exception = lambda typ, val, tb: errors.append(val)
        app = App(root)
        self.addCleanup(root.destroy)

        def until(condition, timeout=5):
            limit = time.monotonic() + timeout
            while not condition():
                root.update()
                if errors:
                    raise errors[0]
                self.assertLess(time.monotonic(), limit, "GUI timed out")
                time.sleep(.002)

        with tempfile.TemporaryDirectory() as directory:
            for source, hz in SIM_RATES.items():
                with self.subTest(hz=hz):
                    app.port.set(source)
                    app.connect()
                    rx = app.rx
                    until(lambda: rx.total > hz / 5)
                    marks = []
                    def boundary(method):
                        def capture(*args):
                            marks.append(method(*args))
                            return marks[-1]
                        return capture
                    draws = []
                    hook = app.canvas.mpl_connect("draw_event", lambda event: draws.append(time.monotonic()))
                    with patch.object(rx, "begin", boundary(rx.begin)):
                        app.begin()
                    start = time.monotonic()
                    until(lambda: time.monotonic() - start >= 3)
                    duration = time.monotonic() - start
                    app.canvas.mpl_disconnect(hook)
                    with patch.object(rx, "finish", boundary(rx.finish)), patch(
                            "gui.filedialog.asksaveasfilename", return_value=""):
                        app.save()
                    expected = marks[1] - marks[0]
                    self.assertTrue(rx.rec.unsaved)
                    self.assertEqual(len(rx.rec.samples), expected)
                    self.assertEqual([s.sequence for s in rx.rec.samples], list(range(*marks)))
                    path = Path(directory) / f"{hz}.csv"
                    with patch("gui.filedialog.asksaveasfilename", return_value=str(path)):
                        app.save()
                    until(lambda: not app.saving)
                    with path.open(newline="") as stream:
                        rows = list(csv.DictReader(stream))
                    self.assertEqual(len(rows), expected)
                    self.assertEqual(float(rows[0]["time_s"]), 0.)
                    self.assertFalse(rx.rec.unsaved)
                    self.assertTrue(rx.connected)
                    observed, fps = expected / duration, len(draws) / duration
                    print(f"{hz} Hz simulator: received={expected}, recorded={len(rows)}, "
                          f"rate={observed:.1f} Hz, rendered={fps:.1f} Hz", flush=True)
                    self.assertAlmostEqual(observed, hz, delta=hz * .10)
                    self.assertTrue(7 <= fps <= 12)
                    app.disconnect()
                    until(lambda: not app.busy)
