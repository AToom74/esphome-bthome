---
title: Encryption
description: Secure your BTHome sensor data with AES-CCM encryption
---

BTHome supports AES-CCM encryption to protect your sensor data from eavesdropping and spoofing.

## Why Use Encryption?

Without encryption:
- Anyone within Bluetooth range can read your sensor data
- Malicious actors could potentially spoof your sensors

With encryption:
- Sensor data is encrypted with AES-128-CCM
- Only devices with the encryption key can read the data
- Message authentication prevents spoofing

## Generating an Encryption Key

Generate a random 16-byte (32 hex character) key:

```bash
# Using OpenSSL
openssl rand -hex 16

# Example output: a1b2c3d4e5f6071829304a5b6c7d8e9f
```

Or using Python:

```bash
python3 -c "import secrets; print(secrets.token_hex(16))"
```

:::caution[Keep Your Key Safe]
Store your encryption key securely. You'll need it for both your ESPHome device and Home Assistant.
:::

## Configuring Encryption

Add the `encryption_key` to your BTHome configuration:

```yaml
bthome:
  encryption_key: "a1b2c3d4e5f6071829304a5b6c7d8e9f"
  sensors:
    - type: temperature
      id: my_temperature
    - type: humidity
      id: my_humidity
```

The key must be:
- Exactly 32 hexadecimal characters (16 bytes)
- Lowercase or uppercase (will be normalized)
- Can include spaces or dashes for readability (will be stripped)

Valid formats:
```yaml
encryption_key: "a1b2c3d4e5f6071829304a5b6c7d8e9f"
encryption_key: "A1B2C3D4E5F6071829304A5B6C7D8E9F"
encryption_key: "a1b2c3d4-e5f60718-29304a5b-6c7d8e9f"
```

## Home Assistant Configuration

When adding an encrypted BTHome device in Home Assistant:

1. Go to **Settings** → **Devices & Services**
2. Find your BTHome device (it will show as encrypted)
3. Click **Configure**
4. Enter the same encryption key you used in ESPHome

## Complete Example

### ESP32 with Encryption

```yaml
esphome:
  name: secure-sensor
  friendly_name: Secure Sensor

esp32:
  board: esp32dev
  framework:
    type: esp-idf

logger:

external_components:
  - source:
      type: git
      url: https://github.com/dz0ny/esphome-bthome
      ref: main
    components: [bthome]

i2c:
  sda: GPIO21
  scl: GPIO22

sensor:
  - platform: bme280_i2c
    temperature:
      id: temp
      name: "Temperature"
    humidity:
      id: humidity
      name: "Humidity"
    update_interval: 30s

bthome:
  encryption_key: "a1b2c3d4e5f6071829304a5b6c7d8e9f"
  min_interval: 30s
  max_interval: 60s
  sensors:
    - type: temperature
      id: temp
    - type: humidity
      id: humidity
```

### nRF52 with Encryption

```yaml
esphome:
  name: secure-sensor
  friendly_name: Secure Sensor

nrf52:
  board: xiao_ble
  bootloader: adafruit

logger:

external_components:
  - source:
      type: git
      url: https://github.com/dz0ny/esphome-bthome
      ref: main
    components: [bthome]

binary_sensor:
  - platform: gpio
    pin:
      number: 3
      mode: INPUT_PULLUP
    id: door
    name: "Door"

bthome:
  encryption_key: "a1b2c3d4e5f6071829304a5b6c7d8e9f"
  binary_sensors:
    - type: door
      id: door
      advertise_immediately: true
```

## Technical Details

BTHome v2 encrypts the measurement data with AES-128-CCM:

- **Key**: 128 bits (16 bytes), the `encryption_key` from your configuration
- **Nonce** (13 bytes): MAC address (6) + service UUID `0xFCD2` (2) + device info byte (1) + packet counter (4)
- **MIC**: 4-byte message integrity code (the CCM authentication tag)
- **Counter**: increases with every advertisement, so each packet uses a unique nonce. The sender stores it in flash in blocks of 1024, so it keeps increasing across restarts and a nonce is never reused.

The service data of an encrypted advertisement looks like this:

```mermaid
---
config:
  packet:
    showBits: false
    bitWidth: 64
    rowHeight: 40
---
packet-beta
  0-1: "Device info (1B)"
  2-7: "Encrypted data (N bytes)"
  8-10: "Counter (4B)"
  11-13: "MIC (4B)"
```

The device info byte is `0x41` for encrypted advertisements (`0x45` for trigger-based devices). The counter and MIC are sent unencrypted, after the encrypted data.

### Implementation

The `bthome` and `bthome_receiver` components share a small, self-contained AES-128-CCM implementation (`bthome_aes_ccm.h`). Encryption therefore works the same way on every supported platform and BLE stack:

| Platform | BLE stack | Encryption |
|----------|-----------|------------|
| ESP32 (ESP-IDF 5 and 6) | Bluedroid | built-in AES-128-CCM |
| ESP32 (ESP-IDF 5 and 6) | NimBLE | built-in AES-128-CCM |
| nRF52 (Zephyr) | Zephyr BT | built-in AES-128-CCM |

It does not depend on mbedTLS or tinycrypt, so it is not affected when ESP-IDF or the nRF Connect SDK change their crypto libraries. ESP-IDF 6, for example, no longer provides the mbedTLS CCM API that earlier versions of this component used. A BTHome payload is only a few dozen bytes, so software AES has no noticeable cost. The implementation is tested against a reference AES-CCM implementation, including rejection of tampered packets.

:::note[Upgrading from an older version]
Older versions of the component used mbedTLS on ESP32 (Bluedroid) and tinycrypt on NimBLE and nRF52. The packet format and keys are unchanged, so existing devices and Home Assistant setups keep working without reconfiguration.
:::

## Troubleshooting

### "Decryption failed" in Home Assistant

- Verify the encryption key matches exactly
- Check that the device is within Bluetooth range
- Restart both the ESPHome device and Home Assistant

### Device not appearing as encrypted

- Ensure `encryption_key` is set in your configuration
- Recompile and reflash the device
- The device info byte should show encryption enabled (bit 0 set)

### `bthome_receiver` rejects packets after the sender restarts

The receiver drops packets whose counter is not higher than the last one it accepted (replay protection) and logs `Counter not increased (replay attack?)`. The sender stores its packet counter in flash, so it keeps increasing across restarts. Senders running firmware from before this was added start again at 0 after a restart. Update them, or restart the receiver once.
