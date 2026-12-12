import csv
import re
from collections import defaultdict

import numpy as np
from catboost import CatBoostClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold

from decisions import adjust, choose, dialogue_score
from prices import candidates, full_price

CATEGORIES = ["Goods", "Transport", "Realty", "Services"]


def normalize(text):
    text = re.sub(r"\d+", "#", text.lower().replace("ё", "е"))
    return " ".join(text.split())


def features(chat):
    messages = chat.messages
    matches = list(candidates(chat))
    for j, (i, m) in enumerate(matches):
        text = messages[i]["text"]
        left = normalize(text[:m.start()])
        right = normalize(text[m.end():])
        previous = normalize(messages[i-1]["text"]) if i else ""
        following = normalize(messages[i+1]["text"]) if i+1 < len(messages) else ""
        digits = re.sub(r"\D", "", m["num"])
        value = float(digits or 0)
        unit = (m["unit"] or "").strip().lower()
        context = f"^{left[-65:]} @ {right[:65]}$"
        dialogue = f"{previous[-55:]} | {context} | {following[:55]}"
        flags = [
            *[chat.category == name for name in CATEGORIES],
            len(messages), i, i / len(messages), len(matches), j, len(matches)-j-1,
            len(left), len(right), len(text), len(digits), value,
            len(digits)-len(digits.rstrip("0")), digits.startswith("0"),
            value % 5 == 0, value % 50 == 0, 1900 <= value <= 2035,
            "." in m["num"], "," in m["num"], " " in m["num"],
            bool(unit), unit.startswith("м"), unit == "м", bool(m["currency"]),
            i > 0 and m[0] in messages[i-1]["text"],
            right.startswith("?"), "?" in right, left.endswith(("за","до","по")),
            left.endswith(("-", "–", "—")), right.startswith(("-", "–", "—")),
            left.endswith(("в","на","с","от")), "#" in left, "#" in right,
            bool(re.search(r"бюдж|макс|готов|предл|потолок|рассчит|есть|могу", left)),
            bool(re.search(r"отда|заб|возьм|прод|куп|уступ|готов|рассмотр|можно", context)),
            bool(re.search(r"скид|скин|доплат|обмен|достав|торг", context)),
            bool(re.search(r"сколько|бюдж|предл|цен|сумм|рассчит", previous)),
            bool(re.search(r"нет|мало|низк|дешев|отдам|край|торг|извин", following)),
            bool(re.match(r"(шт|лет|год|км|час|дн|см|мм|м2|мин|%|:|гб|кг)", right)),
            bool(re.search(r"[а-яa-z]$", text[:m.start()], re.I)),
            bool(re.match(r"[а-яa-z]", text[m.end():], re.I)),
        ]
        scale = 1
        if unit.startswith(("м", "лям", "лим")):
            scale = 1_000_000
        elif unit:
            scale = 1000
        if re.search(r"[.,]\d{1,2}$", m["num"]):
            scale /= 10 ** len(re.split("[.,]", m["num"])[-1])
        yield chat.id, m[0], chat.target == m[0], flags, context, dialogue, value * scale


def text_scores(texts, labels, groups):
    # Каждый обучающий диалог оценивает модель, которая его не видела.
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=4,
                        sublinear_tf=True)
    vectorizer.fit(texts[:len(labels)])
    x = vectorizer.transform(texts)
    n = len(labels)
    labels = np.asarray(labels)
    scores = np.zeros(len(texts))
    folds = GroupKFold(5)
    for train, holdout in folds.split(x[:n], labels, groups):
        model = LogisticRegression(C=12, solver="liblinear", tol=.001)
        model.fit(x[train], labels[train])
        scores[holdout] = model.decision_function(x[holdout])
        scores[n:] += model.decision_function(x[n:]) / folds.n_splits
    return scores


def design_matrix(train, test):
    rows = [row for chat in train for row in features(chat)]
    n = len(rows)
    rows.extend(row for chat in test for row in features(chat))
    ids, spans, labels, flags, contexts, dialogues, amounts = zip(*rows)
    local = text_scores(contexts, labels[:n], ids[:n])
    full = text_scores(dialogues, labels[:n], ids[:n])
    by_chat = defaultdict(list)
    for i, key in enumerate(ids):
        by_chat[key].append(i)
    rival = [max((local[k] for k in by_chat[key] if k != i), default=-10)
             for i, key in enumerate(ids)]
    # Сравнение с другими предложениями в том же диалоге.
    comparison = []
    for i, key in enumerate(ids):
        others = [k for k in by_chat[key] if local[k] > -1 and k != i]
        comparison.append([any(amounts[k] > amounts[i] for k in others),
                           any(amounts[k] < amounts[i] for k in others)])
    x = np.column_stack([flags, local, full, rival, comparison])
    return rows, n, x


def fit_boosters(x, labels):
    n = len(labels)
    scores = []
    for seed, depth in enumerate((5, 6, 7)):
        model = CatBoostClassifier(iterations=430, depth=depth, learning_rate=.075,
                               verbose=False, allow_writing_files=False, random_seed=seed)
        model.fit(x[:n], np.asarray(labels[:n], dtype=int))
        scores.append(model.predict_proba(x[n:])[:, 1])
    return np.mean(scores, axis=0)


def score_candidates(train, test):
    rows, n, x = design_matrix(train, test)
    scores = fit_boosters(x, [row[2] for row in rows[:n]])
    return rows[:n], rows[n:], scores


def seller_context(chat, i):
    def seller(j):
        if 0 <= j < len(chat.messages) and chat.messages[j]["side"]:
            return normalize(chat.messages[j]["text"])
        return ""
    return seller(i - 1)[-100:], seller(i + 1)[:100]


def select_answers(chats, rows, scores):
    offers = defaultdict(list)
    matches = ((chat, i, m) for chat in chats for i, m in candidates(chat))
    for row, score, (chat, i, match) in zip(rows, scores, matches, strict=True):
        key, span, _, _, context, _, amount = row
        left, right = context[1:-1].split(" @ ", 1)
        score = adjust(score, left, right)
        question, response = seller_context(chat, i)
        score = dialogue_score(score, left, right, question, response)
        span = full_price(chat.messages[i]["text"], match)
        offers[key].append((score, amount, span))
    return [choose(chat.category, offers[chat.id]) for chat in chats]


def evaluate(chats, answers):
    results = []
    for name in CATEGORIES:
        pairs = [(c.target, a) for c, a in zip(chats, answers) if c.category == name]
        p = sum(a != "NONE" for t, a in pairs)
        t = sum(t != "NONE" for t, a in pairs)
        correct = sum(t == a != "NONE" for t, a in pairs)
        results.append(2 * correct / (p + t))
        print(name, p, t, correct, round(results[-1], 5))
    print("Macro F1", np.mean(results))


def save(chats, answers, path="answer.csv"):
    if len({c.id for c in chats}) != len(chats):
        raise ValueError("Повторяющийся chat_id")
    rows = []
    for chat, price in zip(chats, answers, strict=True):
        if not price or (price != "NONE" and not any(
            not m["side"] and price in m["text"] for m in chat.messages
        )):
            raise ValueError(f"Некорректная цена для {chat.id}")
        rows.append((chat.id, price))
    with open(path, "w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["chat_id", "target_price"])
        writer.writerows(rows)
