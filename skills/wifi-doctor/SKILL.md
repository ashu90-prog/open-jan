---
name: wifi-doctor
description: Find out why the internet is bad and where the fault is.
triggers: wifi not working, internet is slow, no internet, wifi keeps dropping
tools: network_check, ping, speed_test, dns_lookup, trace_route, wifi_networks, is_site_down
---

1. Test outward: router, then 1.1.1.1, then a name, then a site. The first failure is the place.
2. Router fails: signal or router. Name fails only: DNS. One site only: use is_site_down.
3. Run speed_test beside the router and in the usual place if possible.
4. Give one fix at a time and test after each. Say plainly when it is the provider's fault.
