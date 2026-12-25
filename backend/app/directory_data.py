"""Real organisations, shelters, helplines and services in Sindh, copied by hand from public pages.

Every entry says where it was read and on which day. Nobody here has been contacted by this project and none of them has agreed to anything:
they all start as "Listed". An administrator changes that only after a person has really spoken to them.
"""
from datetime import date

CHECKED = date(2026, 12, 25)
ALL = ["ALL"]

# Approximate positions of the district headquarters, only used to sort offices by distance.
PLACES: dict[str, tuple[float, float]] = {
    "Badin": (24.656, 68.837), "Dadu": (26.731, 67.776), "Ghotki": (28.006, 69.316), "Hyderabad": (25.396, 68.377), "Jacobabad": (28.281, 68.438), "Jamshoro": (25.436, 68.281), "Karachi": (24.861, 67.010),
    "Kashmore": (28.244, 69.182), "Khairpur": (27.530, 68.759), "Larkana": (27.559, 68.212), "Matiari": (25.597, 68.447), "Mirpur Khas": (25.527, 69.011), "Naushahro Feroze": (26.840, 68.123),
    "Qambar Shahdadkot": (27.587, 68.001), "Sanghar": (26.047, 68.949), "Shaheed Benazirabad": (26.244, 68.410), "Shikarpur": (27.956, 68.638), "Sujawal": (24.606, 68.078), "Sukkur": (27.705, 68.857),
    "Tando Allahyar": (25.461, 68.718), "Tando Muhammad Khan": (25.124, 68.536), "Tharparkar": (24.740, 69.797), "Thatta": (24.747, 67.924), "Umerkot": (25.362, 69.736),
}

OLD = "This number was printed in a directory finished in April 2023. Call first to make sure it still works."
DIRECTORY = ("https://shirkatgah.org/wp-content/uploads/2024/02/Referral-Directory-SINDH_GAC.pdf", "Referral Directory Sindh, Shirkat Gah (information collected until April 2023)")
ENTRIES: list[dict] = []


def add(key: str, kind: str, name: str, *, district: str | None = None, office: str | None = None, address: str | None = None, phones=(), email=None, web=None, serves=None, needs=(), about="", who=None, conditions=None, hours=None,
        source: tuple[str, str], caution=None, details=None) -> None:
    ENTRIES.append(dict(seed_key=key, kind=kind, name=name, office=office, district=district, address=address, phones=list(phones), email=email, website=web, districts_served=list(serves or ([district] if district else ALL)), needs=list(needs),
                        about=about, who_for=who, conditions=conditions, hours=hours, source_url=source[0] or None, source_name=source[1], checked_on=CHECKED, caution=caution, details=details or {}))


# ------------------------------------------------------------------ organisations that work with haris and bonded labourers
HWA = ("https://hariwelfare.org/", "Hari Welfare Association website")
add("hwa", "NGO", "Hari Welfare Association", district="Shaheed Benazirabad", office="Head office, Nawabshah", address="Offices B-4, 5, 22 and 23, Wad-e-Hussain Colony, Sanghar Road, Nawabshah", phones=["+92-300-3216672", "+92-244-385300"], email="info@hariwelfare.org",
    web="https://hariwelfare.org/", serves=ALL, needs=["LEGAL", "SHELTER", "EMPLOYMENT", "FINANCIAL"], about="Works for the rights of haris (sharecroppers and farm workers) and on bonded labour in farming.", source=HWA)
add("grdo", "NGO", "Green Rural Development Organization (GRDO)", district="Hyderabad", office="Qasimabad office", address="House A-32, Gulshan-e-Habib, opposite Bank Al Habib, Main Road, Qasimabad, Hyderabad", phones=["+92-22-2651612"], web="http://www.grdo.org.pk", serves=ALL,
    needs=["LEGAL", "SHELTER", "EMPLOYMENT", "EDUCATION"], about="Formed by farm workers in 1997. Dawn newspaper has reported that it helped free bonded families and set up the village of Azad Nagar.",
    source=("https://rocketreach.co/green-rural-development-organisation-grdo-profile_b43eb8efc1eca9f6", "Business directory (RocketReach)"),
    caution="The organisation's own page could not be opened, and other pages print older addresses and numbers. Check this one before relying on it.")
add("scf-hyd", "NGO", "Sindh Community Foundation", district="Hyderabad", office="Head office", address="A-12, first floor, Happy Homes Chowk, Qasimabad, Hyderabad", phones=["0222-107676"], email="sindhfoundation@scfngo.org", web="https://www.scfngo.org/", serves=["Hyderabad", "Matiari", "Tando Muhammad Khan", "Badin", "Mirpur Khas", "Sanghar", "Sukkur", "Thatta", "Karachi"],
    needs=["EDUCATION", "HEALTHCARE", "EMPLOYMENT", "LEGAL"], about="Labour rights and literacy for women farm workers, education, health and work.", source=("https://scfngo.org/contact.html", "Sindh Community Foundation, contact page"))
add("scf-khi", "NGO", "Sindh Community Foundation", district="Karachi", office="Karachi office", address="House N-98/N-99, Block 13, Gulistan-e-Johar, Karachi", email="sindhfoundation@scfngo.org", web="https://www.scfngo.org/", needs=["EDUCATION", "HEALTHCARE", "EMPLOYMENT"],
    about="Karachi office. The website gives no separate phone number; use the Hyderabad office.", phones=["0222-107676"], source=("https://scfngo.org/contact.html", "Sindh Community Foundation, contact page"))
add("piler", "NGO", "Pakistan Institute of Labour Education and Research (PILER)", district="Karachi", office="PILER Centre", address="ST-001, Sector X, Sub-sector V, Gulshan-e-Maymar, Karachi", phones=["+92-21-36351145"], email="piler.institute@gmail.com", web="https://piler.org.pk/", serves=ALL, needs=["LEGAL", "EMPLOYMENT"],
    about="Labour rights organisation since 1982. Research, workers' education and legal support for workers.", source=("https://piler.org.pk/contact/", "PILER, contact page"))
add("trdp", "NGO", "Thardeep Rural Development Programme (TRDP)", district="Tharparkar", office="Head office, Mithi", address="Near North Colony, Mithi, Tharparkar", phones=["+92-232-261661"], email="info@thardeep.org", web="https://thardeep.org/", serves=["Tharparkar", "Umerkot", "Dadu", "Jamshoro", "Khairpur"],
    needs=["EMPLOYMENT", "FINANCIAL", "EDUCATION", "HEALTHCARE"], about="Rural development with poor families: small grants, work, education and health. Also runs a job portal.", source=("https://thardeep.org/contact-f3/", "Thardeep, contact page"),
    caution="The list of districts it serves is our own estimate. Ask the office.")

HANDS = ("https://hands.org.pk/urdu/contact-us/", "HANDS Pakistan, contact page")
HANDS_OFFICES = [
    ("Karachi", "Head office", "Plot 276, off M-9 Motorway, Gadap Road, Karachi", ["+92-21-32120400", "+92-21-111-666-333"], "info@hands.org.pk"), ("Hyderabad", "Hyderabad office", "Plot 32/23, Sadiq Livinia Scheme, bypass, Hyderabad", ["0346-8209539", "0346-8209413"], "hyderabad@hands.org.pk"),
    ("Mirpur Khas", "Mirpurkhas office", "Village Qesar Khan Rajar, near TCF School, Sindhri Road, Mirpurkhas", ["0300-3355804"], "mirpurkhas@hands.org.pk"), ("Thatta", "Thatta office", "House B-252, Makli Cooperative Housing Society, Makli", ["0298-581635", "0336-2428203"], "thatta@hands.org.pk"),
    ("Badin", "Badin office", "Hyderabad Main Road, near Abadgar Rice Mill, Badin", ["0346-8209512", "0346-8209424"], "badin@hands.org.pk"), ("Umerkot", "Umerkot office", "Vehro Sharif, Chachro bypass road, near Sooraj Park, Umerkot", ["0336-2427174"], "umerkot@hands.org.pk"),
    ("Jamshoro", "Sehwan office", "Near the bus terminal, Sehwan, District Jamshoro", ["0333-2787514"], "jamshoro@hands.org.pk"), ("Matiari", "Hala office", "Near Sukoon Hotel, Hala-Matiari bypass, Bhitshah Moree", ["0346-8209413"], "hala@hands.org.pk"),
    ("Sanghar", "Sanghar office", "Near Central Jail, Mirpurkhas Road, Sanghar", ["0333-2868768", "0345-8227107"], "sanghar@hands.org.pk"), ("Naushahro Feroze", "Moro office", "Gulshan-e-Muhammadi Town, National Highway, Moro", ["0346-8209557", "0346-8224469"], None),
    ("Dadu", "Dadu office", "Opposite Shah Petrol Pump, new DHQ Hospital Road, Dadu", ["025-4550848"], "dadu@hands.org.pk"), ("Sukkur", "Sukkur office", "B-151, Professor Society, Airport Road, Sukkur", ["071-5804685", "0346-8209596"], "sukkur@hands.org.pk"),
    ("Larkana", "Larkana office", "Bungalow 174, near 60 Foot Road, Sachal Colony, Larkana", ["0346-8209400"], "larkana@hands.org.pk"), ("Qambar Shahdadkot", "Shahdadkot office", "Dost Ali Road, near NBP, Shahdadkot", ["0346-8209400"], None),
    ("Ghotki", "Mirpur Mathelo office", "Bachal Shah Dargah, Wango Road, Mirpur Mathelo", ["0723-652125", "0346-8209557"], "ghotki@hands.org.pk"), ("Jacobabad", "Jacobabad office", "Near Qureshi CNG, Main Shikarpur Road, Jacobabad", ["0333-7545282"], "jacobabad@hands.org.pk"),
    ("Kashmore", "Kandhkot office", "Near the toll plaza, Degree College Road, Kandhkot", ["0346-8209418"], "Kandhkot@hands.org.pk"), ("Shaheed Benazirabad", "Nawabshah office", "House B-127, Jamali Colony, Society, Nawabshah", [], None),
]
for d, office, addr, ph, mail in HANDS_OFFICES:
    add(f"hands-{d.lower().replace(' ', '-')}", "NGO", "HANDS Pakistan", district=d, office=office, address=addr, phones=ph, email=mail, web="https://hands.org.pk/", needs=["HEALTHCARE", "EDUCATION", "EMPLOYMENT"], about="Health, education, livelihood and emergency work through district offices.", source=HANDS,
        caution=None if ph else "The page prints no phone number for this office. Use the head office: +92-21-32120400.")

SRSO = ("https://srso.org.pk/contact-us/", "Sindh Rural Support Organization, contact page")
SRSO_OFFICES = [
    ("Sukkur", "Head office", "SRSO Complex, Main Shikarpur Road, Sukkur", ["071-5627182"], "info@srso.org.pk"), ("Karachi", "Coordination office", "F-186/02, Block 5, Kehkashan, Clifton, Karachi", ["021-35833483"], None), ("Khairpur", "District office", "Talpur Colony, near the DHO office, Mehran University Road, Khairpur", ["0243-686111"], None),
    ("Ghotki", "District office", "Near Raja Khan House, Shanti Nagar, Rahmoonwali Road, Ghotki", ["0723-682218"], None), ("Naushahro Feroze", "District office", "Munwar Colony, near Omaz Medical Center, Naushahro Feroze", ["0242-481462"], None), ("Shikarpur", "District office", "Kehri Nawab Khan, Mukhtiarkari Road, Shikarpur", ["0726-540278"], None),
    ("Kashmore", "District office, Kandhkot", "Madras Mohalla, Kashmore Road, Kandhkot", ["0722-672093"], None), ("Larkana", "District office", "House 180, Sachal Sarmast Colony, Larkana", ["074-4752824"], None), ("Qambar Shahdadkot", "District office", "Bago Dero Road, near Shell pump, Qambar", ["074-4210955"], None),
    ("Jacobabad", "District office", "Family Line, near Maree Masjid, Shikarpur Road, Jacobabad", ["0722-652261"], None), ("Mirpur Khas", "District office", "House 16, Block C, Liaqat Town, Mirpurkhas", ["0233-862252"], None), ("Sanghar", "District office", "House 12, Zahid Town, Mirpurkhas Road, Sanghar", ["0235-582497"], None),
    ("Umerkot", "District office", "Near Asad Petroleum, Chachro Road, Umerkot", ["0238-500288"], None), ("Shaheed Benazirabad", "District office", "House 13, Housing Society, near Khair Shah Colony, Nawabshah", ["0244-381043"], None),
]
for d, office, addr, ph, mail in SRSO_OFFICES:
    add(f"srso-{d.lower().replace(' ', '-')}", "NGO", "Sindh Rural Support Organization (SRSO)", district=d, office=office, address=addr, phones=ph, email=mail, web="https://srso.org.pk/", needs=["EMPLOYMENT", "FINANCIAL"], about="Village organisations, small loans and income support for poor rural families.", source=SRSO)

# ------------------------------------------------------------------ legal aid and human rights
LAS = ("https://las.org.pk/contactus/", "Legal Aid Society, contact page")
add("las-khi", "LEGAL_AID", "Legal Aid Society", district="Karachi", office="Head office", address="Block C, first floor, FTC Building, Shahrah-e-Faisal, Karachi", phones=["0800-70806", "+92-21-35634112"], web="https://las.org.pk/", serves=ALL, needs=["LEGAL"],
    about="Free legal advice by phone and help with cases for people who cannot pay. The helpline is run together with the Government of Sindh.", hours="Helpline: day and night, free", source=LAS)
add("las-hyd", "LEGAL_AID", "Legal Aid Society", district="Hyderabad", office="Hyderabad", phones=["022-2720042", "0333-3995747"], web="https://las.org.pk/", needs=["LEGAL"], about="Hyderabad office of the free legal aid service.", source=DIRECTORY, caution=OLD)
add("las-lrk", "LEGAL_AID", "Legal Aid Society", district="Larkana", office="Larkana", phones=["074-4765029"], web="https://las.org.pk/", needs=["LEGAL"], about="Larkana office of the free legal aid service.", source=DIRECTORY, caution=OLD)
add("sbc", "LEGAL_AID", "Sindh Bar Council, Legal Aid and Human Rights Committee", district="Karachi", address="First floor, old annex building, High Court of Sindh, Karachi", phones=["021-99205893"], serves=ALL, needs=["LEGAL"], about="Legal aid for people who cannot pay a lawyer. The council also keeps the roll of advocates, so a lawyer's licence can be checked there.", source=DIRECTORY, caution=OLD)
HRCP = ("https://hrcp-web.org/hrcpweb/our-offices/", "Human Rights Commission of Pakistan, offices page")
add("hrcp-hyd", "HUMAN_RIGHTS", "Human Rights Commission of Pakistan (HRCP)", district="Hyderabad", office="Hyderabad regional office", address="Office 306, Faiza Arcade, Saddar Cantt, Hyderabad", phones=["0310-3392222", "022-2783688", "022-2720770"], email="hyderabad@hrcp-web.org", web="https://hrcp-web.org/", serves=ALL, needs=["LEGAL"],
    about="Independent organisation. Takes complaints about rights violations, including bonded labour. The first number is the complaints desk.", source=HRCP)
add("hrcp-khi", "HUMAN_RIGHTS", "Human Rights Commission of Pakistan (HRCP)", district="Karachi", office="Karachi regional office", address="Unit 8, first floor, State Life Building 5, Abdullah Haroon Road, Saddar, Karachi", phones=["0315-1116287", "021-35637131", "021-35637132"], email="karachi@hrcp-web.org", web="https://hrcp-web.org/", needs=["LEGAL"],
    about="Independent organisation. Takes complaints about rights violations. The first number is the complaints desk.", source=HRCP)
SHRC = ("https://www.shrc.org.pk/contact-us.php", "Sindh Human Rights Commission, contact page")
add("shrc-khi", "HUMAN_RIGHTS", "Sindh Human Rights Commission", district="Karachi", office="Head office", address="Rooms 408 and 414, 4th floor, Building 3 (old KDA building), Sindh Secretariat, Kamal Ataturk Road, Karachi", phones=["021-99217318", "021-99213328"], email="info@shrc.org.pk", web="https://www.shrc.org.pk/", serves=ALL, needs=["LEGAL"],
    about="Official commission of the province. It can look into human rights violations and into officials who did not act.", source=SHRC)
add("shrc-lrk", "HUMAN_RIGHTS", "Sindh Human Rights Commission", district="Larkana", office="Larkana regional office", address="Rooms 5 and 6, 3rd floor, Commissioner Office, Larkana", phones=["074-9410352"], web="https://www.shrc.org.pk/", serves=["Larkana", "Qambar Shahdadkot", "Shikarpur", "Jacobabad", "Kashmore"], needs=["LEGAL"],
    about="Regional office of the official human rights commission.", source=SHRC, caution="The list of districts is our own estimate. Any district may use the head office.")
add("hrd-sindh", "HELPLINE", "Human Rights Department helpline, Government of Sindh", district="Karachi", phones=["0800-11100", "021-99203115"], serves=ALL, needs=["LEGAL", "SHELTER"], about="Free government helpline. The directory says it also helps victims of bonded labour with rescue, court action and rehabilitation.", source=DIRECTORY, caution=OLD)
add("mohr", "HELPLINE", "Ministry of Human Rights helpline", phones=["1099"], needs=["LEGAL"], about="Free legal advice on human rights, by phone, for all of Pakistan.", source=DIRECTORY, caution=OLD)

# ------------------------------------------------------------------ danger, children, shelter
add("police", "HELPLINE", "Police emergency", phones=["15"], needs=["SHELTER"], about="For danger right now.", hours="Day and night", source=DIRECTORY)
add("rescue", "HELPLINE", "Rescue 1122", phones=["1122"], needs=["HEALTHCARE"], about="Ambulance and rescue.", hours="Day and night", source=DIRECTORY, caution="Not every district has this service yet.")
add("child-help", "HELPLINE", "Sindh child helpline", district="Karachi", phones=["021-99205892"], serves=ALL, needs=["EDUCATION", "SHELTER"], who="Children under 18", about="For children who are working, hurt or in danger.", source=DIRECTORY, caution=OLD)
add("madadgaar", "HELPLINE", "Madadgaar national helpline", phones=["1098"], needs=["SHELTER", "LEGAL"], who="Women and children", about="Advice and protection for women and children, run by Lawyers for Human Rights and Legal Aid.", source=DIRECTORY, caution=OLD)
SHELTER = "Ask first how many days a family can stay, whether children can come, and whether men and older boys must stay somewhere else."
EDHI = ("https://www.edhi.org/networks", "Edhi Foundation, contact page")
add("edhi-khi", "SHELTER", "Edhi Foundation homes", district="Karachi", office="Head office", address="Sarafa Bazar, Boulton Market, Mithadar, Karachi", phones=["115", "021-32413232"], email="info@edhi.org", web="https://www.edhi.org/", serves=ALL, needs=["SHELTER", "HEALTHCARE"], about="Homes for people with nowhere to go, ambulances and medical care.", hours="Day and night",
    conditions=SHELTER, source=EDHI)
add("edhi-skr", "SHELTER", "Edhi Foundation", district="Sukkur", office="Sukkur", phones=["115", "071-5626050"], web="https://www.edhi.org/", needs=["SHELTER", "HEALTHCARE"], about="Sukkur centre of the Edhi Foundation.", conditions=SHELTER, source=("https://www.edhi.org/sindh", "Edhi Foundation, Sindh page"))
add("panah", "SHELTER", "Panah Shelter Home", district="Karachi", address="Plot ST-6, Block 10, Federal B Area, Karachi", phones=["021-36360025"], email="panahhome@gmail.com", web="https://panahshelter.org/", serves=ALL, needs=["SHELTER", "LEGAL"], who="Women and their children", about="Safe place to stay for women, with legal and personal support.", conditions=SHELTER,
    source=("https://panahshelter.org/", "Panah Shelter Home website and public page"), caution="Two pages print this number differently. Check it with the Edhi helpline 115 or on the shelter's own page.")
add("abad", "SHELTER", "ABAD shelter home", district="Hyderabad", phones=["0310-0001515", "0335-3012121"], serves=["Hyderabad", "Jamshoro", "Matiari", "Tando Allahyar", "Tando Muhammad Khan", "Badin", "Mirpur Khas"], needs=["SHELTER"], who="Women and their children", about="Private shelter for women. The first number is its helpline.", conditions=SHELTER, source=DIRECTORY, caution=OLD)
for key, name, d, ph in (("da-hyd", "Dar-ul-Aman Hyderabad", "Hyderabad", "022-9240175"), ("sh-hyd", "Safe House Hyderabad", "Hyderabad", "0334-2889978"), ("da-lrk", "Dar-ul-Aman Larkana", "Larkana", "074-8239018"), ("sh-kmb", "Safe House Qambar", "Qambar Shahdadkot", "0336-2717441")):
    add(key, "SHELTER", name, district=d, phones=[ph], needs=["SHELTER"], who="Women and their children", about="Government shelter for women." if key.startswith("da") else "Safe house for women. Ask how it can help.", conditions=SHELTER, source=DIRECTORY, caution=OLD)
add("wpc-hyd", "HELPLINE", "Women Protection Centre Hyderabad", district="Hyderabad", phones=["022-9200877"], needs=["SHELTER", "LEGAL"], who="Women", about="Protection and advice for women, at the DIG Police office.", source=DIRECTORY, caution=OLD)
add("cpu-lrk", "GOVERNMENT_OFFICE", "Child Protection Unit Larkana", district="Larkana", phones=["0331-3447208"], needs=["EDUCATION", "SHELTER"], who="Children under 18", about="Government unit for children who are working or in danger.", source=DIRECTORY, caution=OLD)
add("burney", "SHELTER", "Sarim Burney Welfare Trust shelter", district="Karachi", phones=["021-111-955-855"], serves=ALL, needs=["SHELTER", "LEGAL"], about="Shelter and legal help.", conditions=SHELTER, source=DIRECTORY, caution=OLD)

# ------------------------------------------------------------------ work, training, money, papers
add("labour", "GOVERNMENT_OFFICE", "Labour and Human Resources Department, Government of Sindh", district="Karachi", address="Second floor, Tughlaq House, Karachi", phones=["021-99211551"], web="https://lhr.sindh.gov.pk/", serves=ALL, needs=["LEGAL", "EMPLOYMENT"], hours="9 am to 5 pm on working days", about="Enforces the labour laws of the province. The website has a complaint form.",
    source=("https://lhr.sindh.gov.pk/Directorate-functions", "Labour Department, official website"), conditions="A lawyer should advise before a complaint names an employer.")
add("sessi", "GOVERNMENT_OFFICE", "Sindh Employees' Social Security Institution (SESSI)", district="Karachi", phones=["0800-33772", "021-111-173-774", "021-99243813"], email="info@sessi.gov.pk", web="https://sessi.gov.pk/", serves=ALL, needs=["HEALTHCARE", "FINANCIAL"], about="Medical care and cash benefits for workers whose employer has registered them.",
    conditions="Only registered workers and their families are covered. Useful after the worker has a new, registered job.", source=("https://jobs.sessi.gov.pk/contact", "SESSI, official contact page"))
add("bisp", "MONEY_SUPPORT", "Benazir Income Support Programme (BISP)", phones=["0800-26477"], web="https://8171.bisp.gov.pk/", needs=["FINANCIAL"], about="Cash support for poor families. Send the CNIC number by SMS to 8171, or visit the nearest BISP office, to see whether the family is registered.",
    who="Poor families, usually through a woman with a CNIC", conditions="Needs a CNIC. The programme decides after a household survey. Registration is free: nobody may ask for money.", source=("https://which.pk/money/guides/bisp-8171/", "BISP guide, which.pk (the programme's own site is 8171.bisp.gov.pk)"))
add("bbshrrdb", "TRAINING", "Free skills courses with a monthly payment (BBSHRRDB)", district="Karachi", address="Fifth floor, State Life Building 3, Dr Ziauddin Ahmed Road, Karachi. Courses run in many districts.", phones=["021-99201005"], email="info@bbshrrdb.gos.pk", web="https://www.bbshrrdb.gos.pk/", serves=ALL, needs=["EMPLOYMENT"],
    about="The Benazir Bhutto Shaheed board of the Government of Sindh trains unemployed people in practical trades and pays a stipend during the course.", who="Unemployed people aged 18 to 35 from Sindh", conditions="Needs a valid CNIC and a Sindh domicile. Courses open at certain times of the year.", details={"age_from": 18, "age_to": 35, "needs_cnic": True},
    source=("https://www.bbshrrdb.gos.pk/", "BBSHRRDB, official website"))
add("trdp-jobs", "TRAINING", "Thardeep job portal and small business grants", district="Tharparkar", phones=["+92-232-261661"], web="https://thardeep.org/", serves=["Tharparkar", "Umerkot"], needs=["EMPLOYMENT", "FINANCIAL"], about="Lists jobs and, at times, small grants to start a business. Ask what is open now.", source=("https://thardeep.org/contact-f3/", "Thardeep, job portal contact page"))
add("akhuwat", "LOAN", "Akhuwat interest-free loans", phones=["042-111-448-464"], web="https://akhuwat.org.pk/", needs=["EMPLOYMENT", "FINANCIAL"], about="Small loans without interest to start a business. Apply only at a branch: Akhuwat gives no loans online.", who="Adults with a CNIC and a small business plan",
    conditions="Guides say two guarantors and a branch nearby are needed. For a family that has just left a debt, a new loan is a serious step: talk it over first.", details={"needs_cnic": True, "age_from": 18, "age_to": 62}, source=("https://akhuwat.org.pk/", "Akhuwat, official website"),
    caution="Many false pages offer Akhuwat loans on WhatsApp. Use only this number or a branch.")
add("nadra", "IDENTITY", "NADRA registration centre", web="https://www.nadra.gov.pk/", needs=["CNIC", "BIRTH_CERTIFICATE"], about="Makes the national identity card. Go to the nearest centre with a parent, brother or sister who has a card, if that is possible.", conditions="Ask the centre which papers it accepts when no relative has a card.",
    source=("https://www.nadra.gov.pk/assests/downloadsPdf/registration-policy-6-0-2-english.pdf", "NADRA registration policy (see the law library)"), caution="Rules change. Confirm with the centre before travelling.")
add("union-council", "IDENTITY", "Union Council, Town or Municipal Committee office", needs=["BIRTH_CERTIFICATE"], about="Gives the computerised birth certificate that NADRA and schools ask for. Go to the office of the area where the person was born or lives.", source=("https://www.nadra.gov.pk/assests/downloadsPdf/registration-policy-6-0-2-english.pdf", "NADRA registration policy (see the law library)"), caution="Ask first what proof is accepted when there is no hospital record.")
add("school", "EDUCATION", "Nearest government school", needs=["EDUCATION"], who="Children aged 5 to 16", about="The Constitution promises free education from 5 to 16 years. Ask the head teacher about joining in the middle of the year and without all papers.", source=("https://www.pakp.gov.pk/wp-content/uploads/2024/07/CoP27thA.pdf", "Constitution of Pakistan, Article 25A (see the law library)"))
add("hospital", "HEALTH", "Nearest government hospital or Basic Health Unit", needs=["HEALTHCARE"], about="Check-ups, vaccines, care in pregnancy and treatment of injuries. If someone was hurt by another person, ask a lawyer about a medico-legal report before too many days pass.", source=("", "General advice, not taken from a page"))

# ------------------------------------------------------------------ invented examples, clearly marked, so the job screens can be tried
EXAMPLES: list[dict] = [
    dict(seed_key="ex-ngo", kind="NGO", name="Demo Partner NGO (invented)", office="Example partner", district="Hyderabad", address="Example Street 1, Hyderabad", phones=["000-0000000"], districts_served=["ALL"], needs=["SHELTER", "EMPLOYMENT", "EDUCATION", "CNIC"], about="An invented partner, so the partner steps can be tried.", status="ACTIVE_PARTNER"),
    dict(seed_key="ex-job1", kind="JOB", name="Helper, paving block workshop (example)", district="Hyderabad", districts_served=["Hyderabad", "Matiari", "Jamshoro", "Tando Allahyar"], needs=["EMPLOYMENT"], phones=["000-0000000"], about="Moulding and stacking blocks. Day shift.", details={"pay": "paid every month, example", "skills": ["BRICK_KILN", "FACTORY"], "no_advance": True}),
    dict(seed_key="ex-job2", kind="JOB", name="Farm worker with a written agreement (example)", district="Mirpur Khas", districts_served=["Mirpur Khas", "Umerkot", "Sanghar", "Tando Allahyar"], needs=["EMPLOYMENT"], phones=["000-0000000"], about="Fruit picking and packing. Pay in hand each week.", details={"pay": "paid every week, example", "skills": ["FARM"], "no_advance": True}),
    dict(seed_key="ex-job3", kind="JOB", name="Stitching unit for women (example)", district="Karachi", districts_served=["Karachi", "Thatta"], needs=["EMPLOYMENT"], phones=["000-0000000"], about="Training for two months, then paid by the piece. Room for small children.", who_for="Women", details={"pay": "paid by the piece, example", "skills": ["HOUSE", "FACTORY"], "no_advance": True}),
]
for x in EXAMPLES:
    x.setdefault("source_name", "Invented example")
    x["checked_on"], x["is_synthetic"], x["is_public"] = CHECKED, True, False
