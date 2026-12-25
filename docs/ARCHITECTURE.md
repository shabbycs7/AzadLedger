# Architecture

![Architecture](images/architecture.png)

```mermaid
flowchart TB
  subgraph Browser
    W["Worker portal<br/>Sindhi, Urdu, English, Pashto"]
    O["NGO dashboard"]
    L["Legal dashboard"]
  end
  subgraph Backend["FastAPI backend"]
    API["API: sign-in, permissions,<br/>consent checks, audit"]
    LIVE["Agents 1 to 3, live in the worker portal:<br/>intake, work history, evidence"]
    ORCH["Orchestrator (LangGraph)"]
    AG["Agents 1 to 9 and 11 to 13"]
    MON["Agent 10: monitoring<br/>every 30 minutes"]
  end
  subgraph Local["On the same computer"]
    PG[("PostgreSQL<br/>cases, workflow state, audit")]
    FS[["Encrypted evidence files"]]
    OCR["Reading papers<br/>PaddleOCR + number reader"]
    STT["Voice to text<br/>Whisper Turbo"]
  end
  P(["A person decides"])
  X["Optional AI model<br/>only with worker consent"]
  W --> API
  O --> API
  L --> API
  API --> LIVE
  API --> ORCH --> AG
  ORCH -. pauses for .-> P
  P -. approve or send back .-> API
  AG --> PG
  LIVE --> OCR
  LIVE --> STT
  AG --> FS
  MON --> PG
  API --> PG
  AG -.-> X
```

## The workflow

![Workflow](images/workflow.png)

```mermaid
flowchart TB
  L["While the worker adds a case:<br/>Intake, Work History and Evidence agents"] --> A["Worker checks everything and sends"] --> T{"Danger now?"}
  T -- yes --> U["Urgent human review at once"]
  T --> G1
  subgraph AG["Agents, in order"]
    direction LR
    G1["Intake<br/>Identity<br/>Evidence"] --> G2["Work history<br/>Debt<br/>Claims"] --> G3["Conflicts<br/>Legal<br/>Priority"] --> G4["Rehabilitation<br/>Documents<br/>Quality"]
  end
  G4 --> H{{"A person reviews"}}
  H -- needs work --> I["Under investigation"]
  I --> G1
  H -- approved, worker wants legal help --> R["Referred to a lawyer"]
  H -- approved, no legal consent --> Q["Rehabilitation support"]
  R --> M["Monitoring: 7-day internal target"]
  R --> F["Outside submission: lawyer, worker,<br/>coordinator, then confirmed filing"]
  R --> Q
```

| Step | What it guarantees |
|---|---|
| State | Each run is a LangGraph thread. Checkpoints are stored in PostgreSQL, so a run continues after a restart. The state holds only ids and step names, never case content. |
| Isolation | Each agent runs in its own database savepoint. A failed try leaves nothing half-written. |
| Retries | Three tries, each one logged. If all fail, the case still goes on and the reviewer is told which step needs manual work. |
| Human checkpoint | The graph stops at `interrupt()` and continues only when a named person decides. |
| Structured output | Every agent returns a fixed structure, saved in `agent_executions`. |

## The three agents a worker meets

They run while the case is being added, before anything is sent. After sending, the same code runs again inside the workflow, so staff see what the worker saw.

| | Intake Agent | Work History Agent | Evidence Agent |
|---|---|---|---|
| Listens to | A free story, written or spoken, and one short form | Age, marriage, first child, floods, family, breaks, advance, what others remember, earlier NGO help | Photos and PDFs, printed or handwritten |
| Works out | Amounts, year, kind of work and problems, each with the sentence it came from | A range for each event | Dates, amounts and kinds of entry, in date order |
| Shows back | "This is what I understood. Is it right?" | A timeline that grows with each answer: what, when, who says so, how sure, checked or not | Each line read, unclear numbers, missing pages, sums that do not add up, differences from what was said |
| Never does | Keep a fact the worker did not confirm | Turn a memory into an exact date, or pick a winner when memories clash | Change the original file, or call a reading verified |
| Main files | `agents/intake.py`, `services/facts.py`, `services/questions.py` | `agents/employment.py` (`build_timeline`) | `agents/evidence.py`, `ocr/engine.py` |

Reviewer notes are added by staff after the case is sent. The worker's timeline says so.

## The 13 agents

| # | Agent | File in `backend/app/agents` | Method without an AI model |
|---|---|---|---|
| 1 | Worker Intake | `intake.py` | Finds facts in the story by rules, asks follow-ups that depend on earlier answers, reads amounts and dates in four languages and Roman Urdu |
| 2 | Employment History | `employment.py` | Overlap of remembered clues, always a range. Names the two that clash |
| 3 | Evidence Intelligence | `evidence.py` | PaddleOCR and a small number reader, ledger parsing, sums, missing pages, comparison with the worker's answers |
| 4 | Claim Verification | `claims.py` | One rule table, one claim at a time |
| 5 | Evidence Conflict Detection | `conflicts.py` | Side-by-side accounts, no winner |
| 6 | Debt Reconstruction | `debt.py` | Exact decimal arithmetic |
| 7 | Legal Assistance | `legal.py` | BM25 retrieval over the legal records |
| 8 | Case Prioritisation | `priority.py` | Weighted factors, each with reasons |
| 9 | Complaint and Documentation | `documents.py` | Fixed structure filled from stored records |
| 10 | Case Monitoring | `monitoring.py` | Time rules, alerts sent once |
| 11 | Rehabilitation | `rehab.py` | Task templates by need |
| 12 | Identity Assistance | `identity.py` | Status and paperwork tasks |
| 13 | Quality Assurance and Safety | `quality.py` | Checks on language, citations, amounts, privacy and filing claims |

An AI model is optional. Today it does two jobs: translating a worker's statement, and wording an answer in the legal knowledge search. Its output is rejected if it contains a number or a provision that is not in the source.

## Around the agents

| Part | Code | What it does |
|---|---|---|
| Seven-source comparison | `agents/compare.py` | Lays worker, employer's records, family, witnesses, earlier interviews, papers and calculated figures side by side, by topic. Marks agree or differ. Never picks one. |
| Full legal document | `agents/casefile.py` | Fills a lawyer's case file from stored records with fixed sentences. Square brackets mark what only the lawyer can add. |
| Complaint summary | `agents/summary.py` | One page in plain words. |
| Word files | `services/word.py` | Headings, tables, right-to-left lines. |
| Lawyers | `routers/lawyers.py`, `services/lawyers.py` | Application, checks, decision, and which lawyers fit a case and why. |
| Organisations | `directory_data.py`, `services/directory.py`, `routers/directory.py` | Real entries with sources, distance by district, recommendations with reasons, contact record, letter. |
| Follow-ups | `services/followups.py` | Plans check-ins and joins five kinds of dates into one list. |
| Voice, paper to text | `routers/tools.py` | For any box on any form. |
| The form | `services/form.py`, `routers/worker.py` | Which questions it shows, which are mandatory, what counts as a valid answer. The same rules are checked when saving and again when sending. |
| Listening | `ocr/speech_worker.py`, `ocr/whisper.py`, `ocr/urdu_sounds.py` | One model hears the language and the sounds, Whisper writes sentences, and both are joined for Urdu. |
| Reading | `ocr/engine.py`, `ocr/script_reader.py` | Turns and flattens the page, then PaddleOCR, Tesseract and our number reader each do what they do best. |
| English | `ocr/translator.py`, `services/english.py` | Translates once, keeps the result, warns if a number changed. |

The database updates are `alembic/versions/0002` (six tables) and `0003` (translations). Existing cases are left alone.

## Why these choices

- **Rules first.** Amounts, claim status, priority and deadlines are decided by code that can be read and tested. That also means the system runs on a normal laptop with no internet and no cost.
- **LangGraph** gives saved state and a real pause for human approval.
- **Two readers for every number.** Each amount on a photo is read more than once. If the readings differ, the line is marked as unclear.
- **Voice to text in its own process.** The model needs about 1.5 GB of memory. A separate process gives it back when the recording is done.
- **BM25 instead of a vector database.** There are 47 legal records. Keyword search with synonyms is exact, explainable and needs no download.
- **Database rules as a second lock.** PostgreSQL itself refuses a disproved claim without a reviewer, an approved filing without consent, an approved draft without a lawyer, and any change to the audit log.
