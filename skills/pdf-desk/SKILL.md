---
name: pdf-desk
description: 'Do any PDF job in one go: join, sort, shrink, number, sign.'
triggers: combine pdfs, pdf too big, sort out this pdf, pdf under
tools: pdf_info, merge_pdfs, pdf_pick_pages, pdf_reorder, pdf_rotate, pdf_shrink, pdf_number_pages, pdf_add_picture
---

1. Check with pdf_info and pdf_is_scanned. Work on a new file always.
2. Do the steps in this order: pick, turn, order, join, number, stamp, shrink.
3. If a size limit was given, check the result against it. If it cannot be met and stay readable, say so.
4. Give the path, pages and size.
