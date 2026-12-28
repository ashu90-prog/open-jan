---
name: podcast-clean
description: Clean a voice recording so it is easy to listen to.
triggers: clean this audio, fix my recording, podcast, voice recording
tools: audio_info, audio_remove_silence, audio_normalise, audio_fade, audio_join, transcribe_audio
---

1. Check the length and loudness with audio_info. Keep the original.
2. Shorten long gaps, even the loudness, add a short fade at both ends. Join intro and outro if given.
3. Transcribe and give: title, 3-line summary, chapter times.
4. Say plainly if noise is too bad to fix.
