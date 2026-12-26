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

## The public link: private entries

| Area | What is built |
|---|---|
| One lock for all pages | Without a sign-in, a visitor's database session can read only the invented examples and what the same browser entered (`backend/app/privacy.py`). The rule sits under every read, so lists, counts, files, searches, notifications and direct addresses all follow it. A test tries every page and every role as a stranger. |
| The same browser | A random httpOnly cookie. The database keeps only its keyed fingerprint. It ends after three hours, and at once with "Leave quickly". |
| Shared things | Visitors cannot change settings, the law library, staff accounts or the public details of an organisation. If they edit an organisation, only they see the edited copy. |
| The owner | One real account. Its password is made on the owner's computer by `deploy_to_vercel.bat` and saved in `KEEP_PRIVATE.json`. It is not in the project. After signing in at `/staff/owner`, real entries appear and "View as" still works. The history records "for the owner". |

## Attacks

| Area | What is built |
|---|---|
| Limits | Counted in the database, so every copy of the program shares them (on Vercel). |
| Detection | Wrong passwords, wrong secret codes, guessed addresses and attack text get points. 20 points in ten minutes close the dashboards and sign-in to that internet address for 30 minutes. A new complaint, a safety alert and the help pages are never closed, because many families share one mobile address. Addresses are kept only as keyed fingerprints. The owner's own computer is not watched. |
| Emergency lock | Admin, Protection. Ends all sign-ins and closes every real entry for everybody. Opening it needs the owner's password. Five blocked addresses or 40 wrong passwords in ten minutes switch it on by themselves. |
| A stolen database | Names, phones, places, words, answers, papers and notes are encrypted before they are saved. The key is not in the database. Still readable: case numbers, district, kind of work, status, dates, amounts, staff and lawyers' email addresses. |
| Locked backup | Admin, Protection. Every line is encrypted. Put it back into a new, empty database with `alembic upgrade head` and `python -m app.backup restore FILE`, using the same `DATA_ENCRYPTION_KEY`. Tested. |
| Web page | Content-Security-Policy, HSTS, no framing, no referrer, no indexing. The programming manual (`/docs`) is closed on the link. |

## Families who are threatened

- "I am being threatened" is on the first page and on the case page. It works without a case, and it is never blocked.
- The case becomes critical and protected. Name and place then open only for the assigned person and for supervisors, and each opening is recorded.
- "Check that I am safe" raises an alert if the family does not press in time (plus one hour). On Vercel nothing runs between visits, so a missed time is noticed when anybody next opens the website.
- **Location.** When the page opens it asks whether to share the current location. Nothing is taken without a "Yes" there and in the browser. The place is encrypted; the team sees only that one was shared. The map link opens for the one person who accepted the alert, and each opening is recorded. The link opens Google Maps, so Google sees that place when the link is opened.
- The newer place is sent while the page stays open on the phone. When the page is closed, the last place stays. "Stop sharing and delete it" removes it at once. Only the last place is kept, never a trail.
- **Voice.** The words are written down as in "Add a case". The recording is kept with the alert, encrypted, for languages that cannot be written down automatically. It opens after somebody accepted the alert.
- **The software calls nobody.** An alert helps only if real people watch the page "Family safety". Before real use, decide who watches it day and night. The answer times (30 minutes, 4 hours) are our own targets.

## Before real use

1. Set `APP_ENV=production`, `DEMO_MODE=false`, `OPEN_DASHBOARDS=false` and `COOKIE_SECURE=true`, and serve over **HTTPS**. The app refuses to start in production without the last three. Encryption in transit comes from HTTPS, which you set up on the server.
2. **Back up `DATA_ENCRYPTION_KEY` somewhere safe and separate.** If it is lost, the encrypted data cannot be recovered by anyone.
3. Change the database password. The default is for your own computer only.
4. Get an independent security test and a safeguarding review. This has had neither.
5. If you run several server processes outside Vercel, set `BEHIND_PROXY=true` so that they share the limits. Do this only behind a proxy that overwrites the address headers.
6. Encrypt your database backups.

## Papers and recordings

Photos and recordings are read on this computer. Nothing is sent to the internet. The speech and reading models were not trained on any worker's record.

## Known gaps

- "Turn a paper into text" and "Help near me" are open to anyone who can reach the website. They store nothing and are limited per hour, but a public server needs a stronger limit in front of it.
- Rejected lawyer applications are kept. Decide with a lawyer how long you may keep them.
- No two-step sign-in yet.
- The invented examples on the link are shared. What a visitor writes into an example case can be read by other visitors.
- Entries made on the link before 26 December 2026 have no owner mark, so only the owner sees them.
- No system is impossible to break into. If the owner's computer or `KEEP_PRIVATE.json` is stolen, the thief can open everything.
- Closed cases are flagged for deletion review. Deletion itself is not automated.
- The audit chain detects changes, but a database administrator could still replace the whole table.
- `pip-audit` reports CVE-2026-137940 in Pillow 13.0.0 with no fixed version listed at build time. It concerns a maths function on TIFF images. Azad Ledger Agent does not use that function and does not accept TIFF.
- "Leave quickly" closes the page and clears the tab. It cannot clear the browser history.

## Voice on the public link

The copy on Vercel sets `VOICE_IN_BROWSER`. There the visitor's browser turns speech into text, and Chrome sends the sound to Google for this. The page says so beside the Speak button. It is for the demonstration only. For real cases, use the app's own models, which keep the sound on the computer. The setting is off everywhere else.
