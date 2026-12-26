# Azad Ledger Agent

**Live Project Site:** [https://azad-ledger.vercel.app](https://azad-ledger.vercel.app)

Helps workers affected by bonded labour in Sindh, Pakistan, to report what happened, and helps the people who support them. A worker speaks or writes in Sindhi, Urdu, Pashto or English. Thirteen agents organise the case. People make every decision.

It runs on a normal Windows laptop, with no graphics card and no paid AI service. After setup it needs no internet.

> **Demonstration build.** Every person and case in it is invented, and the dashboards open without a password. Do not enter real workers' details yet. Read [Known limitations](#known-limitations) first.

## The parts

| Part | Address | For |
|---|---|---|
| Worker portal | http://localhost:5173 | Workers. Press **Add a new case**. No account, name or CNIC needed. |
| NGO dashboard | http://localhost:5173/ops | NGO staff |
| Legal dashboard | http://localhost:5173/legal | Lawyers and legal coordinators |
| Admin dashboard | http://localhost:5173/admin | The administrator: lawyers, NGOs, jobs and services, staff, settings |
| Lawyer application | http://localhost:5173/lawyers | Lawyers who want to help. No account needed to apply |

**View as**, at the top right of the dashboards, shows the screen as a supervisor, caseworker, investigator, lawyer, coordinator or administrator.

## What happens when a worker adds a case

One short form on one page. About 15 questions, and fewer for someone in danger. A red star marks the ones that need an answer. The form cannot be sent without them, and a wrong number is pointed out at once. Papers, a CNIC, a real name and an exact date are never needed.

| Part of the form | Agent | What it does |
|---|---|---|
| Your story | **Intake Agent** | Takes a spoken or written story and turns speech into text. Shows what it understood beside the worker's own words, and fills in the form only with what the worker marks as right. |
| Your work | **Work History Agent** | Asks for the year. If the worker does not remember it, a few easy questions help to work it out. Shows a timeline. Never makes an exact date from memory. |
| Papers | **Evidence Agent** | Reads photos of ledgers, receipts and letters, printed or handwritten. Shows each line for the worker to check. Points out missing pages, sums that do not add up, and differences from what was said. |
| Check and send | **Intake Agent** | Shows a short summary and every answer. Nothing is sent until the worker says yes. |

## English beside every other language

Everything written or spoken in Urdu, Sindhi or Pashto has its English under it on the NGO, legal and admin dashboards: the story in the case summary, answers, statements, papers, notes and the legal document. It is made on this computer, marked as a computer translation, and never replaces the original. If a number changed on the way, a warning says so. A person can write a better translation, which then always wins.

## From a verified case to a lawyer, and after

1. **A person verifies the case.** Five checks must be ticked: the story, the papers, the differences, the consent and the safety of the next steps. Without them the case cannot move.
2. **The same person chooses the lawyer.** The app lists lawyers by district, experience, language and free places, and says why. Only lawyers whose licence an administrator has checked can be chosen, and only if the worker agreed.
3. **The lawyer gets the full legal document** as a draft: parties, facts, past record, statement of account, liabilities on both sides, points that differ, grounds, law, evidence with fingerprints, and requests. The lawyer changes it, approves it and downloads it as a Word file. Nothing is filed by the app.
4. **Follow-ups** start by themselves: check-ins after 3, 14 and 30 days, the lawyer's 7-day target, support tasks and calls to NGOs, all in one list.
5. **The rehabilitation plan** suggests shelters, jobs, training, money support, papers, health care and schools near the family, with the reason, the phone number and the source.

## Government offices and life after rescue

**NGO dashboard, Government help and supports:** the District Vigilance Committee of each district (always "Not checked yet" until a person has called), the cases a person has checked and that are ready for it, what was sent to an office, its number, its reply and a reminder, a PDF with totals and no names, and public contacts. The app sends nothing, and it claims no partnership. A signed-in owner's PDF counts only cases entered by people; without sign-in the PDF says "Not for sending".

**NGO dashboard, Rehab support:** a checklist for each family (health, birth certificate, CNIC, BISP, registered job, SESSI, school), recommended jobs and training, a job safety check, and check-ins after one, three and six months. BISP opens after the CNIC, SESSI after a registered job.

## When a family is threatened

The red button **I am being threatened** is on the first page and on the case page. It shows 15 and 1099 first, then sends a quiet alert to **NGO dashboard, Family safety**. There a person takes responsibility, sees how the family can be reached safely, opens the current location if the family shared it (only the person who accepted the alert can), finds the nearest shelters, writes down each step and closes the alert. The case is protected from that moment. With **Check that I am safe** a family sets a timer; if nobody presses "I am safe" in time, the team gets an alert. The software calls nobody, so people must watch the page. Details: [docs/SECURITY.md](docs/SECURITY.md).

## Lawyers

A lawyer applies online with licence, CNIC, contact, practice, education, work experience, referees, papers and two questions about trust. The computer reads the licence photo and shows whether the number and name are on it. That is only a hint. An administrator must tick five checks and write who was asked at the bar council before **Approve** works. The administrator can also ask for more, or say no with a reason.

## Real NGOs and services

73 entries from 38 organisations and services come with the app: real public contact details, by district, each with the page it was read on (25 December 2026). See [docs/ORGANISATIONS.md](docs/ORGANISATIONS.md). **Nobody has been contacted, and none of them is a partner of this project.** An administrator adds or changes entries, records each call, and prepares a letter to send from their own email. An organisation can be marked "Works with us" only after a contact is recorded. The job openings that come with the app are invented examples and say so.

## Papers, text and originals

A photo becomes text you can correct by typing or speaking, then send back so that dates and amounts follow the corrected words. The first reading and the original stay. **Original files** lists every file from every case in one place, checks that none has changed, and copies one case's originals as a zip with their fingerprints. Workers can also turn a paper into text without opening a case.

## Install on Windows 11

Follow [docs/WINDOWS_SETUP.md](docs/WINDOWS_SETUP.md), which explains every click. In short:

1. Install **Python 3.12**, **Node.js LTS** and **PostgreSQL 16**.
2. Double-click **setup_windows.bat**, once. It asks for your PostgreSQL password and creates the database for you.
3. Double-click **start_windows.bat**, each time you want to use it.

Then try the [15-minute demo tour](docs/DEMO_WALKTHROUGH.md).

## The same steps as commands

Use Command Prompt, starting in the `azad-ledger-agent` folder.

**Install, once**

```
cd backend
py -3.12 -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.lock.txt
python -m app.setup_env
python -m app.create_database
alembic upgrade head
python -m app.seed
python -m app.get_voice_model
cd ..\frontend
npm ci
```

**Run the backend** (first window)

```
cd backend
.venv\Scripts\activate
uvicorn app.main:app --port 8000
```

**Run the website** (second window)

```
cd frontend
npm run dev
```

**Run the tests**

```
cd backend
.venv\Scripts\activate
python -m pytest
```

**Start the demo again from the beginning.** This erases every case, including your own.

```
cd backend
.venv\Scripts\activate
python -m app.seed --reset --yes
```

## Bring the sign-in back

Open `backend\.env`, set `OPEN_DASHBOARDS=false` and restart the backend. The sign-in page returns. Run `python -m app.seed` to see the demo accounts and their password.

## What is built

| Requirement | State |
|---|---|
| Worker portal: one short form with mandatory answers, four languages, right-to-left, speaking, photos, summary, tracking, rights | Working |
| Intake Agent: understands reports, follow-ups, missing information, structured case, summary, confirmation | Working |
| Work History Agent: all the listed questions and sources, live timeline, reviewer notes on the staff side | Working |
| Evidence Agent: reading, date order, missing pages, comparison, original kept | Working for print. Handwriting is measured in [the results](docs/OCR_EVALUATION.md) and always goes to a person |
| Voice to text on this computer, which notices the spoken language | Working. Measured with [real Urdu speakers](docs/OCR_EVALUATION.md#voice-to-text). Sindhi and Pashto are not measured |
| English for every text in Urdu, Sindhi or Pashto, on this computer | Working after one download. A person should check it |
| NGO, legal and admin dashboards, no sign-in | Working |
| Lawyer application, licence check by a person, approval, refusal, asking for more | Working |
| Verified case goes to a chosen, checked lawyer | Working |
| NGOs, shelters, jobs and services by district, with sources, contact record and letter | Working. The numbers were read on public pages, not tested by phone |
| Seven sources side by side: worker, employer's records, family, witnesses, earlier interviews, papers, calculated figures | Working |
| Full legal document and readable complaint summary, on screen and as Word files | Working. Draft for a lawyer |
| Photo to text (sideways, slanted and bent pages too), correction, sending again; originals in one place with integrity check | Working |
| Rehabilitation plan with recommendations; follow-ups in one list | Working |
| Voice on every text, number and date box | Working after one download |
| 13 agents, orchestrator, saved workflow state, retries, human approval | Working |
| Claim checking with the five statuses, no score for the worker | Working |
| 7-day lawyer follow-up, reassignment, second escalation | Working |
| Legal knowledge base: 47 records from 11 laws and procedures, with sources | Working. Wording needs a lawyer's check |
| PostgreSQL, 53 tables, migrations, encryption, roles, consent, audit | Working |
| 281 automated tests on a real PostgreSQL database | Passing |
| AI language model | Optional and off. Tested only against a simulated service |
| Docker files for the whole system | Written, not test-run |
| Windows scripts | Written, not test-run on Windows. The same commands were run on Linux |

## Optional extras

Edit `backend\.env`, then restart the backend.

**Free local AI model for translation (nothing leaves the computer).** Install [Ollama](https://ollama.com), run `ollama pull qwen2.5:7b`, then set:

```
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=http://localhost:11434/v1
LLM_MODEL=qwen2.5:7b
```

**Claude.** Set `LLM_PROVIDER=anthropic`, `LLM_API_KEY` and `LLM_MODEL`. It is used only for workers who agree, and only after names and numbers are removed.

**Exact wording of the laws.** Run `python -m app.legal.import_official`. See [docs/LEGAL_SOURCES.md](docs/LEGAL_SOURCES.md).

## Put it online for good (Vercel)

Double-click `deploy_to_vercel.bat`. It sends this project to https://azad-ledger.vercel.app. The link is always the same and works when this computer is off. Run it again after you change something in the project.

- It needs the Vercel account that owns the project `azad-ledger`.
- `vercel/KEEP_PRIVATE.json` holds the password of the online database. Keep it and do not share it. Without it the link starts again with the invented cases only.
- Voice to text on the link works in Google Chrome, in Urdu and English. The browser sends the sound to Google, which sends the words back. On this computer the app's own models listen and nothing leaves it.
- Not on the link, because the models are too big: translation into English, voice in Sindhi and Pashto, and the best reader for printed Urdu and Sindhi words. They work on this computer.
- Everyone with the link can open the dashboards without a password, but sees only the invented examples and what they entered themselves. You see everything after signing in at `/staff/owner`. The email and password are shown at the end of `deploy_to_vercel.bat` and saved in `KEEP_PRIVATE.json`.

## Share it online with a link

Double-click `share_online_windows.bat`, type Y, and wait for **YOUR LINK**. Anyone can open that link in a browser, also on a phone. The app still runs on your computer. Cloudflare's free link tool carries the visitors to it, and no account is needed.

- The link works only while the window is open and the computer is on and online. Each start gives a new link.
- Close the normal black windows of the app first.
- Everyone with the link can open the dashboards without a password, but sees only the invented examples and what they entered themselves.
- This is for demonstrations. Real cases need sign-in, a proper server and a security test first.

## Known limitations

1. **No password on the dashboards.** Anyone using this computer can open every case. This is for showing the project, not for real use.
2. **Handwriting.** It is often read wrongly, above all in Urdu numerals. The app marks handwritten papers for a person and lets the worker correct or type each line. [Results](docs/OCR_EVALUATION.md).
3. **Urdu in Nastaliq style.** Numbers are read well. Only about half of the words are exactly right, so compare the text with the photo.
4. **Voice.** With real speakers from television, interviews and the street, about one Urdu word in four is still wrong. Clear speech close to the microphone does better. The worker always sees the text and can correct it, and the recording is kept.
5. **Understanding the story** uses rules and word lists, not a language model. It can miss things said in an unusual way. The questions then ask about them.
6. **English made by computer** can be wrong, above all for Sindhi and Pashto. It is for reading, not for court. Its model may be used only for non-commercial work ([licences](backend/models/NOTICE.md)).
7. **Words on the screens.** The Sindhi, Pashto and Urdu text was written by AI. Native speakers must check it, above all the safety and consent questions.
8. **Law.** The legal summaries were written with AI help and no lawyer has reviewed them.
9. **Priority weights** are for demonstration. Nobody has validated them.
10. **Notifications** appear only inside the app. There is no SMS, WhatsApp or email.
11. **NGO details can be old.** Some numbers come from a directory finished in April 2023. They carry a warning. Call before sending a family.
12. **Licence check.** The app cannot ask a bar council by itself. It relies on the administrator really doing it.
13. **Security.** There has been no outside security test and there is no two-step sign-in. See [docs/SECURITY.md](docs/SECURITY.md).

## Recommended next steps

1. Call the NGOs on the list, starting with those in your district, and record what they say.
1. Ask native speakers and a bonded-labour support group to try the worker portal.
2. Test reading and voice on real, consented and anonymised ledger pages and recordings from Sindh.
3. Ask a Sindh lawyer to check the 47 legal records and record each check in the app.
4. Write a safeguarding plan with an NGO: who answers an urgent case at night, and how.
5. Turn sign-in back on, get a security review, then host it with HTTPS and backups.

## Documents

- [Windows setup](docs/WINDOWS_SETUP.md)
- [Demo tour](docs/DEMO_WALKTHROUGH.md)
- [Architecture and the 13 agents](docs/ARCHITECTURE.md)
- [Database diagram](docs/ER_DIAGRAM.md)
- [Reading papers and voice: test results](docs/OCR_EVALUATION.md)
- [Organisations and where their details were read](docs/ORGANISATIONS.md)
- [Legal sources](docs/LEGAL_SOURCES.md)
- [Security and privacy](docs/SECURITY.md)
- [Credits for the reading and speech models](backend/models/NOTICE.md)

```
azad-ledger-agent
├── setup_windows.bat      first-time setup
├── start_windows.bat      start everything
├── backend
│   ├── app\agents         the 13 agents and the orchestrator
│   ├── app\services       questions, story understanding, sentences in four languages
│   ├── app\ocr            reading papers, voice to text
│   ├── app\legal          legal records, search, official-text importer
│   ├── app\routers        the API
│   ├── models             reading models, and the speech model once downloaded
│   ├── alembic            database migrations
│   ├── demo_data          synthetic ledger pages
│   ├── tools              accuracy tests and number-reader training
│   └── tests
├── frontend\src
│   ├── worker             worker portal
│   ├── ops                NGO dashboard
│   ├── legal              legal dashboard
│   ├── admin              admin dashboard
│   └── lawyers            application form for lawyers
└── docs
```
