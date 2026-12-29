"""Shop brain. Plain rules on purpose so the demo runs with no keys.

Understands simple English plus common Tanglish and Hinglish words for
three jobs: placing an order, asking stock or price, asking udhaar balance.
Swap ``reply`` internals for an LLM later. The call flow stays the same.
"""
import re
from dataclasses import dataclass, field

# name -> (price in rupees, unit, stock, spoken aliases)
ITEMS = {
    "rice": [60, "kg", 40, ("arisi", "chawal", "rice")],
    "milk": [30, "packet", 25, ("paal", "doodh", "milk")],
    "sugar": [45, "kg", 30, ("sarkarai", "cheeni", "sugar")],
    "oil": [140, "litre", 18, ("ennai", "tel", "oil")],
    "atta": [55, "kg", 22, ("maavu", "atta", "flour")],
    "egg": [7, "piece", 120, ("muttai", "anda", "egg", "eggs")],
    "tea": [90, "packet", 15, ("tea", "chai", "tea powder")],
    "soap": [35, "piece", 50, ("soap", "saban")],
}

# Sample udhaar book. Real shops would load this from their own records.
UDHAAR = {"ravi": 450, "priya": 120, "murugan": 800, "anitha": 0}

NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "oru": 1, "rendu": 2, "moonru": 3, "moonu": 3, "naalu": 4, "anju": 5, "aaru": 6,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "chhe": 6,
    "half": 0.5, "arai": 0.5, "aadha": 0.5,
}

TANGLISH = ("venum", "irukka", "iruka", "evlo", "kudunga", "kadan", "sollunga", "aama", "illa", "anna", "akka", "nandri", "vanakkam")
HINGLISH = ("chahiye", "hai kya", "kitna", "bakaya", "bhaiya", "haan", "nahi", "de do", "batao", "dhanyavaad", "namaste")
GOODBYE_WORDS = ("bye", "thanks", "nandri", "dhanyavaad", "shukriya", "podhum")

GREETING = {
    "en": "Hello, this is your shop helper. Ask for an order, stock, price or udhaar balance.",
    "tanglish": "Vanakkam anna. Order venuma, stock theriyanuma, illa kadan evlo nu theriyanuma?",
    "hinglish": "Namaste bhaiya. Order chahiye, stock janna hai, ya udhaar bakaya janna hai?",
}


def _has_any(text, phrases):
    """Match words or multi-word phrases on word boundaries."""
    return any(re.search(rf"\b{re.escape(p)}\b", text) for p in phrases)


def is_goodbye(text):
    """True when the caller is ending the call."""
    return _has_any((text or "").lower(), GOODBYE_WORDS)


def detect_lang(text):
    t = text.lower()
    if _has_any(t, TANGLISH):
        return "tanglish"
    if _has_any(t, HINGLISH):
        return "hinglish"
    return "en"


def find_item(text):
    t = text.lower()
    best = None
    for name, (_, _, _, aliases) in ITEMS.items():
        for alias in aliases:
            if re.search(rf"\b{re.escape(alias)}\b", t):
                if best is None or len(alias) > len(best[1]):
                    best = (name, alias)
    return best[0] if best else None


def find_qty(text):
    neg = re.search(r"(?:^|\s)-\s*\d+(?:\.\d+)?", text)
    if neg:
        return -float(re.search(r"\d+(?:\.\d+)?", neg.group()).group())
    m = re.search(r"\d+(?:\.\d+)?", text)
    if m:
        return float(m.group())
    for word in re.findall(r"[a-z]+", text.lower()):
        if word in NUMBERS:
            return float(NUMBERS[word])
    return 1.0


def fmt_qty(q):
    return str(int(q)) if q == int(q) else str(q)


@dataclass
class Session:
    lang: str = "en"
    pending: dict = field(default_factory=dict)  # item, qty, total awaiting yes
    awaiting_name: bool = False
    orders: list = field(default_factory=list)


class Shop:
    def __init__(self):
        self.reset_demo_state()

    def reset_demo_state(self):
        """Restore sample inventory, udhaar book, and order sequence."""
        self.items = {k: list(v) for k, v in ITEMS.items()}
        self.udhaar = dict(UDHAAR)
        self.order_seq = 100

    def reply(self, session, text):
        text = (text or "").strip()[:1000]
        if not text:
            return GREETING[session.lang]
        lang = detect_lang(text)
        if lang != "en":
            session.lang = lang
        t = text.lower()
        say = lambda en, ta, hi: {"en": en, "tanglish": ta, "hinglish": hi}[session.lang]

        # Yes or no for a pending order comes first. Cancel wins if both appear.
        if session.pending:
            if _has_any(t, ("no", "illa", "nahi", "cancel", "vendaam", "mat karo")):
                session.pending = {}
                return say("Okay, cancelled. Anything else?",
                           "Seri, cancel panniten. Vera edhavadhu venuma?",
                           "Theek hai, cancel kar diya. Aur kuch chahiye?")
            if _has_any(t, ("yes", "aama", "haan", "confirm", "ok", "seri", "theek")):
                p, session.pending = session.pending, {}
                item_row = self.items[p["item"]]
                if p["qty"] > item_row[2]:
                    return say(
                        f"Sorry, only {fmt_qty(item_row[2])} {item_row[1]} {p['item']} is left in stock now.",
                        f"Sorry anna, ippo {fmt_qty(item_row[2])} {item_row[1]} {p['item']} dhaan stock irukku.",
                        f"Sorry bhaiya, abhi sirf {fmt_qty(item_row[2])} {item_row[1]} {p['item']} stock hai.")
                item_row[2] -= p["qty"]
                self.order_seq += 1
                session.orders.append({**p, "id": self.order_seq})
                return say(
                    f"Done. Order {self.order_seq} is noted. {fmt_qty(p['qty'])} {item_row[1]} {p['item']}, total {p['total']} rupees. Shop will keep it ready.",
                    f"Seri anna. Order {self.order_seq} note panniten. {fmt_qty(p['qty'])} {item_row[1]} {p['item']}, total {p['total']} rupees. Kadaila ready vechiruvanga.",
                    f"Theek hai bhaiya. Order {self.order_seq} note kar liya. {fmt_qty(p['qty'])} {item_row[1]} {p['item']}, total {p['total']} rupees. Dukaan par ready rahega.",
                )

        # A name given after we asked whose udhaar.
        if session.awaiting_name:
            session.awaiting_name = False
            return self._udhaar(session, t, say)

        if is_goodbye(t):
            return say("Thank you. Call any time.",
                       "Nandri anna. Eppo venalum call pannunga.",
                       "Dhanyavaad bhaiya. Kabhi bhi call karna.")

        if _has_any(t, ("udhaar", "udhar", "kadan", "bakaya", "balance", "due")):
            return self._udhaar(session, t, say)

        item = find_item(t)
        if item:
            price, unit, stock, _ = self.items[item]
            qty = find_qty(t)
            wants_order = _has_any(t, (
                "venum", "chahiye", "order", "kudunga", "de do", "want", "need",
                "buy", "vaanganum", "lena", "pack", "keep", "vechirunga"))
            asks_stock = _has_any(t, (
                "irukka", "iruka", "hai kya", "stock", "available", "milega", "kidaikuma"))
            asks_price = _has_any(t, (
                "evlo", "kitna", "price", "rate", "cost", "vilai", "daam"))
            if wants_order:
                if qty <= 0:
                    return say(
                        f"Please say how many {unit} {item} you want (more than zero).",
                        f"Evlo {unit} {item} venum nu sollunga anna (zero ku mela).",
                        f"Kitna {unit} {item} chahiye batao bhaiya (zero se zyada).")
                if qty > stock:
                    return say(
                        f"Sorry, only {fmt_qty(stock)} {unit} {item} is in stock now.",
                        f"Sorry anna, ippo {fmt_qty(stock)} {unit} {item} dhaan stock irukku.",
                        f"Sorry bhaiya, abhi sirf {fmt_qty(stock)} {unit} {item} stock hai.")
                total = int(round(price * qty))
                session.pending = {"item": item, "qty": qty, "total": total}
                return say(
                    f"{fmt_qty(qty)} {unit} {item} is {total} rupees. Shall I confirm the order?",
                    f"{fmt_qty(qty)} {unit} {item} {total} rupees aagum anna. Order confirm pannava?",
                    f"{fmt_qty(qty)} {unit} {item} {total} rupees hoga bhaiya. Order confirm karun?")
            if asks_stock:
                return say(
                    f"Yes, {item} is in stock. {fmt_qty(stock)} {unit} left, {price} rupees per {unit}.",
                    f"Aama anna, {item} stock irukku. {fmt_qty(stock)} {unit} irukku, oru {unit} {price} rupees.",
                    f"Haan bhaiya, {item} stock hai. {fmt_qty(stock)} {unit} bacha hai, ek {unit} {price} rupees.")
            if asks_price:
                return say(
                    f"{item} is {price} rupees per {unit}.",
                    f"{item} oru {unit} {price} rupees anna.",
                    f"{item} ek {unit} {price} rupees hai bhaiya.")
            return say(
                f"We have {item} at {price} rupees per {unit}. Say order if you want it.",
                f"{item} irukku anna, oru {unit} {price} rupees. Venumna order sollunga.",
                f"{item} hai bhaiya, ek {unit} {price} rupees. Chahiye to order bolo.")

        if _has_any(t, ("hello", "hi", "vanakkam", "namaste", "hey")):
            return GREETING[session.lang]

        return say(
            "Sorry, I did not catch that. Ask like this. Two kg rice venum. Or milk irukka. Or my udhaar balance.",
            "Sorry anna, puriyala. Ippadi kelunga. Rendu kg arisi venum. Illa paal irukka. Illa en kadan evlo.",
            "Sorry bhaiya, samajh nahi aaya. Aise bolo. Do kg chawal chahiye. Ya doodh hai kya. Ya mera udhaar bakaya.")

    def catalog(self):
        """Read-only snapshot of live stock and sample udhaar book."""
        return {
            "items": [
                {
                    "name": name,
                    "price": price,
                    "unit": unit,
                    "stock": stock,
                    "aliases": list(aliases),
                }
                for name, (price, unit, stock, aliases) in self.items.items()
            ],
            "udhaar": [
                {"name": name, "balance": balance}
                for name, balance in self.udhaar.items()
            ],
        }

    def _udhaar(self, session, t, say):
        name = next((n for n in self.udhaar if re.search(rf"\b{re.escape(n)}\b", t)), None)
        if name is None:
            session.awaiting_name = True
            return say("Whose udhaar should I check? Please say the name.",
                       "Yaaru kadan check pannanum anna? Peru sollunga.",
                       "Kiska udhaar check karun bhaiya? Naam batao.")
        bal = self.udhaar[name]
        if bal == 0:
            return say(f"{name.title()} has no pending udhaar. All clear.",
                       f"{name.title()} ku kadan illa anna. Ellam clear.",
                       f"{name.title()} ka koi bakaya nahi hai bhaiya. Sab clear hai.")
        return say(f"{name.title()} udhaar balance is {bal} rupees.",
                   f"{name.title()} kadan {bal} rupees irukku anna.",
                   f"{name.title()} ka udhaar bakaya {bal} rupees hai bhaiya.")
