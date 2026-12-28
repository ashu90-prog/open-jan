---
name: website-data
description: Get data off any website as a table, and keep it fresh.
triggers: get data from this website, scrape this site, all prices from this page, website data in excel, make an api for this site, track prices on a site
tools: site_data, site_data_again, site_data_saved, web_search, schedule_task
category: Web and research
---

1. Need the page that shows the data. Only a topic given: `web_search`, then take the page of results itself. An official free API or download is better: say so if you know one.
2. `site_data` with url, want (say the fields: "name, price, rating") and rows. Results behind a search box: use `search`.
3. Look at the first rows. Wrong list or empty fields: once more with clearer words for `want`. Do not make up rows.
4. Say how many rows, one or two things worth knowing in them, and where the file is.
5. "Every day" or "tell me when it changes": `schedule_task` with the prompt "site_data_again <name>, tell me what is new".
6. Behind a sign-in: the owner saves a HAR in their own browser (F12, Network, reload, Save all as HAR); use `har`. Tell them to delete the file afterwards.
7. A site that shows a check or refuses is left alone. Never collect private people's contact details in bulk.

Idea from reverse-api-engineer by kalil0321 (MIT).
