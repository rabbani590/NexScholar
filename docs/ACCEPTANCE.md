# Acceptance results

Run again on 31 December 2026, with the V2 features, against the complete container stack, with `tests/e2e/acceptance.py`. Claude and Razorpay were local stand-ins, because no keys were available. **Nothing here has been tested against the real Claude API, a real payment provider, a real mail service or Google.**

| # | Item | Result | What was checked |
|---|---|---|---|
| 1 | User registration | Pass | With an emailed verification link, delivered to a local test mailbox |
| 2 | Secure login | Pass | Wrong password refused, HttpOnly cookie, CSRF enforced |
| 3 | Premium subscription purchase | Pass with a stand-in | USD 150 a month through Razorpay's flow. A real purchase needs your keys |
| 4 | Server-side payment verification | Pass with a stand-in | Forged signature and unsigned webhook refused, repeated webhook counted once |
| 5 | Subscription-based access | Pass | Unpaid users are refused, a subscriber gets in |
| 6 | Access to all 34 skills | Pass | Every skill and all eight disciplines load from the engine |
| 7 | Claude API interaction | Pass with a stand-in | Streaming answer through the gateway. Answer quality is untested until there is a key |
| 8 | Research project creation | Pass | With notes, milestones, findings, references and thesis chapters |
| 9 | Document upload and analysis | Pass | PDF and CSV read, findings extracted, a disguised file refused, text sent to the AI only after consent |
| 10 | Saved AI conversations | Pass | History, search, rename, delete |
| 11 | Research report generation | Pass | Word and PDF report from a statistics run that the engine computed |
| 12 | Usage and cost monitoring | Pass | Tokens and cost per user, model and skill |
| 13 | Account management | Pass | Profile, password reset by mail, account deletion |
| 14 | Admin subscription management | Pass | Overview, grant, refund, cancel, audit log, behind two-step sign-in |
| 15 | Secure multi-user operation | Pass | A second subscriber gets 404 on the first one's data; administrators cannot read research |
| 16 | Research features of V2 | Pass with a stand-in | Papers coded, graph, gaps and an agent team on the real Celery worker; plan, proposal, evidence, repeated statistics, health and an alert; all closed to another subscriber |

These checks use the API. `tests/e2e/pages.mjs` then opens 65 pages in Chromium: 19 public ones, and 46 as a researcher, a supervisor and an administrator. Each is looked at in light and dark, at 1280 and 375 pixels. None had a script error, a failed request, a missing heading, text wider than the screen, or a finding of axe under its WCAG 2.2 AA and best-practice rules. It then goes through all 26 menu entries in one visit, because fresh page loads once hid a crash there. It opens the pages; it does not press every button on them. Both scripts run in CI for every change.

Automated rules find only part of what WCAG asks for. Nobody has tried NexScholar with a screen reader yet, and no researcher has tested whether it is easy to use.

The backend also has its own tests for every module, run against PostgreSQL, and the engine's own 1,547 tests pass on the vendored copy. One further engine test, about removing the Claude plugin, failed on the build machine because that machine had its own copy of the plugin.

## V2 tests

On 31 December 2026 all backend tests ran against PostgreSQL and Redis: 543 passed and 1 was skipped. The skipped one reads a scanned page and needs Tesseract, which was missing on that machine. CI installs it and runs it. 159 of them cover V2, and the tests of the main research features run once for each of the eight disciplines with invented papers. The 229 frontend tests render every workspace page with a failing and with a silent server, and cover the shared parts, the menu, exports and the graph's layout. They also check the contrast of every colour pair in both themes.

What these tests do not show:

- **Quality of AI answers.** Every answer came from a stand-in. The tests show that a made-up quotation is thrown away and that an unapproved number is not accepted. They do not show how good Claude's suggestions, questions or findings are, or what a team run costs.
- **Live lookups in V2.** Journal Finder, citation links in the graph and Research Alerts ran against stand-in answers in the form that OpenAlex, Crossref and DOAJ use. They were not run against the real services.
- **Speech in the Viva Simulator.** It uses the browser's own speech recognition. A test browser has none, so it was not tried with a voice.
- **The gap and trend rules** were checked with small invented sets, not against the judgement of an expert.

## Live literature services

On 31 December 2026 the engine's own live check, `engine/scripts/live_check.py`, ran twice against the real services, without keys. It makes small real requests and sends no personal data. Every check passed in at least one run, except two:

- **Passed:** Crossref (search, DOI check, a wrong title found as a mismatch, a retracted paper reported), doi.org (an invented DOI found missing), DataCite, PubMed (search and lookup by PMID), Semantic Scholar (search), Zotero (a public library), OpenAlex (citation links and funding awards), Grants.gov and NIH RePORTER.
- **Limited, not failed:** OpenAlex search and the OpenAlex fetch for bibliometrics. OpenAlex refused them both times for too many requests, and Semantic Scholar did so once. Without a key these services allow only a small budget.

The backend could not pass an OpenAlex key to the engine. It now reads `OPENALEX_API_KEY`, like the Semantic Scholar and NCBI keys. Set it in production, because OpenAlex is the first source a search tries. The check ran the engine directly, not through the API.

## Not tested, or not there

- A run with real keys: Claude (including the quality of answers and what they cost), Razorpay or Stripe, Google, mail, S3, OpenAlex.
- The AWS template passed a syntax check and has never been deployed. A backup was restored into an empty database here, but the scripts have not run against S3.
- Load with many users at once.
- Tax invoices.
- Pillow 13.0.0 has a known crash in `ImageMath` (CVE-2026-137940). Nothing here and no installed library uses `ImageMath`, so it cannot be reached. Move to 13.1.0 once it is on PyPI.
- Types for the API answers. Most workspace screens read them as `any`, so a renamed field is found by the browser tests and not by the compiler.
- An independent security review. The privacy policy and terms are drafts that need your company details and a lawyer.
