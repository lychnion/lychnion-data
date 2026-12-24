"""Tests for tool/check_translations.py.

    python3 -I -m unittest discover -s tool -p 'test_*.py'
"""
import json
import tempfile
import unittest
from pathlib import Path

import check_translations as ct

TERMS = ct.load_terms("en", "ja")

# The error that started this (lychnion/lychnion#1): the phone model turned
# "snug but not too tight" into 「しっかりと縛って」.
SNAKEBITE = ("• Apply a sterile bandage or dress over the bite, ensuring it is snug but not too tight. "
             "This can help\nimmobilize the area and reduce the spread of venom.")
SNAKEBITE_BAD = "・かまれた部分をしっかりと縛って固定してください。これは毒の広がりを抑えるのに役立ちます。"
SNAKEBITE_OK = ("・かまれた部分の上に、滅菌された包帯または被覆材を当てます。ぴったりと当てますが、きつく締めすぎないようにします。"
                "これは、その部分を動かないようにし、毒の広がりを抑えるのに役立つことがあります。")


def entry(source, text, **extra):
    return ct.passage_key(source), {"source": source, "text": text, "reviewed": False, **extra}


def flags(source, text, src="en", dst="ja", **extra):
    key, e = entry(source, text, **extra)
    return ct.check_entry(key, e, src, dst, TERMS)


class Snakebite(unittest.TestCase):
    def test_tie_firmly_is_flagged(self):
        found, _ = flags(SNAKEBITE, SNAKEBITE_BAD)
        items = {item for check, item, _, level in found if check == "words" and level == "warning"}
        self.assertIn("not-too-tight", items)  # the limit is lost
        self.assertIn("tight-firm", items)  # しっかり added
        self.assertIn("tie-bind", items)  # 縛る added

    def test_stored_translation_is_not_flagged(self):
        found, _ = flags(SNAKEBITE, SNAKEBITE_OK)
        items = {item for _, item, _, _ in found}
        self.assertFalse(items & {"not-too-tight", "tight-firm", "tie-bind"}, found)

    def test_lost_number_fails(self):
        found, _ = flags("• Rewarm the feet in water at 40°C for 15 to 30 minutes.",
                         "・足を40°Cのお湯で15分温めます。")
        errors = [(item, msg) for check, item, msg, level in found if level == "error"]
        self.assertEqual([item for item, _ in errors], ["30"])


class Numbers(unittest.TestCase):
    def nums(self, text, lang):
        return dict(ct.numbers(text, lang)[0])

    def test_same_numbers_in_other_writing(self):
        cases = [
            ("令和７年の山岳遭難は３，１２２件", "en", "Mountain accidents in Reiwa 7 (2025): 3,122"),
            ("最大で約19万9千人", "en", "up to about 199,000 people"),
            ("約８割", "en", "about 80%"),
            ("令和6年（2024年）には", "en", "in Reiwa 6 (2024)"),
            ("正月三が日（1月1日～3日）", "en", "The first 3 days of the New Year (January 1 to 3)"),
            ("四輪駆動車", "en", "four-wheel drive"),
            ("十分に休ませます", "en", "let them rest enough"),
        ]
        for ja, _, en in cases:
            with self.subTest(ja=ja):
                self.assertEqual(self.nums(ja, "ja"), self.nums(en, "en"))

    def test_english_manual_layout_is_ignored(self):
        en = ("16-40. In the event of a snakebite (see figure 4-1 on page 50.)\nChapter 4\n50 TC 21-3\n"
              "Change into dry socks at least twice daily.")
        self.assertEqual(self.nums(en, "en"), self.nums("少なくとも1日2回、乾いた靴下にはき替えます。", "ja"))

    def test_fahrenheit_with_ordinal_sign(self):
        self.assertEqual(self.nums("below 95ºF (35ºC)", "en"), {"95": 1, "35": 1})
        self.assertEqual(ct.numbers("below 95ºF (35ºC)", "en")[1]["95"], {"°F": 1})

    def test_unit_change_fails(self):
        found = ct.check_numbers("Keep the bandage on for 10 minutes.", "en", "包帯を10時間当てておきます。", "ja")
        self.assertEqual(len(found), 1)
        self.assertIn("unit min in the original, h in the translation", found[0][1])

    def test_dose_unit_change_with_space_fails(self):
        found = ct.check_numbers("Give 500 mg.", "en", "500 g を与えます。", "ja")
        self.assertEqual([n for n, _ in found], ["500"])
        found = ct.check_numbers("500 mg を与えます。", "ja", "Give 500 g.", "en")
        self.assertEqual([n for n, _ in found], ["500"])

    def test_minus_sign_is_kept(self):
        for ja in ("5℃以下", "5度以下"):
            with self.subTest(ja=ja):
                self.assertEqual([n for n, _ in ct.check_numbers("below -5°C", "en", ja, "ja")], ["-5", "5"])
        self.assertEqual(ct.check_numbers("below minus 5°C", "en", "−5℃以下", "ja"), [])
        self.assertEqual(ct.check_numbers("below -5°C", "en", "氷点下5度以下", "ja"), [])
        self.assertEqual(ct.check_numbers("3-5 minutes; TC 4-02.3", "en", "3〜5分。TC 4-02.3", "ja"), [])

    def test_critical_unit_on_one_side_fails(self):
        self.assertEqual(len(ct.check_numbers("Give 5 mg.", "en", "5を与えます。", "ja")), 1)
        self.assertEqual(len(ct.check_numbers("Give 20 mcg.", "en", "20 mgを与えます。", "ja")), 1)
        self.assertEqual(len(ct.check_numbers("for 3 h", "en", "3分間", "ja")), 1)
        self.assertEqual(ct.check_numbers("30 degrees", "en", "30度", "ja"), [])

    def test_kanji_minutes(self):
        self.assertEqual(ct.check_numbers("Wait 5 minutes, then 20 minutes.", "en", "五分待ち、次に二十分待ちます。", "ja"), [])
        self.assertEqual(ct.check_numbers("Rest enough. Never again.", "en", "十分に休み、二度としません。", "ja"), [])

    def test_same_number_with_two_units(self):
        src = "Give 5 mg and wait 5 minutes."
        self.assertEqual(ct.check_numbers(src, "en", "5 mgを与え、5分待ちます。", "ja"), [])
        for ja in ("5 mgを与え、5時間待ちます。", "5を与え、5分待ちます。"):
            with self.subTest(ja=ja):
                self.assertEqual([n for n, _ in ct.check_numbers(src, "en", ja, "ja")], ["5"])

    def test_rates(self):
        self.assertEqual(len(ct.check_numbers("Give 0.1 mg/kg.", "en", "0.1 mgを与えます。", "ja")), 1)
        self.assertEqual(len(ct.check_numbers("Give 5 mg per kg.", "en", "5 mgを与えます。", "ja")), 1)
        self.assertEqual(len(ct.check_numbers("Press 100 per minute.", "en", "100回/時間押します。", "ja")), 1)
        self.assertEqual(ct.check_numbers("時速200kmで流れる", "ja", "flows at 200 km/h", "en"), [])
        self.assertEqual(ct.check_numbers("時速200kmで流れる", "ja", "flows at 200 km per hour", "en"), [])

    def test_below_zero(self):
        self.assertEqual(len(ct.check_numbers("5 degrees below zero", "en", "5度", "ja")), 2)
        self.assertEqual(ct.check_numbers("5 degrees below zero", "en", "氷点下5度", "ja"), [])
        self.assertEqual(ct.check_numbers("negative 5°C", "en", "零下5℃", "ja"), [])

    def test_doses_in_words(self):
        self.assertEqual(len(ct.check_numbers("Take one tablet.", "en", "二錠飲みます。", "ja")), 2)
        self.assertEqual(ct.check_numbers("Take one tablet.", "en", "1錠飲みます。", "ja"), [])
        self.assertEqual(len(ct.check_numbers("Take 5 tablets.", "en", "5飲みます。", "ja")), 1)

    def test_wrong_year_in_brackets(self):
        self.assertEqual(len(ct.check_numbers("令和8年", "ja", "Reiwa 8 (2020)", "en")), 1)

    def test_month_names(self):
        self.assertEqual(ct.check_numbers("March to the shelter.", "en", "避難所へ向かいます。", "ja"), [])
        self.assertEqual(ct.check_numbers("例年1~3月に集中", "ja", "mostly from January to March", "en"), [])
        self.assertEqual(ct.check_numbers("Wait 1 second.", "en", "1秒待ちます。", "ja"), [])

    def test_swapped_numbers_warn(self):
        self.assertEqual(ct.check_order("Give 5 mg of A, then 10 mg of B.", "en", "Aを10 mg、Bを5 mg与えます。", "ja"),
                         [("order", "numbers with units in another order: 5, 10 in the original, "
                                    "10, 5 in the translation")])
        self.assertEqual(ct.check_order("Give 5 mg of A, then 10 mg of B.", "en", "Aを5 mg、Bを10 mg与えます。", "ja"), [])

    def test_japanese_minus_after_a_word(self):
        # The sign follows は or が in normal Japanese; it must not be lost.
        for ja in ("気温は氷点下5℃", "気温はマイナス5℃です", "外は-5℃", "外は−5℃", "気温が零下5度"):
            with self.subTest(ja=ja):
                self.assertEqual([n for n, _ in ct.check_numbers("The temperature is 5 °C", "en", ja, "ja")],
                                 ["-5", "5"])
                self.assertEqual(ct.check_numbers("The temperature is -5 °C", "en", ja, "ja"), [])
        self.assertEqual(len(ct.check_numbers("気温は氷点下5度", "ja", "The temperature is 5 degrees", "en")), 2)
        self.assertEqual(ct.check_numbers("COVID-19 and 3-5 days", "en", "COVID-19と3-5日", "ja"), [])

    def test_two_level_rates(self):
        self.assertTrue(ct.check_numbers("5 mg/kg/day", "en", "5 mg/kg", "ja"))
        self.assertTrue(ct.check_numbers("5 mg/kg/dose", "en", "5 mg/kg/日", "ja"))
        self.assertEqual(ct.check_numbers("5 mg/kg/day", "en", "5 mg/kg/日", "ja"), [])
        self.assertEqual(ct.check_numbers("5 mg per day", "en", "5mg/日", "ja"), [])
        self.assertEqual(ct.check_numbers("5 mg/kg/dose", "en", "5 mg/kg/回", "ja"), [])

    def test_spoons(self):
        for en in ("2 teaspoons of salt", "2 tsp of salt"):
            with self.subTest(en=en):
                self.assertTrue(ct.check_numbers(en, "en", "塩大さじ2", "ja"))
                self.assertEqual(ct.check_numbers(en, "en", "塩小さじ2", "ja"), [])
        self.assertEqual(ct.check_numbers("1 tablespoon of sugar", "en", "砂糖大さじ一", "ja"), [])
        self.assertEqual(ct.check_numbers("1 cup of water", "en", "水1杯", "ja"), [])
        self.assertTrue(ct.check_numbers("1 cup of water", "en", "水1 tbsp", "ja"))

    def test_lost_frequency_and_time(self):
        self.assertTrue(ct.check_numbers("Give 5 mg daily.", "en", "5mgを与えます。", "ja"))
        self.assertEqual(ct.check_numbers("Give 5 mg daily.", "en", "毎日5mgを与えます。", "ja"), [])
        self.assertEqual(ct.check_numbers("Prepare for earthquakes in daily life.", "en", "日頃から備えます。", "ja"), [])
        self.assertTrue(ct.check_numbers("Wait 5 minutes.", "en", "5待ちます。", "ja"))
        self.assertEqual(ct.check_numbers("100 to 120 per minute", "en", "1分間に100〜120回", "ja"), [])

    def test_fahrenheit_is_not_japanese_degrees(self):
        self.assertTrue(ct.check_numbers("38 °F", "en", "体温38度", "ja"))
        self.assertEqual(ct.check_numbers("a slope of 30 degrees", "en", "30度の斜面", "ja"), [])

    def test_compound_number_words_and_formulas(self):
        self.assertEqual(ct.check_numbers("twenty-five people, a dozen eggs", "en", "25人、卵12個", "ja"), [])
        self.assertEqual(ct.check_numbers("CO₂ in 1 m²", "en", "1 m²のCO₂", "ja"), [])

    def test_minus_with_number_words(self):
        for en, ja in (("It is minus five degrees", "気温は5度"), ("five degrees below zero", "5度"),
                       ("negative five °C", "5℃"), ("5 degrees", "マイナス五度")):
            with self.subTest(en=en, ja=ja):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))
        self.assertEqual(ct.check_numbers("It is minus five degrees", "en", "マイナス五度", "ja"), [])

    def test_dashes_as_minus(self):
        for en in ("It is –5 °C", "It is ‑5 °C", "It is —5 °C"):
            with self.subTest(en=en):
                self.assertTrue(ct.check_numbers(en, "en", "5℃", "ja"))
                self.assertEqual(ct.check_numbers(en, "en", "‐5℃", "ja"), [])
        self.assertEqual(ct.check_numbers("3–5 days", "en", "3〜5日", "ja"), [])

    def test_frequencies(self):
        ja = "1錠を毎日服用する。"
        self.assertEqual(ct.check_numbers("Take 1 tablet daily.", "en", ja, "ja"), [])
        for en in ("Take 1 tablet weekly.", "Take 1 tablet every week.", "Take 1 tablet monthly.",
                   "Take 1 tablet every other day."):
            with self.subTest(en=en):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))
        self.assertEqual(ct.check_numbers("Take 1 tablet every other day.", "en", "隔日で1錠服用する。", "ja"), [])
        self.assertEqual(ct.check_numbers("3 times a day", "en", "1日3回", "ja"), [])
        self.assertEqual(ct.check_numbers("Updated every hour", "en", "1時間ごとに更新", "ja"), [])
        self.assertEqual(ct.check_numbers("every second counts; each person can help", "en",
                                          "一刻を争います。一人ひとりが助けられます。", "ja"), [])

    def test_rate_is_not_a_duration(self):
        self.assertTrue(ct.check_numbers("Give 5 mg per day.", "en", "5mgを1日間与える。", "ja"))
        self.assertTrue(ct.check_numbers("Give 5 mg for 1 day.", "en", "5mg/日を与える。", "ja"))
        self.assertEqual(ct.check_numbers("Give 5 mg for 1 day.", "en", "5mgを1日間与える。", "ja"), [])

    def test_japanese_ascii_units_and_case(self):
        self.assertEqual(ct.check_numbers("100 km/h", "en", "100km/h", "ja"), [])
        self.assertEqual(ct.check_numbers("5 mL/kg", "en", "5mL/Kg", "ja"), [])
        self.assertEqual(ct.check_numbers("for the second time", "en", "2度目", "ja"), [])

    def test_rate_with_an(self):
        self.assertTrue(ct.check_numbers("Give 100 ml an hour.", "en", "100mlを与えます。", "ja"))
        self.assertEqual(ct.check_numbers("Give 100 ml an hour.", "en", "1時間に100mlを与えます。", "ja"), [])
        self.assertEqual(ct.check_numbers("Check once an hour.", "en", "1時間に1回確認します。", "ja"), [])

    def test_ratios(self):
        self.assertTrue(ct.check_numbers("Mix bleach and water 1:10.", "en", "漂白剤と水を10:1で混ぜます。", "ja"))
        self.assertEqual(ct.check_numbers("Mix bleach and water 1:10.", "en", "漂白剤と水を1：10で混ぜます。", "ja"), [])
        self.assertEqual(ct.check_numbers("at 10:30", "en", "10時30分に", "ja"), [])
        self.assertTrue(ct.check_numbers("at 10:30", "en", "10時40分に", "ja"))

    def test_frequency_on_one_side_only(self):
        self.assertTrue(ct.check_numbers("Use 1 mL monthly.", "en", "1mLを1個使います。", "ja"))
        self.assertEqual(ct.check_numbers("50 km/h", "en", "50km/hで走る", "ja"), [])

    def test_compound_durations(self):
        for en, ja in (("1 hour 30 minutes", "1時間30分"), ("1 minute 30 seconds", "1分30秒"),
                       ("1 day 3 hours", "1日3時間"), ("1 week 2 days", "1週間2日")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertEqual(ct.check_numbers("3 tablets a day", "en", "1日3錠", "ja"), [])

    def test_concentrations(self):
        self.assertTrue(ct.check_numbers("Give 5 mg/mL.", "en", "5 mgを与える。", "ja"))
        self.assertTrue(ct.check_numbers("5 mg/mL", "en", "5 mg/L", "ja"))
        self.assertTrue(ct.check_numbers("5 mg/m²", "en", "5 mg", "ja"))
        self.assertEqual(ct.check_numbers("5 mg/mL", "en", "5 mg/mL", "ja"), [])

    def test_more_frequencies(self):
        for en in ("Take 5 mg every night.", "Take 5 mg every morning.", "Take 5 mg yearly."):
            with self.subTest(en=en):
                self.assertTrue(ct.check_numbers(en, "en", "5 mgを服用する。", "ja"))
        self.assertEqual(ct.check_numbers("Take 5 mg every night.", "en", "毎晩5 mgを服用する。", "ja"), [])

    def test_label_with_colon_is_not_a_ratio(self):
        self.assertEqual(ct.check_numbers("Step 1: wait 5 minutes.", "en", "手順1：5分待つ。", "ja"), [])
        self.assertTrue(ct.check_numbers("Wait 2:30 minutes.", "en", "2:30時間待つ。", "ja"))

    def test_japanese_area_rate(self):
        self.assertEqual(ct.check_numbers("5 mg/m²", "en", "5mg/m²", "ja"), [])
        self.assertTrue(ct.check_numbers("5 mg/m²", "en", "5mg/m", "ja"))
        self.assertTrue(ct.check_numbers("5 mg/dL", "en", "5mg", "ja"))

    def test_common_correct_japanese_passes(self):
        for en, ja in (("10 to 15 days", "10日-15日"), ("10 to 15 minutes", "10分-15分"),
                       ("3 times a week", "週3回"), ("once a month", "月に1回"), ("5 days a week", "週5日"),
                       ("a second-degree burn", "2度の熱傷"), ("give it in 2 doses", "2度に分けて与える"),
                       ("about an hour", "約1時間"), ("2 tablets at a time", "1回2錠"),
                       ("5 m per second", "毎秒5m"), ("2 capsules", "2カプセル"), ("5 ug", "5μg")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("3 times a week", "en", "週3日", "ja"))
        self.assertTrue(ct.check_numbers("38 °C", "en", "38度以上の熱", "ja") == [])
        self.assertTrue(ct.check_numbers("38 °F", "en", "38度以上の熱", "ja"))
        self.assertTrue(ct.check_numbers("-15 °C", "en", "外は15℃", "ja"))

    def test_minus_after_a_counter(self):
        self.assertTrue(ct.check_numbers("Keep for 3 days at 5 °C.", "en", "3日間-5℃で保管する。", "ja"))
        self.assertEqual(ct.check_numbers("Keep for 3 days at -5 °C.", "en", "3日間-5℃で保管する。", "ja"), [])
        self.assertEqual(ct.check_numbers("Store at -18 °C.", "en", "保管温度-18℃", "ja"), [])
        self.assertEqual(ct.check_numbers("5 to 10 °C, 1 to 2 hours", "en", "5℃-10℃、1時間-2時間", "ja"), [])

    def test_more_correct_japanese_passes(self):
        for en, ja in (("Replace twice a year.", "年に2回交換する。"), ("once a year", "年1回"),
                       ("Drink 2 liters of water a day.", "1日に2リットルの水を飲む。"),
                       ("The daily limit is 4 g.", "1日の上限は4 g。"), ("5 kg", "5キロ"), ("5 km", "5キロ"),
                       ("a room of 10 m²", "10㎡の部屋"), ("second-degree burn", "2度の火傷"),
                       ("second-degree burn", "Ⅱ度熱傷"), ("first- and second-degree burns", "1度と2度の熱傷"),
                       ("38 degrees and 40 degrees", "38度と40度"), ("half an hour", "30分"),
                       ("an hour or two", "1〜2時間"), ("98.6 °F", "華氏98.6度"), ("3 %", "3パーセント"),
                       ("3 times a day", "一日3回"), ("every other week", "隔週"), ("every other day", "1日おき"),
                       ("100 km/h", "100km/時"), ("wait for a day", "1日待つ")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("5 kg", "en", "5キロメートル", "ja"))
        self.assertTrue(ct.check_numbers("98.6 °F", "en", "摂氏98.6度", "ja"))
        self.assertTrue(ct.check_numbers("Drink 2 liters of water a day.", "en", "2リットルの水を飲む。", "ja"))

    def test_durations_and_dosing_forms(self):
        for en, ja in (("Symptoms last a week.", "症状は1週間続く。"), ("a day ago", "1日前"),
                       ("An hour before meals", "食事の1時間前"), ("a week later", "1週間後"),
                       ("at least an hour", "最低1時間"), ("Rest a day.", "1日休む。"),
                       ("Take 2 tablets, 3 times a day.", "1回2錠、1日3回服用する。"),
                       ("Take 2 tablets, 3 times a day.", "1日3回、1回2錠服用する。"),
                       ("Take a tablet a day.", "1日1錠服用する。"), ("2 tablets at a time", "1回2錠"),
                       ("5 mg per kg every 4 hours", "1回5mg/kg、4時間ごと"),
                       ("Apply 2 times.", "2度塗る。"), ("twice a day", "1日2度"),
                       ("second- or third-degree burns", "2度または3度の熱傷"),
                       ("30 seconds to 1 minute", "30秒-1分"), ("10 minutes to 1 hour", "10分-1時間"),
                       ("every 21 days", "21日おき"), ("Use 3 m2.", "3㎡を使う。"), ("CO2", "CO₂")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("Take 2 tablets, 3 times a day.", "en", "1回3錠、1日2回服用する。", "ja")
                        or ct.check_order("Take 2 tablets, 3 times a day.", "en", "1回3錠、1日2回服用する。", "ja"))
        self.assertTrue(ct.check_numbers("Drink 2 liters of water a day.", "en", "2リットルの水を飲む。", "ja"))
        self.assertTrue(ct.check_numbers("Store at 38 °C.", "en", "2度塗る。", "ja"))

    def test_time_a_day_and_or_ranges(self):
        for en, ja in (("Apply for 10 minutes a day.", "1日10分当てる。"), ("2 hours a day", "1日2時間"),
                       ("1 day 3 hours", "1日3時間"), ("1 or 2 tablets", "1〜2錠"), ("1 or 2 minutes", "1〜2分"),
                       ("at 10-minute intervals", "10分間隔で"), ("a 2-hour wait", "2時間の待機"),
                       ("Drink 2 cups a day.", "1日2杯飲む。"), ("once every 2 weeks", "2週間に1回"),
                       ("a 1:1 ratio", "1対1の割合")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("Apply for 10 minutes a day.", "en", "1日20分当てる。", "ja"))
        self.assertTrue(ct.check_numbers("Apply for 10 minutes a week.", "en", "1日10分当てる。", "ja"))

    def test_once_a_day_and_vessels(self):
        for en, ja in (("Take 5 mg once a day.", "1日1回5mgを服用する。"), ("Take 2 tablets once a day.", "1日1回2錠"),
                       ("once a week", "週1回5mg"[:3]), ("Take 5 mg once every 2 days.", "2日に1回5mgを服用する。"),
                       ("Take 2 tablets, 3 times a day.", "1回2錠、1日3回"), ("Drink 1 glass of water.", "水1杯を飲む。"),
                       ("a glass of water", "コップ1杯の水"), ("Add 1 spoonful.", "小さじ1杯を加える。"),
                       ("a 10-mg dose", "10mgの用量"), ("a 1 to 10 dilution", "1対10の希釈"),
                       ("at 3:30", "3時30分に"), ("at 3:30", "3時半に"), ("zero", "0"), ("0 °C", "零度")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("Take 5 mg once a day.", "en", "1日2回5mgを服用する。", "ja"))
        self.assertTrue(ct.check_numbers("a 5-mg tablet", "en", "5gの錠剤", "ja"))

    def test_long_digit_runs_are_fast(self):
        import time
        start = time.monotonic()
        ct.check_numbers("1" * 20000, "en", "1" * 20000, "ja")
        self.assertLess(time.monotonic() - start, 2)

    def test_month_year_rates_one_or_two_and_burns(self):
        for en, ja in (("once a month", "1か月に1回"), ("once a year", "1年に1回"),
                       ("once or twice a day", "1日1〜2回"), ("one or two tablets", "1〜2錠"),
                       ("one to two tablets", "1〜2錠"), ("Give 5 mg once.", "1回5mgを与える。"),
                       ("first-, second- and third-degree burns", "1度、2度、3度の熱傷"),
                       ("burns of second degree or higher", "2度以上のやけど"),
                       ("The burn is second degree.", "やけどは2度です。"), ("Third degree burns", "熱傷3度"),
                       ("Take once or twice a week.", "週1〜2回服用します。"), ("once or twice a week", "週に1〜2回"),
                       ("once or twice a month", "月1〜2回"), ("Take 1-2 times a week.", "週1〜2回")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("second-degree burn", "en", "3度の熱傷", "ja"))
        self.assertTrue(ct.check_numbers("Rinse once or twice.", "en", "2回洗う。", "ja"))
        self.assertTrue(ct.check_numbers("once or twice a week", "en", "月1〜2回", "ja"))
        self.assertTrue(ct.check_numbers("Cool the burn with water at 20 °C.", "en", "20℃以下の水でやけどを冷やす。", "ja") == [])

    def test_cpr_and_spray_counts(self):
        ok = (("Give 30 compressions then 2 breaths.", "30回の胸骨圧迫の後、人工呼吸2回を行う。"),
              ("30 chest compressions and 2 rescue breaths", "胸骨圧迫30回と人工呼吸2回"),
              ("Give 2 sprays 3 times a day.", "1日3回2噴霧"), ("2 puffs 4 times a day", "1日4回2吸入"))
        for en, ja in ok:
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        for en, ja in (("Give 30 compressions then 2 breaths.", "2回圧迫し、30回人工呼吸する。"),
                       ("30 chest compressions and 2 rescue breaths", "胸骨圧迫2回と人工呼吸30回"),
                       ("Give 2 sprays 3 times a day.", "1日2回3噴霧"), ("2 puffs 4 times a day", "1日2回4吸入")):
            with self.subTest(swapped=ja):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))

    def test_common_cpr_and_inhaler_wording(self):
        for en, ja in (("Give 30 compressions.", "30回押す。"), ("Give 30 compressions.", "胸の真ん中を30回押す。"),
                       ("Give 30 compressions.", "胸骨圧迫（30回）"), ("Give 30 compressions.", "心臓マッサージを30回"),
                       ("Give 2 breaths.", "息を2回吹き込む。"), ("Give 2 breaths.", "人工呼吸は2回行う。"),
                       ("Give 2 breaths.", "2回、息を吹き込む。"), ("Take 2 puffs.", "2回吸入する。"),
                       ("Use 1 spray.", "1回噴霧する。"), ("Take 2 puffs.", "吸入を2回行う。"),
                       ("Push at 100 to 120 compressions per minute.", "1分間に100〜120回のテンポで胸骨圧迫する。"),
                       ("Take 2 puffs.", "1回2吸入"), ("2 puffs", "2パフ")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("Give 30 compressions then 2 breaths.", "en",
                                         "2回押して、30回息を吹き込む。", "ja"))
        for en, ja in (("Compress 30 times and breathe 2 times.", "30回息を吹き込み、2回圧迫する。"),
                       ("Press the chest 30 times then blow twice.", "胸を2回押し、30回吹き込む。")):
            with self.subTest(swapped=ja):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))
        for en, ja in (("Compress 30 times and breathe 2 times.", "30回圧迫し、2回息を吹き込む。"),
                       ("Press the chest 30 times then blow twice.", "胸を30回押し、2回吹き込む。"),
                       ("Give 5 back blows then 5 thrusts.", "5回叩き、5回押す。")):
            with self.subTest(correct=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])

    def test_inhaler_frequency_swaps(self):
        for en, ja in (("Use 3 sprays once a day.", "各鼻孔に1回、1日3回噴霧"),
                       ("Use 2 sprays once a day.", "各鼻孔に1回ずつ、1日2回噴霧"),
                       ("Take 2 puffs once a day.", "1回ずつ吸入、1日2回"),
                       ("Use 1 spray 3 times a day.", "各鼻孔に3回、1日1回噴霧")):
            with self.subTest(swapped=ja):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))
        for en, ja in (("Use 1 spray 3 times a day.", "各鼻孔に1回、1日3回噴霧"),
                       ("Use 1 spray twice a day.", "各鼻孔に1回ずつ、1日2回噴霧"),
                       ("Take 2 puffs 3 times a day.", "1日3回、2回吸入")):
            with self.subTest(correct=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])

    def test_mixing_parts_and_spoons(self):
        en = "Mix 1 part bleach with 9 parts water."
        for ja in ("漂白剤1に対して水9の割合で混ぜる。", "漂白剤1:水9で混ぜる。", "漂白剤1、水9の割合"):
            with self.subTest(correct=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        for ja in ("漂白剤9に対して水1の割合で混ぜる。", "漂白剤9:水1で混ぜる。", "水1に対して漂白剤9"):
            with self.subTest(swapped=ja):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))
        self.assertTrue(ct.check_numbers("Mix 8 spoons of sugar and 1 spoon of salt.", "en", "砂糖1杯、塩8杯", "ja"))
        self.assertTrue(ct.check_numbers("8 spoons of sugar", "en", "砂糖8", "ja"))
        self.assertEqual(ct.check_numbers("8 spoons of sugar", "en", "砂糖8さじ", "ja"), [])
        for en, ja in (("8 level teaspoons of sugar", "砂糖小さじ8"), ("2 level tablets", "2錠"),
                       ("2 full glasses of water", "コップ2杯の水"), ("1 heaping tablespoon", "大さじ1")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])

    def test_fractions_and_more_dilution_wordings(self):
        for en, ja in (("1/2 teaspoon of salt", "塩小さじ1/2"), ("1/4 teaspoon", "小さじ1/4"),
                       ("1/2 tablespoon", "大さじ1/2"), ("1 1/2 teaspoons", "小さじ1と1/2"), ("5 mg/kg", "5mg/kg")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("1/2 teaspoon", "en", "小さじ2", "ja"))
        en = "Mix 1 part bleach with 9 parts water."
        for ja in ("漂白剤1に水9を加えて混ぜます。", "水9と漂白剤1を混ぜます。", "漂白剤1水9", "漂白剤を1、水を9",
                   "水と漂白剤を9対1で混ぜます。", "漂白剤と水を1対9の割合で混ぜます。", "漂白剤：水＝1：9"):
            with self.subTest(correct=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        for ja in ("漂白剤9に水1を加えて混ぜます。", "水と漂白剤を1対9で混ぜます。", "漂白剤：水＝9：1"):
            with self.subTest(swapped=ja):
                self.assertTrue(ct.check_numbers(en, "en", ja, "ja"))
        self.assertEqual(ct.check_numbers("mix 1 part salt with 8 parts water", "en", "塩1に水8", "ja"), [])

    def test_burn_sentences_are_fast(self):
        import time
        start = time.monotonic()
        ct.numbers("やけど" + "大さじ" * 20000, "ja")
        self.assertLess(time.monotonic() - start, 2)

    def test_regressions_against_main(self):
        for en, ja in (("Check every 1 week.", "1週間ごとに確認する。"), ("Check every 1 hour.", "1時間ごとに確認する。"),
                       ("A ratio of 3 to 1.", "3対1の割合。"), ("Mix 3 to 1.", "3対1で混ぜる。"), ("Ratio 1 to 10", "1対10"),
                       ("The minimum daily liquid requirement is about 3.75 quarts (3.5 liters) per day.",
                        "水分の最低量は、1日あたり約3.75クオート（3.5リットル）です。"),
                       ("2 capsules", "2カプセル"), ("wait 3 to 5 days", "3〜5日待つ"),
                       ("Every year in January to March.", "例年1〜3月に多発します。"),
                       ("It happens every year.", "毎年起こる。"), ("Mix 3 parts to 1 part.", "3対1で混ぜる。"),
                       ("2 and 1/2 teaspoons", "小さじ2と1/2杯"),
                       ("Give 1 to 2 tablespoons", "大さじ1〜2杯"), ("1/2 to 1 teaspoon", "小さじ1/2〜1杯"),
                       ("1 to 2 tablespoons", "大さじ1から2杯"),
                       ("Drink 1 to 2 cups of water.", "水を1〜2杯飲む。"), ("Mix 1 part with 4 parts water.", "1:4の割合で水と混ぜる。"),
                       ("Give 1 and a half tablespoons.", "大さじ1杯半。"), ("Between 36 and 37 degrees.", "36〜37度。"),
                       ("Daily, 2 times per day.", "毎日、1日2回。"),
                       ("Press at 100 to 120 per minute.", "1分間に100〜120回の速さで押す。")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("Take 2 tablets.", "en", "2カプセルを服用する。", "ja"))
        self.assertTrue(ct.check_numbers("A ratio of 3 to 1.", "en", "1対3の割合。", "ja"))
        self.assertTrue(ct.check_numbers("Press at 100 to 120 per minute.", "en", "1分間に100〜120日の速さ", "ja"))
        self.assertTrue(ct.check_numbers("Give 1 to 2 tablespoons", "en", "小さじ1〜2杯", "ja"))
        en = "The daily need is 3.5 liters a day; drink it over the day."
        self.assertTrue(ct.check_numbers("The need is 3.5 liters a day and 1 liter a day for children.", "en",
                                         "1日に3.5リットル、子どもは1週に1リットル。", "ja"))

    def test_weekly_dose_and_more(self):
        for en, ja in (("Take 2 tablets once a week.", "週1回2錠。"), ("Take 2 mg once a week", "週1回2mg"),
                       ("Take 2 tablets once a month.", "月1回2錠。"), ("sleep 8 hours a night", "毎晩8時間眠る"),
                       ("5 or 10 mg", "5または10 mg"), ("a 3 degree burn", "3度のやけど")):
            with self.subTest(ja=ja):
                self.assertEqual(ct.check_numbers(en, "en", ja, "ja"), [])
        self.assertTrue(ct.check_numbers("8 hours a night", "en", "8時間", "ja"))

    def test_phone_number(self):
        self.assertEqual(ct.check_numbers("119番に電話します", "ja", "Call 110.", "en"),
                         [("110", "110 in the translation, not in the original"),
                          ("119", "119 in the original, missing in the translation")])


class Meaning(unittest.TestCase):
    """The same number that says something else (lychnion/lychnion-data#26)."""

    def errors(self, src, dst):
        a, b = ("ja", "en") if not src.isascii() and dst.isascii() else ("en", "ja")
        return ct.check_numbers(src, a, dst, b)

    def warnings(self, src, dst):
        return ct.check_meaning(src, "en", dst, "ja")["warning"]

    def flagged(self, pairs):
        for en, ja in pairs:
            with self.subTest(flagged=en, ja=ja):
                self.assertTrue(self.errors(en, ja))

    def passes(self, pairs):
        for en, ja in pairs:
            with self.subTest(passes=en, ja=ja):
                self.assertEqual(self.errors(en, ja), [])
                self.assertEqual(self.warnings(en, ja), [])

    def warned(self, pairs):
        for en, ja in pairs:
            with self.subTest(warned=en, ja=ja):
                self.assertEqual(self.errors(en, ja), [])
                self.assertTrue(self.warnings(en, ja))

    def test_each_time_and_per_dose(self):
        self.flagged((("Take 5 mg per dose.", "5mgを服用する。"), ("Take 5 mg each time.", "5mgを服用する。"),
                      ("Take 5 mg.", "毎回5mgを服用する。"),
                      ("1000 mg per dose, 4000 mg per day", "1日1000mg、1回4000mg")))
        self.warned((("Rinse each time.", "すすぐ。"), ("Take 5 mg per dose, up to 20 mg per day.", "5mg、1日20mgまで"),
                     ("400 mg, up to 1200 mg a day", "1日400mg、最大1200mg")))
        self.passes((("Take 5 mg per dose.", "1回5mgを服用する。"), ("Take 5 mg each time.", "毎回5mgを服用する。"),
                     ("Take 5 mg each time.", "5mgずつ服用する。"), ("Take 2 tablets at a time, 3 times a day.", "2錠を1日3回服用する。"),
                     ("5 mg per dose, up to 20 mg per day", "1回5mg、1日20mgまで"),
                     ("Wash your hands every time you go out.", "外出するたびに手を洗う。")))

    def test_daily_limit(self):
        self.flagged((("Take up to 1000 mg.", "1日1000mgまで。"), ("Take up to 1000 mg per day.", "1000mgまで。"),
                      ("Take 1 tablet, up to 1000 mg.", "1錠、1日1000mgまで。"), ("up to 1000 mg", "1日最大1000mg"),
                      ("up to 1000 mg for 1 day", "1日最大1000mg")))
        self.passes((("up to 1000 mg a day", "1日1000mgまで"), ("a maximum of 1000 mg daily", "1日最大1000mg"),
                     ("maximum 1000 mg per day", "1日の上限は1000mg")))

    def test_substances_and_spoons(self):
        en = "1 tsp salt and 8 tsp sugar"
        self.flagged(((en, "塩小さじ8、砂糖小さじ1"), (en, "塩を小さじ8杯、砂糖を小さじ1杯混ぜる。"),
                      ("Mix 6 level teaspoons of sugar and 1/2 teaspoon of salt.", "小さじ6の塩と小さじ1/2の砂糖を混ぜる。")))
        self.passes(((en, "塩小さじ1、砂糖小さじ8"), (en, "砂糖小さじ8、塩小さじ1"),
                     ("Mix 6 level teaspoons of sugar and 1/2 teaspoon of salt in 1 liter of water.",
                      "水1リットルに砂糖小さじ6杯と塩小さじ1/2杯を溶かす。"),
                     ("Add 1 teaspoon of salt to 1 liter of water.", "1リットルの水に小さじ1の塩を入れる。")))

    def test_interval_or_duration(self):
        self.flagged((("Take 1 tablet every 6 hours.", "1錠を6時間服用する。"), ("every 4 hours", "4時間"),
                      ("for 4 hours", "4時間に1回"), ("for 4 hours", "4時間ごと"), ("every 4 hours", "4時間に2回"),
                      ("every 4 hours", "6時間に1回"), ("Take 1 tablet every 6 hours.", "6時間に1回服用する。")))
        self.passes((("every 4 hours", "4時間に1回"), ("once every 4 hours", "4時間に1回"), ("once every 4 hours", "4時間ごと"),
                     ("Take 1 tablet every 4 to 6 hours.", "4〜6時間に1回、1錠を服用する。"), ("once every two days", "2日に1回"),
                     ("every 2 days", "2日に一度"), ("at 30-minute intervals", "30分間隔で"),
                     ("Leave at least 4 hours between doses.", "4時間以上の間隔をあける。")))

    def test_direction_of_a_limit(self):
        self.flagged((("under 12", "12歳以上"), ("aged 12 and over", "12歳未満"), ("12 or younger", "12歳以上"),
                      ("Do not give to children under 12.", "12歳以上の子どもには与えない。"),
                      ("Take no more than 4 tablets a day.", "1日4錠以上服用する。"), ("up to 4 tablets", "4錠以上"),
                      ("38 °C or higher", "38℃以下"), ("Stay at least 10 m away.", "10m以内にいる。"),
                      ("12歳以上", "under 12")))
        self.passes((("under 12", "12歳未満"), ("aged 12 or over", "12歳以上"), ("over 38 °C", "38℃を超える"),
                     ("Do not give to children under 12.", "12歳未満の子どもには与えない。"),
                     ("Do not take more than 4 g a day.", "1日4gを超えて服用しないでください。"),
                     ("Never exceed 4 tablets in 24 hours.", "24時間に4錠を超えてはいけない。"),
                     ("above 104 °F or 40 °C", "104°Fまたは40°Cを超える"), ("at least 2 times a day", "少なくとも1日2回"),
                     ("Over the past 10 years it increased.", "過去10年間に増えた。")))
        # Lost on one side, or the same thing said the other way round
        self.warned((("up to 1000 mg", "1000 mg"), ("Do not take more than 4 g a day.", "1日4gまでにしてください。"), ("at least 5 minutes", "5分"),
                     ("Do not eat for at least 2 hours.", "2時間以内は食べない。")))

    def test_dropped_unit(self):
        self.flagged((("Rest for 3 days.", "3の間休む。"), ("for 3 weeks", "3。"), ("3日間休む。", "Rest for 3.")))
        self.warned((("Rest for 3 days.", "3休む。"), ("Press 5 cm deep.", "5押す。")))
        self.passes((("Rest for 3 days.", "3日間休む。"), ("2 or 3 days", "2、3日"), ("a 3-day holiday", "3連休"),
                     ("a 1 year old", "1歳"), ("October 15 and 16", "10月15日・16日"), ("a 5 m by 3 m room", "5m×3mの部屋")))

    def test_unit_change_of_one_occurrence(self):
        self.flagged((("Wait 5 minutes, then 5 minutes.", "5分待ち、次に5時間待つ。"), ("5 days, then 5 days", "5日、次に5週間"),
                      ("5 days and 5 weeks", "5日と5日"), ("in May", "5か月で")))
        self.passes((("Wait 5 minutes, then 5 minutes.", "5分待ち、次に5分待つ。"), ("5 days and 5 weeks", "5日と5週間"),
                     ("in May", "5月に")))

    def test_reversed_range(self):
        self.flagged((("10–15 minutes", "15〜10分"), ("10 to 15 mL", "15〜10mL"), ("5 °C to 10 °C", "10℃〜5℃")))
        self.passes((("10–15 minutes", "10〜15分"), ("from 15 to 10 minutes", "15分から10分"), ("5 °C to 10 °C", "5℃〜10℃")))

    def test_area_is_not_length(self):
        self.flagged((("10 m²", "10m"), ("10 m2", "10 m"), ("10 m³", "10㎡"), ("10 m²", "10"),
                      ("10 square meters", "10平方センチメートル"), ("50 mg per m²", "50 mg/m")))
        self.passes((("10 m²", "10㎡"), ("10 square meters", "10平方メートル"), ("10 cm²", "10平方センチメートル"),
                     ("3 cubic meters", "3m³"), ("50 mg per m²", "50 mg/m²")))

    def test_comma_list_of_phone_numbers(self):
        self.passes((("Call 119,110,118.", "119、110、118に電話する。"),))
        self.flagged((("Call 119,110,118.", "119、110、117に電話する。"), ("119,110,118", "119、110"),
                      ("119,110 people", "119人と110人"), ("119,110,118 people", "119、110、118人"), ("1,000,000 people", "1人")))

    def test_minus_sign_as_range(self):
        self.passes((("5−10 °C", "5〜10℃"), ("5 − 10 °C", "5〜10℃"), ("5 to 10 °C", "5℃−10℃"), ("−5−10 °C", "−5〜10℃")))
        self.flagged((("5−10 °C", "5〜−10℃"), ("5−10 °C", "−5〜10℃"), ("−10 °C", "10℃"), ("5 to −10 °C", "5〜10℃"),
                      ("Keep for 3 days at 5 °C.", "3日間−5℃で保管する。")))

    def both_ways(self, check, pairs):
        check(pairs)
        for en, ja in pairs:
            with self.subTest(source=ja, translation=en):
                found = ct.check_numbers(ja, "ja", en, "en")
                self.assertTrue(found) if check == self.flagged else self.assertEqual(found, [])

    def test_minus_after_a_word_with_a_unit_character(self):
        # 温度 ends in 度, which is not a unit there
        words = ("保存温度", "温度", "薬は温度", "最低温度", "気温は", "最低気温", "湿度")
        for word in words:
            for minus in "−-":
                self.both_ways(self.flagged, (("Store it at 18 °C.", f"{word}{minus}18度で保管する。"),
                                              ("Store it at 18 °C.", f"{word}{minus}18℃で保管する。")))
                self.both_ways(self.passes, (("Store it at −18 °C.", f"{word}{minus}18度で保管する。"),
                                             ("Store it at -18 °C.", f"{word}{minus}18℃で保管する。")))
        self.both_ways(self.passes, (("5 to 10 °C", "5度−10度"), ("5 to 10 °C", "5度 − 10度"), ("5 °C − 10 °C", "5〜10℃"),
                                     ("between −5 and 10 °C", "−5−10度")))
        self.both_ways(self.flagged, (("5 to 10 °C", "5度〜−10度"), ("5 to 10 °C", "温度−5度〜10度")))

    def test_one_dose_every_some_hours(self):
        self.both_ways(self.passes, (("Take one dose every 6 hours.", "6時間ごとに1回服用する。"),
                                     ("Take 1 dose every 8 hours.", "8時間ごとに1回"), ("Take 1 dose every 8 hours.", "8時間に1回"),
                                     ("Take a dose once every 8 hours.", "8時間ごとに1回、1回分"),
                                     ("Use 1 puff every 6 hours.", "6時間ごとに1回吸入する。"), ("every 8 hours", "8時間ごとに1回"),
                                     ("Wait at least 4 hours before the next dose.", "次の服用まで4時間以上あける。"),
                                     ("Do not eat for at least 4 hours.", "4時間以上あける。")))
        self.both_ways(self.flagged, (("2 doses every 8 hours", "8時間ごとに1回"), ("1 dose every 8 hours", "8時間ごとに2回"),
                                      ("1 dose every 8 hours", "8時間ごと"), ("1 tablet every 8 hours", "8時間ごとに1回"),
                                      ("2 tablets every 8 hours", "8時間に1回、1錠"),
                                      ("once for 2 days", "2日に1回"), ("once after 4 hours", "4時間に1回")))

    def test_amount_of_a_solution(self):
        self.both_ways(self.passes, (("200 ml of salt water", "塩を溶かした水200ml"), ("500 ml of sugar water", "砂糖水500ml"),
                                     ("500 ml of sugar water", "500mlの砂糖水"), ("200 ml of water", "200mlの塩を溶かした水"),
                                     ("200 ml of bleach solution", "漂白剤の溶液200ml")))
        self.both_ways(self.flagged, (("1 tsp salt and 8 tsp sugar in 200 ml of salt water",
                                       "塩水200mlに塩小さじ8、砂糖小さじ1"),))

    def test_other_words_for_each_time(self):
        self.both_ways(self.passes, (("Use 2 drops per application.", "1回に2滴使う。"), ("Take 2 tablets in one go.", "1回に2錠飲む。"),
                                     ("The dose for adults is 2 tablets.", "大人は1回2錠。")))
        self.both_ways(self.flagged, (("Take 2 tablets.", "1回に2錠飲む。"),))

    def test_limits_with_exceptions_and_negations(self):
        unless = "Do not take this unless you are 12 or older."
        self.warned(((unless, "12歳未満は服用しないでください。"),))
        self.assertEqual(ct.check_numbers("12歳未満は服用しないでください。", "ja", unless, "en"), [])
        self.both_ways(self.passes, ((unless, "12歳以上でなければ服用しないでください。"),
                                     ("Do not give it except to people aged 12 or older.", "12歳以上の人以外には与えない。"),
                                     ("aged 6 to under 12", "6歳以上12歳未満")))
        self.both_ways(self.flagged, (("Do not take this if you are under 12.", "12歳以上は服用しないでください。"),
                                      (unless, "12歳未満でなければ服用しないでください。")))
        self.warned(((unless, "12歳以上は服用しないでください。"), ("Do not take more than 4 tablets.", "4錠以上服用する。"),
                     ("Take more than 4 tablets.", "4錠を超えて服用しない。")))

    def test_other_phrases_for_an_interval(self):
        # Correct translations that a pattern may not know must not fail the build
        self.both_ways(self.passes, (
            [("Take it every 6 hours.", ja) for ja in (
                "服用間隔は6時間です。", "投与間隔は6時間とする。", "6時間くらいの間隔で服用する。", "6時間程度ごとに服用する。",
                "6時間をおいて服用する。", "6時間たってから次を服用する。", "6時間の間をおいて服用する。", "6時間ずつあけて服用する。",
                "6時間経つごとに服用する。", "6時間おきくらいに服用する。")]
            + [("Take it every 4 to 6 hours.", ja) for ja in (
                "4時間〜6時間ごとに服用する。", "4時間から6時間おきに服用する。", "4時間から6時間ごとに服用する。", "服用間隔は4〜6時間です。")]
            + [("Take it at 6-hour intervals.", "服用間隔は6時間です。"), ("The interval between doses is 6 hours.", "6時間ごとに服用する。")]))
        for en, ja in (("Switch rescuers every 2 minutes.", "2分を目安に交代する。"), ("Take it every 6 hours.", "6時間後に再び服用する。")):
            self.warned(((en, ja),))
            self.assertEqual(ct.check_numbers(ja, "ja", en, "en"), [])
        self.both_ways(self.flagged, [("Take it every 6 hours.", ja) for ja in ("6時間服用する。", "6時間の間服用する。", "間隔をあけずに6時間服用する。")]
                       + [("Take it for 6 hours.", ja) for ja in ("6時間ごとに服用する。", "服用間隔は6時間です。", "4時間〜6時間ごとに服用する。")])
        self.warned((("Take it for 6 hours.", "6時間あけて服用する。"),))

    def test_ordinals_and_a_unit_said_once(self):
        self.both_ways(self.passes, (("On day 3, change the dressing.", "3日目に包帯を交換する。"), ("Do this in week 2.", "2週目に行う。"),
                                     ("Year 2 after the disaster.", "被災後2年目。"), ("See month 3.", "3か月目を見る。"),
                                     ("Children in grade 6 can help.", "6年生は手伝える。"), ("Day 1. Check the wound.", "1日目。傷を確認する。")))
        for en, ja in (("Keep a stock for 3 days, ideally 7.", "3日分、できれば7日分を備蓄する。"),
                       ("Keep a stock for 3 days, ideally 7 days.", "3日分、できれば7を備蓄する。")):
            self.warned(((en, ja),))
        self.both_ways(self.flagged, (("Rest for 3 days.", "3の間休む。"), ("Rest for 3.", "3日間休む。"), ("Rest for 2.", "2週間休む。")))

    def test_dilutions(self):
        self.both_ways(self.passes, (("Soak in 1 litre of bleach-diluted water.", "漂白剤で薄めた水1Lに浸す。"),
                                     ("Soak in 1 litre of bleach-diluted water.", "1Lの漂白剤を薄めた水に浸す。"),
                                     ("Soak in 2 litres of water with bleach.", "漂白剤を溶かした水2Lに浸す。")))
        self.warned((("Soak in 1 litre of diluted bleach.", "漂白剤を溶かした水1Lに浸す。"),))
        self.both_ways(self.flagged, (("Mix 2 cups of water with 1 cup of bleach.", "水1カップに漂白剤2カップを混ぜる。"),
                                      ("Dilute 1 cup of bleach in 2 cups of water.", "漂白剤2カップを水1カップで薄める。"),
                                      ("Boil 1 litre of water.", "塩1Lを沸かす。"), ("Dissolve 1 tsp of salt.", "砂糖小さじ1を溶かす。")))

    def test_more_ways_to_turn_a_limit(self):
        # Correct: not an error, but always a warning, because the directions are opposite
        pairs = (("Not for children under 12.", "12歳以上しか使えません。"),
                 ("Not for children under 12.", "12歳以上しかしない。"),
                 ("Do not give it until the child is 12 or older.", "12歳未満には与えない。"),
                 ("Never carry it with fewer than 2 people.", "2人以上でないと運ばない。"),
                 ("Cool the burn for no less than 10 minutes.", "10分未満でやめずに冷やす。"))
        self.warned(pairs)
        for en, ja in pairs:
            self.assertEqual(ct.check_numbers(ja, "ja", en, "en"), [])
        self.both_ways(self.passes, (("Cool it until it is below 40 °C.", "40℃未満になるまで冷ます。"),
                                     ("However, give it to children under 12.", "しかし、12歳未満の子供には与える。"),
                                     ("Constantly keep it at 40 °C or less.", "絶えず40℃以下に保つ。")))

    def test_words_that_only_look_like_an_exception(self):
        self.both_ways(self.flagged, (("However, give it to children under 12.", "しかし、12歳以上の子供には与える。"),
                                      ("However, keep the water below 40 °C.", "しかし、お湯は40℃以上に保つ。"),
                                      ("Also, keep the water below 40 °C.", "しかも、お湯は40℃以上に保つ。"),
                                      ("Heat to at least 75 °C.", "75℃以下になるまで加熱する。"),
                                      ("Cool it to below 40 °C.", "40℃以上になるまで冷ます。"),
                                      ("Cool it until it is below 40 °C.", "40℃以上になるまで冷ます。"),
                                      ("Wait until it is under 40 °C.", "40℃以上で待つ。"),
                                      ("Constantly keep it at 40 °C or less.", "絶えず40℃以上に保つ。"),
                                      ("Children under 12 can take it.", "もしかして12歳以上の子供が服用できる。")))

    def test_amount_per_interval_and_range_labels(self):
        self.both_ways(self.passes, (("Take 1 tablet every 6 hours.", "6時間に1錠服用する。"), ("Take 1 tablet every 6 hours.", "6時間につき1錠"),
                                     ("Children in grades 1 to 3 can help.", "1〜3年生は手伝える。"), ("Check it every 5 minutes.", "5分刻みで確認する。")))
        self.both_ways(self.flagged, (("Take 3 tablets every 6 hours.", "6時間に1錠服用する。"), ("Take 1 tablet every 6 hours.", "6時間、1錠服用する。"),
                                      ("Check it for 5 minutes.", "5分刻みで確認する。")))
        self.warned((("Replace it every 5 years.", "5年で交換する。"),))
        self.assertEqual(ct.check_numbers("5年で交換する。", "ja", "Replace it every 5 years.", "en"), [])

    def test_kanji_numbers_before_units(self):
        self.passes((("50 mg", "五十mg"), ("100 mg", "百mg"), ("150 mL", "百五十mL"), ("200 milliliters", "二百ミリリットル"),
                     ("120 compressions", "百二十回の胸骨圧迫")))
        self.flagged((("50 mg", "五mg"), ("50 mg", "五百mg"), ("150 mL", "百五mL"), ("100 mg", "百g")))
        self.assertEqual(ct.numbers("十分に、百貨店、百分率、千葉県、二度と", "ja")[0], {})

    def test_composed_number_words(self):
        self.passes((("two hundred mg", "200mg"), ("one hundred twenty mL", "120mL"), ("three thousand people", "3000人"),
                     ("one hundred and twenty-five", "125"), ("two hundred and five people", "205人")))
        self.flagged((("two hundred mg", "100mg"), ("two hundred mg", "2mg"), ("one hundred and twenty mL", "100mL"),
                      ("three thousand people", "3人"), ("one hundred 20-mg tablets", "120mg")))

    def test_new_flags_reach_headings_and_can_be_accepted(self):
        accept = [{"check": "numbers", "item": "limit 12", "for": ct.passage_key("12歳以上"), "reason": "test"}]
        for given, level in (([], "error"), (accept, "accepted")):
            found, _ = ct.check_heading("Children under 12", "12歳以上", given, "en", "ja")
            self.assertEqual([lvl for _, _, _, lvl in found], [level])
        found, _ = ct.check_heading("Up to 4 tablets", "4錠", [], "en", "ja")
        self.assertEqual([lvl for _, _, _, lvl in found], ["warning"])
        found, _ = flags("up to 1000 mg", "1000 mg")
        self.assertEqual([lvl for _, _, _, lvl in found if lvl == "error"], [])
        self.assertIn(("numbers", "limit 1000"), [(c, i) for c, i, _, _ in found])

    def test_long_input_is_fast(self):
        import time
        days = range(2000)
        for en, ja in (("Take 5 mg every 4 hours, up to 20 mg per day, " * 200, "1回5mgを4時間に1回、1日20mgまで、" * 200),
                       (" ".join(f"{i} days" for i in days), " ".join(str(i) for i in days)),
                       (" ".join(str(i) for i in days), "、".join(f"{i}日" for i in days)),
                       (" ".join(f"at least {i} days," for i in days), "、".join(f"{i}日以上" for i in days)),
                       (" ".join(f"every {i} hours," for i in days), "、".join(f"{i}時間" for i in days)),
                       ("at least about the " * 500, "百" * 10000), ("1 tsp a " * 1000, "塩" * 10000),
                       ("one hundred " * 1000, "毎回" * 5000)):
            for pair in ((en, "en", ja, "ja"), (ja, "ja", en, "en")):
                with self.subTest(text=pair[0][:20]):
                    start = time.monotonic()
                    ct.check_numbers(*pair)
                    self.assertLess(time.monotonic() - start, 5)


class Words(unittest.TestCase):
    def items(self, src, dst, a="en", b="ja"):
        return [g for g, _ in ct.check_words(src, a, dst, b, TERMS)]

    def test_lost_prohibition(self):
        self.assertEqual(self.items("Do not rub frostbitten skin.", "凍傷の皮膚をこすります。"), ["prohibition"])

    def test_lost_urgency_japanese_to_english(self):
        self.assertEqual(self.items("すぐに高台へ避難してください。", "Evacuate to high ground.", "ja", "en"),
                         ["immediately"])

    def test_counted_per_sentence(self):
        src = "Do not rub the skin. Do not walk on frozen feet."
        self.assertEqual(self.items(src, "皮膚をこすってはいけません。凍った足で歩きます。"), ["prohibition"])
        self.assertEqual(self.items(src, "皮膚をこすってはいけません。凍った足で歩いてはいけません。"), [])

    def test_split_sentence_is_not_a_loss(self):
        src = "Crack the windows, and do not allow anyone to sleep in a running vehicle."
        self.assertEqual(self.items(src, "窓を少し開けます。また、エンジンがかかっている車の中で誰も寝かせてはいけません。"), [])

    def test_common_words_are_not_matches(self):
        # 非常に is "very", not 常に "always"; できるだけ is not だけ "only".
        self.assertEqual(self.items("This is very dangerous; move as far as possible.",
                                    "非常に危険です。できるだけ遠くへ移動します。"), [])


class Exceptions(unittest.TestCase):
    SRC, DST = "Rest for 2 hours.", "休みます。"

    def accept(self, reason="said in the next sentence", text=DST):
        return [{"check": "numbers", "item": "2", "for": ct.passage_key(text), "reason": reason}]

    def test_accepted_with_reason(self):
        found, unused = flags(self.SRC, self.DST, accept=self.accept())
        self.assertEqual([lvl for _, _, _, lvl in found], ["accepted"])
        self.assertEqual(unused, [])

    def test_exception_without_reason_does_not_count(self):
        found, _ = flags(self.SRC, self.DST, accept=self.accept(" "))
        self.assertEqual([lvl for _, _, _, lvl in found], ["error"])

    def test_edited_translation_brings_the_flag_back(self):
        found, unused = flags(self.SRC, "少し休みます。", accept=self.accept())
        self.assertEqual([lvl for _, _, _, lvl in found], ["error"])
        self.assertIn(ct.passage_key("少し休みます。"), found[0][2])  # tells what to set
        self.assertEqual(len(unused), 1)
        self.assertIn("another translation text", unused[0])

    def test_unused_exception_is_listed(self):
        _, unused = flags(self.SRC, "2時間休みます。", accept=self.accept(text="2時間休みます。"))
        self.assertEqual(unused, ["numbers 2: no such flag any more; remove it"])

    def test_heading_exception(self):
        accept = [{"check": "numbers", "item": "1", "for": ct.passage_key("Hourly forecast"), "reason": "1時間ごと"}]
        found, _ = ct.check_heading("1時間 ごとの予報", "Hourly forecast", accept, "ja", "en")
        self.assertEqual([lvl for _, _, _, lvl in found], [])  # hourly = 1 hour: no flag
        found, unused = ct.check_heading("2時間ごとの予報", "Forecast", accept, "ja", "en")
        self.assertEqual([lvl for _, _, _, lvl in found], ["error"])
        self.assertEqual(len(unused), 1)


class Integrity(unittest.TestCase):
    def test_key_must_be_hash_of_source(self):
        found, _ = ct.check_entry("0000000000000000", {"source": "Rest.", "text": "休みます。"}, "en", "ja", TERMS)
        self.assertEqual([(c, i) for c, i, _, _ in found], [("integrity", "key")])

    def test_source_is_required(self):
        found, _ = ct.check_entry("0000000000000000", {"text": "休みます。"}, "en", "ja", TERMS)
        self.assertEqual([(c, lvl) for c, _, _, lvl in found], [("integrity", "error")])


class BadEntries(unittest.TestCase):
    def test_bad_shapes_are_integrity_errors(self):
        for e in ({"source": "Rest.", "text": None}, {"source": "Rest.", "text": "休む", "accept": "x"},
                  {"source": "Rest.", "text": "休む", "accept": ["x"]}, "text", {"source": "Rest.", "text": ["x"]},
                  {"source": "Rest.", "text": "", "accept": [{"check": ["numbers"], "item": "1"}]}):
            with self.subTest(e=e):
                found, _ = ct.check_entry(ct.passage_key("Rest."), e, "en", "ja", TERMS)
                self.assertIn("error", [lvl for _, _, _, lvl in found])


    def test_bad_heading_is_an_error(self):
        found, _ = ct.check_heading("見出し", None, [], "ja", "en")
        self.assertEqual([lvl for _, _, _, lvl in found], ["error"])


class FileAndReport(unittest.TestCase):
    def test_report_lists_flagged_passages(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "intl.firstaid.basics.ja.json"
            passages = dict([entry(SNAKEBITE, SNAKEBITE_BAD), entry("Rest for 2 hours.", "休みます。"),
                             entry("Rest.", "休みます。")])
            path.write_text(json.dumps({"headings": {"STEP 2": "手順3"}, "passages": passages},
                                       ensure_ascii=False), encoding="utf-8")
            errors, warnings = ct.check_file(path, Path(tmp) / "out", quiet=True)
            report = (Path(tmp) / "out" / "intl.firstaid.basics.ja.md").read_text(encoding="utf-8")
        self.assertEqual(errors, 3)  # 2 hours lost; heading 2 → 3 (two flags)
        self.assertEqual(warnings, 3)
        self.assertIn("snug but not too tight", report)
        self.assertIn("しっかりと縛って", report)
        self.assertIn("not reviewed", report)
        self.assertNotIn(ct.passage_key("Rest."), report)


class Updates(unittest.TestCase):
    def test_stale_entry_that_is_not_an_object(self):
        ct.print_changes({"headings": {}, "passages": {"k": "text"}}, [], "test")  # no crash

    def test_new_and_stale_passages(self):
        old_key, old = entry("Rest for 2 hours.", "2時間休みます。")
        tr = {"headings": {}, "passages": {old_key: old}}
        new, stale = ct.changes(tr, [("Rest", "Rest for 3 hours.")])
        self.assertEqual(new, [("Rest", "Rest for 3 hours.")])
        self.assertEqual([k for k, _ in stale], [old_key])


class RepositoryFiles(unittest.TestCase):
    def test_word_list_patterns_compile_for_both_languages(self):
        data = json.loads((ct.TRANSLATIONS / "terms.en-ja.json").read_text(encoding="utf-8"))
        ids = [g["id"] for g in data["groups"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(set(TERMS), set(ids))


if __name__ == "__main__":
    unittest.main()
