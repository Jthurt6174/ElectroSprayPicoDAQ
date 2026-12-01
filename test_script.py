
import serial
import serial.tools.list_ports

# Discover available serial ports
print("\nAvailable COM ports:")

for port in serial.tools.list_ports.comports():
    print(f"{port.device}: {port.description}")

# Select the Bluetooth COM port
PORT = input("\nEnter COM port: ").strip().upper()
BAUD = 115200

try:
    with serial.Serial(PORT, BAUD, timeout=1) as ser:
        print(f"\nConnected to {PORT}")
        print("Press Ctrl+C to stop.\n")

        while True:
            data = ser.readline()

            if data:
                message = data.decode(
                    "utf-8", errors="replace"
                ).strip()

                print(message)

except serial.SerialException as error:
    print(f"Serial error: {error}")

except KeyboardInterrupt:
    print("\nDisconnected.")
