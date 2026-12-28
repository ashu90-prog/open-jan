---
name: photo-to-notes
description: Turn pictures of a book, board or handwriting into clean notes.
triggers: photo of my notes, picture of the board, scan my notes, notes from this image
tools: image_clean_scan, read_image_text, vault_write, make_cloze_cards, find_screenshots
---

1. Clean each picture with image_clean_scan, then read_image_text. Keep the original files.
2. Rebuild headings, lists and formulas. Where a word cannot be read write [unclear], never a guess.
3. Save one note per topic with vault_write, linking the picture.
4. Offer 5 to 10 cloze cards from it. Show any number or formula you were unsure of so it can be checked.
