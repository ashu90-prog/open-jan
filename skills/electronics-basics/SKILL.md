---
name: electronics-basics
description: Work out simple electronic circuits for a hobby build.
triggers: led resistor value, voltage divider circuit, breadboard circuit, transistor as a switch
tools: led_resistor, voltage_divider, resistor_colours, rc_time_constant
category: 'School: Physics'
---

1. Write the supply voltage and the current each part may take before choosing anything.
2. LED resistor = (supply − LED drop)
3. current; round up to the next standard value.
4. Check resistor wattage is twice the heat.
5. GPIO pins drive only a few mA: use a transistor or MOSFET, and a diode across any motor or relay.
