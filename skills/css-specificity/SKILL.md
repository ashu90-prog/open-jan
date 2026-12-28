---
name: css-specificity
description: Work out why a CSS rule does not apply.
triggers: css not working, style not applying, css override
tools: explain_code, css_layout
category: Web building
---

1. Look in dev tools: is the rule present, crossed out or absent?
2. Absent means file or selector; crossed out means a stronger one.
3. Lower the other's specificity before adding !important.
4. Check cache and spelling of the class.
