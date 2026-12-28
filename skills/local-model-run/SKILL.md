---
name: local-model-run
description: Run a model on this PC.
triggers: run ai locally, ollama, local llm, offline ai
tools: model_memory, pc_spec_sheet, find_model, gpu_info
category: AI building
---

1. Size in GB is about parameters × bits
2. 8, plus a couple for context.
3. With 16 GB, 4-8 billion at 4 bit is comfortable.
4. Without a GPU expect slow answers.
5. Try it on the real task before trusting reviews.
