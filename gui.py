"""Tk controls, live plots and native file dialogs for the acquisition workstation."""
import math
import queue
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import filedialog, messagebox, ttk

from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from serial.tools.list_ports import comports

from data_model import UNITS, currents, resistance
from serial_receiver import Receiver

SIM_RATES = {f"Simulator · {hz} Hz": hz for hz in (20, 100, 500)}


class App:
    def __init__(self, root):
        self.root = root
        root.title("ElectroSprayPicoDAQ")
        root.geometry("1050x760")
        root.minsize(760, 590)
        self.rx = Receiver()
        self.bus = queue.SimpleQueue()
        self.busy = self.saving = self.closing = False
        self.history = deque(maxlen=100_000)
        self.origin = None
        self.field = {}
        self.port = tk.StringVar()
        self.baud = tk.StringVar(value="115200")
        self.shunt = tk.StringVar(value="15")
        self.unit = tk.StringVar(value="MΩ")
        self.window = tk.StringVar(value="30")
        self.status = tk.StringVar(value="Disconnected")
        self.note = tk.StringVar()
        self.last_plot = None
        frame = ttk.Frame(root, padding=14)
        frame.pack(fill="both", expand=True)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        bar = ttk.Frame(frame)
        bar.grid(sticky="ew")
        ttk.Label(bar, text="ElectroSprayPicoDAQ", font=("Segoe UI", 17, "bold")).pack(side="left")
        ttk.Label(bar, textvariable=self.status).pack(side="right")
        conn = ttk.LabelFrame(frame, text="Connection", padding=6)
        conn.grid(row=1, sticky="ew", pady=6)
        self.port_box = self.combo(conn, self.port, [], 24)
        self.refresh_btn = self.button(conn, "Refresh ports", self.refresh_ports)
        self.label(conn, "Baud")
        self.baud_box = self.entry(conn, self.baud, 9)
        self.connect_btn = self.button(conn, "Connect", self.connect)
        self.disconnect_btn = self.button(conn, "Disconnect", self.disconnect)
        config = ttk.Frame(frame)
        config.grid(row=2, sticky="ew", pady=4)
        self.label(config, "Shunt")
        self.shunt_box = self.entry(config, self.shunt, 8)
        self.unit_box = self.combo(config, self.unit, list(UNITS), 5)
        self.label(config, "Display window (s)")
        self.entry(config, self.window, 7)
        self.record_btn = self.button(config, "Start Recording", self.begin)
        self.save_btn = self.button(config, "Stop & Save", self.save)

        fig = Figure(figsize=(8, 4), dpi=100)
        self.axes = fig.subplots(2, 1, sharex=True)
        fig.subplots_adjust(left=.12, right=.97, top=.96, bottom=.14, hspace=.16)
        self.lines = []
        for axis, label, color in zip(self.axes, ("Voltage (V)", "Current (nA)"), ("#12648a", "#ad5a22")):
            axis.set_ylabel(label)
            axis.grid(True, alpha=.22)
            self.lines.append(axis.plot([], [], color=color, lw=1.3)[0])
        self.axes[1].set_xlabel("Pico elapsed time (s)")
        self.axes[1].set_xlim(0, 30)
        self.canvas = FigureCanvasTkAgg(fig, master=frame)
        self.canvas.get_tk_widget().grid(row=3, sticky="nsew")
        metrics = ttk.Frame(frame)
        metrics.grid(row=4, sticky="ew", pady=5)
        for i, name in enumerate(("Voltage", "Current", "Received rate", "Received", "Missing",
                                  "Malformed", "Recording", "Elapsed", "Recorded")):
            row, col = divmod(i, 5)
            metrics.columnconfigure(col, weight=1)
            cell = ttk.Frame(metrics, padding=3)
            cell.grid(row=row, column=col, sticky="w")
            ttk.Label(cell, text=name).pack(anchor="w")
            self.field[name] = tk.StringVar(value="—")
            ttk.Label(cell, textvariable=self.field[name], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(frame, textvariable=self.note, wraplength=720).grid(row=5, sticky="w")
        self.refresh_ports()
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.tick()

    @staticmethod
    def label(parent, text):
        ttk.Label(parent, text=text).pack(side="left", padx=4)

    @staticmethod
    def button(parent, text, command):
        widget = ttk.Button(parent, text=text, command=command)
        widget.pack(side="left", padx=3)
        return widget

    @staticmethod
    def combo(parent, variable, values, width):
        widget = ttk.Combobox(parent, textvariable=variable, values=values, width=width, state="readonly")
        widget.pack(side="left", padx=3)
        return widget

    @staticmethod
    def entry(parent, variable, width):
        widget = ttk.Entry(parent, textvariable=variable, width=width)
        widget.pack(side="left", padx=3)
        return widget

    def refresh_ports(self):
        def scan():
            try:
                self.bus.put(("ports", [p.device for p in comports()]))
            except Exception as exc:
                self.bus.put(("ports", []))
                self.bus.put(("notice", str(exc)))
        self.refresh_btn.state(["disabled"])
        threading.Thread(target=scan, daemon=True).start()

    def connect(self):
        if self.busy or not self.port.get():
            return
        try:
            baud = int(self.baud.get())
            if baud <= 0:
                raise ValueError
        except ValueError:
            self.note.set("Enter a positive integer baud rate.")
            return
        self.busy = True
        self.history.clear()
        self.origin = None
        self.last_plot = None
        self.rx = Receiver(self.rx.rec)
        self.status.set("Connecting…")
        self.note.set("")
        self.rx.start(self.port.get(), baud, SIM_RATES.get(self.port.get()))

    def disconnect(self):
        self.status.set("Disconnecting…")
        self.rx.disconnect()

    def begin(self):
        if self.saving or self.rx.rec.active:
            return
        try:
            ohms = resistance(self.shunt.get(), self.unit.get())
            discard = self.rx.rec.unsaved
            if discard and not messagebox.askyesno("Unsaved recording", "Discard this recording and start another?"):
                return
            self.rx.begin(ohms, discard)
            self.note.set("")
            self.lock_shunt(True)
        except ValueError as exc:
            self.note.set(str(exc))

    def lock_shunt(self, active):
        self.shunt_box.configure(state="disabled" if active else "normal")
        self.unit_box.configure(state="disabled" if active else "readonly")

    def save(self):
        if self.saving:
            return
        self.rx.finish()
        rec = self.rx.rec
        if not rec.unsaved:
            return
        self.saving = True
        path = filedialog.asksaveasfilename(parent=self.root, title="Save recording", defaultextension=".csv",
                    filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
                    initialfile=time.strftime("ElectroSpray_%Y%m%d_%H%M%S.csv"))
        if not path:
            self.saving = self.closing = False
            self.note.set("Recording retained. Choose Save CSV to retry.")
            return

        def write():
            try:
                rec.export(path)
                self.bus.put(("saved", path))
            except Exception as exc:
                self.bus.put(("save error", str(exc)))
        threading.Thread(target=write, daemon=True).start()

    def close(self):
        if self.saving:
            return
        self.rx.finish()
        if self.rx.rec.unsaved:
            answer = messagebox.askyesnocancel("Unsaved recording", "Save the recording before closing?")
            if answer is None:
                return
            if answer:
                self.closing = True
                self.save()
                return
        self.rx.disconnect()
        self.root.destroy()

    def tick(self):
        start = time.monotonic()
        for channel in (self.bus, self.rx.events):
            while not channel.empty():
                kind, value = channel.get_nowait()
                if kind == "ports":
                    choices = value + list(SIM_RATES)
                    self.port_box.configure(values=choices)
                    if not self.busy and self.port.get() not in choices:
                        self.port.set(choices[0])
                    self.refresh_btn.state(["!disabled"])
                elif kind == "closed":
                    self.busy = False
                    self.status.set("Disconnected")
                    self.note.set(value)
                elif kind == "saved":
                    self.saving = self.rx.rec.unsaved = False
                    self.note.set(f"Saved {value}")
                    if self.closing:
                        self.close()
                        return
                else:
                    if kind == "save error":
                        self.saving = self.closing = False
                        value = f"Save failed. Recording retained. {value}"
                    self.note.set(value)
        batch, online, total, missing, bad, rate, active, count, elapsed = self.rx.snapshot()
        if online and not self.rx.stop.is_set():
            self.status.set(f"Connected · {self.port.get()}")
        for sample in batch:
            if sample is None:
                self.history.clear()
                self.origin = None
            else:
                if self.origin is None:
                    self.origin = sample.unwrapped
                self.history.append(sample)
        self.lock_shunt(active)
        self.connect_btn.configure(state="disabled" if self.busy else "normal")
        self.port_box.configure(state="disabled" if self.busy else "readonly")
        self.baud_box.configure(state="disabled" if self.busy else "normal")
        self.disconnect_btn.configure(state="normal" if self.busy else "disabled")
        self.record_btn.configure(state="normal" if online and not active and not self.saving else "disabled")
        self.save_btn.configure(text="Stop & Save" if active else "Save CSV",
                                state="normal" if self.rx.rec.unsaved and not self.saving else "disabled")
        status = "Recording" if active else "Unsaved" if self.rx.rec.unsaved else "Idle"
        for key, val in zip(("Received", "Missing", "Malformed", "Received rate", "Elapsed", "Recorded", "Recording"),
                            (total, missing, bad, f"{rate:.1f} Hz", f"{elapsed:.3f} s", count, status)):
            self.field[key].set(val)
        self.update_plot()
        self.root.after(max(1, round(100 - (time.monotonic() - start) * 1000)), self.tick)

    def update_plot(self):
        try:
            span = float(self.window.get())
            if not math.isfinite(span) or not 0.001 <= span <= 86400:
                raise ValueError
        except ValueError:
            self.window_error = "Display window must be between 0.001 and 86400 seconds."
            self.note.set(self.window_error)
            return
        if self.note.get() == getattr(self, "window_error", None):
            self.note.set("")
        try:
            ohms = resistance(self.shunt.get(), self.unit.get())
        except ValueError:
            ohms = None
        end = self.history[-1] if self.history else None
        key = (end, ohms, span)
        if key == self.last_plot:
            return
        self.last_plot = key
        right = (end.unwrapped - self.origin) / 1e6 if end else 0
        while self.history and (end.unwrapped - self.history[0].unwrapped) / 1e6 > span:
            self.history.popleft()
        times = [(s.unwrapped - self.origin) / 1e6 for s in self.history]
        volts = [s.voltage for s in self.history]
        amps = [currents(v, ohms)[1] for v in volts] if ohms else []
        self.field["Voltage"].set(f"{volts[-1]:.7g} V" if volts else "—")
        self.field["Current"].set(f"{amps[-1]:.7g} nA" if amps else "—")
        for axis, line, values in zip(self.axes, self.lines, (volts, amps)):
            line.set_data(times if values else [], values)
            axis.relim()
            axis.autoscale_view(scalex=False)
        self.axes[1].set_xlim(max(0, right - span), max(span, right))
        self.canvas.draw_idle()
