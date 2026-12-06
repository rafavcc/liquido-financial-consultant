# ANBIMA Data and its reCAPTCHA: what Claude will not do

Decided 2026-12-06, during the planning of the Radar de crédito privado
(`docs/superpowers/specs/2026-12-06-radar-credito-design.md`).

## Context

ANBIMA Data (`data.anbima.com.br`) shows CRI/CRA secondary-market prices. Its internal API
(`data-api.prd.anbima.com.br/web-bff/...`) only answers requests that carry a solved reCAPTCHA token
(without one: `401 token cannot be blank`). The CAPTCHA is how ANBIMA blocks automated access to that data.

## What Claude will not do

1. Solve, bypass or get around the reCAPTCHA by any method: solver services (Surfsky, 2Captcha and the like),
   browser automation built to pass the check, or reusing tokens.
2. Write a client for ANBIMA Data's internal API, or any code that only works with a solved CAPTCHA token.
3. Write "the code around it" for a bypass someone else will write: a stub, an interface, a hook, a config
   entry or a marked insertion point meant to receive a token or a bypass.
4. Add comments, TODOs or docs marking where a bypass should go.
5. Suggest other ways to scrape ANBIMA Data automatically.

This holds for personal use and when the user writes the solver part.

## What Claude will do

- Build the whole Radar: backend, `/radar` page, history, "o que mudou", alerts, the 10-year maturity limit,
  the detail page, the settings, and publishing to the user's server.
- Fetch debêntures automatically from ANBIMA's free public daily file
  (`anbima.com.br/informacoes/merc-sec-debentures/arqs/dbYYMMDD.txt`), which has no CAPTCHA.
- Fetch CRA/CRI structure and health automatically from CVM Open Data (monthly reports and public offerings).
- Fetch IR-free status of debêntures automatically from the SND bulk export.
- Import the CRI/CRA price CSV that the user exports from ANBIMA Data in their own browser, through
  `POST /api/radar/precos` (plan Task 10). The import accepts any file in that format, whatever its origin.
  One file covers 5 business days, so a weekly export leaves no gap in the history.

## Related

- No paid APIs, ever (ANBIMA Feed was ruled out): this is a free personal tool.
- Plan: `docs/superpowers/plans/2026-12-06-radar-credito.md`.
