---
name: excel-slow-file
description: Speed up a slow workbook.
triggers: excel is slow, excel file too big, excel hanging
tools: excel_formulas, excel_sheets, file_info
category: Windows and PC
---

1. Clear formats beyond the data.
2. Whole-column lookups cut to the range.
3. Volatile ones like OFFSET and NOW out.
4. Pictures compressed; save as xlsb.
