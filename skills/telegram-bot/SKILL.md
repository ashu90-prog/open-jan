---
name: telegram-bot
description: Build a Telegram or Discord bot.
triggers: telegram bot, discord bot, make a bot
tools: make_chat_bot, make_systemd_service
category: Python and backend
---

1. Token in env only.
2. Polling for home use, webhook when hosted.
3. Handle errors per message so one bad one does not stop it.
4. Limit admin commands to your own id.
