---
name: esp32-iot
description: Make an ESP32 or ESP8266 connected device.
triggers: esp32, esp8266, iot project, nodemcu
tools: voltage_divider, make_fastapi_app, wifi_signal
category: Python and backend
---

1. Pins are 3.3 V only; divide 5 V signals.
2. WiFi is 2.4 GHz.
3. Reconnect when it drops, watchdog on.
4. Deep sleep for battery. Keep WiFi password out of shared code.
