"""Pico wire format, counter continuity and SI conversions."""
import math
from dataclasses import dataclass

MOD = 1 << 32
UNITS = {"Ω": 1, "kΩ": 1e3, "MΩ": 1e6, "GΩ": 1e9}


def resistance(value, unit):
    ohms = float(value) * UNITS[unit]
    if not math.isfinite(ohms) or ohms <= 0:
        raise ValueError("Enter a positive finite shunt resistance.")
    return ohms


def currents(voltage, ohms):
    amps = voltage / ohms
    return amps, amps * 1e9


def parse_packet(line: bytes):
    seq, stamp, voltage = line.decode("ascii").strip().split(",")
    if not (seq.isdecimal() and stamp.isdecimal()):
        raise ValueError("Invalid unsigned counter")
    seq, stamp, voltage = int(seq), int(stamp), float(voltage)
    if max(seq, stamp) >= MOD or not math.isfinite(voltage):
        raise ValueError("Counter or voltage outside protocol range")
    return seq, stamp, voltage


@dataclass(frozen=True, slots=True)
class Sample:
    sequence: int
    timestamp: int
    voltage: float
    unwrapped: int


class Timeline:
    def __init__(self):
        self.last = None

    def accept(self, sequence, timestamp, voltage):
        """Classify modular forward progress within half a counter range."""
        reset, missing, unwrapped = False, 0, timestamp
        if self.last is not None:
            ds = (sequence - self.last.sequence) % MOD
            dt = (timestamp - self.last.timestamp) % MOD
            reset = ds >= MOD // 2 or dt >= MOD // 2
            if not reset:
                missing = max(0, ds - 1)
                unwrapped = self.last.unwrapped + dt
        self.last = Sample(sequence, timestamp, voltage, unwrapped)
        return self.last, missing, reset
