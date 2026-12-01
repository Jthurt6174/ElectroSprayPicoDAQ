
#include <SerialBT.h>
#include <math.h>

// =====================================================
// USER CONFIGURATION
// =====================================================

// Frequencies in Hz
constexpr float READ_FREQ_HZ = 100.0f;
constexpr float SEND_FREQ_HZ = 20.0f;
constexpr float LED_FREQ_HZ  = 1.0f;

// Test mode
constexpr bool SIMULATE_DATA = true;
constexpr bool USB_DEBUG = true;

// Simulated voltage parameters
constexpr float SIM_FREQ_HZ = 0.2f;
constexpr float SIM_OFFSET_V = 1.5f;
constexpr float SIM_AMPLITUDE_V = 1.0f;

// ADC configuration
constexpr int ADC_PIN = A0;
constexpr int ADC_BITS = 12;
constexpr float ADC_VREF = 3.3f;

// Bluetooth configuration
constexpr char BT_NAME[] = "Electrospray_DAQ";
constexpr unsigned long BAUD_RATE = 115200;

// =====================================================
// CALCULATED PARAMETERS
// =====================================================

// Convert frequencies into periods in microseconds
constexpr uint32_t READ_PERIOD_US =
    1000000.0f / READ_FREQ_HZ;

constexpr uint32_t SEND_PERIOD_US =
    1000000.0f / SEND_FREQ_HZ;

// Two LED transitions per complete flash cycle
constexpr uint32_t LED_PERIOD_US =
    1000000.0f / (2.0f * LED_FREQ_HZ);

constexpr int ADC_MAX = (1 << ADC_BITS) - 1;

// =====================================================
// GLOBAL VARIABLES
// =====================================================

uint32_t lastRead = 0;
uint32_t lastSend = 0;
uint32_t lastLED = 0;

uint32_t sampleTimestamp = 0;
uint32_t sequenceNumber = 0;

float latestVoltage = 0.0f;

bool ledState = false;
bool sampleAvailable = false;

// =====================================================
// VOLTAGE ACQUISITION
// =====================================================

float readVoltage(uint32_t timestamp)
{
    if (SIMULATE_DATA)
    {
        float timeSeconds = timestamp / 1000000.0f;

        return SIM_OFFSET_V +
               SIM_AMPLITUDE_V *
               sinf(2.0f * PI *
                    SIM_FREQ_HZ * timeSeconds);
    }

    // Real ADC measurement
    int rawADC = analogRead(ADC_PIN);

    return rawADC * ADC_VREF / ADC_MAX;
}

// =====================================================
// DATA TRANSMISSION
// =====================================================

void transmitData()
{
    char packet[80];

    // Packet format:
    // sequence,timestamp_us,voltage_V

    snprintf(
        packet,
        sizeof(packet),
        "%lu,%lu,%.6f",
        (unsigned long)sequenceNumber,
        (unsigned long)sampleTimestamp,
        latestVoltage
    );

    // Bluetooth transmission
    if (SerialBT)
    {
        SerialBT.println(packet);
    }

    // Optional USB debugging
    if (USB_DEBUG && Serial)
    {
        Serial.println(packet);
    }

    sequenceNumber++;
}

// =====================================================
// SETUP
// =====================================================

void setup()
{
    pinMode(LED_BUILTIN, OUTPUT);
    pinMode(ADC_PIN, INPUT);

    analogReadResolution(ADC_BITS);

    Serial.begin(BAUD_RATE);

    SerialBT.setName(BT_NAME);
    SerialBT.begin();

    uint32_t now = micros();

    lastRead = now;
    lastSend = now;
    lastLED = now;

    // No waiting for USB connection.
    // Required for standalone battery operation.
}

// =====================================================
// MAIN LOOP
// =====================================================

void loop()
{
    uint32_t now = micros();

    // -------------------------------------------------
    // ADC acquisition
    // -------------------------------------------------

    if ((uint32_t)(now - lastRead) >= READ_PERIOD_US)
    {
        lastRead = now;

        latestVoltage = readVoltage(now);
        sampleTimestamp = now;
        sampleAvailable = true;
    }

    // -------------------------------------------------
    // Data transmission
    // -------------------------------------------------

    if ((uint32_t)(now - lastSend) >= SEND_PERIOD_US)
    {
        lastSend = now;

        if (sampleAvailable)
        {
            transmitData();
        }
    }

    // -------------------------------------------------
    // LED heartbeat
    // -------------------------------------------------

    if ((uint32_t)(now - lastLED) >= LED_PERIOD_US)
    {
        lastLED = now;

        ledState = !ledState;

        digitalWrite(LED_BUILTIN, ledState);
    }
}
