"""What the Intake Agent understands from a free story: amounts, year, kind of work and problems, each with the words it came from.

Nothing found here is used until the worker says it is right. If two different values fit, it returns none and the question is asked instead.
"""
import re
from datetime import date
from functools import lru_cache

from . import textnorm as tn

WORK = {
    "BRICK_KILN": "kiln bhatta bhatti bhatte brick بھٹ اینٹ بٺ سرن بټۍ خښت",
    "FARM": "farm field crop zamindar kheti hari کھیت زمیندار ہاری فصل ٻني زميندار هاري کرنه ځمک کروند",
    "FACTORY": "factory mill فیکٹری کارخان ڪارخان فابریک",
    "HOUSE": "housework maid گھریلو گهرو نوڪر",
    "FISHING": "fishing fisherm مچھلی ماہی مڇي کبان",
}
ADVANCE = re.compile(r"advance|peshgi|loan|borrow|پیشگی|پیش (?:لی|دی|گی)|قرض لی|پيشگي|قرض ورت|اڌار|پېشګي|پور مو اخیست|\btook\b|لی تھی|لیے تھے|لیا تھا|\bلی\b|ورتي|ورتا|واخیست|اخیستې", re.I)
CLAIMED = re.compile(r"\bowe|debt is|now (?:they )?say|claim|\bab\b.*(?:qarz|karz)|(?:اب|قرض).*(?:کہتے|ہے|ہو گیا)|(?:هاڻي|قرض).*(?:چون|آهي)|(?:اوس|پور).*(?:وایي|دی)", re.I)
LATER = re.compile(r"(?=\b(?:but|now|and now|then they|ab|lekin)\b|(?<!\w)(?:اب|لیکن|مگر|هاڻي|پر هو|اوس|خو)(?!\w))", re.I)
PAY = re.compile(r"\bpaid|\bpay\b|wage|salary|mazdoori|tankhwah|مزدوری|تنخواہ|اجرت|مزدوري|پگهار|معاش", re.I)
UNIT = [("DAY", re.compile(r"per day|a day|daily|roz|روزانہ|روز کے|دن کے|ڏهاڙي|روزانو|هر ڏينهن|ورځ", re.I)), ("WEEK", re.compile(r"per week|a week|weekly|ہفتے کے|ہفتہ وار|هفتي|اونۍ", re.I)),
        ("MONTH", re.compile(r"per month|a month|monthly|mahana|ماہانہ|مہینے کے|مهيني|میاشت", re.I))]
BEGAN = re.compile(r"\d{4}\s*(?:se|سے|کان|راهيسي|راهیسې)(?!\w)|since|start|began|came here|came in|joined|shuru|شروع|سے کام|سے یہاں|آئے|آیا|آئی|کان ڪم|کان هتي|آيا|راهيسي|راهیسې|پیل|راغل", re.I)
SPAN = [re.compile(r"(?:for|since|last|past)\s+(?:about\s+|the last\s+)?([\w-]+)\s+years", re.I), re.compile(r"([\w-]+)\s+(?:saal|sal)\s+se", re.I), re.compile(r"(\w+)\s+سال\s+سے"), re.compile(r"(\w+)\s+سالن\s+کان"),
        re.compile(r"له\s+(\w+)\s+کلونو")]
SINDHI_OBLIQUE = {"ٻن": 2, "ٽن": 3, "چئن": 4, "پنجن": 5, "ڇهن": 6, "ستن": 7, "اٺن": 8, "نون": 9, "ڏهن": 10, "پندرهن": 15, "ويهن": 20, "درې": 3, "څلورو": 4, "پنځو": 5, "شپږو": 6, "اوو": 7, "اتو": 8, "نهو": 9, "لسو": 10}
NOT_SO = re.compile(r"did not|didn't|never|nobody|no one|نہیں مار|نه ماري|کبھی نہیں|ڪڏهن نه|هېڅکله نه|do not work|don't work|کام نہیں کرتے|ڪم نٿا ڪن", re.I)
TOPIC_ANSWER = {"MOVEMENT_RESTRICTION": ("can_leave", "NO"), "THREATS_OR_VIOLENCE": ("threats", "YES"), "DOCUMENTS_HELD": ("documents_held", "YES"), "CHILD_LABOUR": ("children_work", "YES"),
                "WAGES_WITHHELD": ("wages_withheld", "YES")}


def _starts(word: str, text: str) -> bool:
    return bool(re.search(r"(?<!\w)" + re.escape(word), text, re.I))


@lru_cache(maxsize=512)
def understand(story: str, today: date) -> tuple[dict, ...]:
    found: dict[str, dict] = {}
    unsure: set[str] = set()

    def add(key: str, value, quote: str, **more) -> None:
        old = found.get(key)
        if old and str(old["value"]) != str(value):
            unsure.add(key)
        elif not old:
            found[key] = {"key": key, "value": value, "quote": quote.strip(), **more}

    for s in tn.sentences(story):
        for kind, words in WORK.items():
            if any(_starts(w, s) for w in words.split()):
                add("work_type", kind, s)
        for part in (x for x in LATER.split(s) if x and x.strip()):
            sums = tn.find_amounts(part)
            if not sums and (ADVANCE.search(part) or CLAIMED.search(part) or PAY.search(part)):  # "they say I owe 200,000"
                sums = [n for n in tn.find_amounts(part, need_money_context=False) if n >= 500 and not 1940 <= n <= 2100]
            if len(sums) == 1:
                unit = next((u for u, rx in UNIT if rx.search(part)), None)
                if PAY.search(part) and unit and not re.search(r"advance|peshgi|پیشگی|پيشگي|پېشګي", part, re.I):
                    add("wage_amount", str(sums[0]), s, unit=unit)
                elif CLAIMED.search(part) and not re.search(r"advance|peshgi|پیشگی|پيشگي|پېشګي|\btook\b", part, re.I):
                    add("balance_claimed", str(sums[0]), s)
                elif ADVANCE.search(part):
                    add("advance_amount", str(sums[0]), s)
        if BEGAN.search(s):
            d, precision = tn.parse_date(s, today)
            if d and precision == "YEAR":
                add("start_year", d.year, s)
        for rx in SPAN:
            if m := rx.search(tn.ascii_digits(s)):
                n = SINDHI_OBLIQUE.get(m[1]) or tn.parse_small_int(m[1], 1, 70)
                if n:
                    add("start_year", today.year - int(n), s, years=int(n))
    for topic, quotes in tn.find_topics(story).items():
        if topic in TOPIC_ANSWER:
            key, value = TOPIC_ANSWER[topic]
            if key in ("threats", "children_work"):
                quotes = [q for q in quotes if not NOT_SO.search(q)]
                if not quotes:
                    continue
            add(key, value, quotes[0])
    return tuple(f for k, f in found.items() if k not in unsure)


def pending(answers: dict, today: date) -> list[dict]:
    """Facts from the story that the worker has not already answered."""
    story = answers.get("story")
    return [f for f in understand(story, today) if f["key"] not in answers] if story else []
