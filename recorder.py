"""In-memory recording. The receiver lock serializes all state transitions."""
import csv
import os
import tempfile
from pathlib import Path

from data_model import currents

HEADER = ("time_s", "voltage_V", "current_A", "current_nA", "shunt_ohm",
          "sequence_number", "pico_timestamp_us")


class Recorder:
    def __init__(self):
        self.active = self.unsaved = False
        self.samples = []
        self.ohms = None

    def start(self, ohms, discard=False):
        if self.active or (self.unsaved and not discard):
            raise ValueError("Save or discard the previous recording first.")
        self.samples = []
        self.ohms = ohms
        self.active = self.unsaved = True

    def accept(self, sample):
        if self.active:
            self.samples.append(sample)

    def stop(self):
        self.active = False

    @property
    def elapsed(self):
        if not self.samples:
            return 0.0
        return (self.samples[-1].unwrapped - self.samples[0].unwrapped) / 1e6

    def export(self, path):
        """Atomically replace the destination after writing a frozen session."""
        if self.active or not self.unsaved:
            raise ValueError("Stop the recording before saving.")
        path = Path(path)
        temp = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="",
                                             dir=path.parent, delete=False) as stream:
                temp = Path(stream.name)
                writer = csv.writer(stream)
                writer.writerow(HEADER)
                for sample in self.samples:
                    seconds = (sample.unwrapped - self.samples[0].unwrapped) / 1e6
                    writer.writerow((seconds, sample.voltage, *currents(sample.voltage, self.ohms),
                                     self.ohms, sample.sequence, sample.timestamp))
            os.replace(temp, path)
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
