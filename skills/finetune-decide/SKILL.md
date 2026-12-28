---
name: finetune-decide
description: Decide if fine-tuning is worth it.
triggers: fine tune, train my own model, lora training
tools: compute_options, find_dataset, training_report
category: AI building
---

1. Prompting and retrieval first; tuning teaches style and format, not facts.
2. Needs hundreds of clean examples.
3. LoRA on a free Kaggle GPU suits small ones.
4. Hold out 10% and beat the plain model there or stop.
