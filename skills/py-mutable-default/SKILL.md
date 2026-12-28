---
name: py-mutable-default
description: Use surprising mutable behaviour in Python correctly.
triggers: python surprising mutable behaviour, surprising mutable behaviour in python, surprising mutable behaviour
category: Python in practice
---

1. Default list lives on: use None.
2. b = a is the same list; copy or deepcopy.
3. Class attribute shared by all.
4. Closures in loops take the last value: bind with a default.
