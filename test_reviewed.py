import csv
import tempfile
import unittest
from pathlib import Path

from prices import Chat
from reviewed import apply_review, review_key


class ReviewTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "changes.csv"
        self.chats = [Chat(key, "Goods", [], None) for key in ("7", "007")]
        self.original = ["NONE", "NONE"]

    def write_changes(self, *ids):
        with self.path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(["chat_id_sha256", "original", "revised", "reason"])
            for key in ids:
                writer.writerow([review_key(key), "NONE", "12,5к", "Предложение"])

    def test_only_matching_id_changes(self):
        self.write_changes("007")
        result = apply_review(self.chats, self.original, self.path)
        self.assertEqual(result, ["NONE", "12,5к"])
        self.assertEqual(self.original, ["NONE", "NONE"])

    def test_wrong_version(self):
        self.write_changes("007")
        with self.assertRaises(ValueError):
            apply_review(self.chats, ["NONE", "13000"], self.path)

    def test_unknown_or_duplicate_id(self):
        for ids in [("008",), ("007", "007")]:
            self.write_changes(*ids)
            with self.assertRaises(ValueError):
                apply_review(self.chats, self.original, self.path)
