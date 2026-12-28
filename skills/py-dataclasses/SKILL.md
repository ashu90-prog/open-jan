---
name: py-dataclasses
description: Use dataclasses in Python correctly.
triggers: python dataclasses, dataclasses in python
category: Python in practice
---

1. For plain records; field(default_factory=list) for lists.
2. frozen=True for keys.
3. asdict to JSON.
4. Validation in __post_init__ or use pydantic at borders.
