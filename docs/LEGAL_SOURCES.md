# Legal sources and what still needs a lawyer

Checked on 24 December 2026. The records are in `backend/app/legal/kb_seed.py`.

**Every summary was written with AI help.** They are plain-language paraphrases, not the wording of the law. A qualified Pakistani lawyer must compare each one with the official text before real use. The Legal knowledge page has a button to record that check.

| Law or procedure | Read from | Status in the system |
|---|---|---|
| Sindh Bonded Labour System (Abolition) Act, 2015 | Provincial Assembly of Sindh | Official source |
| Constitution of Pakistan, as amended to the 27th Amendment | Official text dated 21 November 2025 | Official source |
| Prevention of Trafficking in Persons Act, 2018, with the 2025 amendment | Sindh Judicial Academy | Official source |
| Sindh Prohibition of Employment of Children Act, 2017 | Provincial Assembly of Sindh | Official source |
| Sindh Protection of Human Rights Act, 2011 | Sindh Laws and the Commission's website | Official source |
| NADRA registration policy 6.0.2 | NADRA | Official source |
| Pakistan Penal Code, sections 343, 344, 370, 374 | Secondary compilations | Compare with official text |
| Code of Criminal Procedure, section 491 | High Court of Sindh orders | Compare with official text |
| Sindh Payment of Wages Act, 2015, section 15 | High Court of Sindh order | Compare with official text |
| Sindh Child Protection Authority Act, 2011 | Press reports only | Compare with official text |
| **Sindh Bonded Labour System (Abolition) Rules, 2021** | No official copy found | **Do not cite** |

## Points to know

1. **The 2021 Rules.** The Nation reported in April 2021 that the Sindh cabinet approved them. A later Business Recorder report says the rules were not notified or made public. No gazette copy was found, so the agents are not allowed to cite them. Ask the Sindh Labour Department.
2. **High Court petitions.** The 26th and 27th Amendments changed how Article 199 matters are heard. The records point to Constitutional Benches. A lawyer must confirm the correct bench.
3. **Trafficking penalties** went up in 2025. Older guides show lower figures.
4. **First CNIC.** News reports say a birth-certificate waiver ends on **31 December 2026**. Confirm with NADRA.
5. **Not included yet:** Sindh Tenancy Act, 1950, minimum wage notifications, and detailed case law.

## Loading the exact wording

No AI types the text of a law in this system. This command downloads the official PDFs and copies the wording by code, with a fingerprint of each file:

```
cd backend
.venv\Scripts\activate
python -m app.legal.import_official
```

If a site blocks the download, save the PDF yourself and run:

```
python -m app.legal.import_official --act SBLSA2015 --file C:\Users\you\Downloads\act.pdf
```

The importer was tested with a synthetic PDF. It could not be tested against the live government sites from the build environment, and scanned PDFs without a text layer will not work.
