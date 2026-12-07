# Terms check before an aggregator is opted in

Direct reads of an aggregator site are off by default. Follow this rule strictly. Code enforces it only for hosts listed in `presets/gamedev/sources.json`: `browse_budget.py` (`check`, `queue seed`) and, in headless runs, the gate's browser navigation refuse such a host unless its `<data>/sources.json` record (or a parent domain's) has `opted_in: true`. Any other aggregator relies on this rule alone.

`presets/gamedev/sources.json` lists candidate sources only. Its own `note` says every entry is unverified: none has had robots.txt or terms checked. Listing there is not permission.

## Procedure (per site, only when the owner asks to opt in)

1. Ask the owner which site and confirm: no login, low request rate, read-only. LinkedIn is never opted in.
2. Fetch `https://<host>/robots.txt` with a plain read. Record whether it exists and whether the paths you need (job list, posting pages) are disallowed for generic agents (`User-agent: *`). A disallow on those paths means stop: not opted in.
3. Find and read the site's terms of use (footer link "Terms", "Terms of Service", "Умови використання"). Look for clauses on automated access, scraping, bots, data reuse. Quote the decisive sentence verbatim. If the terms forbid automated access, stop. If you cannot find or read them, stop and record "unverified".
4. Ask the owner for an explicit yes for that site. Without it, not opted in.
5. Record the result in `<data>/sources.json` (create the file if missing, keep other entries). Never log in, never store credentials.

## Record format (convention, not enforced by code)

```json
{
  "sites": {
    "example-board.com": {
      "checked_on": "YYYY-MM-DD",
      "robots_txt": "allows job pages | disallows job pages | missing | unreadable",
      "terms_url": "https://...",
      "terms_quote": "verbatim sentence or empty",
      "automated_access": "allowed | forbidden | unclear",
      "opted_in": false,
      "opted_in_on": null,
      "note": ""
    }
  }
}
```

Set `opted_in` to true only when robots.txt allows, the terms do not forbid, and the owner said yes; set `opted_in_on` to that date. Re-check when the record is older than 12 months or the owner reports a change (the 12-month period is this project's suggestion, unverified).

## At collect time

Read a site directly only if its record has `opted_in: true`. Otherwise skip it and write it to `source-status.json` under `skipped` with the reason "no terms record" or "not opted in". Pasted text and URLs of employer or ATS pages stay allowed without a record.
