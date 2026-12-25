"""Sentences shown to workers by the Intake, Work History and Evidence agents, in four languages.

They are fixed templates filled with the worker's own answers, so nothing can be made up. Native speakers still need to check the translations.
"""
from .questions import t

P: dict[str, dict[str, str]] = {
    # ---- readable summary (Intake Agent)
    "danger": t("You are in danger now.", "آپ اس وقت خطرے میں ہیں۔", "توهان هن وقت خطري ۾ آهيو.", "تاسو اوس په خطر کې یاست."),
    "work_in": t("Your work is: {work}, in {district} district.", "آپ کا کام: {work}، ضلع {district}۔", "توهان جو ڪم: {work}، ضلعو {district}.", "ستاسو کار: {work}، ضلع {district}."),
    "work": t("Your work is: {work}.", "آپ کا کام: {work}۔", "توهان جو ڪم: {work}.", "ستاسو کار: {work}."),
    "district": t("It is in {district} district.", "یہ ضلع {district} میں ہے۔", "اهو ضلعي {district} ۾ آهي.", "دا په {district} ضلع کې دی."),
    "began": t("Work began {when}.", "کام شروع ہوا: {when}۔", "ڪم شروع ٿيو: {when}.", "کار پیل شو: {when}."),
    "advance": t("An advance of {x} was taken.", "{x} پیشگی لی گئی۔", "{x} پيشگي ورتي وئي.", "{x} پېشګي واخیستل شوه."),
    "advance_unknown": t("An advance was taken. The amount is not known.", "پیشگی لی گئی۔ رقم معلوم نہیں۔", "پيشگي ورتي وئي. رقم جي خبر ناهي.", "پېشګي واخیستل شوه. اندازه یې معلومه نه ده."),
    "no_advance": t("No advance was taken.", "کوئی پیشگی نہیں لی گئی۔", "ڪا به پيشگي نه ورتي وئي.", "پېشګي نه ده اخیستل شوې."),
    "balance": t("They say the debt is now {x}.", "وہ کہتے ہیں اب قرض {x} ہے۔", "هو چون ٿا ته هاڻي قرض {x} آهي.", "هغوی وایي چې پور اوس {x} دی."),
    "wage": t("The pay is {x} for one {unit}.", "مزدوری {x} ہے ({unit})۔", "مزدوري {x} آهي ({unit}).", "مزدوري {x} ده ({unit})."),
    "wage_only": t("The pay is {x}.", "مزدوری {x} ہے۔", "مزدوري {x} آهي.", "مزدوري {x} ده."),
    "withheld": t("They cut or hold back the pay.", "وہ مزدوری کاٹتے یا روکتے ہیں۔", "هو مزدوري ڪٽين يا روڪين ٿا.", "هغوی مزدوري کموي یا بندوي."),
    "withheld_x": t("About {x} is cut each month.", "ہر مہینے تقریباً {x} کٹتے ہیں۔", "هر مهيني لڳ ڀڳ {x} ڪٽجن ٿا.", "هره میاشت نږدې {x} کمېږي."),
    "cannot_leave": t("You cannot leave when you want.", "آپ اپنی مرضی سے وہاں سے نہیں جا سکتے۔", "توهان پنهنجي مرضيءَ سان اتان نٿا وڃي سگهو.", "تاسو په خپله خوښه له هغه ځایه نه شئ تللی."),
    "sometimes_leave": t("You can leave only sometimes.", "آپ صرف کبھی کبھی جا سکتے ہیں۔", "توهان رڳو ڪڏهن ڪڏهن وڃي سگهو ٿا.", "تاسو یوازې کله کله تللی شئ."),
    "threats": t("Someone has hurt or threatened you.", "کسی نے آپ کو مارا یا دھمکی دی ہے۔", "ڪنهن توهان کي ماريو يا ڌمڪي ڏني آهي.", "چا تاسو وهلي یا ګواښلي یاست."),
    "papers_held": t("They are keeping your papers.", "آپ کے کاغذات ان کے پاس ہیں۔", "توهان جا ڪاغذ انهن وٽ آهن.", "ستاسو کاغذونه له هغوی سره دي."),
    "papers_held_x": t("They are keeping these papers: {list}.", "یہ کاغذات ان کے پاس ہیں: {list}۔", "هي ڪاغذ انهن وٽ آهن: {list}.", "دا کاغذونه له هغوی سره دي: {list}."),
    "children": t("Children under 14 work there too.", "14 سال سے کم عمر بچے بھی وہاں کام کرتے ہیں۔", "14 سالن کان ننڍا ٻار به اتي ڪم ڪن ٿا.", "له ۱۴ کلونو کم عمره ماشومان هم هلته کار کوي."),
    "children_x": t("{n} children under 14 work there.", "14 سال سے کم عمر کے {n} بچے وہاں کام کرتے ہیں۔", "14 سالن کان ننڍا {n} ٻار اتي ڪم ڪن ٿا.", "له ۱۴ کلونو کم عمره {n} ماشومان هلته کار کوي."),
    "family": t("{n} people from your family are there.", "آپ کے خاندان کے {n} لوگ وہاں ہیں۔", "توهان جي خاندان جا {n} ماڻهو اتي آهن.", "ستاسو د کورنۍ {n} کسان هلته دي."),
    "needs": t("You are asking for: {list}.", "آپ کو یہ مدد چاہیے: {list}۔", "توهان کي هي مدد گهرجي: {list}.", "تاسو دا مرسته غواړئ: {list}."),
    "forgot": t("You do not remember: {list}. That is fine.", "آپ کو یہ یاد نہیں: {list}۔ کوئی بات نہیں۔", "توهان کي هي ياد ناهي: {list}. ڪا ڳالهه ناهي.", "تاسو ته دا نه دي یاد: {list}. خیر دی."),
    "files": t("Papers or photos you added: {n}.", "آپ کے لگائے ہوئے کاغذ یا تصویریں: {n}۔", "توهان جا لڳايل ڪاغذ يا تصويرون: {n}.", "ستاسو ورکړي کاغذونه یا عکسونه: {n}."),
    # ---- dates. "about" is always kept: memory never becomes an exact date
    "about": t("about {y}", "تقریباً {y}", "لڳ ڀڳ {y}", "نږدې {y}"),
    "between": t("between {a} and {b}", "{a} اور {b} کے درمیان", "{a} ۽ {b} جي وچ ۾", "د {a} او {b} تر منځ"),
    "before_y": t("in {y} or earlier", "{y} یا اس سے پہلے", "{y} يا ان کان اڳ", "په {y} یا تر هغه مخکې"),
    "after_y": t("in {y} or later", "{y} یا اس کے بعد", "{y} يا ان کان پوءِ", "په {y} یا تر هغه وروسته"),
    "unknown_when": t("not remembered", "یاد نہیں", "ياد ناهي", "نه دی یاد"),
    # ---- timeline events (Work History Agent)
    "WORK_STARTED": t("Work for this employer began", "اس مالک کے پاس کام شروع ہوا", "هن مالڪ وٽ ڪم شروع ٿيو", "له دې مالک سره کار پیل شو"),
    "ADVANCE_AT_START": t("Advance received when work began", "کام شروع کرتے وقت پیشگی ملی", "ڪم شروع ڪرڻ وقت پيشگي ملي", "د کار په پیل کې پېشګي واخیستل شوه"),
    "ADVANCE_LATER": t("Advance received after work began", "کام شروع ہونے کے بعد پیشگی ملی", "ڪم شروع ٿيڻ کان پوءِ پيشگي ملي", "د کار له پیل وروسته پېشګي واخیستل شوه"),
    "MARRIAGE": t("Marriage", "شادی", "شادي", "واده"),
    "FIRST_CHILD": t("First child was born", "پہلا بچہ پیدا ہوا", "پهريون ٻار ڄائو", "لومړی ماشوم وزېږېد"),
    "FLOOD_2010": t("Big floods of 2010 (to help place other dates)", "2010 کا بڑا سیلاب (دوسری تاریخیں سمجھنے کے لیے)", "2010 جي وڏي ٻوڏ (ٻيون تاريخون سمجهڻ لاءِ)", "د ۲۰۱۰ لوی سېلاب (د نورو نېټو د پوهېدو لپاره)"),
    "FLOOD_2022": t("Big floods of 2022 (to help place other dates)", "2022 کا بڑا سیلاب (دوسری تاریخیں سمجھنے کے لیے)", "2022 جي وڏي ٻوڏ (ٻيون تاريخون سمجهڻ لاءِ)", "د ۲۰۲۲ لوی سېلاب (د نورو نېټو د پوهېدو لپاره)"),
    "FAMILY_BEFORE": t("Your family already worked there", "آپ کا خاندان پہلے سے وہاں کام کرتا تھا", "توهان جو خاندان اڳ ۾ ئي اتي ڪم ڪندو هو", "ستاسو کورنۍ له مخکې هلته کار کاوه"),
    "STOPPED": t("You stopped working there", "آپ نے وہاں کام چھوڑ دیا", "توهان اتي ڪم ڇڏي ڏنو", "تاسو هلته کار پرېښود"),
    "RETURNED": t("You went back to work there", "آپ واپس کام پر گئے", "توهان واپس ڪم تي ويا", "تاسو بېرته کار ته لاړئ"),
    "OTHERS_RECALL": t("Someone else remembers the work starting", "کسی اور کو کام شروع ہونا یاد ہے", "ڪنهن ٻئي کي ڪم شروع ٿيڻ ياد آهي", "بل چا ته د کار پیل یاد دی"),
    "EARLIER_NGO": t("You asked another organisation for help", "آپ نے ایک اور ادارے سے مدد مانگی", "توهان هڪ ٻئي اداري کان مدد گهري", "تاسو له بلې ادارې مرسته وغوښته"),
    "FIRST_LEDGER_ENTRY": t("First date written in your papers", "آپ کے کاغذات میں پہلی تاریخ", "توهان جي ڪاغذن ۾ پهرين تاريخ", "ستاسو په کاغذونو کې لومړۍ نېټه"),
    # ---- sources
    "src_you": t("You told us", "آپ نے بتایا", "توهان ٻڌايو", "تاسو وویل"),
    "src_family": t("A family member, told to us by you", "خاندان کا فرد، آپ کے ذریعے", "خاندان جو فرد، توهان جي ذريعي", "د کورنۍ غړی، ستاسو له لارې"),
    "src_coworker": t("Someone who worked with you, told to us by you", "ساتھ کام کرنے والا، آپ کے ذریعے", "گڏ ڪم ڪندڙ، توهان جي ذريعي", "له تاسو سره کار کوونکی، ستاسو له لارې"),
    "src_paper": t("Your paper, read by the computer", "آپ کا کاغذ، کمپیوٹر نے پڑھا", "توهان جو ڪاغذ، ڪمپيوٽر پڙهيو", "ستاسو کاغذ، کمپیوټر ولوست"),
    "src_history": t("A well-known event", "سب کو معلوم واقعہ", "سڀني کي معلوم واقعو", "ټولو ته معلومه پېښه"),
    # ---- how sure
    "sure_year": t("From memory. It may be a year earlier or later.", "یادداشت سے۔ ایک سال آگے پیچھے ہو سکتا ہے۔", "يادگيريءَ مان. هڪ سال اڳ يا پوءِ ٿي سگهي ٿو.", "له یاده. یو کال مخکې یا وروسته کېدای شي."),
    "sure_clues": t("Worked out from {n} things you remember. It is not an exact date.", "آپ کی {n} یادوں سے اندازہ۔ یہ پکی تاریخ نہیں۔", "توهان جي {n} يادن مان اندازو. اها پڪي تاريخ ناهي.", "ستاسو له {n} یادونو اټکل. دا کره نېټه نه ده."),
    "sure_clash": t("The things you remember do not fit together yet. That is normal. A person will go through it with you.", "یادیں ابھی آپس میں نہیں ملتیں۔ یہ عام بات ہے۔ ایک شخص آپ کے ساتھ بیٹھ کر دیکھے گا۔",
                    "يادون اڃا پاڻ ۾ نٿيون ملن. اها عام ڳالهه آهي. هڪ ماڻهو توهان سان گڏ ڏسندو.", "یادونه لا سره سمون نه خوري. دا عادي خبره ده. یو کس به یې له تاسو سره وګوري."),
    "sure_pair": t("These two do not fit together yet: “{a}” and “{b}”. That is normal. You can change an answer, or a person will go through it with you.", "یہ دو باتیں ابھی آپس میں نہیں ملتیں: “{a}” اور “{b}”۔ یہ عام بات ہے۔ آپ جواب بدل سکتے ہیں، یا ایک شخص آپ کے ساتھ بیٹھ کر دیکھے گا۔",
                   "هي ٻه ڳالهيون اڃا پاڻ ۾ نٿيون ملن: “{a}” ۽ “{b}”. اها عام ڳالهه آهي. توهان جواب بدلائي سگهو ٿا، يا هڪ ماڻهو توهان سان گڏ ڏسندو.", "دا دوه خبرې لا سره سمون نه خوري: “{a}” او “{b}”. دا عادي ده. ځواب بدلولی شئ، یا به یې یو کس له تاسو سره وګوري."),
    "sure_none": t("You do not remember. That is common and does not harm your complaint.", "آپ کو یاد نہیں۔ یہ عام بات ہے اور اس سے شکایت کمزور نہیں ہوتی۔", "توهان کي ياد ناهي. اها عام ڳالهه آهي ۽ ان سان شڪايت ڪمزور نٿي ٿئي.",
                   "تاسو ته نه دي یاد. دا عادي خبره ده او ستاسو شکایت نه کمزوری کوي."),
    "sure_others": t("Another person's memory. We have not spoken to them.", "کسی اور کی یاد۔ ہم نے ان سے بات نہیں کی۔", "ڪنهن ٻئي جي ياد. اسان انهن سان نه ڳالهايو آهي.", "د بل چا یاد. موږ ورسره خبرې نه دي کړې."),
    "sure_ngo": t("Staff can look for that old record.", "عملہ وہ پرانا ریکارڈ تلاش کر سکتا ہے۔", "عملو اهو پراڻو رڪارڊ ڳولي سگهي ٿو.", "کارکوونکي هغه زوړ ریکارډ لټولی شي."),
    "sure_paper": t("This is what the paper seems to say. Work may have started earlier.", "کاغذ پر یہی لکھا لگتا ہے۔ کام اس سے پہلے بھی شروع ہوا ہو سکتا ہے۔", "ڪاغذ تي اهو لکيل لڳي ٿو. ڪم ان کان اڳ به شروع ٿيو هجي سگهي ٿو.", "په کاغذ کې داسې ښکاري. کار ښايي مخکې پیل شوی وي."),
    "sure_marker": t("Used only to help place other events.", "صرف دوسری باتوں کا وقت سمجھنے کے لیے۔", "رڳو ٻين ڳالهين جو وقت سمجهڻ لاءِ.", "یوازې د نورو پېښو د وخت د پوهېدو لپاره."),
    # ---- clues
    "clue_year": t("You remember about {y}", "آپ کو تقریباً {y} یاد ہے", "توهان کي لڳ ڀڳ {y} ياد آهي", "تاسو ته نږدې {y} یاد دی"),
    "clue_age": t("You were about {a} then and about {b} now", "تب عمر تقریباً {a}، اب تقریباً {b}", "تڏهن عمر لڳ ڀڳ {a}، هاڻي لڳ ڀڳ {b}", "هغه وخت عمر نږدې {a}، اوس نږدې {b}"),
    "clue_before_marriage": t("Before your marriage (about {y})", "شادی سے پہلے (تقریباً {y})", "شاديءَ کان اڳ (لڳ ڀڳ {y})", "له واده مخکې (نږدې {y})"),
    "clue_after_marriage": t("After your marriage (about {y})", "شادی کے بعد (تقریباً {y})", "شاديءَ کان پوءِ (لڳ ڀڳ {y})", "له واده وروسته (نږدې {y})"),
    "clue_before_child": t("Before your first child (about {y})", "پہلے بچے سے پہلے (تقریباً {y})", "پهرين ٻار کان اڳ (لڳ ڀڳ {y})", "له لومړي ماشوم مخکې (نږدې {y})"),
    "clue_after_child": t("After your first child (about {y})", "پہلے بچے کے بعد (تقریباً {y})", "پهرين ٻار کان پوءِ (لڳ ڀڳ {y})", "له لومړي ماشوم وروسته (نږدې {y})"),
    "clue_before_flood": t("Before the {y} floods", "{y} کے سیلاب سے پہلے", "{y} جي ٻوڏ کان اڳ", "د {y} له سېلاب مخکې"),
    "clue_after_flood": t("After the {y} floods", "{y} کے سیلاب کے بعد", "{y} جي ٻوڏ کان پوءِ", "د {y} له سېلاب وروسته"),
    "clue_family": t("Someone in your family says about {y}", "خاندان میں کسی نے تقریباً {y} بتایا", "خاندان ۾ ڪنهن لڳ ڀڳ {y} ٻڌايو", "په کورنۍ کې چا نږدې {y} وویل"),
    "clue_coworker": t("Someone who worked with you says about {y}", "ساتھ کام کرنے والے نے تقریباً {y} بتایا", "گڏ ڪم ڪندڙ لڳ ڀڳ {y} ٻڌايو", "له تاسو سره کار کوونکي نږدې {y} وویل"),
    # ---- papers (Evidence Agent)
    "ORDER": t("Some entries are not in date order.", "کچھ اندراج تاریخ کی ترتیب میں نہیں۔", "ڪجهه داخلائون تاريخ جي ترتيب ۾ ناهن.", "ځینې لیکنې د نېټې په ترتیب نه دي."),
    "GAP": t("Nothing is written between {a} and {b}. A page may be missing.", "{a} اور {b} کے درمیان کچھ نہیں لکھا۔ شاید کوئی صفحہ کم ہے۔", "{a} ۽ {b} جي وچ ۾ ڪجهه لکيل ناهي. شايد ڪو صفحو گهٽ آهي.", "د {a} او {b} تر منځ څه نه دي لیکل شوي. ښايي یوه پاڼه کمه وي."),
    "BAD_DATE": t("One date on the paper does not exist in the calendar.", "کاغذ پر ایک تاریخ کیلنڈر میں موجود نہیں۔", "ڪاغذ تي هڪ تاريخ ڪئلينڊر ۾ موجود ناهي.", "په کاغذ کې یوه نېټه په جنترۍ کې نشته."),
    "UNREAD": t("{n} lines with numbers could not be read well.", "نمبروں والی {n} سطریں ٹھیک سے نہیں پڑھی گئیں۔", "انگن واريون {n} سٽون چڱي طرح نه پڙهيون ويون.", "د شمېرو {n} کرښې سمې ونه لوستل شوې."),
    "BALANCE": t("Line {line}: the balance written is {x}, but the lines above add up to {y}. It may be a reading mistake.", "سطر {line}: لکھا بقایا {x} ہے، مگر اوپر کا حساب {y} بنتا ہے۔ پڑھنے کی غلطی ہو سکتی ہے۔",
                 "سٽ {line}: لکيل بقايا {x} آهي، پر مٿيون حساب {y} ٿئي ٿو. پڙهڻ جي غلطي ٿي سگهي ٿي.", "کرښه {line}: لیکلې پاتې {x} ده، خو پورته حساب {y} کېږي. د لوستلو تېروتنه کېدای شي."),
    "LOW_CONF": t("The page is hard to read. A person will read it.", "صفحہ پڑھنا مشکل ہے۔ ایک شخص اسے پڑھے گا۔", "صفحو پڙهڻ ڏکيو آهي. هڪ ماڻهو ان کي پڙهندو.", "پاڼه لوستل ګران دي. یو کس به یې ولولي."),
    "DOUBT": t("{n} numbers are not clear. Please compare them with your paper.", "{n} نمبر صاف نہیں۔ اپنے کاغذ سے ملا لیں۔", "{n} انگ صاف ناهن. پنهنجي ڪاغذ سان ڀيٽيو.", "{n} شمېرې روښانه نه دي. له خپل کاغذ سره یې پرتله کړئ."),
    "HANDWRITTEN": t("Handwriting is often read wrongly. A person must compare every number with the photo.", "ہاتھ کی لکھائی اکثر غلط پڑھی جاتی ہے۔ ایک شخص ہر نمبر تصویر سے ملائے گا۔", "هٿ جي لکت اڪثر غلط پڙهبي آهي. هڪ ماڻهو هر انگ تصوير سان ڀيٽيندو.",
                     "لاسي لیکنه ډېری غلطه لوستل کېږي. یو کس به هره شمېره له عکس سره پرتله کوي."),
    "GPS": t("This photo has a hidden location. We do not pass it on.", "اس تصویر میں جگہ کی معلومات چھپی ہے۔ ہم اسے آگے نہیں دیتے۔", "هن تصوير ۾ جاءِ جي معلومات لڪل آهي. اسان ان کي اڳتي نٿا ڏيون.", "په دې عکس کې د ځای پټ معلومات دي. موږ یې نور چا ته نه ورکوو."),
    "NO_TEXT": t("The computer could not read this. A person will read it.", "کمپیوٹر اسے نہیں پڑھ سکا۔ ایک شخص پڑھے گا۔", "ڪمپيوٽر هي نه پڙهي سگهيو. هڪ ماڻهو پڙهندو.", "کمپیوټر دا ونه لوستله. یو کس به یې ولولي."),
    "PAGES": t("The record says it has {total} pages. Missing: page {pages}.", "ریکارڈ کے مطابق {total} صفحے ہیں۔ کم ہیں: صفحہ {pages}۔", "رڪارڊ موجب {total} صفحا آهن. گهٽ آهن: صفحو {pages}.", "د ریکارډ له مخې {total} پاڼې دي. کمې دي: پاڼه {pages}."),
    "TWICE": t("You added the same photo twice.", "آپ نے ایک ہی تصویر دو بار لگائی۔", "توهان ساڳي تصوير ٻه ڀيرا لڳائي.", "تاسو یو عکس دوه ځله ورکړی."),
    # ---- comparison with what the worker said
    "cmp_ADVANCE": t("First advance", "پہلی پیشگی", "پهرين پيشگي", "لومړۍ پېشګي"),
    "cmp_BALANCE": t("Debt now", "اب قرض", "هاڻي قرض", "اوس پور"),
    "cmp_START": t("When work began", "کام کب شروع ہوا", "ڪم ڪڏهن شروع ٿيو", "کار کله پیل شو"),
    "cmp_same": t("These are the same.", "یہ ایک جیسے ہیں۔", "اهي هڪجهڙا آهن.", "دا یو شان دي."),
    "cmp_differ": t("These are different. That does not mean you are wrong. A person will look at both.", "یہ مختلف ہیں۔ اس کا مطلب یہ نہیں کہ آپ غلط ہیں۔ ایک شخص دونوں کو دیکھے گا۔", "اهي مختلف آهن. ان جو مطلب اهو ناهي ته توهان غلط آهيو. هڪ ماڻهو ٻنهي کي ڏسندو.",
                    "دا سره توپیر لري. دا معنا نه لري چې تاسو غلط یاست. یو کس به دواړه وګوري."),
    "cmp_start_ok": t("The paper starts after you began work. That is normal.", "کاغذ آپ کے کام شروع کرنے کے بعد کا ہے۔ یہ عام بات ہے۔", "ڪاغذ توهان جي ڪم شروع ڪرڻ کان پوءِ جو آهي. اها عام ڳالهه آهي.", "کاغذ ستاسو د کار له پیل وروسته دی. دا عادي ده."),
    "cmp_start_early": t("The paper has a date before the time you remember. A person will ask you about it.", "کاغذ پر آپ کی یاد سے پہلے کی تاریخ ہے۔ ایک شخص اس بارے میں پوچھے گا۔", "ڪاغذ تي توهان جي ياد کان اڳ جي تاريخ آهي. هڪ ماڻهو ان بابت پڇندو.",
                         "په کاغذ کې ستاسو له یاده مخکې نېټه ده. یو کس به یې درڅخه وپوښتي."),
    "cmp_charges": t("The paper adds charges or interest of {x}. Did they explain this to you?", "کاغذ میں {x} سود یا جرمانہ شامل ہے۔ کیا آپ کو یہ سمجھایا گیا تھا؟", "ڪاغذ ۾ {x} وياج يا ڏنڊ شامل آهي. ڇا توهان کي اهو سمجهايو ويو هو؟",
                     "په کاغذ کې {x} سود یا جریمه زیاته شوې. ایا دا یې درته تشریح کړې وه؟"),
    # ---- kinds of entry
    "ADVANCE": t("Advance", "پیشگی", "پيشگي", "پېشګي"), "REPAYMENT": t("Paid back", "واپس دیا", "واپس ڏنو", "بېرته ورکړل"), "DEDUCTION": t("Cut from pay", "مزدوری سے کٹوتی", "مزدوريءَ مان ڪٽوتي", "له مزدورۍ کمښت"),
    "WAGE_CREDIT": t("Pay", "مزدوری", "مزدوري", "مزدوري"), "INTEREST_OR_CHARGE": t("Charge or interest", "جرمانہ یا سود", "ڏنڊ يا وياج", "جریمه یا سود"), "STATED_BALANCE": t("Balance written", "لکھا ہوا بقایا", "لکيل بقايا", "لیکلې پاتې"),
    "UNKNOWN": t("Not clear", "صاف نہیں", "صاف ناهي", "روښانه نه ده"),
}


# The same facts as staff and lawyers read them: about the worker, not to the worker.
STAFF: dict[str, str] = {
    "FAMILY_BEFORE": "The worker's family already worked there", "STOPPED": "The worker stopped working there", "RETURNED": "The worker went back to work there", "OTHERS_RECALL": "Another person's memory of the start",
    "EARLIER_NGO": "The worker asked another organisation for help", "FIRST_LEDGER_ENTRY": "First date written in the papers", "FLOOD_2010": "Floods of 2010 (time marker)", "FLOOD_2022": "Floods of 2022 (time marker)",
    "src_you": "Told by the worker", "src_family": "A family member, as told by the worker", "src_coworker": "A co-worker, as told by the worker", "src_paper": "Read from a document by the computer",
    "sure_clues": "Worked out from {n} things the worker remembers. Not an exact date.", "sure_none": "The worker does not remember. That is common and does not weaken the complaint.",
    "sure_clash": "The memories do not fit together yet. That is normal.", "sure_others": "Second-hand. We have not spoken to this person.", "sure_paper": "This is what the document seems to say. Work may have started earlier.",
    "clue_year": "Worker recalls about {y}", "clue_age": "Was about {a} then, about {b} now", "clue_before_marriage": "Before marriage (about {y})", "clue_after_marriage": "After marriage (about {y})",
    "clue_before_child": "Before the first child (about {y})", "clue_after_child": "After the first child (about {y})", "clue_family": "A family member is said to recall about {y}", "clue_coworker": "A co-worker is said to recall about {y}",
    "DOUBT": "{n} line(s) hold a number that was hard to read. Compare with the photo.", "HANDWRITTEN": "Written by hand. Handwriting is often read wrongly: compare every number with the photo.",
    "GPS": "This photo stores a GPS location. Do not pass the original outside the team.", "NO_TEXT": "Nothing could be read. A person needs to read this file.", "LOW_CONF": "Hard to read. A person should read the page.",
}


def say(code: str, lang: str, **kw) -> str:
    """`lang` is one of the worker's languages, or "staff" for English in the third person."""
    return (STAFF.get(code) or P[code]["en"] if lang == "staff" else P[code][lang]).format(**kw)


def when(low: int | None, high: int | None, lang: str) -> str:
    """A span of years in words. A single year still says 'about'."""
    if low and high:
        return say("about", lang, y=(low + high) // 2) if high - low <= 2 else say("between", lang, a=low, b=high)
    return say("after_y", lang, y=low) if low else say("before_y", lang, y=high) if high else say("unknown_when", lang)


