---
name: dataset-clean
description: Prepare data for training or analysis.
triggers: clean my dataset, prepare training data, messy data
tools: table_check, table_duplicates, fuzzy_duplicates, find_outliers
category: AI building
---

1. Look at 30 random rows by eye.
2. Fix types, duplicates, blanks, labels spelled two ways.
3. Split before scaling so test data does not leak.
4. Write each change as a script.
