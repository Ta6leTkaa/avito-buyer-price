"""Обучение второй модели на реальных и контрастных репликах."""

import numpy as np
from scipy.sparse import hstack
from scipy.special import expit, logit
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from examples import teaching_chats
from intent import intent_features
from prices import read
from model import evaluate, features, save, score_candidates, select_answers


def cues(chats):
    return np.array([row for chat in chats for row in intent_features(chat)], dtype=float)


def second_opinion(train, test, train_rows, rows):
    examples = list(teaching_chats())
    extra = [row for chat in examples for row in features(chat)]
    labeled = train_rows + extra
    vectorizer = TfidfVectorizer(analyzer="char", ngram_range=(2, 5), min_df=2)
    texts = vectorizer.fit_transform([row[4] for row in labeled])
    unseen = vectorizer.transform([row[4] for row in rows])
    x = hstack([texts, .3 * cues(train + examples)])
    y = [row[2] for row in labeled]
    # Короткие учебные примеры иначе теряются среди тысяч обычных фраз.
    weights = [1] * len(train_rows) + [12] * len(extra)
    model = LogisticRegression(C=5, solver="liblinear", tol=.001)
    model.fit(x, y, sample_weight=weights)
    return model.decision_function(hstack([unseen, .3 * cues(test)]))


def combine(chats, rows, base, opinion):
    # Вторая модель улучшила результат на валидации только в недвижимости.
    realty = {chat.id for chat in chats if chat.category == "Realty"}
    eligible = np.array([row[0] in realty for row in rows])
    correction = np.where(eligible & (abs(opinion) > 2.5), .6 * opinion, 0)
    return select_answers(chats, rows, expit(logit(base) + correction))


def predict(train, test):
    train_rows, rows, base = score_candidates(train, test)
    opinion = second_opinion(train, test, train_rows, rows)
    return combine(test, rows, base, opinion)


if __name__ == "__main__":
    train, val, test = [read(f"{name}.csv") for name in ("train", "val", "test")]
    evaluate(val, predict(train, val))
    save(test, predict(train + val, test))
