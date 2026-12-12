"""Подсказки о роли числа в разговоре. Разметка для них не нужна."""
import re

from prices import candidates
from model import normalize


def has(pattern, text):
    return bool(re.search(pattern, text))


def intent_features(chat):
    messages = chat.messages
    seller = [normalize(m["text"]) if m["side"] else "" for m in messages]
    for i, match in candidates(chat):
        text = messages[i]["text"]
        left = normalize(text[:match.start()])[-55:]
        right = normalize(text[match.end():])[:55]
        before = " ".join(filter(None, seller[max(0, i-4):i]))[-160:]
        after = " ".join(filter(None, seller[i+1:i+5]))[:160]
        local = left + " @ " + right

        # В коротких ответах сам вопрос часто задаёт смысл числа.
        asks_price = has(r"бюдж|сколько хотите|цену|почем|по чем|предложите|на какую сумму|ваша цена|рассчитыва|за сколько", before)
        asks_size = has(r"вес|размер|площад|метраж|сколько штук|возраст|по времени|километр|пробег|какой год|сколько человек", before)
        rejection = has(r"мало|низк|нет\b|не интерес|не отдам|откаж|не готов|не смо|дешев|не продам|дорого|не устро|минимум|не получится|не пойдет|край", after)
        counter = has(r"за #|# (?:тыс|млн|руб)|#₽|#к\b|# край|могу #", after)

        budget = has(r"(бюджет|расс?читыва\w*|предел|потолок|макс\w*|на руках|могу собрать|располагаю|наскреб|есть только|не более|уложиться|на сумму|денег|в пределах|по цене|цену вижу)[^#]{0,16}$", left)
        limit = has(r"^[ ,.?!-]*(макс|край|предел|бюджет|больше нет|не больше|потолок|на руках|налич|и по рукам)", right)
        proposal = has(r"(предл[оа]\w*|готов\w*|куплю|давайте|заберу|отда\w*|возьму|дам|договори\w*|рассмотр\w*|примете|интерес появится|выкуп|можно|купить|торг)[^#]{0,14}$", left)
        action = has(r"^[^#]{0,14}(заб[еи]р|возьм|от\s*да|отд[оа]|уступ|продад|сдела|рассмотр|можно|куплю|купил бы|готов|договор|поед|приед|интерес|заплачу|дам\b)", right)
        report = has(r"(купил[аи]?|покупал\w*|наш[её]л|предложили|брали|продан\w*|выставляли|уже взял|написано|объявлени\w*|указан\w*|у вас цена|стоит|стоил\w*)[^#]{0,15}$", left)
        rejected = has(r"(дорого|дороговато|не потяну|не готов|не осилю|много|не подходит|нашел|покупал|предложили|выставили)", right[:24])
        extra = has(r"(залог|доплат|первый взнос|скидк|скин|доставк|предоплат|комисси|в месяц по)[^#]{0,15}$", left)
        measure = has(r"^(шт|чел|метр|час|лет|год|км|мм|см|кг|дн|мин|сек|соток|%|гр\b|гб|кв|руб.*достав|:#)", right)
        upper = has(r"#(?:[.,]#)?\s*[-–—]\s*$", left)
        lower = has(r"^[-–—]\s*#", right)
        direct = has(r"\b(за|до|по|на) $", left + " ")
        money = bool(match["currency"] or match["unit"])
        short = len(left + right) < 6
        # Сочетания дают сигнал даже для редких формулировок.
        positive = budget or limit or proposal or action or (asks_price and short)
        negative = report or rejected or extra or measure or (asks_size and short)
        yield [
            asks_price, asks_size, rejection, counter, budget, limit, proposal,
            action, report, rejected, extra, measure, upper, lower, direct,
            short, positive, negative, positive and not negative,
            short and (rejection or counter), direct and (money or action),
            has(r"сегодня|сразу|завтра|налич|сейчас|самовывоз", local),
            has(r"окончательн|актуальн|правильно|верно|указано|это цена|получается", local),
            has(r"по цене|торг|уступ|скидк|сколько|край|бюдж", before + after),
        ]
