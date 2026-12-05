
import csv
import json
import unittest
from types import SimpleNamespace
from pathlib import Path

from services.symptom_extractor import extract_symptom_mentions


CSV_PATH = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "import"
    / "exote"
    / "symptoms_exote_2026-12-02_fixed.csv"
)


def load_symptoms_from_csv():
    symptoms = []

    with open(CSV_PATH, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)

        for row in reader:
            symptom_data = json.loads(row["json_tab2"])

            symptoms.append(
                SimpleNamespace(
                    id=row["symptom_group_id"],
                    name=row["standard_name"],
                    name_vi=row["common_name_vi"],
                    symptom_data=symptom_data,
                )
            )

    return symptoms


class TestSymptomExtractorCSV(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.symptoms = load_symptoms_from_csv()

    def test_csv_loaded(self):
        self.assertEqual(len(self.symptoms), 345)

    def test_extract_vietnamese_cough(self):
        result = extract_symptom_mentions(
            "Tôi bị ho",
            self.symptoms
        )
        self.assertTrue(result)

    def test_extract_vietnamese_headache(self):
        result = extract_symptom_mentions(
            "Tôi bị đau đầu",
            self.symptoms
        )
        self.assertTrue(result)

    def test_extract_multiple_symptoms(self):
        result = extract_symptom_mentions(
            "Tôi bị ho và đau đầu",
            self.symptoms
        )
        self.assertGreaterEqual(len(result), 2)

    def test_no_symptom(self):
        result = extract_symptom_mentions(
            "Hôm nay tôi đi học",
            self.symptoms
        )
        self.assertEqual(len(result), 0)


if __name__ == "__main__":
    unittest.main()
