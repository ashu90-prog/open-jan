---
name: php-wordpress
description: Fix PHP or WordPress sites.
triggers: wordpress, php error, wordpress plugin, white screen wordpress
tools: tail_log, security_headers_live, backup_folder
category: More code
---

1. Back up files and database first.
2. White screen: turn on the log, switch plugins off by renaming.
3. Update core, then plugins.
4. Few plugins, from known makers.
