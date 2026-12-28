---
name: vps-setup
description: Set up a small Linux server.
triggers: set up a vps, linux server setup, oracle cloud server
tools: make_ssh_key, make_nginx_site, make_systemd_service, make_caddyfile
category: Python and backend
---

1. Key login, then disable passwords, keep one session open while testing.
2. Firewall: 22, 80, 443 only.
3. Automatic security updates.
4. App as a systemd service behind Caddy or Nginx. Backups off the machine.
