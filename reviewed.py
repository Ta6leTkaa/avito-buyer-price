"""Воспроизведение ранней модели и отправки с 94 ручными исправлениями."""
import csv
from collections import defaultdict
from hashlib import sha256

from decisions import adjust, choose
from model import evaluate, save, score_candidates
from prices import read


def baseline(train, chats):
    # В ранней версии ещё не было уточнения границ и второй модели для Realty.
    _, rows, scores = score_candidates(train, chats)
    offers = defaultdict(list)
    for row, score in zip(rows, scores, strict=True):
        key, span, _, _, context, _, amount = row
        left, right = context[1:-1].split(" @ ", 1)
        offers[key].append((adjust(score, left, right), amount, span))
    return [choose(chat.category, offers[chat.id]) for chat in chats]


def review_key(chat_id):
    return sha256(chat_id.encode("utf-8")).hexdigest()


def apply_review(chats, predictions, path="review.csv"):
    positions = {review_key(chat.id): i for i, chat in enumerate(chats)}
    if len(positions) != len(chats) or len(predictions) != len(chats):
        raise ValueError("Проверьте число ответов и уникальность chat_id")
    answers = list(predictions)
    seen = set()
    with open(path, encoding="utf-8", newline="") as file:
        for line, row in enumerate(csv.DictReader(file), start=2):
            key = row["chat_id_sha256"]
            if key not in positions or key in seen or not row["reason"].strip():
                raise ValueError(f"Проверьте строку {line} в {path}")
            i = positions[key]
            if answers[i] != row["original"]:
                raise ValueError(f"Прогноз не совпал с исходным в строке {line} файла {path}")
            answers[i] = row["revised"]
            seen.add(key)
    return answers


if __name__ == "__main__":
    train, val, test = [read(f"{name}.csv") for name in ("train", "val", "test")]
    evaluate(val, baseline(train, val))
    predictions = baseline(train + val, test)
    save(test, predictions, "answer_baseline.csv")
    result = apply_review(test, predictions)
    print("Изменено ответов:", sum(a != b for a, b in zip(predictions, result)))
    save(test, result, "answer_reviewed.csv")
