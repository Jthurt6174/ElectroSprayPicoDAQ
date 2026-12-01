
#include <SerialBT.h>

unsigned long counter = 0;

void setup() {
    pinMode(LED_BUILTIN, OUTPUT);

    // USB serial
    Serial.begin(115200);

    // Bluetooth serial
    SerialBT.setName("Electrospray_DAQ");
    SerialBT.begin();

    Serial.println("Bluetooth initialized");
}

void loop() {
    digitalWrite(LED_BUILTIN, HIGH);

    // USB transmission
    Serial.print("Sample: ");
    Serial.println(counter);

    // Bluetooth transmission
    if (SerialBT) {
        SerialBT.print("Sample: ");
        SerialBT.println(counter);
    }

    counter++;

    delay(500);
    digitalWrite(LED_BUILTIN, LOW);
    delay(500);
}
