# Acceptance results

Run on 30 December 2026 against the complete container stack, with `tests/e2e/acceptance.py`. Claude and Razorpay were local stand-ins, because no keys were available. **Nothing here has been tested against the real Claude API, a real payment provider, a real mail service or Google.**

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
| 9 | Document upload and analysis | **Not built yet** | |
| 10 | Saved AI conversations | Pass | History, search, rename, delete |
| 11 | Research report generation | **Not built yet** | |
| 12 | Usage and cost monitoring | Pass | Tokens and cost per user, model and skill |
| 13 | Account management | Pass | Profile, password reset by mail, account deletion |
| 14 | Admin subscription management | Pass | Overview, grant, refund, cancel, audit log, behind two-step sign-in |
| 15 | Secure multi-user operation | Pass | A second subscriber gets 404 on the first one's data; administrators cannot read research |

These checks use the API. **The sign-in pages and the signed-in workspace are not in this version**, so in the browser only the public website works.

## Still missing

- Documents, literature search, statistics and reports.
- Sign-in pages, the research workspace, the supervisor portal pages and the administrator pages.
- Tests of the AI modules.
- A run with real keys: Claude, Razorpay or Stripe, Google, mail, S3.
- An independent security review, and a legal review of the privacy policy and terms.
