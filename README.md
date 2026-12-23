# AzadLedger
the right we deserve 
# AzadLedger — Autonomous Agentic Legal Enforcement Engine

> **HackX 2026 | Initial Product Concept Submission**  
> An open-source, non-profit multi-agent platform helping human rights NGOs and legal-aid lawyers dismantle intergenerational debt bondage (*peshgi*).

---

## 1. Initial Product Concept
**AzadLedger** is an open-source, non-profit **multi-agent legal enforcement platform** designed to accelerate the rescue and rehabilitation of families trapped in intergenerational debt bondage (*peshgi*). Rather than building a passive case-management spreadsheet or training another conventional AI model from scratch, AzadLedger sits behind the scenes at trusted NGO intake desks—converting raw family case notes into verified wage-theft audits, cross-case trafficking patterns, court-ready statutory complaints with automated escalation timers, and post-rescue survival checklists.

> **Privacy & Safety Principle:** AzadLedger explicitly does **not** ask trapped families to download an app or carry a tracked smartphone. It strips personal device metadata, separates incident site details (village/*Deh*, landmark, employer name) from the reporter’s phone location, and requires explicit human-lawyer sign-off before any legal notice is dispatched.

---

## 2. Problem Statement
Across rural Sindh’s brick kilns and agricultural estates—and similarly across Punjab, India, Bangladesh, Nepal, and parts of Africa—thousands of families, especially women and children, remain trapped in generational unpaid labor over inflated advance loans (*peshgi*).

**Bonded labor is already illegal.** Under the **Sindh Bonded Labour System (Abolition) Act, 2015**:
- **Section 6:** Bonded debts are legally **extinguished**.
- **Section 11:** Forcing bonded labor carries **2–5 years imprisonment** and/or a minimum fine of **Rs. 100,000**.
- **Section 15:** **District Vigilance Committees (DVCs)** are mandated to enforce rescue and rehabilitate freed workers.
- **Minimum Wage Benchmark:** Effective July 1, 2026, Sindh’s official unskilled adult minimum wage is **Rs. 43,000/month**.

Yet families remain trapped due to four operational bottlenecks:
1. **Manipulated Debt Records:** Loans exist only in landlords’ private handwritten ledgers (*khatas*) with illegal compound interest and zero verifiable wage trail.
2. **Overwhelmed Legal Capacity:** Compiling wage audits and drafting statutory petitions manually takes 3–4 hours per family.
3. **Stalled Bureaucratic Follow-Up:** Complaints sent to local officials or DVCs frequently go unanswered with no automated escalation clock.
4. **Post-Rescue Relapse:** Freed families often lack CNICs, birth certificates, or emergency credit—forcing them back into debt when illness or crisis strikes.

---

## 3. Target Audience
- **Primary Users (Operators):** Registered grassroots NGOs, human rights paralegals, district bar legal-aid lawyers, and labor union fieldworkers who already receive walk-in, phone, and word-of-mouth referrals.
- **Secondary Beneficiaries:** Bonded families, women, and children who gain faster legal rescue, mathematically proven wage restitution, and relapse-proof reintegration support.
- **Downstream Authorities:** District Vigilance Committees (DVCs), First Class Magistrates, Provincial Labour Departments, and High Court human rights cells.

---

## 4. Proposed Solution & Agentic AI Architecture
Unlike conventional AI—which stops at training a static dataset or drawing bounding boxes—AzadLedger uses **zero custom model training**. It orchestrates **four coordinated, tool-using agents** inside a lean open-source pipeline:

| Agent Module | How It Uses AI / Logic | Concrete Impact |
| :--- | :--- | :--- |
| **1. Intake & Privacy Agent** | Extracts structured facts (family size, child labor flag, site landmark, claimed debt, duration worked) from raw NGO notes or voice transcripts while stripping uploader metadata. | Turns messy field narratives into clean, safe, anonymized case records (e.g., `AZD-884`) in seconds. |
| **2. Wage-Theft Audit Agent** | Runs deterministic math comparing claimed debt against statutory minimum wages (Sindh unskilled rate: Rs. 43,000/month) to flag illegal interest and unpaid earnings. | Eliminates AI hallucination risks and proves the debt is legally extinguished under Section 6. |
| **3. Pattern Clustering Agent** | Fuzzy-matches records across the database by employer name, village/*Deh*, and landmark—even with spelling variations. | Upgrades 2+ separate family claims into a single **systemic trafficking pattern** for stronger court leverage. |
| **4. Escalation & Reintegration Agent** | Drafts statutory DVC complaints, runs a 7-day / 14-day follow-up accountability clock, and generates post-rescue checklists (NADRA CNIC, BISP cash transfer, school enrollment). | Prevents stalled complaints (even if an owner flees, Section 6 frees the family) and breaks the economic relapse cycle. |

---

## 5. Planned Tech Stack & Repository Structure
```text
azad-ledger/
├── backend/
│   ├── main.py              # FastAPI server + multi-agent orchestration pipeline
│   └── requirements.txt
├── legal_rules/
│   └── sindh_pk.json        # Swappable regional law, wage & DVC routing config
├── frontend/
│   └── index.html           # Lightweight NGO intake desk UI (GitHub Pages)
└── README.md
```
- **Backend:** Python (FastAPI) deployed on free-tier hosting (Render/Railway).
- **Frontend:** Clean single-page HTML/JS dashboard hosted on GitHub Pages.
- **Configuration:** All regional statutes, minimum wages, and escalation endpoints live in a swappable JSON file (or Python dictionary)—no retraining required.

---

## 6. Non-Profit Sustainability & Global Scalability
- **100% Non-Profit & Open-Source (MIT License):** Zero subscription cost for NGOs, paralegals, or lawyers.
- **Plug-and-Play Cross-Border Scaling:** Because debt-bondage mechanics are identical across South Asia and Africa, deploying in **Punjab (Pakistan)**, **India (Bihar/UP/Tamil Nadu)**, **Bangladesh**, **Nepal**, or **Africa** requires only swapping one regional rulebook (`legal_rules/<region>.json`).
