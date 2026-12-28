---
name: python-env-fix
description: Repair virtual environments and pip.
triggers: virtual environment, pip not working, pip install failed, wrong python version
tools: venv_info, python_packages, check_environment
category: Debugging
---

1. One .venv per project; never install into system Python.
2. Build errors for a package usually mean no wheel for this Python version; use one version older.
3. Recreate the venv rather than repair it.
4. Freeze versions once it works.
