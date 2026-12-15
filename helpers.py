from datetime import date, datetime

ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
        "Ten", "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen",
        "Seventeen", "Eighteen", "Nineteen"]
TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two_digits(n):
    if n < 20:
        return ONES[n]
    return (TENS[n // 10] + " " + ONES[n % 10]).strip()


def _three_digits(n):
    hundred, rest = divmod(n, 100)
    words = ""
    if hundred:
        words = ONES[hundred] + " Hundred"
        if rest:
            words += " "
    return words + _two_digits(rest)


def amount_in_words(amount):
    """Indian numbering: 1,25,000 -> One Lakh Twenty Five Thousand"""
    amount = round(float(amount), 2)
    rupees = int(amount)
    paise = int(round((amount - rupees) * 100))
    if rupees == 0:
        words = "Zero"
    else:
        parts = []
        crore, rupees = divmod(rupees, 10000000)
        lakh, rupees = divmod(rupees, 100000)
        thousand, rupees = divmod(rupees, 1000)
        if crore:
            parts.append(_three_digits(crore) + " Crore")
        if lakh:
            parts.append(_two_digits(lakh) + " Lakh")
        if thousand:
            parts.append(_two_digits(thousand) + " Thousand")
        if rupees:
            parts.append(_three_digits(rupees))
        words = " ".join(parts)
    result = "Rupees " + words
    if paise:
        result += " and " + _two_digits(paise) + " Paise"
    return result + " Only"


def inr(value):
    """Format a number with Indian commas, e.g. 125000 -> 1,25,000.00"""
    value = float(value or 0)
    neg = value < 0
    whole, dec = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups) + "," + tail
    return ("-" if neg else "") + whole + "." + dec


def parse_date(s):
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except ValueError:
        return None


def days_left(s):
    d = parse_date(s)
    if not d:
        return None
    return (d - date.today()).days


def nice_date(s):
    d = parse_date(s)
    return d.strftime("%d %b %Y") if d else ""
