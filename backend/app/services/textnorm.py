"""Rule-based reading of amounts, dates and key phrases in English, Urdu, Sindhi, Pashto and Roman Urdu.

Works offline. It only ever extracts what is written; when unsure it returns nothing.
"""
import re
from datetime import date
from decimal import Decimal, InvalidOperation

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

NUMBER_WORDS: dict[str, Decimal] = {}


def _add(value, words: str) -> None:
    for w in words.split():
        NUMBER_WORDS.setdefault(w, Decimal(str(value)))


for _v, _w in {
    1: "one ek aik ایک هڪ یو", 2: "two do دو ٻه دوه", 3: "three teen تین ٽي درې", 4: "four char chaar چار څلور",
    5: "five panch paanch پانچ پنج پنځه", 6: "six che chay چھ چھے ڇهه شپږ", 7: "seven saat sat سات ست اووه",
    8: "eight aath آٹھ اٺ اته", 9: "nine nau نو نهه", 10: "ten das dus دس ڏهه لس", 11: "eleven gyarah گیارہ يارنهن",
    12: "twelve barah بارہ ٻارنهن", 15: "fifteen pandrah پندرہ پندرنهن", 20: "twenty bees بیس ويهه شل",
    25: "twenty-five pachees پچیس پنجويهه", 30: "thirty tees تیس ٽيهه دېرش", 35: "thirty-five پینتیس",
    40: "forty chalis chalees چالیس چاليهه څلوېښت", 45: "forty-five پینتالیس",
    50: "fifty pachas pachaas پچاس پنجاهه پنځوس", 60: "sixty saath ساٹھ سٺ شپېته", 70: "seventy sattar ستر اويا اویا",
    75: "seventy-five پچھتر", 80: "eighty assi اسی اسي اتیا", 90: "ninety nawway نوے نوي",
    1.5: "derh dedh ڈیڑھ ڏيڍ", 2.5: "dhai ڈھائی اڍائي",
}.items():
    _add(_v, _w)

# Urdu has its own word for every number up to 99. چون (54) and بہتر (72) are left out: they also mean "they say" and "better".
for _v, _w in enumerate("تیرہ چودہ - سولہ سترہ اٹھارہ انیس - اکیس بائیس تئیس چوبیس - چھبیس ستائیس اٹھائیس انتیس - اکتیس بتیس تینتیس چونتیس - چھتیس سینتیس اڑتیس انتالیس - اکتالیس بیالیس تینتالیس چوالیس - چھیالیس سینتالیس اڑتالیس انچاس - "
                        "اکیاون باون ترپن - پچپن چھپن ستاون اٹھاون انسٹھ - اکسٹھ باسٹھ تریسٹھ چونسٹھ پینسٹھ چھیاسٹھ سڑسٹھ اڑسٹھ انہتر - اکہتر - تہتر چوہتر - چھہتر ستتر اٹھہتر اناسی - اکاسی بیاسی تراسی چوراسی پچاسی چھیاسی ستاسی اٹھاسی نواسی - "
                        "اکانوے بانوے ترانوے چورانوے پچانوے چھیانوے ستانوے اٹھانوے ننانوے".split(), start=13):
    if _w != "-":
        _add(_v, _w)

MULTIPLIERS: dict[str, int] = {}
for _v, _w in {100: "hundred sau so سو", 1000: "thousand hazar hazaar k ہزار هزار زره",
               100_000: "lakh lac lakhs لاکھ لک لکھ", 10_000_000: "crore karor کروڑ"}.items():
    for _x in _w.split():
        MULTIPLIERS[_x] = _v

CURRENCY = r"(?:rs\.?|pkr|rupees?|rupay|rupaye|روپے|روپیہ|روپيا|رپيا|روپۍ|روپي)"
_NUM = re.compile(r"\d{1,3}(?:[,،٬]\d{2,3})+(?:\.\d+)?|\d+(?:\.\d+)?")


def ascii_digits(text: str) -> str:
    return text.translate(DIGITS)


def _tokens(text: str) -> list[str]:
    return re.findall(r"\d[\d,،٬]*(?:\.\d+)?|[^\W\d_]+(?:-[^\W\d_]+)?", ascii_digits(text).lower())


def _num(tok: str) -> Decimal | None:
    if tok[0].isdigit():
        try:
            return Decimal(re.sub(r"[,،٬]", "", tok))
        except InvalidOperation:
            return None
    return NUMBER_WORDS.get(tok)


def parse_amount(text: str) -> Decimal | None:
    """Read ONE amount from an answer such as '50,000', '۵۰ ہزار', 'pachas hazar', '1 lakh 20 hazar'.
    Returns None if there is no number or if several unrelated numbers make the answer ambiguous."""
    amounts = find_amounts(text, need_money_context=False)
    return amounts[0] if len(amounts) == 1 else None


def find_amounts(text: str, *, need_money_context: bool = True) -> list[Decimal]:
    text = ascii_digits(text)
    money = bool(re.search(CURRENCY, text, re.I))
    toks = _tokens(text)
    found: list[Decimal] = []
    total, current, had_mult, is_open = Decimal(0), None, False, False
    last_mult = None
    near_money = False

    def flush():
        nonlocal total, current, had_mult, is_open, last_mult, near_money
        if is_open:
            value = total + (current or 0)
            bare_year = need_money_context and not had_mult and not near_money and value % 1 == 0 and 1940 <= value <= 2100
            if value > 0 and not bare_year and (not need_money_context or had_mult or (money and value >= 50)):
                found.append(value)
        total, current, had_mult, is_open, last_mult = Decimal(0), None, False, False, None
        near_money = False

    for i, tok in enumerate(toks):
        n = _num(tok)
        nxt = toks[i + 1] if i + 1 < len(toks) else ""
        if n is not None:
            word = not tok[0].isdigit()
            if word and need_money_context and nxt not in MULTIPLIERS:
                flush()  # 'two children' is not money
                continue
            if current is not None or (is_open and last_mult is None):
                flush()
            current, is_open = n, True
            prev = toks[i - 1] if i else ""
            near_money = near_money or any(re.fullmatch(CURRENCY, x, re.I) for x in (prev, nxt) if x)
        elif tok in MULTIPLIERS and (current is not None or (is_open and last_mult == 100)):
            mult = MULTIPLIERS[tok]
            if current is None:
                continue
            if last_mult is not None and mult >= last_mult:
                keep = current
                current = None
                flush()
                current, is_open = keep, True
            total += current * mult
            current, had_mult, last_mult = None, True, mult
        elif tok in ("and", "اور", "aur", "۽", "او") or re.fullmatch(CURRENCY, tok, re.I):
            continue
        else:
            flush()
    flush()
    return [a.quantize(Decimal("0.01")) if a % 1 else a.quantize(Decimal(1)) for a in found]


def plain_numbers(text: str) -> str:
    """Writes big numbers in digits: 'دو لاکھ' becomes '200,000'. Translation software often gets lakh and crore wrong, but copies digits."""
    size = "|".join(sorted(map(re.escape, MULTIPLIERS), key=len, reverse=True))
    word = r"(?:\d[\d,،٬]*(?:\.\d+)?|" + "|".join(sorted(map(re.escape, NUMBER_WORDS), key=len, reverse=True)) + ")"
    many = re.compile(rf"(?<!\w){word}\s+(?:{size})(?!\w)(?:\s+(?:اور\s+|۽\s+|او\s+)?{word}(?:\s+(?:{size})(?!\w))?)*", re.I)

    def digits(m: re.Match) -> str:
        n = parse_amount(m[0])
        return f"{n.normalize():,f}" if n is not None else m[0]

    return many.sub(digits, ascii_digits(text))


MONTHS = {}
for _i, _names in enumerate([
    "january jan جنوری جنوري", "february feb فروری فيبروري", "march mar مارچ", "april apr اپریل اپريل", "may مئی مئي",
    "june jun جون", "july jul جولائی جولاءِ", "august aug اگست آگسٽ", "september sep sept ستمبر سيپٽمبر",
    "october oct اکتوبر آڪٽوبر", "november nov نومبر", "december dec دسمبر ڊسمبر"], start=1):
    for _n in _names.split():
        MONTHS[_n] = _i


def _year(y: int, today: date) -> int | None:
    if y < 100:
        y += 2000 if y <= today.year % 100 else 1900
    return y if 1940 <= y <= today.year else None


def parse_date(text: str, today: date | None = None) -> tuple[date | None, str]:
    """Returns (date, precision). Day-first, as used in Pakistan. Never fills in a day that is not written."""
    today = today or date.today()
    t = ascii_digits(text).lower()
    m = re.search(r"(?<!\d)(\d{1,2})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{4}|\d{2})(?!\d)", t)
    if m:
        y = _year(int(m[3]), today)
        try:
            if y:
                return date(y, int(m[2]), int(m[1])), "DAY"
        except ValueError:
            return None, "UNREADABLE"
    m = re.search(r"(\d{1,2})?\s*(" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\b\.?,?\s*(\d{4})", t)
    if m:
        y = _year(int(m[3]), today)
        if y:
            try:
                return date(y, MONTHS[m[2]], int(m[1]) if m[1] else 1), "DAY" if m[1] else "MONTH"
            except ValueError:
                return None, "UNREADABLE"
    m = re.search(r"(?<!\d)(19[4-9]\d|20\d\d)(?!\d)", t)
    if m and (y := _year(int(m[1]), today)):
        return date(y, 1, 1), "YEAR"
    return None, "NONE"


def parse_year(text: str, today: date | None = None) -> int | None:
    d, p = parse_date(text, today)
    return d.year if d else None


def parse_small_int(text: str, low: int = 0, high: int = 120) -> int | None:
    vals = [n for n in (_num(t) for t in _tokens(text)) if n is not None and n % 1 == 0 and low <= n <= high]
    return int(vals[0]) if len(vals) == 1 else None


# Phrases that raise a topic. They flag a sentence for a person to read; they never prove anything.
TOPIC_PHRASES: dict[str, list[str]] = {
    "IMMEDIATE_DANGER": [
        "will kill", "going to kill", "kill us", "kill me", "gun", "armed", "locked us", "locked in", "locked up", "tonight",
        "help us now", "beating us", "jaan ka khatra", "maar denge", "bandooq", "taala", "جان کا خطرہ", "مار دیں گے", "بندوق", "قتل",
        "تالا لگا", "بند کر رکھا", "جان جو خطرو", "ماري ڇڏيندا", "تالو", "بند ڪري", "وژني", "ټوپک", "بندي کړي", "ژوند ته خطر"],
    "THREATS_OR_VIOLENCE": [
        "beat", "hit me", "hit us", "threat", "slap", "abuse", "hurt", "dhamki", "maar peet", "mara", "مارا", "مار پیٹ", "دھمکی", "تشدد",
        "ماريو", "مارڪٽ", "ڌمڪي", "تشدد", "وهل", "ګواښ", "ټکول"],
    "MOVEMENT_RESTRICTION": [
        "cannot leave", "can't leave", "not allowed to leave", "guard", "won't let us go", "do not let us", "don't let us", "nahi jane dete",
        "نہیں جانے دیتے", "جانے نہیں دیتے", "پہرہ", "نه ڇڏين", "وڃڻ نٿا ڏين", "پهرو", "نه پرېږدي", "تلو ته نه پرېږدي"],
    "DOCUMENTS_HELD": [
        "took our cnic", "took my cnic", "keeping my cnic", "keeping our cnic", "kept my cnic", "has my cnic", "keep my identity card", "keeps my identity card", "keeping my identity card", "took my identity card", "keep our papers", "keeping our papers", "keeping my papers", "took our id", "kept our cards", "keeps our cards", "holds our id", "shanakhti card", "shanakti card",
        "شناختی کارڈ لے لی", "شناختی کارڈ رکھ", "شناختی کارڈ مالک کے پاس", "کارڈ ان کے پاس", "شناختي ڪارڊ", "شناختي کارډ"],
    "CHILD_LABOUR": [
        "my children work", "children also work", "children work", "my son works", "my daughter works", "bachay kaam", "bachche kaam",
        "بچے کام", "بچے بھی کام", "ٻار ڪم", "ٻار به ڪم", "ماشومان کار", "ماشومان هم کار"],
    "WAGES_WITHHELD": [
        "not paid", "no wages", "didn't pay", "did not pay", "cut our wages", "deduct", "don't pay", "mazdoori nahi", "tankhwah nahi",
        "مزدوری نہیں", "اجرت نہیں", "تنخواہ نہیں", "کٹوتی", "مزدوري نه", "پگهار نه", "ڪٽوتي", "مزدوري نه راکوي", "معاش نه"],
}


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?۔؟])\s+|\n+", text) if s.strip()]


def find_topics(text: str) -> dict[str, list[str]]:
    """topic -> the exact sentences (unchanged) that mention it."""
    out: dict[str, list[str]] = {}
    for s in sentences(text):
        low = s.lower()
        for topic, phrases in TOPIC_PHRASES.items():
            if any(re.search(r"(?<!\w)" + re.escape(p), low) for p in phrases):
                out.setdefault(topic, []).append(s)
    return out
