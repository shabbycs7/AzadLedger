"""The guided complaint, one simple question at a time, in English, Urdu, Sindhi and Pashto.

Every question can be skipped or answered "I don't know". Nothing here requires a CNIC, an exact date or a document.
Translations need checking by native speakers before real use (see README, Known limitations).
"""
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

T = dict[str, str]
Answers = dict[str, Any]


def t(en: str, ur: str, sd: str, ps: str) -> T:
    return {"en": en, "ur": ur, "sd": sd, "ps": ps}


YES = ("YES", t("Yes", "ہاں", "ها", "هو"))
NO = ("NO", t("No", "نہیں", "نه", "نه"))
SOMETIMES = ("SOMETIMES", t("Sometimes", "کبھی کبھی", "ڪڏهن ڪڏهن", "کله کله"))
BEFORE = ("BEFORE", t("Before", "پہلے", "اڳ ۾", "مخکې"))
AFTER = ("AFTER", t("After", "بعد میں", "پوءِ", "وروسته"))

DISTRICTS = ["Badin", "Dadu", "Ghotki", "Hyderabad", "Jacobabad", "Jamshoro", "Karachi", "Kashmore", "Khairpur", "Larkana", "Matiari",
             "Mirpur Khas", "Naushahro Feroze", "Qambar Shahdadkot", "Sanghar", "Shaheed Benazirabad", "Shikarpur", "Sujawal", "Sukkur",
             "Tando Allahyar", "Tando Muhammad Khan", "Tharparkar", "Thatta", "Umerkot"]


@dataclass(frozen=True)
class Question:
    key: str
    section: str
    kind: str  # choice | multi | amount | number | year | text | story | facts | upload | select
    text: T
    options: list[tuple[str, T]] = field(default_factory=list)
    help: T | None = None
    show_if: Callable[[Answers], bool] = lambda a: True
    summary: T | None = None  # label used in the summary the worker checks


_ALL: list[Question] = [
    Question("danger_now", "safety", "choice",
             t("Are you or your family in danger right now?", "کیا آپ یا آپ کا خاندان اس وقت خطرے میں ہے؟",
               "ڇا توهان يا توهان جو خاندان هن وقت خطري ۾ آهي؟", "ایا تاسو یا ستاسو کورنۍ اوس په خطر کې یاست؟"), [YES, NO],
             summary=t("In danger now", "اس وقت خطرہ", "هن وقت خطرو", "اوس خطر")),
    Question("safe_contact", "about", "choice",
             t("How can we contact you safely?", "ہم آپ سے محفوظ طریقے سے کیسے رابطہ کریں؟", "اسان توهان سان محفوظ طريقي سان ڪيئن رابطو ڪريون؟",
               "موږ له تاسو سره په خوندي ډول څنګه اړیکه ونیسو؟"),
             [("PHONE_CALL", t("Call me", "مجھے فون کریں", "مون کي فون ڪريو", "ما ته زنګ ووهئ")),
              ("MESSAGE_ONLY", t("Message only, no calls", "صرف پیغام، فون نہیں", "صرف پيغام، فون نه", "یوازې پیغام، زنګ نه")),
              ("DO_NOT_CONTACT", t("Do not contact me. I will check myself", "رابطہ نہ کریں، میں خود دیکھوں گا/گی", "رابطو نه ڪريو، مان پاڻ ڏسندس",
                                   "اړیکه مه نیسئ، زه به یې پخپله ګورم"))],
             summary=t("Safe contact", "محفوظ رابطہ", "محفوظ رابطو", "خوندي اړیکه")),
    Question("phone", "about", "text",
             t("What number is safe to use?", "کون سا نمبر محفوظ ہے؟", "ڪهڙو نمبر محفوظ آهي؟", "کومه شمېره خوندي ده؟"),
             show_if=lambda a: a.get("safe_contact") in ("PHONE_CALL", "MESSAGE_ONLY")),
    Question("name_choice", "about", "choice",
             t("Do you want to give a name? You do not have to.", "کیا آپ نام بتانا چاہتے ہیں؟ یہ ضروری نہیں۔",
               "ڇا توهان نالو ٻڌائڻ چاهيو ٿا؟ اهو ضروري ناهي.", "ایا غواړئ نوم ووایئ؟ دا ضروري نه ده."),
             [("NO_NAME", t("No name", "نام نہیں", "نالو نه", "نوم نه")),
              ("NICKNAME", t("Use another name", "کوئی اور نام", "ڪو ٻيو نالو", "بل نوم")),
              ("REAL_NAME", t("My real name", "میرا اصل نام", "منهنجو اصل نالو", "زما اصلي نوم"))]),
    Question("name", "about", "text",
             t("What name should we use?", "ہم کون سا نام استعمال کریں؟", "اسان ڪهڙو نالو استعمال ڪريون؟", "کوم نوم وکاروو؟"),
             show_if=lambda a: a.get("name_choice") in ("NICKNAME", "REAL_NAME")),
    Question("story", "story", "story",
             t("Tell us what happened, in your own words. You can write or speak.", "ہمیں اپنے الفاظ میں بتائیں کیا ہوا۔ آپ لکھ سکتے ہیں یا بول سکتے ہیں۔",
               "اسان کي پنهنجن لفظن ۾ ٻڌايو ته ڇا ٿيو. توهان لکي يا ڳالهائي سگهو ٿا.", "په خپلو خبرو کې راته ووایئ چې څه شوي. لیکلی یا ویلی شئ."),
             summary=t("What you told us", "آپ نے جو بتایا", "توهان جيڪو ٻڌايو", "هغه څه چې تاسو وویل")),
    Question("work_type", "work", "choice",
             t("What kind of work is it?", "یہ کس قسم کا کام ہے؟", "اهو ڪهڙي قسم جو ڪم آهي؟", "دا څه ډول کار دی؟"),
             [("BRICK_KILN", t("Brick kiln", "اینٹوں کا بھٹہ", "سرن جو بٺو", "د خښتو بټۍ")), ("FARM", t("Farm", "کھیتی باڑی", "ٻني ٻارو", "کرنه")),
              ("FACTORY", t("Factory", "فیکٹری", "ڪارخانو", "فابریکه")), ("HOUSE", t("House work", "گھریلو کام", "گهر جو ڪم", "د کور کار")),
              ("FISHING", t("Fishing", "ماہی گیری", "مڇي مارڻ", "کب نیول")), ("OTHER", t("Other", "کوئی اور", "ٻيو", "بل"))],
             summary=t("Work", "کام", "ڪم", "کار")),
    Question("district", "work", "select",
             t("Which district is it in? Do not write the exact place.", "یہ کس ضلع میں ہے؟ صحیح جگہ نہ لکھیں۔", "اهو ڪهڙي ضلعي ۾ آهي؟ صحيح جاءِ نه لکو.",
               "دا په کومه ضلع کې دی؟ کره ځای مه لیکئ."),
             [(d, t(d, d, d, d)) for d in DISTRICTS], summary=t("District", "ضلع", "ضلعو", "ضلع")),
    Question("can_leave", "work", "choice",
             t("Can you leave the workplace when you want?", "کیا آپ جب چاہیں کام کی جگہ سے جا سکتے ہیں؟", "ڇا توهان جڏهن چاهيو ڪم جي جاءِ تان وڃي سگهو ٿا؟",
               "ایا کله چې وغواړئ د کار له ځایه تللی شئ؟"), [YES, NO, SOMETIMES],
             summary=t("Free to leave", "جانے کی آزادی", "وڃڻ جي آزادي", "د تلو آزادي")),
    Question("threats", "work", "choice",
             t("Has anyone hurt you or threatened you?", "کیا کسی نے آپ کو مارا یا دھمکی دی؟", "ڇا ڪنهن توهان کي ماريو يا ڌمڪي ڏني؟",
               "ایا چا تاسو وهلي یا ګواښلي یاست؟"), [YES, NO],
             summary=t("Hurt or threatened", "تشدد یا دھمکی", "تشدد يا ڌمڪي", "وهل یا ګواښ")),
    Question("documents_held", "work", "choice",
             t("Is the employer keeping your CNIC or papers?", "کیا مالک نے آپ کا شناختی کارڈ یا کاغذات رکھے ہیں؟",
               "ڇا مالڪ توهان جو شناختي ڪارڊ يا ڪاغذ رکيا آهن؟", "ایا مالک ستاسو شناختي کارډ یا کاغذونه ساتلي دي؟"), [YES, NO],
             summary=t("Papers kept by employer", "کاغذات مالک کے پاس", "ڪاغذ مالڪ وٽ", "کاغذونه له مالک سره")),
    Question("children_work", "work", "choice",
             t("Do children under 14 work there too?", "کیا 14 سال سے کم عمر بچے بھی وہاں کام کرتے ہیں؟", "ڇا 14 سالن کان ننڍا ٻار به اتي ڪم ڪن ٿا؟",
               "ایا له ۱۴ کلونو کم عمره ماشومان هم هلته کار کوي؟"), [YES, NO],
             summary=t("Children under 14 working", "14 سال سے کم بچوں کا کام", "14 سالن کان ننڍن ٻارن جو ڪم", "له ۱۴ کم ماشومانو کار")),
    Question("family_size", "work", "number",
             t("How many people from your family are there?", "آپ کے خاندان کے کتنے لوگ وہاں ہیں؟", "توهان جي خاندان جا ڪيترا ماڻهو اتي آهن؟",
               "ستاسو د کورنۍ څو کسان هلته دي؟"), summary=t("Family members there", "خاندان کے افراد", "خاندان جا فرد", "د کورنۍ غړي")),
    Question("advance_taken", "money", "choice",
             t("Did you or your family take an advance (peshgi)?", "کیا آپ نے یا خاندان نے پیشگی لی تھی؟", "ڇا توهان يا خاندان پيشگي ورتي هئي؟",
               "ایا تاسو یا کورنۍ پېشګي اخیستې وه؟"), [YES, NO], summary=t("Advance taken", "پیشگی لی", "پيشگي ورتي", "پېشګي اخیستې")),
    Question("advance_amount", "money", "amount",
             t("How much was the advance?", "پیشگی کتنی تھی؟", "پيشگي ڪيتري هئي؟", "پېشګي څومره وه؟"),
             show_if=lambda a: a.get("advance_taken") != "NO", summary=t("Advance amount", "پیشگی کی رقم", "پيشگي جي رقم", "د پېشګي اندازه")),
    Question("balance_claimed", "money", "amount",
             t("How much do they say you owe now?", "وہ کہتے ہیں اب آپ پر کتنا قرض ہے؟", "هو چون ٿا ته هاڻي توهان تي ڪيترو قرض آهي؟",
               "هغوی وایي اوس څومره پوروړی یاست؟"), summary=t("Debt they claim now", "وہ جو قرض بتاتے ہیں", "هو جيڪو قرض ٻڌائين ٿا", "هغه پور چې دوی یې وایي")),
    Question("wage_amount", "money", "amount",
             t("How much are you paid?", "آپ کو کتنی مزدوری ملتی ہے؟", "توهان کي ڪيتري مزدوري ملي ٿي؟", "څومره مزدوري درکول کېږي؟"),
             summary=t("Pay", "مزدوری", "مزدوري", "مزدوري")),
    Question("wage_unit", "money", "choice",
             t("Is that for one day, one week or one month?", "یہ ایک دن، ہفتے یا مہینے کی ہے؟", "اها هڪ ڏينهن، هفتي يا مهيني جي آهي؟", "دا د یوې ورځې، اونۍ یا میاشتې ده؟"),
             [("DAY", t("Day", "دن", "ڏينهن", "ورځ")), ("WEEK", t("Week", "ہفتہ", "هفتو", "اونۍ")), ("MONTH", t("Month", "مہینہ", "مهينو", "میاشت")),
              ("1000_BRICKS", t("1,000 bricks", "ہزار اینٹیں", "هزار سرون", "زر خښتې")), ("SEASON", t("Crop season", "فصل", "فصل", "فصل"))],
             show_if=lambda a: a.get("wage_amount") is not None, summary=t("Pay period", "مدت", "مدت", "موده")),
    Question("wages_withheld", "money", "choice",
             t("Do they cut or hold back your pay?", "کیا وہ آپ کی مزدوری کاٹتے یا روکتے ہیں؟", "ڇا هو توهان جي مزدوري ڪٽين يا روڪين ٿا؟",
               "ایا هغوی ستاسو مزدوري کموي یا بندوي؟"), [YES, NO], summary=t("Pay cut or held back", "مزدوری کٹنا یا رکنا", "مزدوري ڪٽجڻ يا روڪجڻ", "د مزدورۍ کمول یا بندول")),
    Question("current_age", "time", "number",
             t("About how old are you now?", "اب آپ کی عمر تقریباً کتنی ہے؟", "هاڻي توهان جي عمر لڳ ڀڳ ڪيتري آهي؟", "اوس مو عمر نږدې څومره ده؟"),
             summary=t("Age now, about", "اب عمر تقریباً", "هاڻي عمر لڳ ڀڳ", "اوس عمر نږدې")),
    Question("start_age", "time", "number",
             t("About how old were you when you started this work?", "جب یہ کام شروع کیا تو آپ کی عمر تقریباً کتنی تھی؟",
               "جڏهن هي ڪم شروع ڪيو ته توهان جي عمر لڳ ڀڳ ڪيتري هئي؟", "کله مو چې دا کار پیل کړ، عمر مو نږدې څومره وه؟"),
             summary=t("Age when work began, about", "کام شروع کرتے وقت عمر", "ڪم شروع ڪرڻ وقت عمر", "د کار د پیل عمر")),
    Question("start_year", "time", "year",
             t("Do you remember about which year you started?", "کیا آپ کو یاد ہے تقریباً کس سال شروع کیا؟", "ڇا توهان کي ياد آهي لڳ ڀڳ ڪهڙي سال شروع ڪيو؟",
               "ایا یاد مو دي چې نږدې په کوم کال مو پیل کړ؟"), summary=t("Year work began, about", "کام شروع ہونے کا سال", "ڪم شروع ٿيڻ جو سال", "د کار د پیل کال")),
    Question("start_vs_marriage", "time", "choice",
             t("Did you start before or after your marriage?", "شادی سے پہلے شروع کیا یا بعد میں؟", "شاديءَ کان اڳ شروع ڪيو يا پوءِ؟", "له واده مخکې مو پیل کړ که وروسته؟"),
             [BEFORE, AFTER, ("NOT_MARRIED", t("Not married", "شادی نہیں ہوئی", "شادي نه ٿي", "واده مې نه دی کړی"))],
             summary=t("Compared with marriage", "شادی کے لحاظ سے", "شاديءَ جي لحاظ کان", "د واده په پرتله")),
    Question("marriage_years_ago", "time", "number",
             t("About how many years ago did you marry?", "شادی کو تقریباً کتنے سال ہوئے؟", "شاديءَ کي لڳ ڀڳ ڪيترا سال ٿيا؟", "له واده مو نږدې څو کاله کېږي؟"),
             show_if=lambda a: a.get("start_vs_marriage") in ("BEFORE", "AFTER"), summary=t("Years since marriage, about", "شادی کو سال", "شاديءَ کي سال", "له واده کلونه")),
    Question("start_vs_first_child", "time", "choice",
             t("Was it before or after your first child was born?", "پہلے بچے کی پیدائش سے پہلے یا بعد؟", "پهرين ٻار جي ڄمڻ کان اڳ يا پوءِ؟", "د لومړي ماشوم له زېږېدو مخکې که وروسته؟"),
             [BEFORE, AFTER, ("NO_CHILDREN", t("No children", "بچے نہیں", "ٻار ناهن", "ماشومان نه لرم"))],
             summary=t("Compared with first child", "پہلے بچے کے لحاظ سے", "پهرين ٻار جي لحاظ کان", "د لومړي ماشوم په پرتله")),
    Question("first_child_age", "time", "number",
             t("About how old is your first child now?", "پہلا بچہ اب تقریباً کتنے سال کا ہے؟", "پهريون ٻار هاڻي لڳ ڀڳ ڪيترن سالن جو آهي؟", "لومړی ماشوم مو اوس نږدې د څو کالو دی؟"),
             show_if=lambda a: a.get("start_vs_first_child") in ("BEFORE", "AFTER"), summary=t("First child's age, about", "پہلے بچے کی عمر", "پهرين ٻار جي عمر", "د لومړي ماشوم عمر")),
    Question("start_vs_flood", "time", "choice",
             t("Was it before or after the big floods of 2010?", "2010 کے بڑے سیلاب سے پہلے یا بعد؟", "2010 جي وڏي ٻوڏ کان اڳ يا پوءِ؟", "د ۲۰۱۰ له لوی سېلاب مخکې که وروسته؟"),
             [BEFORE, AFTER], summary=t("Compared with 2010 floods", "2010 کے سیلاب کے لحاظ سے", "2010 جي ٻوڏ جي لحاظ کان", "د ۲۰۱۰ سېلاب په پرتله")),
    Question("family_before", "time", "choice",
             t("Did your family work there before you?", "کیا آپ سے پہلے خاندان وہاں کام کرتا تھا؟", "ڇا توهان کان اڳ خاندان اتي ڪم ڪندو هو؟", "ایا له تاسو مخکې کورنۍ هلته کار کاوه؟"),
             [YES, NO], summary=t("Family worked there before", "خاندان پہلے سے وہاں", "خاندان اڳ ۾ اتي", "کورنۍ مخکې هلته")),
    Question("stopped_returned", "time", "choice",
             t("Did you ever stop and then go back?", "کیا کبھی کام چھوڑ کر واپس گئے؟", "ڇا ڪڏهن ڪم ڇڏي واپس ويا؟", "ایا کله مو کار پرېښی او بېرته تللي یاست؟"),
             [YES, NO], summary=t("Stopped and returned", "چھوڑ کر واپس آئے", "ڇڏي واپس آيا", "پرېښودل او بېرته راتلل")),
    Question("evidence", "proof", "upload",
             t("Do you have a photo of a record, receipt or ledger? It is fine if you do not.", "کیا آپ کے پاس کھاتے، رسید یا ریکارڈ کی تصویر ہے؟ نہ ہو تو کوئی بات نہیں۔",
               "ڇا توهان وٽ کاتي، رسيد يا رڪارڊ جي تصوير آهي؟ نه هجي ته ڪا ڳالهه ناهي.", "ایا د کھاتې، رسید یا ریکارډ عکس لرئ؟ که یې نه لرئ خیر دی.")),
    Question("has_cnic", "help", "choice",
             t("Do you have a CNIC? You can get help without one.", "کیا آپ کے پاس شناختی کارڈ ہے؟ اس کے بغیر بھی مدد ملے گی۔",
               "ڇا توهان وٽ شناختي ڪارڊ آهي؟ ان کان سواءِ به مدد ملندي.", "ایا شناختي کارډ لرئ؟ پرته له هغې هم مرسته کېږي."),
             [YES, NO, ("OTHER_PAPERS", t("I have other papers", "دوسرے کاغذات ہیں", "ٻيا ڪاغذ آهن", "نور کاغذونه لرم"))],
             summary=t("CNIC", "شناختی کارڈ", "شناختي ڪارڊ", "شناختي کارډ")),
    Question("needs", "help", "multi",
             t("What help do you need? Choose all that you want.", "آپ کو کس مدد کی ضرورت ہے؟ جو چاہیں چنیں۔", "توهان کي ڪهڙي مدد گهرجي؟ جيڪي چاهيو چونڊيو.",
               "کومې مرستې ته اړتیا لرئ؟ ټول هغه وټاکئ چې غواړئ."),
             [("LEGAL", t("A lawyer", "وکیل", "وڪيل", "وکیل")), ("CNIC", t("CNIC", "شناختی کارڈ", "شناختي ڪارڊ", "شناختي کارډ")),
              ("BIRTH_CERTIFICATE", t("Birth certificate", "پیدائش کا سرٹیفکیٹ", "ڄم جو سرٽيفڪيٽ", "د زېږېدو سند")),
              ("HEALTHCARE", t("Doctor", "ڈاکٹر", "ڊاڪٽر", "ډاکټر")), ("EDUCATION", t("School for children", "بچوں کا اسکول", "ٻارن جو اسڪول", "د ماشومانو ښوونځی")),
              ("SHELTER", t("Safe place to stay", "رہنے کی محفوظ جگہ", "رهڻ جي محفوظ جاءِ", "د اوسېدو خوندي ځای")), ("FINANCIAL", t("Money for basic needs", "ضروری خرچ", "ضروري خرچ", "د اړتیا لګښت")),
              ("EMPLOYMENT", t("Another job", "کوئی اور کام", "ٻيو ڪم", "بل کار"))],
             summary=t("Help wanted", "مطلوبہ مدد", "گهربل مدد", "غوښتل شوې مرسته")),
    Question("consent_legal", "about", "choice",
             t("May we show your case to our lawyers?", "کیا ہم آپ کا کیس اپنے وکیلوں کو دکھا سکتے ہیں؟", "ڇا اسان توهان جو ڪيس پنهنجن وڪيلن کي ڏيکاري سگهون ٿا؟",
               "ایا ستاسو قضیه خپلو وکیلانو ته ښودلی شو؟"), [YES, NO],
             help=t("Nothing goes to a court, an office or your employer unless you agree again later.", "آپ کی دوبارہ اجازت کے بغیر کچھ بھی عدالت، دفتر یا مالک کو نہیں جائے گا۔",
                    "توهان جي ٻيهر اجازت کان سواءِ ڪجهه به عدالت، آفيس يا مالڪ ڏانهن نه ويندو.", "ستاسو له بیا اجازې پرته هېڅ شی محکمې، دفتر یا مالک ته نه ځي."),
             summary=t("Lawyers may see the case", "وکیل کیس دیکھ سکتے ہیں", "وڪيل ڪيس ڏسي سگهن ٿا", "وکیلان قضیه لیدلی شي")),
    Question("consent_identity", "about", "choice",
             t("May the lawyer also see your name and number?", "کیا وکیل آپ کا نام اور نمبر بھی دیکھ سکتا ہے؟", "ڇا وڪيل توهان جو نالو ۽ نمبر به ڏسي سگهي ٿو؟",
               "ایا وکیل ستاسو نوم او شمېره هم لیدلی شي؟"), [YES, NO], show_if=lambda a: a.get("consent_legal") == "YES",
             summary=t("Lawyer may see name", "وکیل نام دیکھ سکتا ہے", "وڪيل نالو ڏسي سگهي ٿو", "وکیل نوم لیدلی شي")),
    # --- follow-up questions: asked only when an earlier answer makes them useful
    Question("story_facts", "story", "facts",
             t("This is what I understood. Is it right?", "میں یہ سمجھا ہوں۔ کیا یہ درست ہے؟", "مان هي سمجهيو آهي. ڇا اهو صحيح آهي؟", "ما داسې وپوهېدل. ایا دا سمه ده؟"),
             help=t("These come only from your own words.", "یہ صرف آپ کے اپنے الفاظ سے ہے۔", "هي رڳو توهان جي پنهنجن لفظن مان آهي.", "دا یوازې ستاسو له خپلو خبرو څخه دي.")),
    Question("leave_consequence", "work", "multi",
             t("What happens if you try to leave?", "اگر آپ جانے کی کوشش کریں تو کیا ہوتا ہے؟", "جيڪڏهن توهان وڃڻ جي ڪوشش ڪريو ته ڇا ٿئي ٿو؟", "که د تلو هڅه وکړئ څه کېږي؟"),
             [("GUARDS", t("Someone stops us", "کوئی روکتا ہے", "ڪو روڪي ٿو", "څوک مو درووي")), ("THREATS", t("They threaten us", "دھمکی دیتے ہیں", "ڌمڪي ڏين ٿا", "ګواښ کوي")),
              ("VIOLENCE", t("They beat us", "مارتے ہیں", "مارين ٿا", "وهل کوي")), ("DEBT_FIRST", t("They say pay the debt first", "کہتے ہیں پہلے قرض دو", "چون ٿا پهرين قرض ڏيو", "وایي لومړی پور ورکړئ")),
              ("FAMILY_KEPT", t("They keep my family", "خاندان کو روک لیتے ہیں", "خاندان کي روڪي ڇڏين ٿا", "کورنۍ مې ساتي")), ("POLICE_CASE", t("They threaten a police case", "پولیس کیس کی دھمکی", "پوليس ڪيس جي ڌمڪي", "د پولیسو د قضیې ګواښ"))],
             show_if=lambda a: a.get("can_leave") in ("NO", "SOMETIMES"), summary=t("If you try to leave", "جانے کی کوشش پر", "وڃڻ جي ڪوشش تي", "د تلو د هڅې پر مهال")),
    Question("threat_when", "work", "choice",
             t("When did it last happen?", "آخری بار یہ کب ہوا؟", "آخري ڀيرو اهو ڪڏهن ٿيو؟", "وروستی ځل دا کله وشول؟"),
             [("THIS_WEEK", t("This week", "اس ہفتے", "هن هفتي", "دا اونۍ")), ("THIS_MONTH", t("This month", "اس مہینے", "هن مهيني", "دا میاشت")),
              ("THIS_YEAR", t("This year", "اس سال", "هن سال", "سږکال")), ("LONGER", t("Longer ago", "بہت پہلے", "گهڻو اڳ", "ډېر پخوا"))],
             show_if=lambda a: a.get("threats") == "YES", summary=t("Last time it happened", "آخری بار", "آخري ڀيرو", "وروستی ځل")),
    Question("documents_which", "work", "multi",
             t("Which papers are they keeping?", "کون سے کاغذات ان کے پاس ہیں؟", "ڪهڙا ڪاغذ انهن وٽ آهن؟", "کوم کاغذونه له هغوی سره دي؟"),
             [("CNIC", t("CNIC", "شناختی کارڈ", "شناختي ڪارڊ", "شناختي کارډ")), ("BIRTH", t("Birth papers", "پیدائش کے کاغذات", "ڄم جا ڪاغذ", "د زېږېدو کاغذونه")),
              ("AGREEMENT", t("A paper I put my thumb on", "وہ کاغذ جس پر انگوٹھا لگایا", "اهو ڪاغذ جنهن تي آڱوٺو هنيو", "هغه کاغذ چې ګوته مې پرې لګولې")), ("OTHER", t("Something else", "کچھ اور", "ڪجهه ٻيو", "بل شی"))],
             show_if=lambda a: a.get("documents_held") == "YES", summary=t("Papers they keep", "ان کے پاس کاغذات", "انهن وٽ ڪاغذ", "له هغوی سره کاغذونه")),
    Question("children_count", "work", "number",
             t("How many children under 14 work there?", "14 سال سے کم عمر کے کتنے بچے وہاں کام کرتے ہیں؟", "14 سالن کان ننڍا ڪيترا ٻار اتي ڪم ڪن ٿا؟", "له ۱۴ کلونو کم عمره څو ماشومان هلته کار کوي؟"),
             show_if=lambda a: a.get("children_work") == "YES", summary=t("Number of children working", "کام کرنے والے بچے", "ڪم ڪندڙ ٻار", "کار کوونکي ماشومان")),
    Question("withheld_amount", "money", "amount",
             t("About how much do they cut in one month?", "ایک مہینے میں تقریباً کتنے پیسے کاٹتے ہیں؟", "هڪ مهيني ۾ لڳ ڀڳ ڪيترا پئسا ڪٽين ٿا؟", "په یوه میاشت کې نږدې څومره پیسې کموي؟"),
             show_if=lambda a: a.get("wages_withheld") == "YES", summary=t("Cut each month, about", "ہر مہینے کٹوتی تقریباً", "هر مهيني ڪٽوتي لڳ ڀڳ", "هره میاشت کمښت نږدې")),
    Question("advance_at_start", "time", "choice",
             t("Do you remember receiving an advance when you started?", "کیا آپ کو یاد ہے کہ کام شروع کرتے وقت پیشگی ملی تھی؟", "ڇا توهان کي ياد آهي ته ڪم شروع ڪرڻ وقت پيشگي ملي هئي؟", "ایا یاد مو دي چې د کار د پیل پر مهال مو پېشګي اخیستې وه؟"),
             [YES, ("LATER", t("It came later", "بعد میں ملی", "پوءِ ملي", "وروسته راکړل شوه")), NO],
             show_if=lambda a: a.get("advance_taken") != "NO", summary=t("Advance when work began", "شروع میں پیشگی", "شروع ۾ پيشگي", "په پیل کې پېشګي")),
    Question("start_vs_flood22", "time", "choice",
             t("Was it before or after the big floods of 2022?", "2022 کے بڑے سیلاب سے پہلے یا بعد؟", "2022 جي وڏي ٻوڏ کان اڳ يا پوءِ؟", "د ۲۰۲۲ له لوی سېلاب مخکې که وروسته؟"),
             [BEFORE, AFTER], show_if=lambda a: a.get("start_vs_flood") == "AFTER" and not a.get("start_year"),
             summary=t("Compared with 2022 floods", "2022 کے سیلاب کے لحاظ سے", "2022 جي ٻوڏ جي لحاظ کان", "د ۲۰۲۲ سېلاب په پرتله")),
    Question("family_who", "time", "multi",
             t("Who in your family worked there first?", "خاندان میں سب سے پہلے کس نے وہاں کام کیا؟", "خاندان ۾ سڀ کان پهرين ڪنهن اتي ڪم ڪيو؟", "په کورنۍ کې لومړی چا هلته کار کاوه؟"),
             [("PARENT", t("Father or mother", "والد یا والدہ", "پيءُ يا ماءُ", "پلار یا مور")), ("GRANDPARENT", t("Grandparent", "دادا، دادی، نانا یا نانی", "ڏاڏو، ڏاڏي، نانو يا ناني", "نیکه یا انا")),
              ("SPOUSE", t("Husband or wife", "شوہر یا بیوی", "مڙس يا زال", "مېړه یا ښځه")), ("SIBLING", t("Brother or sister", "بھائی یا بہن", "ڀاءُ يا ڀيڻ", "ورور یا خور")), ("OTHER", t("Someone else", "کوئی اور", "ڪو ٻيو", "بل څوک"))],
             show_if=lambda a: a.get("family_before") == "YES", summary=t("Family member there first", "پہلے کام کرنے والا", "پهريان ڪم ڪندڙ", "لومړی کار کوونکی")),
    Question("family_since", "time", "year",
             t("Since about which year did they work there?", "وہ تقریباً کس سال سے وہاں کام کرتے تھے؟", "هو لڳ ڀڳ ڪهڙي سال کان اتي ڪم ڪندا هئا؟", "هغوی نږدې له کوم کال راهیسې هلته کار کاوه؟"),
             show_if=lambda a: a.get("family_before") == "YES", summary=t("Family there since, about", "خاندان وہاں کب سے", "خاندان اتي ڪڏهن کان", "کورنۍ له کله راهیسې")),
    Question("stopped_year", "time", "year",
             t("About which year did you stop?", "آپ نے تقریباً کس سال کام چھوڑا؟", "توهان لڳ ڀڳ ڪهڙي سال ڪم ڇڏيو؟", "نږدې په کوم کال مو کار پرېښود؟"),
             show_if=lambda a: a.get("stopped_returned") == "YES", summary=t("Year you stopped, about", "کام چھوڑنے کا سال", "ڪم ڇڏڻ جو سال", "د پرېښودو کال")),
    Question("returned_year", "time", "year",
             t("About which year did you go back?", "تقریباً کس سال واپس گئے؟", "لڳ ڀڳ ڪهڙي سال واپس ويا؟", "نږدې په کوم کال بېرته لاړئ؟"),
             show_if=lambda a: a.get("stopped_returned") == "YES", summary=t("Year you went back, about", "واپسی کا سال", "واپسيءَ جو سال", "د بېرته تلو کال")),
    Question("others_remember", "time", "choice",
             t("Does someone else remember which year you started?", "کیا کسی اور کو یاد ہے کہ آپ نے کس سال شروع کیا؟", "ڇا ڪنهن ٻئي کي ياد آهي ته توهان ڪهڙي سال شروع ڪيو؟", "ایا بل چا ته یاد دي چې تاسو په کوم کال پیل کړ؟"),
             [("FAMILY", t("Yes, someone in my family", "ہاں، خاندان میں کسی کو", "ها، خاندان ۾ ڪنهن کي", "هو، زما په کورنۍ کې")), ("CO_WORKER", t("Yes, someone who worked with me", "ہاں، ساتھ کام کرنے والے کو", "ها، گڏ ڪم ڪندڙ کي", "هو، له ما سره کار کوونکي ته")), NO],
             help=t("Ask only if it is safe. We will not contact them without your permission.", "صرف اس صورت میں پوچھیں جب محفوظ ہو۔ ہم آپ کی اجازت کے بغیر ان سے رابطہ نہیں کریں گے۔",
                    "رڳو تڏهن پڇو جڏهن محفوظ هجي. اسان توهان جي اجازت کان سواءِ انهن سان رابطو نه ڪنداسين.", "یوازې هغه وخت وپوښتئ چې خوندي وي. موږ به ستاسو له اجازې پرته ورسره اړیکه ونه نیسو."),
             summary=t("Someone else remembers", "کسی اور کو یاد ہے", "ڪنهن ٻئي کي ياد آهي", "بل چا ته یاد دي")),
    Question("others_year", "time", "year",
             t("Which year do they say?", "وہ کون سا سال بتاتے ہیں؟", "هو ڪهڙو سال ٻڌائين ٿا؟", "هغوی کوم کال وایي؟"),
             show_if=lambda a: a.get("others_remember") in ("FAMILY", "CO_WORKER"), summary=t("Year they remember", "ان کا بتایا سال", "انهن جو ٻڌايل سال", "د هغوی ویلی کال")),
    Question("ngo_before", "time", "choice",
             t("Did you ask any organisation for help before?", "کیا آپ نے پہلے کسی ادارے سے مدد مانگی؟", "ڇا توهان اڳ ۾ ڪنهن اداري کان مدد گهري؟", "ایا مخکې مو له کومې ادارې مرسته غوښتې؟"),
             [YES, NO], summary=t("Asked for help before", "پہلے مدد مانگی", "اڳ ۾ مدد گهري", "مخکې مرسته غوښتې")),
    Question("ngo_year", "time", "year",
             t("About which year was that?", "یہ تقریباً کس سال کی بات ہے؟", "اها لڳ ڀڳ ڪهڙي سال جي ڳالهه آهي؟", "دا نږدې په کوم کال کې وه؟"),
             help=t("They may have an old record that helps.", "ان کے پاس پرانا ریکارڈ ہو سکتا ہے جو مدد کرے۔", "انهن وٽ پراڻو رڪارڊ ٿي سگهي ٿو جيڪو مدد ڪري.", "ښايي زوړ ریکارډ ولري چې مرسته وکړي."),
             show_if=lambda a: a.get("ngo_before") == "YES", summary=t("Year you asked for help", "مدد مانگنے کا سال", "مدد گهرڻ جو سال", "د مرستې غوښتلو کال")),
]
BY_KEY = {q.key: q for q in _ALL}

# Four steps the worker sees. Each belongs to one agent.
STEPS: list[tuple[str, str, list[str]]] = [
    ("story", "INTAKE", ["danger_now", "story", "story_facts", "work_type", "district", "can_leave", "leave_consequence", "threats", "threat_when", "documents_held", "documents_which",
                         "children_work", "children_count", "family_size", "advance_taken", "advance_amount", "balance_claimed", "wage_amount", "wage_unit", "wages_withheld", "withheld_amount"]),
    ("history", "EMPLOYMENT", ["start_year", "start_age", "current_age", "advance_at_start", "start_vs_marriage", "marriage_years_ago", "start_vs_first_child", "first_child_age", "start_vs_flood", "start_vs_flood22",
                               "family_before", "family_who", "family_since", "stopped_returned", "stopped_year", "returned_year", "others_remember", "others_year", "ngo_before", "ngo_year"]),
    ("papers", "EVIDENCE", ["evidence"]),
    ("send", "INTAKE", ["needs", "has_cnic", "safe_contact", "phone", "name_choice", "name", "consent_legal", "consent_identity"]),
]
QUESTIONS: list[Question] = [BY_KEY[k] for _, _, keys in STEPS for k in keys]
STEP_OF = {k: n for n, (_, _, keys) in enumerate(STEPS, start=1) for k in keys}
assert len(QUESTIONS) == len(_ALL), "every question belongs to exactly one step"
DONT_KNOW = t("I don't know", "معلوم نہیں", "خبر ناهي", "نه پوهېږم")


def option_label(q: Question, code: str, lang: str) -> str:
    return next((lab[lang] for c, lab in q.options if c == code), code)


def visible(q: Question, answers: Answers) -> bool:
    return bool(q.show_if(answers))


def in_order(answers: Answers) -> list[Question]:
    """Someone in danger is asked how to be reached straight away, not at the end."""
    if answers.get("danger_now") != "YES":
        return QUESTIONS
    first = ["danger_now", "safe_contact", "phone"]
    return [BY_KEY[k] for k in first] + [q for q in QUESTIONS if q.key not in first]
