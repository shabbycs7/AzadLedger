# Security and privacy

> **The dashboards have no password in this version.** You asked for that while the project is being shown. Anyone who uses this computer can open every case, so keep to invented people until sign-in is back on. To turn it on, set `OPEN_DASHBOARDS=false` in `backend/.env` and restart. The sign-in page returns, and `python -m app.seed` prints the demo accounts.

| Area | What is built |
|---|---|
| Open dashboards | Work only in a browser on the same computer. Requests from another device, or through another web address, are refused. Only invented staff can be shown. Each role still sees only what it is allowed to. The app refuses to start in production while this is on. |
| Sign-in, when switched on | Argon2 password hashing. Sessions in an httpOnly, SameSite=Strict cookie. Account locks for 15 minutes after five wrong passwords. Signing out ends every open session. |
| Permissions | 25 permissions in 6 roles, checked on every request. Lawyers see only their own referrals. Administrators cannot unmask workers. |
| Worker access | Case number plus a secret code. The code is stored only as a hash. No account needed. |
| Identity | Names and phone numbers are hidden everywhere. Showing them needs a reason, is logged, and hides again after one minute. |
| Encryption at rest | Names, phones, CNIC, exact place, statements, notes, OCR text, drafts, lawyers' applications and all uploaded files are encrypted by the application. |
| Lawyers | No account before a named administrator has recorded five checks and how the bar council was asked. A lawyer whose licence date has passed cannot be given a case. The database refuses an approval without a person. |
| Originals | Never changed by reading or correcting. Each has a SHA-256 fingerprint, and one button checks them all. |
| Organisations | Only public contact details, each with its source. The app writes to nobody. A family's details may be given to an organisation only after a separate yes from the worker, which is recorded. |
| Translation | Made on this computer. The English is stored encrypted, and found again by a keyed fingerprint, so the original text is not stored a second time. |
| Email to organisations | Opens a message in your own Gmail, Outlook or mail program. The app sends nothing, and the letter holds nothing about any case. |
| Voice in forms | Turned into text on this computer and then forgotten. Only recordings in a worker's own complaint are kept. |
| The worker's own summary | Behind a separate button on the tracking page, because someone else may see the screen. |
| Uploads | Type decided by file content, not name. 10 MB limit. Random names outside the web folder. The browser shrinks photos, which also removes location tags. |
| Consent | Separate records for legal sharing, identity sharing, each outside submission and outside AI. Withdrawing legal consent locks the legal file at once. |
| Audit | Every entry is linked to the one before it. The database refuses edits and deletions. |
| Outside contact | There is no code that contacts an employer, court, office or minister. |
| Outside AI | Off by default. Needs the worker's consent. Names, phone numbers and CNICs are removed first. |

## Before real use

1. Set `APP_ENV=production`, `DEMO_MODE=false`, `OPEN_DASHBOARDS=false` and `COOKIE_SECURE=true`, and serve over **HTTPS**. The app refuses to start in production without the last three. Encryption in transit comes from HTTPS, which you set up on the server.
2. **Back up `DATA_ENCRYPTION_KEY` somewhere safe and separate.** If it is lost, the encrypted data cannot be recovered by anyone.
3. Change the database password. The default is for your own computer only.
4. Get an independent security test and a safeguarding review. This has had neither.
5. The rate limiter works in memory for one server process. Use a shared store if you run several.
6. Encrypt your database backups.

## Papers and recordings

Photos and recordings are read on this computer. Nothing is sent to the internet. The speech and reading models were not trained on any worker's record.

## Known gaps

- "Turn a paper into text" and "Help near me" are open to anyone who can reach the website. They store nothing and are limited per hour, but a public server needs a stronger limit in front of it.
- Rejected lawyer applications are kept. Decide with a lawyer how long you may keep them.
- No two-step sign-in yet.
- Closed cases are flagged for deletion review. Deletion itself is not automated.
- The audit chain detects changes, but a database administrator could still replace the whole table.
- `pip-audit` reports CVE-2026-137940 in Pillow 13.0.0 with no fixed version listed at build time. It concerns a maths function on TIFF images. Azad Ledger Agent does not use that function and does not accept TIFF.
- "Leave quickly" closes the page and clears the tab. It cannot clear the browser history.
