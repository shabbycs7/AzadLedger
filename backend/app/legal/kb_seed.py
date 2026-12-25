"""Legal knowledge base records (checked 24 December 2026).

`summary` is a plain-language paraphrase, never statutory wording. Exact wording is loaded only by
app.legal.import_official, straight from the official PDF, so no AI ever types the text of a law.

status:
  CHECKED_OFFICIAL_SOURCE  summary written from the document published by the government or court body named. It was prepared with AI
                           help on the date above, so a lawyer must still compare it with the official text before relying on it
  SECONDARY_SOURCE_ONLY    official document located but not read directly; cited with a warning
  NOT_CITABLE              existence, status or wording not established; agents may not cite it
"""
from datetime import date

CHECKED, SECONDARY, NOT_CITABLE = "CHECKED_OFFICIAL_SOURCE", "SECONDARY_SOURCE_ONLY", "NOT_CITABLE"
VERIFIED_ON = date(2026, 12, 24)

ACTS: dict[str, dict] = {
    "SBLSA2015": dict(
        act_name="Sindh Bonded Labour System (Abolition) Act, 2015", jurisdiction="Sindh",
        source_url="https://www.pas.gov.pk/uploads/acts/Sindh%20Act%20No.XX%20of%202016.pdf",
        alt_source_urls=["https://www.sindhlaws.gov.pk/setup/publications_SindhCode/PUB-NEW-18-000171.pdf",
                         "https://dglabour.gos.pk/wp-content/uploads/2025/06/sindh-bonded-labour-System-abolition-act-2015.pdf"],
        issuing_authority="Provincial Assembly of Sindh", effective_date=date(2016, 6, 28),
        document_version="Sindh Act No. XX of 2016, as published 28 June 2016", amendment_history="No amendment found in the sources checked.",
        status=CHECKED),
    "CONST": dict(
        act_name="Constitution of the Islamic Republic of Pakistan", jurisdiction="Pakistan (federal)",
        source_url="https://www.pakp.gov.pk/wp-content/uploads/2024/07/CoP27thA.pdf",
        alt_source_urls=["https://na.gov.pk/uploads/documents/63e602ca09b5d_461.pdf"],
        issuing_authority="Government of Pakistan, Law and Justice Division", effective_date=date(1973, 8, 14),
        document_version="As amended up to the Twenty-Seventh Amendment (21 November 2025)",
        amendment_history="Read in the version that includes the 26th (2024) and 27th (2025) Amendments.", status=CHECKED),
    "PTPA2018": dict(
        act_name="Prevention of Trafficking in Persons Act, 2018", jurisdiction="Pakistan (federal)",
        source_url="https://sja.gos.pk/assets/Updated_Laws/Trafficking%20in%20Persons%20Act%2C2018.pdf",
        alt_source_urls=["https://senate.gov.pk/uploads/documents/1755767630_341.pdf"],
        issuing_authority="Parliament of Pakistan (text published by the Sindh Judicial Academy)", effective_date=date(2018, 5, 30),
        document_version="Act No. XXXIV of 2018, updated text", amendment_history="Amended by Act No. IX of 2025: higher penalties, organised begging and "
        "sexual exploitation added, offences made non-compoundable.", status=CHECKED),
    "SPECA2017": dict(
        act_name="Sindh Prohibition of Employment of Children Act, 2017", jurisdiction="Sindh",
        source_url="https://www.pas.gov.pk/uploads/acts/Sindh%20Act%20No.III%20of%202017.pdf",
        alt_source_urls=["https://sindhlaws.gov.pk/setup/publications_SindhCode/PUB-NEW-18-000183.pdf"],
        issuing_authority="Provincial Assembly of Sindh", effective_date=date(2017, 3, 22),
        document_version="Sindh Act No. III of 2017, as published 22 March 2017", amendment_history="No amendment found in the sources checked.",
        status=CHECKED),
    "PPC1860": dict(
        act_name="Pakistan Penal Code, 1860", jurisdiction="Pakistan (federal)",
        source_url="https://sja.gos.pk/assets/Updated_Laws/THE%20PAKISTAN%20PENAL%20CODE%20INDEX%20FINAL.pdf",
        alt_source_urls=["https://pakistancode.gov.pk/"], issuing_authority="Government of Pakistan (text published by the Sindh Judicial Academy)",
        effective_date=date(1860, 10, 6), document_version="Text stated as amended to 14 December 2023",
        amendment_history="Frequently amended. Confirm the current penalty before relying on it.", status=SECONDARY,
        status_note="Summary prepared from secondary compilations. A lawyer must compare it with the official text."),
    "CRPC1898": dict(
        act_name="Code of Criminal Procedure, 1898", jurisdiction="Pakistan (federal)",
        source_url="https://caselaw.shc.gov.pk/caselaw/view-file/Mjc2NDUxY2Ztcy1kYzgz", alt_source_urls=["https://pakistancode.gov.pk/"],
        issuing_authority="Government of Pakistan (as discussed in High Court of Sindh orders)", effective_date=date(1898, 7, 1),
        document_version="As described in C.P. No. D-625 of 2025, High Court of Sindh, Larkana", amendment_history="Confirm the current text.",
        status=SECONDARY, status_note="Summary drawn from High Court of Sindh orders, not from the Code itself."),
    "SPWA2015": dict(
        act_name="Sindh Payment of Wages Act, 2015", jurisdiction="Sindh",
        source_url="https://caselaw.shc.gov.pk/caselaw/view-file/MzMzMzkxY2Ztcy1kYzgz", alt_source_urls=["https://www.sindhlaws.gov.pk/"],
        issuing_authority="Provincial Assembly of Sindh (as quoted in a High Court of Sindh order)", effective_date=None,
        document_version="Section as quoted by the High Court of Sindh", amendment_history="Not established.", status=SECONDARY,
        status_note="Summary drawn from a High Court of Sindh order that quotes the section. Whether it covers farm or kiln work must be checked by a lawyer."),
    "SPHRA2011": dict(
        act_name="Sindh Protection of Human Rights Act, 2011", jurisdiction="Sindh",
        source_url="https://www.sindhlaws.gov.pk/setup/publications_SindhCode/PUB-NEW-26-000075.pdf",
        alt_source_urls=["https://shrc.org.pk/introduction.php", "https://shrc.org.pk/power-function.php"],
        issuing_authority="Provincial Assembly of Sindh / Sindh Human Rights Commission", effective_date=date(2013, 4, 30),
        document_version="Sindh Act No. XIII of 2011, amended by Sindh Act No. III of 2023",
        amendment_history="Amended by Sindh Act No. III of 2023.", status=CHECKED,
        status_note="Checked against the Commission's own description of its mandate."),
    "SCPA2011": dict(
        act_name="Sindh Child Protection Authority Act, 2011", jurisdiction="Sindh", source_url="https://www.sindhlaws.gov.pk/",
        alt_source_urls=["https://www.dawn.com/news/1854067"], issuing_authority="Provincial Assembly of Sindh", effective_date=None,
        document_version="Reported as amended in 2021", amendment_history="Press reports say a 2021 amendment added child domestic labour to child abuse.",
        status=SECONDARY, status_note="Known from press reports only. Read the official text before use."),
    "NADRA": dict(
        act_name="NADRA Registration Policy", jurisdiction="Pakistan (federal)",
        source_url="https://www.nadra.gov.pk/assests/downloadsPdf/registration-policy-6-0-2-english.pdf",
        alt_source_urls=["https://www.nadra.gov.pk/"], issuing_authority="National Database and Registration Authority", effective_date=None,
        document_version="Version 6.0.2", amendment_history="Updated from time to time by NADRA. Confirm at a registration centre.", status=CHECKED),
    "SBLSR2021": dict(
        act_name="Sindh Bonded Labour System (Abolition) Rules, 2021", jurisdiction="Sindh",
        source_url="https://www.nation.com.pk/14-Apr-2021/sindh-cabinet-approves-taking-up-census-issue-in-sindh-assembly",
        alt_source_urls=["https://www.brecorder.com/news/40374829"], issuing_authority="Government of Sindh", effective_date=None,
        document_version="No gazette copy found", amendment_history="Not established.", status=NOT_CITABLE,
        status_note="The Sindh cabinet was reported to have approved these rules in April 2021, but a later press report says they were not notified or made "
                    "public. No official gazette copy was found on 24 December 2026. Do not cite until the Labour Department confirms them."),
}


def r(act: str, section: str, heading: str, summary: str, topics: str, keywords: str = "", **over) -> dict:
    base = dict(ACTS[act])
    base.update(over)
    return dict(act_code=act, section=section, heading=heading, summary=summary, topics=topics.split(), keywords=keywords,
                last_verified_on=VERIFIED_ON, **base)


RECORDS: list[dict] = [
    r("SBLSA2015", "section 2", "Definitions", "Explains the key terms used in the Act, including advance (peshgi), bonded debt, bonded labour, bonded labourer, "
      "bonded labour system, family and nominal wages. Whether a person's situation meets these definitions is a legal question.",
      "BONDED_LABOUR DEBT", "peshgi advance definition meaning who is bonded labourer"),
    r("SBLSA2015", "section 3", "Act to override other laws", "Where another law or agreement conflicts with this Act, this Act prevails.", "BONDED_LABOUR", "override conflict contract"),
    r("SBLSA2015", "section 4", "Abolition of bonded labour system", "Ends the bonded labour system in Sindh and frees bonded labourers from any duty to give bonded labour. "
      "It also forbids giving advances under that system and forbids compelling anyone into bonded or other forced labour.",
      "BONDED_LABOUR DEBT FORCED_LABOUR", "free leave work advance peshgi forced"),
    r("SBLSA2015", "section 5", "Agreements and customs to be void", "Customs, contracts or other instruments that require a person to do bonded labour have no legal effect.",
      "BONDED_LABOUR DEBT", "signed paper thumbprint agreement contract custom void"),
    r("SBLSA2015", "section 6", "Liability to repay bonded debt extinguished", "A bonded labourer's duty to repay bonded debt ends. Recovery cases over such debt are barred, "
      "pending ones are to be dismissed, and people detained for such debt are to be released. Property taken for it is to be returned, with a 90-day period stated in "
      "the section. Whether a particular debt is a bonded debt must be decided by the proper authority.",
      "DEBT BONDED_LABOUR", "repay owe loan money cancelled recovery property"),
    r("SBLSA2015", "section 7", "Property freed from mortgage", "Property of a bonded labourer that was tied to a bonded debt is released from that charge and is to be restored.",
      "DEBT", "land animals house mortgage property"),
    r("SBLSA2015", "section 8", "Creditor not to accept payment against extinguished debt", "Makes it an offence to accept payment for a debt the Act has ended. The stated penalty is up to "
      "three years in prison, a fine of at least Rs. 25,000, or both.", "DEBT PENALTY", "taking repayment deduction creditor"),
    r("SBLSA2015", "section 9", "Authorities for implementing the Act", "Lets the Government give Deputy Commissioners the powers and duties needed to carry out the Act.",
      "AUTHORITY", "deputy commissioner DC who responsible"),
    r("SBLSA2015", "section 10", "Duties of the Deputy Commissioner", "The authorised Deputy Commissioner promotes the welfare of freed labourers and inquires into whether bonded or forced labour "
      "is being used in the area.", "AUTHORITY REHABILITATION", "deputy commissioner complaint inquiry welfare freed"),
    r("SBLSA2015", "section 11", "Punishment for enforcing bonded labour", "Compelling a person to give bonded labour carries two to five years in prison, or a fine of at least Rs. 100,000, or both.",
      "BONDED_LABOUR PENALTY FORCED_LABOUR", "punishment jail employer compel"),
    r("SBLSA2015", "section 12", "Punishment for extracting bonded labour", "Enforcing a custom, agreement or instrument that demands bonded service carries the same range of penalties as section 11. "
      "The section also provides for a daily payment to the labourer out of any fine recovered.", "BONDED_LABOUR PENALTY COMPENSATION", "punishment compensation daily"),
    r("SBLSA2015", "section 13", "Failure to restore property", "Failing to return a bonded labourer's property carries up to one year in prison, a fine of Rs. 5,000 to Rs. 10,000, or both.",
      "DEBT PENALTY", "property not returned"),
    r("SBLSA2015", "section 14", "Abetment", "A person who helps another commit an offence under the Act faces the same punishment as for the offence itself.", "PENALTY", "helper agent jamadar abet"),
    r("SBLSA2015", "section 15", "Vigilance Committees", "Provides for district committees with elected representatives, the district administration, bar associations, press, social services and the "
      "Labour Department. They advise on applying the law and help freed labourers.", "AUTHORITY REHABILITATION", "vigilance committee district help"),
    r("SBLSA2015", "section 16", "Trial of offences", "A first-class Magistrate empowered by the Government may try offences under the Act.", "PROCEDURE", "court magistrate which court trial"),
    r("SBLSA2015", "section 17", "Cognizance", "Every offence under the Act is cognizable and bailable.", "PROCEDURE", "police FIR arrest bail"),
    r("CONST", "Article 4", "Right to be dealt with according to law", "Everyone in Pakistan is entitled to the protection of law, and no harmful action may be taken against a person except as the law allows.",
      "RIGHTS", "protection of law"),
    r("CONST", "Article 9", "Security of person", "No one may lose life or liberty except in accordance with law.", "RIGHTS CONFINEMENT", "liberty freedom life"),
    r("CONST", "Article 10A", "Right to fair trial", "Fair trial and due process are guaranteed when a person's civil rights or a criminal charge are decided.", "RIGHTS PROCEDURE", "fair hearing"),
    r("CONST", "Article 11", "Slavery and forced labour prohibited", "Forbids slavery in any form, all forced labour and human trafficking. Children under fourteen may not be employed in factories, mines or "
      "other hazardous work.", "FORCED_LABOUR BONDED_LABOUR CHILD_LABOUR TRAFFICKING RIGHTS", "slavery forced labour children fundamental right"),
    r("CONST", "Article 14", "Dignity of person", "Human dignity is protected and, subject to law, so is the privacy of the home.", "RIGHTS VIOLENCE", "dignity humiliation privacy"),
    r("CONST", "Article 15", "Freedom of movement", "Every citizen may move and live anywhere in Pakistan, subject to reasonable legal restrictions in the public interest.", "RIGHTS CONFINEMENT",
      "leave move locked guard freedom movement"),
    r("CONST", "Article 25", "Equality of citizens", "All citizens are equal before law. Special provision for women and children is allowed.", "RIGHTS", "equality women discrimination"),
    r("CONST", "Article 25A", "Right to education", "The State is to provide free and compulsory education to children aged five to sixteen, as set by law.", "EDUCATION CHILD_LABOUR REHABILITATION",
      "school children education free"),
    r("CONST", "Article 199", "Jurisdiction of the High Court", "A High Court may issue certain orders, including for enforcing fundamental rights and checking whether someone is lawfully held. The court must first be "
      "satisfied that no other adequate remedy exists, and it may not act beyond what the application asks. Whether this route is open in a given case is for a qualified lawyer to decide.",
      "HIGH_COURT PROCEDURE CONFINEMENT", "high court petition writ constitutional bench habeas adequate remedy"),
    r("CONST", "Article 202A", "Constitutional Benches of High Courts", "In the 27th Amendment text, Article 199 matters are heard by Constitutional Benches of the High Court. A lawyer must confirm which bench hears a petition now.",
      "HIGH_COURT PROCEDURE", "constitutional bench high court jurisdiction"),
    r("PTPA2018", "section 3", "Trafficking in persons", "Covers recruiting, harbouring, transporting, providing or obtaining a person for compelled labour by force, fraud or coercion. Compelled labour includes debt bondage "
      "and forced labour. After the 2025 amendment the penalty is up to ten years in prison and a fine of up to Rs. 1 million, or up to fourteen years and Rs. 2 million where the victim is a child or woman. "
      "A victim's consent is not a defence.", "TRAFFICKING FORCED_LABOUR BONDED_LABOUR CHILD_LABOUR PENALTY", "trafficking debt bondage coercion recruiter"),
    r("PTPA2018", "section 4", "Aggravating circumstances", "Sets a heavier penalty, at least fourteen years in prison, where there is serious injury or death, an organised group, travel papers taken or destroyed, "
      "or a repeat offender.", "TRAFFICKING PENALTY", "injury organised group travel document"),
    r("PTPA2018", "section 6", "Victims of trafficking", "A trafficking victim is not liable for acts that were the direct result of being trafficked, and may be a witness.", "TRAFFICKING RIGHTS", "victim protection liability"),
    r("PTPA2018", "section 9", "Cognizance", "Offences under the Act are cognizable, non-compoundable and non-bailable.", "TRAFFICKING PROCEDURE", "police FIR bail settle"),
    r("PTPA2018", "section 12", "Protection of victims and witnesses", "Allows for measures such as closed hearings, restricted records, screens, video link and pseudonyms.", "TRAFFICKING PROCEDURE SAFETY",
      "witness protection private hearing"),
    r("PTPA2018", "section 13", "Compensation to victims", "On conviction the court may order compensation for the victim.", "TRAFFICKING COMPENSATION", "compensation money victim"),
    r("SPECA2017", "section 2", "Definitions", "A child is someone who has not completed the fourteenth year. An adolescent has completed the fourteenth year but not the eighteenth.", "CHILD_LABOUR", "age child adolescent"),
    r("SPECA2017", "section 3", "Prohibition of employment", "No child may work in any establishment, and no adolescent may do the hazardous work listed in the Schedule.", "CHILD_LABOUR", "children work kiln hazardous"),
    r("SPECA2017", "section 14", "Penalties", "Employing a child carries up to six months in prison, a fine of up to Rs. 50,000, or both. Penalties are higher for hazardous work. Where a child or adolescent is held in slavery, "
      "debt bondage or forced labour, the stated range is five to ten years in prison and a fine of Rs. 200,000 to Rs. 1,000,000.", "CHILD_LABOUR PENALTY BONDED_LABOUR", "punishment child bonded"),
    r("SPECA2017", "section 17", "Complaints and courts", "Any person, a police officer or a Labour Inspector may file a complaint. Trials are before the Labour Court set up under the Sindh Industrial Relations Act, 2013.",
      "CHILD_LABOUR PROCEDURE AUTHORITY", "who can complain labour court inspector"),
    r("PPC1860", "section 343", "Wrongful confinement for three or more days", "Wrongfully confining a person for three days or more is punishable with up to two years in prison, a fine, or both.", "CONFINEMENT PENALTY", "locked confined guard cannot leave"),
    r("PPC1860", "section 344", "Wrongful confinement for ten or more days", "Wrongfully confining a person for ten days or more is punishable with up to three years in prison and a fine.", "CONFINEMENT PENALTY", "locked confined guard"),
    r("PPC1860", "section 370", "Buying or disposing of a person as a slave", "Buying, selling, or keeping a person as a slave against their will is punishable with up to seven years in prison and a fine.", "TRAFFICKING FORCED_LABOUR PENALTY", "sold slave buy"),
    r("PPC1860", "section 374", "Unlawful compulsory labour", "Unlawfully compelling a person to work against their will is punishable with up to five years in prison, a fine, or both.", "FORCED_LABOUR PENALTY", "forced to work against will"),
    r("CRPC1898", "section 491", "Directions of the nature of habeas corpus", "Used to seek release of a person who is unlawfully held. High Court of Sindh orders show such applications being made before Sessions Judges as well as "
      "the High Court. The right court and procedure must be chosen by a lawyer.", "CONFINEMENT PROCEDURE", "habeas corpus release detained locked family recover sessions judge"),
    r("SPWA2015", "section 15", "Claims about wage deductions or delay", "An authority appointed by the Government hears claims about deductions from wages, delayed wages and certain unpaid dues.", "WAGES PROCEDURE AUTHORITY",
      "unpaid wages deduction late pay mazdoori claim"),
    r("SPHRA2011", "section 4", "Functions of the Sindh Human Rights Commission", "The Commission may inquire, by itself or on a petition by a victim or someone acting for them, into human rights violations or official negligence in preventing them.",
      "AUTHORITY RIGHTS", "human rights commission complaint inquiry SHRC"),
    r("SCPA2011", "general", "Child Protection Authority", "Sets up a provincial authority for children who need special protection.", "CHILD_LABOUR AUTHORITY", "child protection authority"),
    r("NADRA", "fresh registration", "First CNIC: birth certificate", "NADRA's policy treats the birth certificate as the main document for a new registration. A computerised, verified birth certificate comes from the Union Council, "
      "Municipal Committee or Cantonment.", "IDENTITY REHABILITATION", "CNIC identity card shanakhti birth certificate union council"),
    r("NADRA", "applicants without registered family", "First CNIC when parents or siblings are not registered", "News reports from October 2026 say such applicants need a verified birth certificate, two adult CNIC-holding witnesses for "
      "biometrics, and an attested form. They also report a birth-certificate waiver for some applicants until 31 December 2026. Confirm the current rule with NADRA.", "IDENTITY REHABILITATION",
      "CNIC no parents no family witness waiver", status=SECONDARY, status_note="From October 2026 news reports of NADRA guidance, not from the policy document itself. The reported waiver ends on 31 December 2026.",
      source_url="https://www.techjuice.pk/nadra-issues-guidelines-for-first-time-cnic-applicants/", alt_source_urls=["https://pakera.pk/first-cnic-at-18-parents-not-registered-nadra/"]),
    r("SBLSR2021", "whole instrument", "Rules under the 2015 Act", "Reported draft or approved rules under the 2015 Act. Their legal status could not be confirmed.", "BONDED_LABOUR AUTHORITY", "rules 2021 vigilance committee fund"),
]
