# ElectroSprayPicoDAQ

A Windows Tkinter application for Pico W voltage measurements and shunt-derived current. The Pico sets its acquisition and transmission rates. The PC listens continuously.

## Run on Windows (64-bit Intel or AMD)

1. On GitHub, choose **Code → Download ZIP**. In File Explorer, right-click the ZIP and choose **Extract All**.
2. Open the extracted project folder and double-click **ElectroSprayPicoDAQ.exe**. Python and the required libraries are bundled.
3. To try the app without hardware, select **Simulator · 20 Hz** and click **Connect**. For hardware, pair **Electrospray_DAQ** in Windows Bluetooth settings, then choose **Refresh ports** and select its outgoing COM port.

## Run from Python (developers)

On a fresh checkout, install 64-bit Python 3.12 with Tcl/Tk support and run these commands in the project folder.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

From PowerShell in the project directory, use the existing virtual environment directly.

```powershell
.\.venv\Scripts\python.exe main.py
```

To run the test suite, use the command below. The GUI integration test opens a real Tk window and requires a desktop session.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Rebuild the Windows executable (maintainers)

After changing the Python application, close any running copy of the executable and rebuild on 64-bit Windows using the environment above.

```powershell
.\.venv\Scripts\python.exe -m pip install PyInstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller --onefile --windowed --name ElectroSprayPicoDAQ --specpath build --distpath . main.py
```

Include the root-level `ElectroSprayPicoDAQ.exe` in the same Git commit as the source changes so the repository ZIP contains the matching application.

## Acquire and record

1. Select a simulated source at 20, 100 or 500 Hz, or pair the Pico and use **Refresh ports** to select its outgoing Bluetooth serial port. Close any other program using that port. The baud setting defaults to 115200.
2. Click **Connect**. Live plots begin as valid packets arrive. The received rate counts valid packets in the last two seconds and takes two seconds to fill at startup.
3. Set the shunt value and units. The default is 15 MΩ. Live current uses the displayed resistance. Choose **Start Recording** to lock the shunt and capture subsequent valid packets.
4. Choose **Stop & Save** and select a CSV destination. Acquisition continues during the dialog and export. Canceling or encountering a write error leaves the frozen session available through **Save CSV**. Starting another recording or closing the application prompts before discarding unsaved data.

## Wire format and timing

Each ASCII line contains an unsigned 32-bit sequence number, an unsigned 32-bit Pico timestamp in microseconds and a finite voltage in volts, for example `120,6000000,1.500000`. End each packet with LF or CRLF. The existing `BT_Test/BT_Test.ino` sketch emits a human-readable counter once per second. Use CSV-producing firmware for measurements. The existing `test_script.py` can still inspect raw serial traffic.

The acquisition worker assembles partial lines and processes complete packets in batches. A shared lock orders packet acceptance, recording start and recording stop. A packet belongs to the session that is active when the worker accepts its completed batch. Display backlog does not affect recording membership. A loss of connection or detected counter reset freezes the active session. The reset packet begins a new live plot.

CSV columns are `time_s,voltage_V,current_A,current_nA,shunt_ohm,sequence_number,pico_timestamp_us`. The raw Pico timestamp is preserved. Relative time and displayed recording duration use unwrapped acquisition timestamps, with the first recorded sample at 0.0 seconds. Missing transmissions are counted without filling gaps.

## Prototype limits

- The sequence and timestamp counters use modular arithmetic. A modular advance of half the counter range or more in either field is treated as a discontinuity. Normal rollover is supported. Unobserved intervals of about 35.8 minutes or longer can be ambiguous. A restart that looks like ordinary forward progression requires a firmware boot identifier to distinguish reliably.
- Plot history is limited by the selected time window and a ceiling of 100,000 samples. Increasing the window fills additional history as new packets arrive. Rendering targets 10 Hz and depends on window size and PC load.
- Recordings stay in memory until exported. Available RAM limits session length, and an application or power failure can lose an unsaved session. A completed export replaces its destination atomically.
- Development and simulator testing cover the PC software. Physical Bluetooth link behavior, measurement accuracy, input protection and high-voltage insulation require separate validation. Use simulated or appropriately qualified low-voltage inputs for this prototype.
