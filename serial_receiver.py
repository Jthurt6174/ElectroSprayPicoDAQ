"""Continuous serial input and a wire-compatible timed simulator."""
import math
import queue
import threading
import time
from collections import deque

import serial

from data_model import MOD, Timeline, parse_packet
from recorder import Recorder


class Simulator:
    def __init__(self, hz, stop):
        self.hz, self.stop = hz, stop
        self.origin = time.monotonic()
        self.sent = 0

    def read_chunk(self):
        deadline = self.origin + (self.sent + 1) / self.hz
        if self.stop.wait(max(0, deadline - time.monotonic())):
            return b""
        due = min(int((time.monotonic() - self.origin) * self.hz), self.sent + 256)
        data = bytearray()
        for i in range(self.sent, due):
            stamp = round(i * 1e6 / self.hz) % MOD
            voltage = 1.5 + math.sin(i / self.hz * math.tau)
            data.extend(f"{i % MOD},{stamp},{voltage:.9f}\n".encode("ascii"))
        self.sent = due
        return bytes(data)


class Receiver:
    def __init__(self, recorder=None):
        self.lock = threading.Lock()
        self.rec = recorder if recorder is not None else Recorder()
        self.events = queue.SimpleQueue()
        self.pending = deque(maxlen=100_000)
        self.arrivals = deque()
        self.timeline = Timeline()
        self.partial = bytearray()
        self.oversize = False
        self.total = self.missing = self.malformed = 0
        self.connected = False
        self.stop = threading.Event()
        self.thread = None

    def start(self, port, baud, hz=None):
        self.thread = threading.Thread(target=self._run, args=(port, baud, hz), daemon=True)
        self.thread.start()

    def _run(self, port, baud, hz):
        device = None
        reason = "Disconnected"
        try:
            if hz:
                source = Simulator(hz, self.stop)
                read_chunk = source.read_chunk
            else:
                device = serial.Serial(port, baud, timeout=0.1)

                def read_chunk():
                    return device.read(min(8192, device.in_waiting) or 1)

            with self.lock:
                self.connected = not self.stop.is_set()
            while not self.stop.is_set():
                data = read_chunk()
                if data:
                    self.feed(data)
        except Exception as exc:
            reason = f"Connection error: {exc}"
        finally:
            with self.lock:
                self.connected = False
                self.rec.stop()
            try:
                if device:
                    device.close()
            finally:
                self.events.put(("closed", reason))

    def feed(self, data):
        """Accept a read batch atomically with respect to recording controls."""
        with self.lock:
            now = time.monotonic()
            parts = data.split(b"\n")
            for i, part in enumerate(parts):
                if not self.oversize:
                    self.partial.extend(part)
                    self.oversize = len(self.partial) > 512
                if i == len(parts) - 1:
                    break
                try:
                    if self.oversize:
                        raise ValueError("Oversized packet")
                    packet = parse_packet(self.partial)
                except ValueError:
                    self.malformed += 1
                else:
                    sample, lost, reset = self.timeline.accept(*packet)
                    if reset:
                        if self.rec.active:
                            self.rec.stop()
                            self.events.put(("reset", "Device counters restarted. Recording stopped and preserved."))
                        self.pending.clear()
                        self.pending.append(None)  # Mark the new plot epoch.
                    self.missing += lost
                    self.total += 1
                    self.arrivals.append(now)
                    self.pending.append(sample)
                    self.rec.accept(sample)
                self.partial.clear()
                self.oversize = False
            self._prune(now)

    def _prune(self, now):
        while self.arrivals and self.arrivals[0] <= now - 2:
            self.arrivals.popleft()

    def snapshot(self):
        with self.lock:
            self._prune(time.monotonic())
            batch = self.pending
            self.pending = deque(maxlen=batch.maxlen)
            return (batch, self.connected, self.total, self.missing, self.malformed,
                    len(self.arrivals) / 2, self.rec.active, len(self.rec.samples), self.rec.elapsed)

    def begin(self, ohms, discard=False):
        with self.lock:
            if not self.connected or self.stop.is_set():
                raise ValueError("Connect a source before recording.")
            self.rec.start(ohms, discard)
            return self.total

    def finish(self):
        with self.lock:
            self.rec.stop()
            return self.total

    def disconnect(self):
        with self.lock:
            self.stop.set()
            self.rec.stop()
