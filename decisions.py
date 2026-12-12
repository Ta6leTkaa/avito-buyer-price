import re

# Порог подбирается для точного совпадения всей строки, включая валюту.
THRESHOLD = {"Goods": .5, "Transport": .38, "Realty": .38, "Services": .44}


NOT_PRICE = re.compile(
    r"^(?:соток|секций|недел\w*|класс|час\w*|вечера|утра|январ\w*|феврал\w*|"
    r"марта|апрел\w*|мая|июн\w*|июл\w*|август\w*|сентябр\w*|октябр\w*|ноябр\w*|декабр\w*)\b|^:#"
)
BUDGET = re.compile(
    r"(?:бюджет(?:ом)?|потолок|расс?читыва\w*|планирую по цене|по цене планирую|"
    r"вижу цену|цену вижу в|ближе к|готов отдать|могу отдать за|не более|в пределах)"
    r"[ :–-]*(?:(?:до|в|на) *)?$"
)
OFFER = re.compile(
    r"(?:сегодня )?(?:сможем )?(?:договори|сдела(?:ете|ть)|поедете|заберу|"
    r"отдадите|готовы взять|возьмете)"
)


def adjust(score, before, after):
    """Отличаем собственный бюджет от пересказа чужой цены."""
    if NOT_PRICE.match(after):
        return 0
    if re.search(r"дорог\w*$", before) or re.match(r"[-–—]\s*#", after):
        return score * .2
    if re.search(r"(доплат\w*|скидк\w*|доставк\w*)(.{0,18})$", before):
        return score * .5
    if re.search(r"(уехал[аои]?|продан[аоы]?|купил[аи]?|покупал[аи]?|предложили|нашел) за$", before):
        return score * .18
    if re.match(r"(?:[.,! ]*|за \w+ )(?:нашел|купил[аи]?|покупал[аи]?|предложили|берут|не готов|не осилим)", after):
        return score * .2
    if re.match(r"[., ]*(?:нам |мне |очень |это |сутки |за \w+ )*дорог", after):
        return score * .2

    # В смете на ремонт «потолок» может обозначать часть комнаты.
    if "потолок" in before + after and re.search(r"монтаж|люстр|матов|карниз|натяж", before + after):
        return score
    if after.startswith(("на #", ". бюджет #", "бюджет на услугу")):
        return score
    if BUDGET.search(before) or re.match(r"[ .,!-]*(?:бюджет|потолок|если решите|не больше)\b", after):
        return max(score, .96)
    if before.endswith("за") and OFFER.match(after):
        return max(score, .96)
    if re.search(r"(?:за|бюджет) #\s*[-–—]$", before):
        return max(score, .8)
    return score


def choose(category, offers):
    best = max(offers, default=(0, 0, "NONE"))
    if best[0] < THRESHOLD[category]:
        return "NONE"
    # Среди уверенных предсказаний выбираем верхнюю границу.
    credible = [offer for offer in offers if offer[0] >= max(.55, best[0] - .18)]
    if credible:
        best = max(credible, key=lambda offer: (offer[1], offer[0]))
    return best[2]


def dialogue_score(score, left, right, question, response):
    """Уточняем смысл короткой реплики по реакции собеседника."""
    if re.match(r"(?:запас хода|пробег|за доставку|доставка|это дорого|мне дорого)", right):
        return 0
    if re.search(r"(?:скидку|доплат\w*|залог|доставк\w*)\s*(?:в|на)?$", left):
        return score * .1
    if re.search(r"(?:указано|написано|в описании|раньше стоил\w*)\s*$", left):
        return score * .1

    short = len(left + right) < 10
    if short and re.search(r"пробег|сколько (?:штук|человек|квадрат)|вес|сколько лет", question):
        return score * .1
    if short and re.search(r"бюджет|какую сумму|ваша цена|крайняя цена|сколько хотите", question):
        return max(score, .9)
    if short and re.search(r"маловато|слишком мало|за столько не|не отдам", response):
        return max(score, .88)

    if re.match(r"^(?:это )?(?:потолок|прям край|даю\b|готов купить|и по рукам)", right):
        return max(score, .95)
    if re.search(r"\b(?:предложу|могу предложить|на руках|располагаю|готов заплатить|наскреб|собрал)\s*(?:всего|только|чуть больше)?$", left):
        return max(score, .94)
    if left.endswith("за") and re.match(r"(?:купил бы|думал взять|дам|отдам|возьму|заберу|готов\b|рассмотрите|договоримся)", right):
        return max(score, .95)
    return score
