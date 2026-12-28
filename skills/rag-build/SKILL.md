---
name: rag-build
description: Let a model answer from documents.
triggers: rag, chat with my documents, ask my pdf, embeddings
tools: search_documents, vault_search, split_text
category: AI building
---

1. Try simple keyword search first; it is often enough.
2. Split by headings, keep the title in each piece.
3. Fetch many, keep the best few, show the source.
4. Measure whether the right piece is found before blaming the model.
