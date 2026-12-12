import csv
import tempfile
import unittest
from pathlib import Path

from decisions import adjust, choose
from prices import Chat, candidates
from model import save


def chat(text):
    return Chat("007", "Goods", [
        {"side": True, "text": "Отдам за 14 тысяч"},
        {"side": False, "text": text},
    ], None)


class PricesTest(unittest.TestCase):
    def test_exact_spans(self):
        for price in ["12,5к", "1 000 000", "13 тысяч", "6\xa0000\xa0₽", "шесть сотен"]:
            with self.subTest(price=price):
                offers = candidates(chat(f"За {price}?"))
                self.assertEqual([m[0] for _, m in offers], [price])

    def test_seller_and_placeholders(self):
        self.assertEqual(list(candidates(chat("Дорого <PHONE-#0>"))), [])

    def test_maximum(self):
        self.assertEqual(choose("Goods", [(.95, 12500, "12,5к"), (.9, 13000, "13 тысяч")]),
                         "13 тысяч")
        self.assertEqual(choose("Goods", []), "NONE")

    def test_rejected_price(self):
        self.assertLess(adjust(.9, "для меня", "очень дорого"), .5)

    def test_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "answer.csv"
            save([chat("За 12,5к?")], ["12,5к"], path)
            with path.open(encoding="utf-8") as file:
                self.assertEqual(list(csv.reader(file)), [
                    ["chat_id", "target_price"], ["007", "12,5к"]
                ])

    def test_compound_price(self):
        from prices import full_price

        text = "Готов предложить 4 млн 900 т за квартиру"
        for _, match in candidates(chat(text)):
            self.assertEqual(full_price(text, match), "4 млн 900 т")

    def test_seller_question(self):
        from decisions import dialogue_score

        budget = dialogue_score(.5, "", "", "какой бюджет?", "")
        weight = dialogue_score(.5, "", "", "какой вес?", "")
        self.assertGreater(budget, .8)
        self.assertLess(weight, .2)

    def test_unknown_id(self):
        from model import features, select_answers

        example = chat("За 12,5к заберу")
        example.id = "new-id"
        self.assertEqual(select_answers([example], list(features(example)), [.8]), ["12,5к"])
