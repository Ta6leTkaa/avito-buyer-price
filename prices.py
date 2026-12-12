import csv
import json
import re
from dataclasses import dataclass

# Пробел разделяет разряды только перед группой из трёх цифр.
NUMBER = r"\d+(?:[ ’\x27\xa0\u202f]\d{3}(?!\d))*(?:[.,]\d+)*"
SCALE = r"тыс(?:яч[аиу]?)?|тыщ[аиу]?|[ткk]|млн|миллион(?:а|ов)?|мил|мл|м|лям(?:а|ов)?|лимон"
CURRENCY = r"₽|руб(?:лей|ля|ль)?|р|доллар(?:а|ов)?|\$|€"
WORDS = """
один одну одна два две три четыре пять шесть семь восемь девять десять
одиннадцать двенадцать тринадцать четырнадцать пятнадцать шестнадцать
семнадцать восемнадцать девятнадцать двадцать тридцать сорок пятьдесят
шестьдесят семьдесят восемьдесят девяносто сто двести триста четыреста
пятьсот шестьсот семьсот восемьсот девятьсот тысяча тысячу тысячи тысяч
миллион миллиона миллионов лям сотку полтинник полтора полмиллиона десятку
тыщу лимон пятёрку сотен
""".split()
WORD = rf"\b(?:{'|'.join(WORDS)})\b"
PRICE = re.compile(
    rf"(?P<num>{NUMBER}|{WORD}(?: +{WORD})*)"
    rf"(?P<unit> *(?:{SCALE})\.?(?= *р(?:уб\w*)?\b)| *(?:{SCALE})(?![а-яa-z]))?"
    rf"(?P<currency>[ \xa0]*(?:{CURRENCY})(?![а-яa-z]))?", re.I
)
MASK = re.compile(r"<[^>]*>|\\u[0-9a-fA-F]{4}")


@dataclass
class Chat:
    id: str
    category: str
    messages: list
    target: str | None


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as file:
        return [Chat(row["chat_id"], row["vertical"], json.loads(row["payload"]),
                     row.get("target")) for row in csv.DictReader(file)]


def candidates(chat):
    for i, message in enumerate(chat.messages):
        if message["side"]:
            continue
        text = message["text"]
        # Сохраняем позиции символов, убирая цифры из тегов и кодов эмодзи.
        clean = MASK.sub(lambda m: "_" * len(m[0]), text)
        for match in PRICE.finditer(clean):
            yield i, match


# Второе число после миллионов обычно обозначает тысячи.
COMPOUND = re.compile(
    r"(?<!\w)(?:\d+ *(?:млн|мил|м|миллион(?:а|ов)?)|миллион)\.? +"
    r"\d{1,3}(?!\d)(?:[. ]000)?(?: *(?:тыс(?:яч)?|т)\.?)?"
    r"(?: *(?:руб(?:лей)?|р|₽))?(?!\w)", re.I
)


def full_price(text, match):
    """Расширяем фрагмент, если он входит в составную запись суммы."""
    for amount in COMPOUND.finditer(text):
        if amount.start() <= match.start() and match.end() <= amount.end():
            return amount[0]
    if re.search(r"т\.р$", match[0], re.I) and text[match.end():].startswith("."):
        return match[0] + "."
    return match[0]
