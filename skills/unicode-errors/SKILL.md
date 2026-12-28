---
name: unicode-errors
description: Fix encoding errors and broken characters.
triggers: unicodedecodeerror, charmap codec, weird characters in file, encoding problem
tools: detect_encoding, fix_mojibake, convert_to_utf8
category: Debugging
---

1. Find the real encoding of the file first.
2. In Python always pass encoding="utf-8"; Windows defaults differ.
3. "Ã©" is UTF-8 read as Latin-1; repair with fix_mojibake.
4. Excel wants UTF-8 with BOM for CSV.
