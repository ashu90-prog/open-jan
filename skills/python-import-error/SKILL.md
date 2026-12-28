---
name: python-import-error
description: Fix module not found and import problems.
triggers: modulenotfounderror, no module named, importerror, circular import
tools: venv_info, python_package, import_graph
category: Debugging
---

1. Check which python runs against where pip installed: use python -m pip.
2. A file named like the library (random.py) hides it.
3. Run packages with -m from the root.
4. Circular: move the shared part to a third file.
