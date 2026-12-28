---
name: robotics-control
description: Tune motors and simple control.
triggers: pid tuning, line follower, robot car, servo control
tools: motor_torque_kv, gear_ratio, pwm_voltage
category: Python and backend
---

1. Get sensors printing right first.
2. P until it reaches with small swing, then D to calm, I last and small.
3. Limit output and reset I at the limit.
4. Low battery changes everything; test charged.
