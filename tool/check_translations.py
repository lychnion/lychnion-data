#!/usr/bin/env python3
"""Checks stored translations for changes in meaning, and writes a report
for the person who reviews them.

    python3 -I tool/check_translations.py [packages/translations/<id>.<lang>.json ...]

Without files it checks every translation file. The build runs it too
(tool/build_package.py, tool/add_translations.py), and so does CI.

Each passage entry holds its original ("source"), the translation ("text")
and "reviewed". The checks:

- **numbers** (error): the same numbers in original and translation, after
  reading full-width digits, Japanese era years (令和8年 = Reiwa 8 = 2026),
  month names and small English number words; and the same unit where both
  sides give one (minutes, °C, cm, litres, ...). Fails the build.
- **meaning of numbers** (error or warning, also as "numbers"): 12 or over /
  under 12, every 4 hours / for 4 hours, per dose / per day, 8 spoons of
  sugar / of salt, 10–15 / 15–10. A clear contradiction is an error. A word
  that is only missing on one side ("up to", "each time") is mostly a
  warning, because it is often said in another way.
- **words** (warning): degree, negation and urgency words that appear on
  one side only, from the reviewed word list
  packages/translations/terms.<a>-<b>.json ("not too tight" without
  「締めすぎない」, 「縛って」 without "tie"), or that are in more sentences
  on one side ("do not" twice, 「しない」 once).
- **integrity** (error): the key is the hash of the original, and the
  translation is not empty.

A flag that a person has checked and found fine gets an exception in the
entry, with a reason: "accept": [{"check": "numbers", "item": "2026",
"for": "<hash of the translation text>", "reason": "..."}]. "item" is what
the flag names (a number, "limit 12", or a word group id); "for" ties the exception to
the translation as it was checked (the error message gives it), so an edit
brings the flag back. Headings take the same list in "accept_headings":
{"<original heading>": [...]}. Exceptions that no longer match a flag or a
text are listed, so they do not pile up. The tool never changes "reviewed".

The report per file goes to build/translation-checks/<id>.<lang>.md: every
flagged passage with its original and translation. Exit status 1 when an
error is left.
"""
import functools
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TRANSLATIONS = ROOT / "packages" / "translations"
REPORTS = ROOT / "build" / "translation-checks"


def passage_key(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


# ---- numbers ---------------------------------------------------------------

ERAS = {"令和": 2018, "平成": 1988, "昭和": 1925, "reiwa": 2018, "heisei": 1988, "showa": 1925}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
         "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "fifteen": 15, "twenty": 20,
         "thirteen": 13, "fourteen": 14, "sixteen": 16, "seventeen": 17, "eighteen": 18,
         "nineteen": 19, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
         "eighty": 80, "ninety": 90, "hundred": 100}
TENS = "twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety"
ONES = "one|two|three|four|five|six|seven|eight|nine"
KANJI = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10}
# What follows a number, by language: canonical unit names.
UNITS = {
    "en": [(r"sqkm\b|(?:sq\.?|square)[ -](?:km|kilomet(?:er|re)s?)\b", "km2"),
           (r"sqcm\b|(?:sq\.?|square)[ -](?:cm|centimet(?:er|re)s?)\b", "cm2"),
           (r"sqm\b|(?:sq\.?|square)[ -](?:m|met(?:er|re)s?)\b", "m2"),
           (r"cucm\b|cubic (?:cm|centimet(?:er|re)s?)\b", "cm3"), (r"cum\b|cubic (?:m|met(?:er|re)s?)\b", "m3"),
           (r"°\s?c\b|degrees? (?:celsius|c\b)|℃", "°C"), (r"°\s?f\b|degrees? (?:fahrenheit|f\b)", "°F"),
           (r"°|degrees?\b", "deg"), (r"mcg\b|µg\b|μg\b|ug\b|micrograms?\b", "mcg"), (r"mmhg\b", "mmHg"),
           (r"iu\b|international units?\b|units?\b", "IU"), (r"cc\b", "ml"), (r"(?:tablet|pill)s?\b", "tablet"), (r"capsules?\b", "capsule"),
           (r"drops?\b", "drop"), (r"gm\b", "g"), (r"tsp\b|teaspoons?\b", "tsp"),
           (r"tbsp\b|tablespoons?\b", "tbsp"), (r"cups?\b|cupfuls?\b|glass(?:es)?\b|mugs?\b|bowls?\b", "cup"), (r"spoonfuls?\b", "tsp"), (r"spoons?\b", "spoon"),
           (r"parts? (?:of )?(?:chlorine )?bleach\b", "part-bleach"), (r"parts? (?:of )?water\b", "part-water"),
           (r"parts? (?:of )?salt\b", "part-salt"), (r"parts? (?:of )?sugar\b", "part-sugar"), (r"parts?\b", "part"),
           (r"(?:chest )?compressions?\b", "compression"), (r"(?:rescue )?breaths?\b", "breath"),
           (r"(?:sprays?|puffs?|inhalations?|pushes)\b", "spray"),
           (r"min(?:ute)?s?\b", "min"), (r"h(?:ou)?rs?\b|hours?\b|h\b", "h"), (r"sec(?:ond)?s?\b", "s"),
           (r"days?\b", "day"), (r"weeks?\b", "week"), (r"monthname\b", "monthname"), (r"months?\b", "month"), (r"years?\b", "year"),
           (r"cm\b|centimet(?:er|re)s?\b", "cm"), (r"mm\b|millimet(?:er|re)s?\b", "mm"),
           (r"km\b|kilomet(?:er|re)s?\b", "km"), (r"m\b|met(?:er|re)s?\b", "m"),
           (r"kg\b|kilograms?\b", "kg"), (r"mg\b|milligrams?\b", "mg"), (r"g\b|grams?\b", "g"),
           (r"ml\b|millilit(?:er|re)s?\b", "ml"), (r"l\b|lit(?:er|re)s?\b", "l"),
           (r"%|percent\b|per cent\b", "%"), (r"people\b|persons?\b", "person"),
           (r"times\b", "times")],
    # 度 alone is Celsius in Japanese (or an angle, which English writes as degrees)
    "ja": [(r"sqkm|平方(?:km|キロ(?:メートル)?)", "km2"), (r"sqcm|平方(?:cm|センチ(?:メートル)?)", "cm2"),
           (r"sqm|平方(?:m(?![a-z])|メートル)|平米", "m2"), (r"cucm|立方(?:cm|センチ(?:メートル)?)", "cm3"),
           (r"cum|立方(?:m(?![a-z])|メートル)|立米", "m3"),
           (r"dayish", "dayish"), (r"℃|°C", "°C"), (r"°F", "°F"), (r"°|度(?!目|に分け|(?:(?:と|および|または|もしくは|か|、|~|〜|-)\d+度)?の?(?:熱傷|火傷|やけど))", "°C"), (r"tsp", "tsp"), (r"tbsp", "tbsp"),
           (r"カップ|cup", "cup"), (r"mcg|µg|μg|ug|マイクログラム", "mcg"),
           (r"mmHg", "mmHg"), (r"IU|単位", "IU"), (r"cc", "ml"), (r"錠", "tablet"), (r"カプセル", "capsule"), (r"compression", "compression"), (r"breath", "breath"), (r"spray", "spray"),
           (r"噴霧|吸入|プッシュ|パフ", "spray"), (r"さじ", "spoon"),
           (r"part-bleach", "part-bleach"), (r"part-water", "part-water"), (r"part-salt", "part-salt"),
           (r"part-sugar", "part-sugar"), (r"part", "part"), (r"杯", "cup"), (r"滴", "drop"),
           (r"分(?!の)", "min"), (r"時間", "h"), (r"秒", "s"),
           (r"日", "day"), (r"週間?", "week"), (r"[かカヶケ]月", "month"), (r"年", "year"),
           (r"cm|センチ", "cm"), (r"mm|ミリ(?!リットル|グラム)", "mm"), (r"km|キロメートル", "km"), (r"キロ(?!グラム)", "kilo"),
           (r"m(?![lgL])|メートル", "m"), (r"kg|キログラム", "kg"), (r"mg|ミリグラム", "mg"),
           (r"g|グラム", "g"), (r"ml|mL|ミリリットル", "ml"), (r"[lL]|リットル", "l"),
           (r"%|パーセント", "%"), (r"人", "person"), (r"回", "times")],
}
# Units where a number on one side only with the unit is an error (doses,
# temperatures): "5 mg" and 「5」 is not the same instruction.
CRITICAL = {"°C", "°F", "deg", "mcg", "mg", "g", "kg", "ml", "l", "%", "IU", "tablet", "drop", "mmHg",
            "tsp", "tbsp", "cup", "compression", "breath", "spray", "spoon", "capsule",
            "part", "part-bleach", "part-water", "part-salt", "part-sugar",
            "m2", "m3", "cm2", "cm3", "km2"}
TEMPERATURE = {"°C", "°F", "deg"}  # deg: English "degrees" without a scale
# Times that must not get lost next to a number ("Wait 5 minutes" / 「5待つ」).
SHORT_TIMES = {"min", "h", "s"}
TIMES = SHORT_TIMES | {"day", "week", "month", "year"}
LENGTHS = {"mm", "cm", "m", "km"}
# A rate after a unit: 0.1 mg/kg, 5 mg/kg/dose. Rates per time are read as
# numbers instead (per minute = 1 minute, /日 = 1日), so both languages agree.
RATE = {"en": r"\s*(?:/|per\s+)\s*(kg|kilograms?|dose|ml|millilit(?:er|re)s?|dl|l|lit(?:er|re)s?|m2|m|cm)\b",
        "ja": r"\s*/\s*(kg|回|dose|ml|dl|l|m2|cm|m)(?![a-zA-Z0-9])"}
RATE_NAMES = {"kilogram": "kg", "kilograms": "kg", "回": "dose", "milliliter": "ml", "milliliters": "ml",
              "millilitre": "ml", "millilitres": "ml", "liter": "l", "liters": "l", "litre": "l", "litres": "l"}
# Minus sign from words (マイナス, 氷点下, minus): always a sign.
MINUS = "−"
# Left by _normalize where a text says "each time", "per dose", 毎回 (EACH) or
# 「1回」 before a dose (ONE_DOSE): not a number, but check_each compares them.
EACH, ONE_DOSE = "\ue000", "\ue001"
# The "once" of "once every 4 hours" and 4時間に1回: "every 4 hours" and "one dose
# every 4 hours" say the same, so this 1 may be missing on the other side.
ONCE = "\ue002"
# Emergency and service numbers, for lists written "119,110,118".
SERVICE_NUMBERS = "110|112|118|119|171|188|189|911|999"
JA_COUNTERS = ("つ|回|分|時間|日|人|度|週間|か月|ヶ月|カ月|年|歳|倍|枚|本|個|件|段階|か所|箇所|錠|粒|滴|包|袋|杯"
               "|グラム|ミリ|キロ|リットル|メートル|センチ")


def _canon(n):
    return str(int(float(n))) if float(n).is_integer() else str(float(n))


@functools.lru_cache(maxsize=16)  # several checks read the same two texts
def _normalize(text, lang):
    # NFKC makes º an "o", and m² or CO₂ a number
    # (mg/m² keeps its area: m2; ㎡ is m²)
    text = text.replace("º", "°").replace("㎡", "m²").replace("㎥", "m³")
    # 10 m² = 10 sqm, so that it is not 10 m
    text = re.sub(r"(?<!/)(?<!per )(?<![A-Za-z])([kc]?m)([²³])(?![A-Za-z])", _area, text)
    t = unicodedata.normalize("NFKC", re.sub(r"(?<!/m)(?<!per m)[²³₂₃]", "", text))
    t = re.sub(r"\d{40,}", lambda m: m[0][:40], t)  # no real number is this long; keeps the regexes fast
    # 119,110,118 is a list of phone numbers, not 119 million
    t = re.sub(rf"(?<![\d.,])(?:{SERVICE_NUMBERS})(?:,(?:{SERVICE_NUMBERS})){{2,}}(?![\d,]|\.\d|\s?(?:people|persons|units|cases|人|件|名|円|yen))",
               lambda m: m[0].replace(",", ", "), t)
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)  # 3,122
    # Fractions are one value: 1/2 = 0.5, 1 1/2 = 1と1/2 = 1.5 (not mg/kg: digits only)
    t = re.sub(r"(?<![\d./])(?:(\d+)(?:\s+and\s+|\s|と))?(\d+)/(\d+)(?![\d/])",
               lambda m: _canon((int(m[1]) if m[1] else 0) + int(m[2]) / int(m[3])) if int(m[3]) else m[0], t)
    t = re.sub(r"(?<=\d)\s?([kc]?m)([23])(?!\d)", _area, t)  # 3 m2 = 3㎡
    t = re.sub(r"\bCO2\b", "CO", t)
    # Dashes as minus or range: –5 °C, 3–5. (Joining dashes are told apart in numbers().)
    t = re.sub(r"[‐‑‒–—]|(?<![ァ-ヶー])ー(?=\d)", "-", t)
    # The minus sign U+2212 as a range: 5−10 °C, 5 − 10 °C, 5℃−10℃ (told apart from
    # a sign in numbers()). Only after a number: "5 °C −10 °C", 「5〜−10℃」 and
    # 「保存温度−18度」 keep the sign
    t = re.sub(r"(\d(?:\s?(?:%|度|°\s?[CF]))?)(?:−| − )(?=\d)", r"\1-", t)
    # Figure references, which translations may leave out.
    t = re.sub(r"\((?:see )?(?:figure|table) [\d-]+(?: on page \d+)?\.?\)|[(]図\s?[\d-]+[)]", " ", t, flags=re.I)
    if lang == "en":
        # Paragraph numbers, chapter lines, page footers and figure titles
        # of the US manuals ("16-40. In the event of ...", "50 TC 21-3").
        t = re.sub(r"(?m)^\s*\d+-\d+\.\s", " ", t)
        # "daily … per day" in one sentence is one rate
        t = re.sub(r"\bdaily\b(?=(?:[^.!?]|\.\d)*\b(?:per|a) day\b)", "", t, flags=re.I)
        t = re.sub(r"(\b(?:per|a) day\b(?:[^.!?]|\.\d)*?)\bdaily\b", r"\1", t, flags=re.I)
        t = re.sub(r"(?m)^(?:Chapter \d+|\d+ (?:TC|ATP) [\d.-]+|(?:TC|ATP) [\d.-]+ \d+|Figure \d+-\d+\..*)$",
                   " ", t)
        t = re.sub(r"(?<=\d)-(?=(?:second|minute|hour|day|week|month|year|meter|metre|liter|litre|mile|kilometer|km|kg|mg|mcg|g|ml|l"
                   r"|tablet|cup|iu|unit)s?\b)",
                   " ", t, flags=re.I)  # a 10-minute walk
        t = re.sub(r"\bonce or twice\b", "1 or 2 times", t, flags=re.I)
        # every 1 hour = 1時間ごと (a rate); every 4 hours = 4時間ごと (an interval)
        t = re.sub(r"\bevery 1 (hour|day|week|month|minute)s?\b", lambda m: f" 1 per-{_per(m[1])} ", t, flags=re.I)
        # In a sentence about a ratio or mixing, "3 to 1" is 3:1 (= 3対1)
        t = "".join(re.sub(r"(?<![\d.])(\d+(?:\.\d+)?) to (\d+(?:\.\d+)?)(?!\d|\.\d| ?[a-z%°])", r"\1:\2", part)
                    if re.search(r"ratio|proportion|mix|dilut", part, re.I) else part
                    for part in re.split(r"((?<=[.!?])\s+)", t))
        # 3 parts to 1 part = 3:1 (= 3対1)
        t = re.sub(r"(?<![\d.])(\d+(?:\.\d+)?) parts? (?:to|with) (\d+(?:\.\d+)?) parts?\b", r"\1:\2", t, flags=re.I)
        # bleach and water 1:10 = 1 part bleach, 10 parts water (as in Japanese 漂白剤と水を1：10)
        t = re.sub(r"\b(bleach|water|salt|sugar),? (?:and|to|with) (bleach|water|salt|sugar)\b(\D{0,16}?)"
                   r"(\d+(?:\.\d+)?)\s?(?::|to)\s?(\d+(?:\.\d+)?)",
                   lambda m: f"{m[1]} and {m[2]}{m[3]} {m[4]} parts {m[1].lower()} {m[5]} parts {m[2].lower()}",
                   t, flags=re.I)
        t = re.sub(r"\bbetween ([-−]?\d+(?:\.\d+)?) and (?=\d)", r"between \1 to ", t, flags=re.I)  # = 36〜37
        t = re.sub(r"(?<![\d.])(\d+) and a half\b", lambda m: f"{m[1]}.5", t, flags=re.I)
        t = re.sub(r"\btwice\b", "2 times", t, flags=re.I)
        t = _hundreds(t)
        # once every 4 hours = every 4 hours (= 4時間に1回, 4時間ごと)
        t = re.sub(r"\b(?:once|(?<![\d.] )(?<![\d.])(?:1|one) time) (?:every|in|per) "
                   rf"(?=(?:(?!1\b)\d+(?:\.\d+)?|{'|'.join(WORDS)})(?: ?(?:to|or|-) ?\w+)?[ -](?:minute|hour|day|week|month|year)s?\b)",
                   f"{ONCE} every ", t, flags=re.I)
        # compress 30 times = 30 compressions; breathe 2 times = 2 breaths
        t = re.sub(r"\b((?:compress|press|push)\w*\b[^.;:\d]{0,30}?)(\d+) times\b", r"\1\2 compressions", t, flags=re.I)
        t = re.sub(r"\b((?:breathe|blow|ventilate)\w*\b[^.;:\d]{0,30}?)(\d+) times\b", r"\1\2 breaths", t, flags=re.I)
        t = re.sub(r"\bonce(?= (?:an?|per|every) (?:\d+ )?(?:days?|weeks?|months?|years?|hours?|minutes?)\b| daily\b)",
                   "1 times", t, flags=re.I)
        # "100 to 120 per minute": the count is "times" (= 100〜120回/分)
        t = re.sub(r"(?<![\d.])(\d+(?:\.\d+)?)(?= (?:/|per) (?:minute|min|hour|second|day)\b)", r"\1 times", t,
                   flags=re.I)
        # Frequencies and rates are "1 per-day" (not a duration "1 day"):
        # per day, a day (after a dose), every day, daily = 1日あたり, 毎日;
        # every other day = 隔日
        t = re.sub(r"\bevery other (day|week)\b", lambda m: f" 2 per-{m[1].lower()} ", t, flags=re.I)
        t = re.sub(r"\b24 hours a day\b", "24 hours", t, flags=re.I)  # = 24時間体制
        t = re.sub(r"(?:/\s*|\bper\s+)(day|person|minute|min|hour|hr|h|second|sec|s|week|month|year)\b"
                   r"|\b(?:every|each)\s+(day|minute|hour|week|month)\b",
                   lambda m: f" 1 per-{_per(m[1] or m[2])} ", t, flags=re.I)
        t = re.sub(r"\ban? (tablet|pill|capsule|dose|drop|glass|cup|mug|bowl|spoonful)\b", r"1 \1", t, flags=re.I)
        t = re.sub(r"\bone(?= (?:or|to) (?:two|three|four|five|\d))", "1", t, flags=re.I)
        t = re.sub(r"\b(\d+) to (\d+)(?= (?:dilution|ratio|solution|mix))", r"\1:\2", t, flags=re.I)
        t = re.sub(r"(\btimes|\btwice|\bonce|\d+(?:\.\d+)?\s?(?:[a-z%]{1,10}s?)?(?: of \w+)?) an? (day|night|morning|evening|week|month|year|hour|minute)\b",
                   lambda m: f"{m[1]} 1 per-{_per(m[2])} ", t, flags=re.I)
        t = re.sub(r"\b(daily|weekly|monthly|hourly|yearly|annually|nightly)\b"
                   r"(?! (?:life|lives|living|use|routine|activities))",
                   lambda m: f" 1 per-{_per(FREQ[m[1].lower()])} ", t, flags=re.I)
        # "at a time", "each time" = 1回, 毎回: no number on either side
        t = re.sub(r"\b(?:at a|per|each|every) (?:time|dose)\b", f" {EACH} ", t, flags=re.I)
        # ("every year" stays a plain phrase, like 例年 and 毎年: main read it so)
        t = re.sub(r"\b(?:every|each) (night|morning|evening)\b",
                   lambda m: f" 1 per-{_per(m[1])} ", t, flags=re.I)
        t = re.sub(r"\b(" + TENS + r")[- ](" + ONES + r")\b",
                   lambda m: str(WORDS[m[1].lower()] + ONE_TO_NINE[m[2].lower()]), t, flags=re.I)
        t = re.sub(r"\ba dozen\b", "12", t, flags=re.I)
        # "half an hour", "an hour or two"; "for a day" is a duration, "2 liters a day" a rate
        t = re.sub(r"\bhalf an hour\b", "30 minutes", t, flags=re.I)
        t = re.sub(r"\ban? (hour|minute|day|week|month|year) or two\b", r"1 to 2 \1s", t, flags=re.I)
        t = re.sub(r"\ban? (hour|minute|day|week|month|year)\b", r"1 \1", t, flags=re.I)
        # Reiwa 8 (2026): one year, not two numbers.
        # (a wrong year in brackets stays, so it shows as a difference)
        t = re.sub(r"\b(Reiwa|Heisei|Showa) (\d+)(?: \((\d{4})\))?", _era, t, flags=re.I)
        # January 1 = 1月1日; a month name only next to a number ("March to
        # the shelter" is not a date)
        names = "|".join(m.capitalize() for m in MONTHS)
        t = re.sub(r"\b(" + names + r")\b(?: (\d{1,2})(?:st|nd|rd|th)?\b(?!,? \d{4}\b(?! )))?", _month, t)
        t = re.sub(r"(?<!than )\b(?:one|a single)(?= (?:hour|minute|second|day|week|month|year|person|time|tablet|pill"
                   r"|drop|dose|gram|milligram|liter|litre|cup|meter|metre|kilogram|unit)s?\b)", "1", t, flags=re.I)
        t = re.sub(r"\bthe first one\b", "1", t, flags=re.I)
        # second-degree burn = 2度の熱傷; first- and second-degree = 1度と2度; a 3 degree burn
        t = re.sub(r"\b(\d)[- ]degree (?=burns?\b)", r"\1 grade ", t, flags=re.I)
        t = re.sub(r"\b(first|second|third)-?(?=,? (?:(?:second|third)-?,? )*(?:and|or|to) (?:first|second|third|fourth)[- ]degree\b)",
                   lambda m: f"{['first', 'second', 'third'].index(m[1].lower()) + 1} grade", t, flags=re.I)
        t = re.sub(r"\b(first|second|third|fourth)[- ]degree\b",
                   lambda m: f"{['first', 'second', 'third', 'fourth'].index(m[1].lower()) + 1} grade", t, flags=re.I)
        # the second (2), not "a second" (time) or "every second"
        t = re.sub(r"(?<!every )(?<!\ba )(?<!\d )\bsecond\b(?! of)|\b(?:third|fourth|fifth)\b(?! of)",
                   lambda m: str(["second", "third", "fourth", "fifth"].index(m[0].lower()) + 2), t)
        t = re.sub(r"\b(" + "|".join(WORDS) + r")\b", lambda m: str(WORDS[m[1].lower()]), t, flags=re.I)
        t = re.sub(r"(?<!below )\bzero\b", "0", t, flags=re.I)
    else:
        t = re.sub(r"(令和|平成|昭和)(元|\d+)年",
                   lambda m: f"{ERAS[m[1]] + (1 if m[2] == '元' else int(m[2]))}年", t)
        # 令和6年（2024年）: one year
        t = re.sub(r"(\d{4})年(度|中)?\(\1年?(?:度|中)?\)", r"\1年\2", t)
        # 二つ, 五分, 二十分, 四輪 (not 十分 "enough", not 二度と "never again")
        t = re.sub(r"(?<![一-鿿])([二三四五六七八九]?十[一二三四五六七八九]?|[二三四五六七八九])(?=" + JA_COUNTERS + "|輪)",
                   _kanji, t)
        # 五十mg, 百mg, 百五十mL, 二百回 (not 百分率, 千年, 百貨店)
        t = re.sub(r"(?<![一-鿿\d])([一二三四五六七八九十百千]{1,8})(?=\s?(?:mcg|[μµ]g|ug|mg|kg|g|ml|cc|l|cm|mm|IU|%|℃|°C)(?![a-z])"
                   r"|(?:マイクログラム|ミリグラム|グラム|キログラム|ミリリットル|リットル|単位|パーセント))"
                   r"|(?<![一-鿿\d])([一二三四五六七八九十]{0,3}百[一二三四五六七八九十]{0,3})(?=錠|滴|回|秒|時間)",
                   lambda m: _kanji_value(m[1] or m[2]), t, flags=re.I)
        t = re.sub(r"三が日", "3日間", t)
        # 大さじ2 = 2 tbsp; /日 = 1日; 毎日5mg = 1日5mg
        # 大さじ1杯半, 2錠半, 1時間半 = 1.5
        t = re.sub(r"(?<![\d.])(\d+)(杯|錠|時間|日|年|か月|個|本)半", r"\1.5\2", t)
        # (大さじ1〜2杯: both numbers are tablespoons)
        t = re.sub(r"([大小])さじ\s?(\d+(?:\.\d+)?|[一二三四五六七八九十])"
                   r"(?:\s?(?:[~〜-]|から)\s?(\d+(?:\.\d+)?|[一二三四五六七八九十]))?杯?",
                   lambda m: f"{KANJI.get(m[2], m[2])} {'tbsp' if m[1] == '大' else 'tsp'}"
                             + (f"〜{KANJI.get(m[3], m[3])} {'tbsp' if m[1] == '大' else 'tsp'}" if m[3] else ""), t)
        t = re.sub(r"毎日(?=[^。\n]*?(?<![\d.])1\s?日)", "", t)  # 毎日、1日2回 = one rate
        # Frequencies and rates: /日, 毎日, 1日3回, 1日あたり, 1分間に = 1 per-…;
        # 隔日 = every other day
        t = re.sub(r"隔日|(?<![\d.])1日おき", " 2 per-day ", t)
        t = re.sub(r"隔週|(?<![\d.])1週間?おき", " 2 per-week ", t)
        t = re.sub(r"一(?=日\s?\d|回\s?\d)|(?<=日)一(?=回)", "1", t)
        # 4時間に1回, 4時間ごとに1回 = 4時間ごと (1日1回 and 10月3日に1回 stay)
        t = re.sub(r"(?<![\d.月])(?!1(?![\d.]))(\d+(?:\.\d+)?\s?(?:時間|分|日|週間?|[かカヶケ]月|年))(?:ごと)?に[1一][回度](?![分目~〜-])",
                   rf"\1ごと{ONCE}", t)
        t = re.sub(r"(?<![\d.])1日(?=量|最大|合計|上限|総量|の(?:上限|量|摂取量|最大|最高))", " 1 per-day ", t)
        # In a sentence about burns, N度 is a grade (1度、2度、3度の熱傷; 2度以上のやけど)
        t = "".join(re.sub(r"(\d+)\s?度", r"\1級", part) if re.search(r"熱傷|火傷|やけど", part) else part
                    for part in re.split(r"([。\n])", t))
        # 度 as "times": 1日2度, 週3度, 2度塗る
        t = re.sub(r"(?<=[日週月])(\d+)度", r"\1回", t)
        t = re.sub(r"(\d+)度(?=塗|繰り返|行|洗|拭|測|飲|服用|吸|使|かけ)", r"\1回", t)
        # 華氏98.6度 = 98.6 °F; 摂氏 = °C; Ⅱ度熱傷 (NFKC: II度) = 2度
        t = re.sub(r"華氏\s?(-?\d+(?:\.\d+)?)\s?度", r"\1°F", t)
        t = re.sub(r"摂氏\s?(?=-?\d)", "", t)
        t = re.sub(r"(?<![A-Za-z])(IV|III|II|I)(?=度)", lambda m: str(["I", "II", "III", "IV"].index(m[1]) + 1), t)
        t = re.sub(r"\s*/\s*(日|分|時間|秒|週|人|月|min|h|s|day)(?![a-zA-Z])|\s*/\s*(日|分|時間|時|秒|週|人|月)"
                   r"|毎(日|週|月|時|分|秒|朝|晩|夜)", lambda m: f" 1 per-{_per(m[1] or m[2] or m[3])} ", t)
        # 1日30分 is "30 minutes a day" or "1 day 30 minutes": either, by the other side
        t = re.sub(r"(?<![\d.月])1日(?=\s?\d+(?:\.\d+)?\s?(?:秒|分|時間))", " 1 dayish ", t)
        # 3時30分, 3時半 = 3:30; 零度 = 0度
        t = re.sub(r"(?<![\d.])(\d{1,2})時(?:(\d{1,2})分|(半))", lambda m: f"{m[1]}:{m[2] or 30} ", t)
        t = re.sub(r"零(?=度|℃)|ゼロ", "0", t)
        # CPR counts: 胸骨圧迫30回 / 30回の胸骨圧迫 = 30 compressions; 人工呼吸2回 = 2 breaths
        t = re.sub(r"(?:胸骨)?圧迫を?(\d+)回", r"\1compression", t)
        t = re.sub(r"(\d+)回の?(?:胸骨)?圧迫", r"\1compression", t)
        t = re.sub(r"(?:人工呼吸|息の吹き込み|吹き込み)を?(\d+)回", r"\1breath", t)
        t = re.sub(r"(\d+)回の?(?:人工呼吸|息を吹き込|息の吹き込み|吹き込み)", r"\1breath", t)
        t = re.sub(r"(\d+)回(?:連続で)?(?:圧迫|心臓マッサージ|胸部圧迫)", r"\1compression", t)
        t = re.sub(r"(胸[^。、\d]{0,6}?)(\d+)回(?:連続で)?押|(\d+)回(?:連続で)?(胸[^。、\d]{0,6}?)押",
                   lambda m: f"{m[1] or ''}{m[2] or m[3]}compression{m[4] or ''}", t)
        t = re.sub(r"(\d+)回(?:、)?(?:息を)?吹き込", r"\1breath", t)
        # N回噴霧 is N sprays, except after 1日, 週 or 月 (1日3回噴霧 = 3 times a day);
        # in an inhaler or spray text, 各鼻孔に1回 and 1回ずつ are sprays per dose.
        t = re.sub(r"(?<![日週月])(?<![日週月]に)(\d+)回(?:噴霧|吸入|スプレー|噴射)", r"\1spray", t)
        if re.search(r"噴霧|吸入|スプレー|噴射|点鼻", t):
            t = re.sub(r"(各[^、。\d]{0,8}?)(\d+)回(?:ずつ)?|(?<![日週月\d])(?<![日週月]に)(\d+)回ずつ",
                       lambda m: f"{m[1] or ''}{m[2] or m[3]}spray", t)
        # Mixing ratios: 漂白剤1に対して水9, 漂白剤1:水9, 水9の割合 = 1 part bleach, 9 parts water
        names = {"塩素系漂白剤": "bleach", "漂白剤": "bleach", "水": "water", "塩": "salt", "砂糖": "sugar"}
        subst = "塩素系漂白剤|漂白剤|水|塩|砂糖"
        # 水と漂白剤を9対1で, 漂白剤：水＝1：9: the numbers follow the order of the substances
        t = re.sub(r"(" + subst + r")(?:と|[:：・])(" + subst + r")(?:を|は|[=＝])?\s?(\d+(?:\.\d+)?)\s?(?:対|[:：])\s?(\d+(?:\.\d+)?)",
                   lambda m: f"{m[1]}・{m[2]} {m[3]}part-{names[m[1]]} {m[4]}part-{names[m[2]]} ", t)
        # 漂白剤1に水9, 水9と漂白剤1, 漂白剤を1、水を9
        t = re.sub(r"(塩素系漂白剤|漂白剤|水|塩|砂糖)(?:を|は)?\s?(\d+(?:\.\d+)?)(?![\d.]|\s?[:：]\s?\d|\s?(?:[~〜-]|から)\s?\d|\s?[a-zA-Z%℃度分時日回錠杯]|\s?(?:リットル|ミリ|グラム|cc|倍|さじ|スプーン|カップ|つまみ|個|粒|包))",
                   lambda m: f"{m[1]}{m[2]}part-{names[m[1]]} ", t)
        t = re.sub(r"(?<![\d.])(\d+(?:\.\d+)?)(?=\s?に対し)", r"\1part ", t)
        # 1対1 = 1:1
        t = re.sub(r"(\d+(?:\.\d+)?)対(\d+(?:\.\d+)?)", r"\1:\2", t)
        # 週3回, 月に1回 = per week 3 times; 1回2錠 = 2 tablets per time
        t = re.sub(r"(?<![\d.毎一-鿿かカヶケ])(週|月|年)に?(?=\d+(?:\.\d+)?\s?(?:[~〜-]\s?\d+(?:\.\d+)?\s?)?(?:回|日))", lambda m: f" 1 per-{_per(m[1])} ", t)
        # (only before a dose: 1日1回5mg keeps its "once")
        t = re.sub(r"(?<![\d.第一日週月にでと])(?<!per-week )(?<!per-month )(?<!per-year )1回(に|あたり|につき)?"
                   r"(?=\d+(?:\.\d+)?\s?(?:錠|カプセル|滴|包|粒|mg|g|ml|cc|μg|mcg|ug|IU|単位|杯|tsp|tbsp|吸入|噴霧|パフ|プッシュ))|毎回",
                   lambda m: f" {EACH if m[1] or m[0] == '毎回' else ONE_DOSE} ", t, flags=re.I)
        t = re.sub(r"(?<![\d.月])1\s?(日|分間?|時間|週間?|人|[かカヶケ]月|年)\s?(?:あたり|当たり|につき|ごと|に(?!は)|(?=1\s?日\s?\d)|(?=\d+(?:\.\d+)?\s?(?![\d.]|秒|分|時間|日|週|か月|ヶ月|カ月|年)))",
                   lambda m: f" 1 per-{_per(m[1])} ", t)
        # 時速200km = 200 km/h = 200 km 1時間
        t = re.sub(r"([時分秒])速\s?(\d+(?:\.\d+)?)\s?(km|キロ(?:メートル)?|m(?![lgL])|メートル)",
                   lambda m: f"{m[2]}{'km' if m[3].startswith(('k', 'キ')) else 'm'} 1 per-"
                             f"{ {'時': 'h', '分': 'min', '秒': 's'}[m[1]]} ", t)
        # 10万, 19万9千, 8割 (= 80 %)
        t = re.sub(r"(\d+(?:\.\d+)?)万(?:(\d+)千)?",
                   lambda m: _canon(float(m[1]) * 10000 + int(m[2] or 0) * 1000), t)
        t = re.sub(r"(\d+)千(?!葉)", lambda m: str(int(m[1]) * 1000), t)
        t = re.sub(r"(\d+)割", lambda m: f"{int(m[1]) * 10}%", t)
    # Minus, after number words and kanji are digits: −5℃, minus five,
    # negative 5, マイナス五度, 氷点下5度, 零下5度, 5 degrees below zero
    t = re.sub(r"\b(?:minus|negative)\s+(?=\d)|(?:マイナス|氷点下|零下)\s?(?=\d)", MINUS, t, flags=re.I)
    t = re.sub(r"(?<![\d.-])(\d+(?:\.\d+)?)(\s*(?:°\s?[CF]\b|degrees?(?: (?:celsius|fahrenheit|c|f)\b)?)?)"
               r"\s+below zero\b", MINUS + r"\1\2", t, flags=re.I)
    return t


ONE_TO_NINE = {w: i + 1 for i, w in enumerate(ONES.split("|"))}
PER = {"day": "day", "日": "day", "person": "person", "人": "person", "minute": "min", "min": "min", "分": "min",
       "分間": "min", "hour": "h", "hr": "h", "h": "h", "時間": "h", "時": "h", "second": "s", "sec": "s", "s": "s",
       "秒": "s", "week": "week", "週": "week", "週間": "week", "month": "month", "月": "month",
       "か月": "month", "カ月": "month", "ヶ月": "month", "ケ月": "month"}


FREQ = {"daily": "day", "weekly": "week", "monthly": "month", "hourly": "hour", "yearly": "year",
        "annually": "year", "nightly": "night"}
PER.update({"dose": "time", "year": "year", "年": "year", "night": "night", "晩": "night", "夜": "night", "morning": "morning",
            "朝": "morning", "evening": "night", "time": "time", "回": "time"})


def _per(word):
    return PER.get(word.lower(), word.lower())


def _area(m):
    return f" {'sq' if m[2] in '2²' else 'cu'}{m[1]}"


def _era(m):
    year = ERAS[m[1].lower()] + int(m[2])
    return f" {year} " + (f"{m[3]} " if m[3] and int(m[3]) != year else "")


def _month(m):
    near = m.string[m.end():m.end() + 8]
    before = m.string[max(0, m.start() - 4):m.start()]
    names = "|".join(x.capitalize() for x in MONTHS)
    wider = m.string[max(0, m.start() - 14):m.start()]
    dated = (m[2] or re.match(r",?\s+\d", near) or re.search(r"\d\s*$", before)
             or re.match(r"\s*(?:to|through|until|-|–|and)\s+(?:" + names + ")", m.string[m.end():])
             or re.search(r"(?:\b(?:in|from|until|since|by|early|late|mid)\s*-?|(?:" + names + r")\s+(?:to|through|-|–|and)\s+)$",
                          wider))
    if not dated:
        return m[0]
    return f" {MONTHS.index(m[1].lower()) + 1} monthname " + (f"{m[2]} day " if m[2] else "")


def _kanji(m):
    k, after = m[1], m.string[m.end():m.end() + 2]
    if (k == "十" and after.startswith("分") and after != "分間") or after in ("度と", "度目"):
        return k
    if "十" in k:
        tens, _, ones = k.partition("十")
        return str(KANJI.get(tens, 1) * 10 + KANJI.get(ones, 0))
    return str(KANJI[k])


def _kanji_value(k):
    """百五十 = 150; text that is no number (十五十) stays as it is."""
    m = re.fullmatch(r"(?:([二三四五六七八九]?)(千))?(?:([二三四五六七八九]?)(百))?(?:([二三四五六七八九]?)(十))?([一二三四五六七八九]?)", k)
    if not m:
        return k
    return str(sum(KANJI.get(m[d], 1) * size for d, u, size in ((1, 2, 1000), (3, 4, 100), (5, 6, 10)) if m[u])
               + KANJI.get(m[7], 0))


def _hundreds(t):
    """two hundred = 200, one hundred and twenty-five = 125, three thousand = 3000."""
    small = rf"(?:(?:{TENS})(?:[- ](?:{ONES}))?|{'|'.join(w for w in [*WORDS, 'one'] if w != 'hundred')})"

    def value(words):
        return sum(ONE_TO_NINE.get(w) or WORDS[w] for w in re.split(r"[- ]", words.lower())) if words else 0
    # "one hundred 20-mg tablets" has digits and stays two numbers
    t = re.sub(rf"\b({ONES}) hundred\b(?:(?: and)? ({small})\b(?![- ](?:hundred|thousand)))?",
               lambda m: str(value(m[1]) * 100 + value(m[2])), t, flags=re.I)
    return re.sub(rf"(?<![\d.])(\d{{1,3}}|\b{small}) thousand\b(?! and| \d)",
                  lambda m: str((int(m[1]) if m[1].isdigit() else value(m[1])) * 1000), t, flags=re.I)


def numbers(text, lang):
    """Counter of numbers, and for each number the units found after it."""
    t = _plain(text, lang)
    found, units, order = Counter(), {}, []
    # A ratio or a clock time is one value: 1:10 is not 10:1.
    # Not when a unit follows: 「手順1：5分」 is a label and 5 minutes;
    # "2:30 minutes" is read as 2 and 30 minutes.
    def ratio(m):
        after = t[m.end():m.end() + 12].lstrip()
        if any(re.match(p, after, re.I) for p, _ in UNITS[lang]):
            return m[0]
        found[f"{_canon(m[1])}:{_canon(m[2])}"] += 1
        return " "
    t = re.sub(r"(?<![\d.:])(\d+(?:\.\d+)?):(\d+(?:\.\d+)?)(?!\d|\.\d|:\d)", ratio, t)
    for m in re.finditer(r"(?<![\d.])([-−]?)(\d+(?:\.\d+)?|\.\d+)", t):
        # − (from マイナス, 氷点下, minus) is a sign; "-" is one unless it
        # joins two words or numbers (3-5, TC 4-02, COVID-19), so 「外は-5℃」 keeps it.
        before = t[m.start() - 1] if m.start() else " "
        # after a counter, a range only when the same counter follows: 10日-15日, 5℃-10℃
        # (not 3日間-5℃ or 保管温度-18℃)
        after = t[m.end():m.end() + 3].lstrip()
        times = "秒分時間日週月年"
        joined = (before.isascii() and before.isalnum()) or (before in "日分時間秒週年月人回歳%℃度個錠"
                                                             and (before in after or (before in times
                                                                                      and after[:1] in times)))
        if before == "度" and not re.match(r"\d", t[max(0, m.start() - 2):]):
            joined = False  # 保存温度-18度: 度 ends a word here
        sign = "-" if m[1] == MINUS or (m[1] == "-" and not joined) else ""
        n = sign + _canon(m[2])
        found[n] += 1
        rest = t[m.end():m.end() + 40].lstrip()
        flags = re.I
        # 15 to 30 minutes, 3〜5分: the unit after the range is for both numbers
        span = re.match(r"(?:to|or|-|–|~|〜|から|または|もしくは|か)\s*\d+(?:\.\d+)?\s*", rest, flags)
        if span:
            rest = rest[span.end():]
        # 8 level teaspoons, 2 full glasses: the unit is after the adjective
        rest = re.sub(r"^(?:(?:level|heaping|heaped|full|whole|large|small|rounded)\s+)+", "", rest, flags=re.I)
        unit = ""
        per = re.match(r"per-(\w+)", rest)
        for pattern, name in [] if per else UNITS[lang]:
            u = re.match(pattern, rest, flags)
            if u:
                unit, rest = name, rest[u.end():]
                break
        if per:
            unit, rest = per[0], rest[per.end():]
        for _ in range(2):  # mg/kg/dose
            rate = re.match(RATE[lang], rest, flags) if unit else None
            if not rate:
                break
            per = rate[1].lower()
            unit += "/" + RATE_NAMES.get(per, per)
            rest = rest[rate.end():]
        if unit:
            units.setdefault(n, Counter())[unit] += 1
            order.append(n)
    return found, units, order


def check_numbers(src, src_lang, dst, dst_lang):
    a, au, _ = numbers(src, src_lang)
    b, bu, _ = numbers(dst, dst_lang)
    for x, xu, text, lang, y, other, other_lang in ((a, au, src, src_lang, b, dst, dst_lang),
                                                    (b, bu, dst, dst_lang, a, src, src_lang)):
        once = _normalize(text, lang).count(ONCE)
        t = _plain(other, other_lang) if once else ""
        if once and intervals(_plain(text, lang), lang) <= intervals(t, other_lang) | intervals(t, other_lang, _GAP):
            once = min(once, y["1"] - x["1"])  # counts only when the other side has this 1, too
        if once > 0:
            x["1"] += once
            xu.setdefault("1", Counter())["times"] += once
    # キロ alone is kg or km, 1日30分 a day or per day: take what the other side uses
    for x, y in ((au, bu), (bu, au)):
        for n, units in x.items():
            other = y.get(n, Counter())
            if units["kilo"]:
                units["kg" if other["kg"] else "km"] += units.pop("kilo")
            if units["dayish"]:
                units["per-day" if other["per-day"] else "day"] += units.pop("dayish")
    # A plain 回 ("times") can stand for compressions, breaths or sprays the
    # other side names, one for one (心臓マッサージを30回 = 30 compressions),
    # but only when its own side names no count of that kind anywhere: in
    # 「1日2回3噴霧」 the 2回 is not a spray.
    for x, y in ((au, bu), (bu, au)):
        named = {c for units in x.values() for c in ("compression", "breath", "spray") if units[c]}
        other_named = {c for units in y.values() for c in ("compression", "breath", "spray") if units[c]}
        plain = sum(units["times"] for units in x.values())
        if plain > 1 and len(other_named) > 1:
            continue  # which 回 is which is unknown: let a difference show
        for n, units in x.items():
            other = y.get(n, Counter())
            for count in ("compression", "breath", "spray"):
                if count in named:
                    continue
                take = min(units["times"], max(0, other[count] - units[count]))
                if take:
                    units["times"] -= take
                    units[count] += take
            if not units["times"]:
                units.pop("times", None)
    flags = check_meaning(src, src_lang, dst, dst_lang, au, bu)["error"]
    for n in sorted(set(a) | set(b), key=lambda x: (float(x.split(":")[0]), x)):
        if a[n] > b[n]:
            flags.append((n, f"{n} in the original{_times(a[n] - b[n])}, missing in the translation"))
        elif b[n] > a[n]:
            flags.append((n, f"{n} in the translation{_times(b[n] - a[n])}, not in the original"))
        elif _units_differ(au.get(n, Counter()), bu.get(n, Counter())):
            ua, ub = au.get(n, Counter()), bu.get(n, Counter())
            flags.append((n, f"{n} has unit {_names(ua)} in the original, {_names(ub)} in the translation"))
    return flags


def check_order(src, src_lang, dst, dst_lang):
    """Numbers with a unit in another order ("30 presses, then 2 breaths" /
    「2回押して30回息を」). Word order differs between languages, so this is a
    warning; numbers that appear more than once are left out."""
    _, _, x = numbers(src, src_lang)
    _, _, y = numbers(dst, dst_lang)
    once = {n for n in set(x) & set(y) if x.count(n) == 1 and y.count(n) == 1}
    x, y = [n for n in x if n in once], [n for n in y if n in once]
    if x != y:
        return [("order", f"numbers with units in another order: {', '.join(x)} in the original, "
                          f"{', '.join(y)} in the translation")]
    return []


# ---- what a number means ---------------------------------------------------
# The same number with the same unit can still say something else: 12 or over
# / under 12, every 4 hours / for 4 hours, 8 spoons of sugar / of salt. These
# checks read the words around a number. An error needs a clear contradiction,
# or a meaning that is clearly missing. When the other side has any word that
# could carry the meaning, in a phrase these patterns do not know, it is a
# warning: there are many correct ways to say "every 6 hours".

NUM = r"(?<![\d.])(\d+(?:\.\d+)?)"
DOSE = {"en": r"(?:mcg|µg|μg|ug|mg|g|ml|cc|l|iu|units?|tablets?|pills?|capsules?|drops?|tsp|tbsp|teaspoons?|tablespoons?"
              r"|spoonfuls?|puffs?|sprays?|(?:milli|micro)?grams?|(?:milli)?lit(?:er|re)s?)\b",
        "ja": r"(?:mcg|µg|μg|ug|mg|g|ml|cc|l|IU|tsp|tbsp|spray)(?![a-z])"
              r"|(?:錠|カプセル|滴|包|粒|単位|吸入|噴霧|パフ|プッシュ|(?:マイクロ|ミリ)?グラム|(?:ミリ)?リットル)"}


def _plain(text, lang):
    return re.sub(f"[{EACH}{ONE_DOSE}{ONCE}]", " ", _normalize(text, lang))


@functools.lru_cache(maxsize=16)
def _places(t):
    """{number: its matches in the text}."""
    found = {}
    for m in re.finditer(NUM, t):
        found.setdefault(_canon(m[1]), []).append(m)
    return found


def _near(t, m, width=60):
    """The text around a number, up to the ends of its sentence."""
    before = re.split(r"[。!?;\n]|\.\s", t[max(0, m.start() - width):m.start()])[-1]
    return before + re.split(r"[。!?;\n]|\.(?:\s|$)", t[m.start():m.end() + width])[0]


def _clauses(t, lang):
    return re.split(r"(?<=[.!?])\s+|;|\n(?=\s*[•*-])" if lang == "en" else r"[。!?]|\n(?=\s*[・•])", t)


# Limits: +1 is "this or more", -1 is "this or less".
_EN_MORE = r"at least|(?:more|greater|older|higher|longer|larger) than|over|above|exceed(?:s|ed|ing)?|minimum(?: of)?"
_EN_LESS = (r"at most|up to|(?:less|fewer|younger|lower|shorter|smaller) than|under|below|within|maximum(?: of)?")
_EN_BEFORE = re.compile(rf"\b((?:no|not|never|cannot)\s+(?:be\s+)?)?(?:({_EN_MORE})|{_EN_LESS})[\s-]+"
                        r"(?:(?:about|around|approximately|roughly|the|an?|ages?|aged|of|magnitude|level|class)\s+){0,4}"
                        + NUM + r"(\s+(?:to\s+\d+\s+)?(?:second|minute|hour|day|week|month)s?\b)?", re.I)
_EN_AFTER = re.compile(NUM + r"[^.,;:!?\d()]{0,25}?(?:\([^()]{0,30}\)\s*)?\b(?:or\s+(?:(more|older|over|above|higher|longer|greater)"
                             r"|less|fewer|younger|under|below|lower|shorter)|and\s+(?:(older|over|above|up)|younger|under|below))\b"
                             r"(?!\s+(?:the|an?|your|their|his|her|its?)\b)", re.I)
_JA_AFTER = re.compile(NUM + r"\s?[^\d、。,!?()\s]{0,8}?(?:\([^()]{0,30}\))?\s?"
                             r"(?:((?:を?(?:超|越)え|を上回)(?:ない|ず|らない|ては(?:いけ|なら)(?:ない|ません)|てはだめ))"
                             r"|(以上|を?超|を越え|を上回|よりも?(?:多|高|大き|長|年上))"
                             r"|以下|未満|以内|まで|に満たない|を下回|よりも?(?:少|低|小さ|短|若|年下))")
_JA_BEFORE = re.compile(r"(?:(少なくとも|最低|最小|最短|下限)|最大|最高|最長|多くとも|上限)(?:でも|限|で|は|が)?\s*(?:約|およそ)?\s*"
                        r"(?:1 per-\w+\s+)?" + NUM)
_NOT = {"en": re.compile(r"\b(?:not|no|never|cannot|avoid|without)\b|n['’]t\b", re.I),
        "ja": re.compile(r"(?<!少)(?<!危)(?<!まっ)な(?:い|く|けれ)|ません|禁止|禁忌|避け|控え|(?:[せさらかめべけえばた]|わ(?!ずか))(?<!絶え)(?<!たえ)ず(?!ら)")}


_NOT_NEAR = {"en": re.compile(r"(?:\b(?:not|never|cannot)\b|n['’]t\b)[^.,;:]{0,40}$", re.I),
             "ja": re.compile(r"^[^、,]{0,25}?(?:" + _NOT["ja"].pattern + ")")}
_EXCEPT = {"en": re.compile(r"\b(?:unless|except|other than|(?:no one|nobody|anyone|anybody) but)\b", re.I),
           "ja": re.compile(r"以外|を除|なければ(?!な[らりい])|でない限り|でないかぎり|でないと"
                           r"|(?<!も)しか(?!し(?!ない|ません)|も(?!ら))[^。]{0,30}?(?:ない|ません)")}


# "not until you are 12": an exception only in a negated sentence
_UNTIL = {"en": re.compile(r"\buntil\b", re.I), "ja": re.compile(r"[るつ]まで")}


def limits(t, lang):
    """{number: Counter of (direction, sentence is negated, sentence has an
    exception)}, the numbers with a plain word of limit (not まで, which is
    also "until"), and those with the negation right at the limit ("do not
    take more than 4", 「4錠以上服用しない」)."""
    found, clear, near = {}, set(), set()
    for clause in _clauses(t, lang):
        negated = {}
        hits = set()  # (position, number, direction): 最低2回以上 is one limit
        if lang == "en":
            for m in _EN_BEFORE.finditer(clause):
                if (m[2] or "").lower() == "over" and m[4]:
                    continue  # "over 3 days" is also "during 3 days"
                up = bool(m[2]) != bool(m[1])  # no more than = up to
                hits.add((m.start(3), m[3], 1 if up else -1))
                if m[1]:
                    negated[m.start(3)] = m.span(1)
            for m in _EN_AFTER.finditer(clause):
                hits.add((m.start(1), m[1], 1 if m[2] or m[3] else -1))
        else:
            for m in _JA_AFTER.finditer(clause):
                hits.add((m.start(1), m[1], 1 if m[3] else -1))
                if m[2]:
                    negated[m.start(1)] = m.span(2)
                if not m[0].endswith("まで") or re.match(r"\s?(?:" + DOSE["ja"] + ")", clause[m.end(1):m.end()]):
                    clear.add(_canon(m[1]))
            for m in _JA_BEFORE.finditer(clause):
                hits.add((m.start(2), m[2], 1 if m[1] else -1))
                clear.add(_canon(m[2]))
        nots = [m.span() for m in _NOT[lang].finditer(clause)]
        excepted = bool(_EXCEPT[lang].search(clause) or nots and _UNTIL[lang].search(clause))
        for pos, n, way in hits:
            n = _canon(n)
            if lang == "en":
                clear.add(n)
            around = clause[max(0, pos - 60):pos] if lang == "en" else clause[pos:pos + 45]
            if _NOT_NEAR[lang].search(around):
                near.add(n)
            # the "no" of "no more than" is already in the direction
            a, b = negated.get(pos, (0, 0))
            found.setdefault(n, Counter())[way, any(not (a <= i and j <= b) for i, j in nots), excepted] += 1
    return found, clear, near


# "above 104°F or 40°C", "3 to 5 days or more": the limit stands at one of two numbers
_PAIR = (r"[^\d.;。、]{0,14}(?:\bor\b|または|もしくは|[(~〜-]|\bto\b|から)\s?(?:(?:under|below|less than|up to)\s)?")


def _in_pair(t, m):
    return re.match(_PAIR + r"\d", t[m.end():m.end() + 35]) or re.search(r"\d" + _PAIR + "$", t[max(0, m.start() - 35):m.start()])


def _turned(way, negated, excepted):
    return way if negated == excepted else -way


def check_limits(ta, la, tb, lb, au, bu):
    """12 or over / under 12 is an error; a limit on one side only
    ("up to 4 tablets" / 「4錠」) a warning. A negation or an exception turns a
    limit round: "not more than 4" can be 「4まで」, "not unless you are 12 or
    older" 「12歳未満は…ない」. So a different direction is an error only when
    both sentences have the same of these; otherwise it is always a warning,
    never silent. The same direction is a warning when only one side is
    turned round ("not more than 4" / 「4以上」)."""
    x, xclear, xnear = limits(ta, la)
    y, yclear, ynear = limits(tb, lb)
    names = {1: "or more", -1: "or less"}
    errors, warnings = [], []
    for n in sorted(set(x) | set(y), key=float):
        a, b = x.get(n, Counter()), y.get(n, Counter())
        # "not for at least 2 hours" can be "not within 2 hours" or "wait 2 hours or more"
        timed = (set(au.get(n, ())) | set(bu.get(n, ()))) & TIMES
        against = [(way, no) for way, no, out in a - b if (b - a)[-way, no, out]]
        if against:
            way, no = against[0]
            (warnings if no and timed else errors).append(
                (f"limit {n}", f"{n} {names[way]} in the original, {n} {names[-way]} in the translation"))
        elif any((b - a)[-way, no, out] for way, *_ in a - b for no in (True, False) for out in (True, False)):
            warnings.append((f"limit {n}", f"{n} \"or more\" on one side, \"or less\" on the other, with a negation or an "
                                           "exception: check that they mean the same"))
        elif sum(a.values()) == sum(b.values()) == 1 and _turned(*next(iter(a))) != _turned(*next(iter(b))) \
                and n in xnear | ynear and not timed:
            warnings.append((f"limit {n}", f"the limit {n} is negated or has an exception on one side only"))
        elif bool(a) != bool(b) and n in (xclear if a else yclear):
            here, there = _places(ta).get(n, []), _places(tb).get(n, [])
            if len(here) == len(there) == 1 and not _in_pair(ta, here[0]) and not _in_pair(tb, there[0]):
                warnings.append((f"limit {n}", f"{n} is a limit (\"or more\", \"up to\") only in the "
                                               f"{'original' if a else 'translation'}"))
    return errors, warnings


def ranges(t, lang):
    link = r"(?:\s?to\s|\s?[-~〜]\s?)" if lang == "en" else r"(?:\s?[-~〜]\s?|から\s?)"
    return [(_canon(m[1]), _canon(m[2])) for m in re.finditer(
        NUM + r"\s?(?:[^\d\s.,;:、。()-]{1,10})?" + link + r"(\d+(?:\.\d+)?)", t)]


def check_ranges(ta, la, tb, lb):
    """10–15 / 15〜10. The same order on both sides is fine ("from 15 to 10")."""
    x, y = ranges(ta, la), ranges(tb, lb)
    return [(f"range {a}-{b}", f"range {a} to {b} in the original, {b} to {a} in the translation")
            for a, b in sorted(set(x), key=lambda r: (float(r[0]), float(r[1])))
            if a != b and (a, b) not in y and (b, a) in y and (b, a) not in x]


_EN_TIME = r"(second|minute|hour|day|week|month|year)s?\b"
_JA_TIME = r"(秒|分|時間|日|週|[かカヶケ]月|年)間?"
_SPAN = r"(?:\s?(?:to|or|-)\s?(\d+(?:\.\d+)?))?"
_JA_SPAN = rf"(?:\s?(?:{_JA_TIME.replace('(', '(?:', 1)})?\s?(?:[~〜-]|から)\s?(\d+(?:\.\d+)?))?"
_JA_EVERY = rf"(?<!月){NUM}{_JA_SPAN}\s?{_JA_TIME}(?:くらい|ぐらい|程度|ほど)?"
_EVERY = {"en": (re.compile(rf"\bevery {NUM}{_SPAN}\s+{_EN_TIME}", re.I),
                 re.compile(rf"{NUM}{_SPAN}[\s-]+{_EN_TIME}\s+intervals?\b", re.I),
                 re.compile(rf"\bintervals? (?:of|(?:between [a-z ]{{1,20}})?is) {NUM}{_SPAN}\s+{_EN_TIME}", re.I)),
          "ja": (re.compile(_JA_EVERY + r"(?:の?間隔|(?:が?経つ|が?たつ)?ごと|毎|おき|刻み|に\d+[回度])"),
                 re.compile(rf"間隔[はをが]?(?:約|およそ)?{NUM}{_JA_SPAN}\s?{_JA_TIME}(?!以上)"))}
# A gap to keep ("wait at least 4 hours before the next dose", 4時間以上あける) can
# stand for "every 4 hours", but also for "do not eat for 4 hours".
_GAP = {"en": (re.compile(rf"{NUM}{_SPAN}\s+{_EN_TIME}\s+(?:or more |or longer )?(?:apart|between|before (?:the next|another|taking|giving))\b", re.I),
               re.compile(rf"\bintervals? (?:of|(?:between [a-z ]{{1,20}})?is) (?:at least|about) {NUM}{_SPAN}\s+{_EN_TIME}", re.I)),
        "ja": (re.compile(_JA_EVERY + r"(?:以上)?(?:の?間隔|(?:の間|ずつ)?を?(?:[あ空開]け(?!ず|な)|おい|置い)|が?(?:たっ|経っ|経過)"
                          r"|に(?:つき)?\s?\d)"),  # 6時間に1錠: also "2 litres over 6 hours"
               re.compile(rf"間隔[はをが]?(?:約|およそ)?{NUM}{_JA_SPAN}\s?{_JA_TIME}以上"))}
# Any other word that may say "every" near the number: 2分を目安に交代する
_MAYBE_EVERY = {"en": re.compile(r"\b(?:every|each|intervals?|apart|between|again|repeat(?:ed)?|next|once|after|later|spaced?|gaps?|hourly)\b", re.I),
                "ja": re.compile(r"間隔|[あ空開]け(?!ず|な)|(?:間|分|日|月|週|年)を?(?:おい|置い)|おき|ごと|毎|たっ|たつ|経|目安|再び|再度|もう[1一]|次の|次[はをに]|繰り返"
                                 r"|[間分日月週年]で(?:交換|取り替え|取りかえ|買い替え|更新)")}


def intervals(t, lang, patterns=_EVERY):
    return {(_canon(n), PER.get(m[3], m[3]) if lang == "ja" else _per(m[3].lower()))
            for rx in patterns[lang] for m in rx.finditer(t) for n in m.group(1, 2) if n}


# "wait 4 hours", "do not eat for 4 hours" are gaps, too
_WAIT = {"en": re.compile(r"\b(?:wait|leave|allow|keep|until|passed)\b|" + _NOT["en"].pattern, re.I),
         "ja": re.compile(r"待|まで|以内|" + _NOT["ja"].pattern)}


def check_intervals(ta, la, tb, lb, au, bu):
    """every 6 hours / 「6時間」: how often became how long."""
    errors, warnings = [], []
    x, y = intervals(ta, la), intervals(tb, lb)
    gx, gy = intervals(ta, la, _GAP), intervals(tb, lb, _GAP)
    lost = (x - y - gy) | (y - x - gx)
    for n, unit in sorted(lost, key=lambda i: (float(i[0]), i[1])):
        kept = (n, unit) in x
        t, lang, units = (tb, lb, bu) if kept else (ta, la, au)
        if units.get(n, Counter())[unit]:
            here, there = ("original", "translation") if kept else ("translation", "original")
            around = (_near(t, m) for m in _places(t).get(n, []))
            unclear = any(_MAYBE_EVERY[lang].search(a) and not re.search(r"[あ空開]け(?:ず|な)", a) for a in around)
            (warnings if unclear else errors).append(
                (f"every {n}", f"every {n} {unit} in the {here}, only {n} {unit} in the {there}"))
    # 「6時間あけて服用する」 / "take it for 6 hours"
    for (n, unit), t, lang, units in [(g, tb, lb, bu) for g in sorted(gx - gy - y - x)] + [(g, ta, la, au) for g in sorted(gy - gx - x - y)]:
        around = [_near(t, m) for m in _places(t).get(n, [])]
        if units.get(n, Counter())[unit] and not any(_MAYBE_EVERY[lang].search(a) or _WAIT[lang].search(a) for a in around):
            warnings.append((f"every {n}", f"{n} {unit} is a gap to keep on one side, only {n} {unit} on the other"))
    return errors, warnings


_SUBSTANCES = {"en": {"salt": "salt", "sugar": "sugar", "bleach": "bleach", "water": "water", "baking soda": "baking soda"},
               "ja": {"塩": "salt", "食塩": "salt", "砂糖": "sugar", "漂白剤": "bleach", "塩素系漂白剤": "bleach", "水": "water",
                      "重曹": "baking soda"}}
_MEASURE = {"en": r"(tsp|tbsp|teaspoons?|tablespoons?|cups?|glass(?:es)?|spoons?|spoonfuls?|m?l|m?g|(?:milli)?lit(?:er|re)s?|(?:milli)?grams?)\b",
            "ja": r"(tsp|tbsp|杯|カップ|さじ|m?[lL]|m?g|(?:ミリ)?リットル|(?:ミリ)?グラム)"}
_AMOUNTS = {
    "en": (re.compile(NUM + r"\s?(?:(?:level|heaping|heaped|full|rounded)\s)?" + _MEASURE["en"]
                      + r"(?:\s+of)?(?:\s+(?!and\b|or\b|with\b|in\b|per\b|to\b|for\b)[a-z-]+){0,2}?\s+(salt|sugar|bleach|water|baking soda)\b(?!-|\s+(?:water|solution|mix))", re.I),
           re.compile(r"\b(salt|sugar|bleach|water|baking soda)\s?[:(=]\s?" + NUM + r"\s?" + _MEASURE["en"], re.I)),
    "ja": (re.compile(NUM + r"\s?" + _MEASURE["ja"] + r"杯?(?:分)?の(塩素系漂白剤|漂白剤|食?塩(?![素分])|砂糖|水(?![分道位])|重曹)"
                      # 塩水, 漂白剤液, 砂糖を溶かした水: an amount of the mixture
                      r"(?!水|溶?液|の溶液|[をがので](?:溶かし|薄め|うすめ|希釈|溶け|とかし|入れ|入っ|混ぜ|加え|含)[^、。\d]{0,4}?(?:水|液|湯))"),
           re.compile(r"(塩素系漂白剤|漂白剤|食?塩|砂糖|(?<![一-鿿])水|重曹)(?:を|は|が|に|、)?\s?[:(=]?\s?(?:スプーン|コップ|カップ)?\s?"
                      + NUM + r"\s?" + _MEASURE["ja"]))}


def amounts(t, lang):
    """{(number, unit): the substances it measures}."""
    found = {}
    before, after = _AMOUNTS[lang]
    hits = [(m[1], m[2], m[3]) for m in before.finditer(t)] + [(m[2], m[3], m[1]) for m in after.finditer(t)]
    for n, unit, what in hits:
        name = next((u for p, u in UNITS[lang] if re.match(p, unit, re.I)), unit)
        found.setdefault((_canon(n), name), set()).add(_SUBSTANCES[lang][what.lower()])
    return found


def check_amounts(ta, la, tb, lb):
    """1 tsp salt and 8 tsp sugar / 「塩小さじ8、砂糖小さじ1」."""
    x, y = amounts(ta, la), amounts(tb, lb)
    differ = [(k, x[k], y[k]) for k in sorted(set(x) & set(y), key=lambda k: (float(k[0]), k[1]))
              if x[k] - y[k] and y[k] - x[k]]
    # "1 litre of water with bleach" / 「1Lの薄めた漂白剤」: water against what is in
    # it can be the same mixture, unless another amount went the other way
    mixed = re.search(r"dilut|dissolv|solution|溶|薄め|うすめ|希釈", ta + tb, re.I)
    errors, warnings = [], []
    for (n, unit), a, b in differ:
        swapped = any(b & c and a & d for _, c, d in differ)
        unclear = mixed and "water" in a | b and not swapped
        (warnings if unclear else errors).append(
            (f"{n} {unit}", f"{n} {unit} of {'/'.join(sorted(a))} in the original, "
                            f"of {'/'.join(sorted(b))} in the translation"))
    return errors, warnings


# Other ways to say "each time", so that they do not count as lost.
_EACH_WORDS = {"en": re.compile(r"\b(?:once|single|one dose|1 dose|at once|always|whenever|(?:one|1|a) (?:go|sitting|time))\b|/\s?dose\b"
                                r"|\bper (?:application|use|treatment|administration|serving|feed|feeding|intake|injection|session|occasion)\b"
                                r"|\b(?:each|every)\s+(?!\d|child|person|adult|patient|other)[a-z]", re.I),
               "ja": re.compile(r"たび|都度|(?<=[るの])度に|ずつ|[一1]度に|[一1]回|/\s?(?:回|dose)|いつも|必ず|同時に|まとめて|(?<=[るた用])ごとに")}


# Words that may say it in a phrase not known here
_MAYBE_EACH = re.compile(r"\b(?:each|every|per|times?|doses?|after|before|when|needed)\b|毎|[^\d]回|[一二両再]度|ごと|時に|とき|食後|食前", re.I)


def doses(t, lang):
    """The doses said to be per day and per single dose: two sets of (number, unit)."""
    day, single = set(), set()
    n_unit = NUM + rf"\s?({DOSE[lang]})"
    mark = f"[{EACH}{ONE_DOSE}]"
    gap = r"[^.;,、。\d" + EACH + ONE_DOSE + "]"
    for rx, to in ((rf"{n_unit}{gap}{{0,20}}?\s1 per-day(?!\s*\d)", day), (rf"\b1 per-day\s+(?:{gap}{{0,20}}?\s?)?{n_unit}", day),
                   (rf"{n_unit}{gap}{{0,20}}?{mark}", single), (rf"{mark}[,、]?{gap}{{0,20}}?{n_unit}", single)):
        for m in re.finditer(rx, t, re.I):
            unit = next((u for p, u in UNITS[lang] if re.match(p, m[2], re.I)), m[2])
            to.add((_canon(m[1]), unit))
    return day, single


def check_each(ta, la, tb, lb):
    """"5 mg per dose" / 「5mg」, and a dose per day that became one per dose."""
    errors, warnings = [], []
    (day_a, one_a), (day_b, one_b) = doses(ta, la), doses(tb, lb)
    for n, unit in sorted((day_a - one_a) & (one_b - day_b) | (one_a - day_a) & (day_b - one_b)):
        a, b = ("per day", "per dose") if (n, unit) in day_a else ("per dose", "per day")
        errors.append((f"dose {n}", f"{n} {unit} {a} in the original, {b} in the translation"))
    if day_a and day_b and not day_a & day_b:
        x, y = (", ".join(f"{n} {unit}" for n, unit in sorted(d)) for d in (day_a, day_b))
        warnings.append(("per day", f"{x} per day in the original, {y} per day in the translation"))
    for t, lang, one, o, o_lang, here in ((ta, la, one_a, tb, lb, "original"), (tb, lb, one_b, ta, la, "translation")):
        if EACH not in t and ONE_DOSE not in t or EACH in o or ONE_DOSE in o or _EACH_WORDS[o_lang].search(o):
            continue
        msg = f"\"each time\" or \"per dose\" (毎回, 1回) in the {here} only"
        # "2 tablets, 3 times a day" says it without the word
        often = re.search(r"\d\s?(?:times\b|回)", o) or intervals(o, o_lang)
        if one and often or EACH not in t and re.search(r"\bdoses?\b", o, re.I):
            continue
        clear = one and EACH in t and "per-" not in o and not _MAYBE_EACH.search(o)
        (errors if clear else warnings).append(("each time", msg))
    return errors, warnings


# A number with nothing that counts after it. Japanese: end, punctuation or
# hiragana (clear), or a kanji that is no counter (「3休む」).
_BARE = {"en": (r"\s*(?:$|[.;!?)](?!\d)|,(?!\s?\d)|\s(?:and|or|then|before|after|in|on|at|the|until|if|when|while)\b(?!\s\d))", None),
         "ja": (r"\s?(?:$|[。!?」)]|、(?!\s?\d)|(?!つ|か[月所国]|こ(?![ぁ-ん])|から\s?\d|または|もしくは|か\d|と\d|や\d)[ぁ-ん])",
                r"\s?[一-鿿](?<![秒分時日週月年歳才人名回度個本枚件段階番号種類代周連泊割倍点箇条項章節軒棟頭匹羽台冊通級合袋包粒錠滴杯切"
                r"機区丁目市町村校社組班列両車室部食晩夜桁字次等位品皿束着足膳畳坪里尺寸円万億千百十弱強輪県府都道団体系列世])")}


# "day 3" = 3日目, "grade 6" = 6年生: the word stands before the number
_LABEL = re.compile(r"\b(day|week|month|year|grade|class|level|phase|stage)s?\s+(?:\d+\s?(?:to|and|or|-)\s?)?$", re.I)
_UNIT_WORDS = {"day": r"\bday|日", "week": r"\bweek|週", "month": r"\bmonth|月", "year": r"\byear|\bage|年|歳|才",
               "mm": r"mm|\bmillimet|ミリ", "cm": r"cm|\bcentimet|センチ", "m": r"\bm\b|\bmet(?:er|re)|(?<=\d)m(?![a-z])|メートル",
               "km": r"km|\bkilomet|キロ"}


def check_bare(au, tb, lb, bu, here):
    """3 days / 「3」: a time or a length without its unit. au: the units of
    one side; tb and bu: the text and the units of the other. A warning when
    the unit is said elsewhere in the sentence ("for 3 days, ideally 7")."""
    errors, warnings = [], []
    dates = r"\d monthname\b[^.]{0,25}$"
    for n, units in sorted(au.items(), key=lambda i: float(i[0])):
        lost = {u for u in units if u in TIMES - SHORT_TIMES or u in LENGTHS}
        if not lost or bu.get(n) or abs(float(n)) >= 1000:
            continue
        for m in _places(tb).get(n.lstrip("-"), []):
            before = tb[max(0, m.start() - 35):m.start()]
            label = _LABEL.search(before) if lb == "en" else None
            if lb == "en" and re.search(dates, before) or label and (label[1].lower() in lost or label[1].lower() not in TIMES):
                continue
            rest = tb[m.end():m.end() + 12]
            clear, maybe = _BARE[lb]
            level = errors if re.match(clear, rest) else warnings if maybe and re.match(maybe, rest) else None
            if level is errors and (label or any(re.search(_UNIT_WORDS[u], _near(tb, m), re.I) for u in lost)):
                level = warnings
            if level is not None:
                level.append((f"unit {n}", f"{n} {'/'.join(sorted(lost))} in the {here}, {n} without a unit on the other side"))
                break
    return errors, warnings


def check_meaning(src, src_lang, dst, dst_lang, au=None, bu=None):
    """The checks above, as {"error": [(item, message)], "warning": [...]}."""
    if au is None:
        au, bu = numbers(src, src_lang)[1], numbers(dst, dst_lang)[1]
    ta, tb = _normalize(src, src_lang), _normalize(dst, dst_lang)
    pa, pb = _plain(src, src_lang), _plain(dst, dst_lang)
    found = [check_each(ta, src_lang, tb, dst_lang), check_limits(pa, src_lang, pb, dst_lang, au, bu),
             (check_ranges(pa, src_lang, pb, dst_lang), []), check_intervals(pa, src_lang, pb, dst_lang, au, bu),
             check_amounts(pa, src_lang, pb, dst_lang), check_bare(au, pb, dst_lang, bu, "original"),
             check_bare(bu, pa, src_lang, au, "translation")]
    return {"error": [f for errors, _ in found for f in errors], "warning": [f for _, warnings in found for f in warnings]}


def _base(unit):
    return unit.split("/")[0]


def _units_differ(x, y):
    """Units after the same number on both sides. Doses and temperatures
    (with their rate, mg/kg) must match one for one; other units only
    when one side uses a unit the other does not (5 minutes / 5時間)."""
    tx = sum(k for u, k in x.items() if _base(u) in TEMPERATURE)
    ty = sum(k for u, k in y.items() if _base(u) in TEMPERATURE)
    sx, sy = {_base(u) for u in x} & {"°C", "°F"}, {_base(u) for u in y} & {"°C", "°F"}
    if tx != ty or (sx and sy and sx != sy):
        return True
    # A short time on one side only: "Wait 5 minutes" / 「5待つ」
    if sum(k for u, k in x.items() if u in SHORT_TIMES) != sum(k for u, k in y.items() if u in SHORT_TIMES) \
            and not ({u for u in x} & SHORT_TIMES and {u for u in y} & SHORT_TIMES):
        return True
    crit = {u for u in x | y if _base(u) in CRITICAL - TEMPERATURE}
    if any(x[u] != y[u] for u in crit):
        return True
    rates = {u for u in x | y if "/" in u and _base(u) not in TEMPERATURE}
    if any(x[u] != y[u] for u in rates):
        return True
    # Frequencies must match kind for kind: per day is not per week, and
    # a frequency on one side only fails ("1 mL monthly" / 「1mLを1個」)
    if any(x[u] != y[u] for u in set(x) | set(y) if u.startswith("per-")):
        return True
    # 5 minutes twice / 「5分、5時間」: one of them changed its unit
    measures = TIMES | LENGTHS
    if any(x[u] > y[u] for u in measures) and any(y[u] > x[u] for u in measures):
        return True
    bx = {_base(u) for u in x} - CRITICAL
    by = {_base(u) for u in y} - CRITICAL
    return bool(bx - by) and bool(by - bx)


def _names(units):
    return "/".join(sorted(units)) or "none"


def _times(k):
    return "" if k == 1 else f" ({k} more times)"


# ---- words -----------------------------------------------------------------

def load_terms(a, b):
    """The word list for a language pair, as {group: {lang: [regex]}}."""
    for name in (f"terms.{a}-{b}.json", f"terms.{b}-{a}.json"):
        path = TRANSLATIONS / name
        if path.exists():
            groups = json.loads(path.read_text(encoding="utf-8"))["groups"]
            return {g["id"]: {lang: [re.compile(p, re.I | re.M) for p in g[lang]] for lang in (a, b)}
                    for g in groups}
    return {}


def sentences(text, lang):
    """Splits into sentences and list items (hard line wraps joined)."""
    t = unicodedata.normalize("NFKC", text)
    if lang == "en":
        t = re.sub(r"\n(?![•\-*]|\d+-\d+\.)", " ", t)
        parts = re.split(r"(?<=[.!?:])\s+(?=[A-Z•(\"])|\n|•", t)
    else:
        parts = re.split(r"(?<=[。！？])|\n|・", t)
    return [p.strip() for p in parts if p and len(p.strip()) > 1]


def _has(patterns, text):
    return any(p.search(text) for p in patterns)


def check_words(src, src_lang, dst, dst_lang, terms):
    """Word groups found in a different number of sentences on each side.
    Counting sentences (not pairing them by position) keeps a sentence the
    translator split in two from looking like a lost word."""
    if not terms:
        return []
    sa, sb = sentences(src, src_lang), sentences(dst, dst_lang)
    flags = []
    for gid, pats in terms.items():
        na = sum(1 for x in sa if _has(pats[src_lang], x))
        nb = sum(1 for y in sb if _has(pats[dst_lang], y))
        if na != nb:
            if not nb or not na:
                flags.append((gid, f"{gid}: in the {'original' if na else 'translation'} only"))
            else:
                flags.append((gid, f"{gid}: in {na} sentences of the original, {nb} of the translation"))
    return sorted(flags)


# ---- one file --------------------------------------------------------------

def langs(path):
    """(source language, target language) of packages/translations/<id>.<lang>.json."""
    name = Path(path).name
    if not name.endswith(".json") or name.count(".") < 2:
        sys.exit(f"{path}: expected packages/translations/<id>.<lang>.json")
    pid, dst = name[:-len(".json")].rsplit(".", 1)
    manifest = ROOT / "packages" / f"{pid}.json"
    src = json.loads(manifest.read_text(encoding="utf-8")).get("language", "ja") if manifest.exists() else "ja"
    if {src, dst} != {"en", "ja"}:
        sys.exit(f"{path}: only English and Japanese are supported ({src} → {dst})")
    return pid, src, dst


def check_entry(key, e, src_lang, dst_lang, terms):
    """Flags of one passage: [(check, item, message, level)], and the exceptions not used."""
    flags = []
    if not isinstance(e, dict):
        return [("integrity", "entry", "entry is not an object", "error")], []
    src, text = e.get("source"), e.get("text")
    if not isinstance(text, str):
        text = ""
    accept = e.get("accept", [])
    if not isinstance(accept, list) or not all(isinstance(a, dict) for a in accept):
        return [("integrity", "accept", "\"accept\" must be a list of {check, item, reason}", "error")], []
    if not isinstance(src, str) or not src:
        return [("integrity", "source", "no original (\"source\") stored next to the translation", "error")], []
    if passage_key(src) != key:
        flags.append(("integrity", "key", f"key {key} is not the hash of the stored original "
                                          f"({passage_key(src)})", "error"))
    if not text.strip():
        flags.append(("integrity", "text", "translation is empty", "error"))
    flags += [("numbers", n, msg, "error") for n, msg in check_numbers(src, src_lang, text, dst_lang)]
    flags += [("words", g, msg, "warning") for g, msg in check_words(src, src_lang, text, dst_lang, terms)]
    flags += [("numbers", g, msg, "warning") for g, msg in check_order(src, src_lang, text, dst_lang)
              + check_meaning(src, src_lang, text, dst_lang)["warning"]]
    return apply_accept(flags, accept, text)


def apply_accept(flags, accept, text):
    """Applies a person's exceptions to the flags of one translation. An
    exception counts only with a reason, and only for the translation text
    it was made for ("for": its hash), so editing the translation brings
    the flag back."""
    current = passage_key(text)
    accepted, outdated = {}, []
    for a in accept:
        k = (str(a.get("check")), str(a.get("item")))
        if a.get("for") == current:
            accepted[k] = str(a.get("reason") or "")
        else:
            outdated.append(k)
    out = []
    for check, item, msg, level in flags:
        reason = accepted.get((check, item))
        if reason is not None and check != "integrity" and reason.strip():
            out.append((check, item, f"{msg} — accepted: {reason}", "accepted"))
        else:
            if level != "warning" and check != "integrity":
                msg += f" (to accept: {{\"check\": \"{check}\", \"item\": \"{item}\", \"for\": \"{current}\", \"reason\": ...}})"
            out.append((check, item, msg, level))
    used = {(c, i) for c, i, _, lvl in out if lvl == "accepted"}
    unused = [f"{c} {i}: no such flag any more; remove it" for c, i in accepted if (c, i) not in used]
    unused += [f"{c} {i}: made for another translation text; check again and set \"for\": \"{current}\""
               for c, i in outdated]
    return out, unused


def check_heading(orig, tr, accept, src_lang, dst_lang):
    if not isinstance(tr, str) or not tr.strip():
        return [("integrity", "text", "heading translation is missing or not text", "error")], []
    if not isinstance(accept, list) or not all(isinstance(a, dict) for a in accept):
        return [("integrity", "accept", "\"accept_headings\" entries must be lists of {check, item, for, reason}",
                 "error")], []
    flags = [("numbers", n, msg, "error") for n, msg in check_numbers(orig, src_lang, tr, dst_lang)]
    flags += [("numbers", n, msg, "warning") for n, msg in check_meaning(orig, src_lang, tr, dst_lang)["warning"]]
    return apply_accept(flags, accept, tr)


def check_file(path, report_dir=REPORTS, quiet=False):
    """Checks one translation file and writes its report. Returns (errors, warnings)."""
    path = Path(path)
    pid, src_lang, dst_lang = langs(path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("passages"), dict) or not isinstance(data.get("headings", {}), dict):
        sys.exit(f"{path}: needs \"passages\" and \"headings\" objects")
    terms = load_terms(src_lang, dst_lang)
    if not terms and not quiet:
        print(f"{path.name}: no word list terms.{src_lang}-{dst_lang}.json: word checks are off")
    results = []
    for key, e in data["passages"].items():
        flags, unused = check_entry(key, e, src_lang, dst_lang, terms)
        if flags or unused:
            results.append((key, e, flags, unused))
    heading_flags = []
    accept_h = data.get("accept_headings", {})
    if not isinstance(accept_h, dict):
        sys.exit(f"{path}: \"accept_headings\" must be an object")
    for orig, tr in data.get("headings", {}).items():
        flags, unused = check_heading(orig, tr, accept_h.get(orig, []), src_lang, dst_lang)
        if flags or unused:
            heading_flags.append((orig, tr, flags, unused))
    for orig in accept_h:
        if orig not in data.get("headings", {}):
            heading_flags.append((orig, "", [], ["heading no longer in the file; remove its exceptions"]))
    errors = sum(1 for _, _, f, _ in results + heading_flags for x in f if x[3] == "error")
    warnings = sum(1 for _, _, f, _ in results + heading_flags for x in f if x[3] == "warning")
    reviewed = sum(1 for e in data["passages"].values() if isinstance(e, dict) and e.get("reviewed"))
    report = _report(path, pid, src_lang, dst_lang, data, results, heading_flags, errors, warnings, reviewed)
    report_dir.mkdir(parents=True, exist_ok=True)
    out = report_dir / f"{pid}.{dst_lang}.md"
    out.write_text(report, encoding="utf-8")
    if not quiet:
        flagged = sum(1 for r in results if any(x[3] in ("error", "warning") for x in r[2]))
        print(f"{path.name}: {len(data['passages'])} passages, {reviewed} reviewed; "
              f"{flagged} flagged: {errors} errors, {warnings} warnings → {_rel(out)}")
        for key, e, flags, _ in results:
            for check, item, msg, level in flags:
                if level == "error":
                    print(f"  error {key} {check}: {msg}")
        for key, _, _, unused in results:
            for u in unused:
                print(f"  outdated exception {key} {u}")
        for orig, _, _, unused in heading_flags:
            for u in unused:
                print(f"  outdated exception heading {orig!r} {u}")
        for orig, _, flags, _ in heading_flags:
            for check, item, msg, level in flags:
                if level == "error":
                    print(f"  error heading {orig!r} {check}: {msg}")
    return errors, warnings


def _rel(p):
    try:
        return Path(p).resolve().relative_to(ROOT)
    except ValueError:
        return p


def _text(x):
    return x if isinstance(x, str) else ""


def _quote(text):
    return "\n".join("> " + line for line in text.strip().splitlines())


def _report(path, pid, a, b, data, results, heading_flags, errors, warnings, reviewed):
    n = len(data["passages"])
    lines = [f"# Translation check: {pid} ({a} → {b})", "",
             f"File: `{_rel(path)}`. {n} passages, {reviewed} reviewed by a person. "
             f"Flagged: {errors} errors (numbers, integrity: fail the build), "
             f"{warnings} warnings (degree and negation words, limits: for the reviewer).", "",
             "Machine checks only point at places to look; a passage without a flag is not checked "
             "by them. Every passage still needs the review by a person.", ""]
    if heading_flags:
        lines += ["## Headings", ""]
        for o, t, flags, unused in heading_flags:
            lines += [f"- `{o}` → `{t}`"]
            lines += [f"  - **{level}** {check}: {msg}" for check, _, msg, level in flags]
            lines += [f"  - **outdated exception** {u}" for u in unused]
        lines.append("")
    order = {"error": 0, "warning": 1, "accepted": 2}
    results = sorted(results, key=lambda r: min((order[x[3]] for x in r[2]), default=3))
    for key, e, flags, unused in results:
        e = e if isinstance(e, dict) else {}
        state = "reviewed" if e.get("reviewed") else "not reviewed"
        lines += [f"## {key} ({state})", ""]
        lines += [f"- **{level}** {check}: {msg}" for check, _, msg, level in flags]
        lines += [f"- **outdated exception** {u}" for u in unused]
        lines += ["", "Original:", "", _quote(_text(e.get("source"))), "",
                  "Translation:", "", _quote(_text(e.get("text"))), ""]
    if not results and not heading_flags:
        lines.append("No flags.")
    return "\n".join(lines) + "\n"


# ---- updates ---------------------------------------------------------------

def changes(tr, rows):
    """For the build: passages without a translation (new or changed since the
    translation was made) and stored translations no source passage uses any
    more (removed or changed). rows: [(heading, text)]."""
    keys = {passage_key(t) for _, t in rows}
    new = [(h, t) for h, t in rows if passage_key(t) not in tr["passages"]]
    stale = [(k, e) for k, e in tr["passages"].items() if k not in keys]
    return new, stale


def print_changes(tr, rows, where):
    new, stale = changes(tr, rows)
    for h, t in new:
        print(f"  new or changed: {passage_key(t)} [{h}] {_first(t)}")
    for k, e in stale:
        e = e if isinstance(e, dict) else {}
        print(f"  no longer in the source: {k} {_first(_text(e.get('source')) or _text(e.get('text')))}")
    if new or stale:
        print(f"{where}: {len(new)} passages need a translation, "
              f"{len(stale)} stored translations are no longer used")
    return new, stale


def _first(text, n=70):
    line = " ".join(text.split())
    return line if len(line) <= n else line[:n] + "…"


def main(files):
    files = files or sorted(p for p in TRANSLATIONS.glob("*.json") if not p.name.startswith("terms."))
    errors = 0
    for f in files:
        errors += check_file(f)[0]
    if errors:
        sys.exit(f"{errors} translation errors: fix the translation, or add an exception with a reason")


if __name__ == "__main__":
    main(sys.argv[1:])
