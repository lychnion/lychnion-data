"""tool/safety_lines.py: a package builds only when a person has reviewed
every English safety line as it is now (lychnion/lychnion-data#51)."""
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parent


def _load(name):
    spec = importlib.util.spec_from_file_location(name, TOOL / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sl = _load("safety_lines")
JA, EN = "高い場所へ避難してください。", "Go to high ground."


def alert(**more):
    return {"id": "a", "all": [["津波"]], "source": "s", "text": JA, "text_en": EN, **more}


def reviewed(**more):
    return alert(text_en_reviewed={"date": "2026-12-24", "for": sl.line_hash(JA, EN)}, **more)


class Marks(unittest.TestCase):
    def check(self, a):
        return sl.problems({"alerts": [a]})

    def test_reviewed_line_passes(self):
        self.assertEqual(self.check(reviewed()), [])

    def test_unreviewed_line_fails_and_shows_both_texts_and_the_hash(self):
        [m] = self.check(alert())
        for part in ("not reviewed", JA, EN, sl.line_hash(JA, EN)):
            self.assertIn(part, m)

    def test_edit_of_either_text_needs_a_new_review(self):
        for key in ("text", "text_en"):
            a = reviewed()
            a[key] += "x"
            [m] = self.check(a)
            self.assertIn("changed since its review", m)

    def test_a_mark_without_date_or_hash_does_not_count(self):
        h = sl.line_hash(JA, EN)
        for mark in (True, "yes", {}, {"date": "2026-12-24"}, {"for": h}, {"date": "", "for": h},
                     {"date": "2026-13-01", "for": h}, {"date": "20261224", "for": h}):
            self.assertEqual(len(self.check(alert(text_en_reviewed=mark))), 1, mark)

    def test_line_without_english_text_needs_no_review(self):
        a = alert()
        del a["text_en"]
        self.assertEqual(self.check(a), [])
        self.assertEqual(self.check(alert(text_en=None)), [])
        self.assertEqual(len(self.check(alert(text_en=""))), 1)
        self.assertEqual(sl.problems({}), [])

    def test_command_exit_status(self):
        with tempfile.TemporaryDirectory() as d:
            for a, status in ((reviewed(), 0), (alert(), 1)):
                p = Path(d) / "m.json"
                p.write_text(json.dumps({"alerts": [a]}), encoding="utf-8")
                with contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(sl.main([p]), status)


class Quotes(unittest.TestCase):
    """The build checks this too, but it needs reviewed lines first.
    Sources without a saved text are skipped."""

    def test_every_sentence_is_in_the_saved_text_of_its_source(self):
        packages = TOOL.parent / "packages"
        for path in sorted(packages.glob("*.json")):
            manifest = json.loads(path.read_text(encoding="utf-8"))
            sources = {s["id"]: s for s in manifest.get("sources", [])}
            for a in manifest.get("alerts", []):
                self.assertIn(a["source"], sources, a["id"])
                if "snapshot" not in sources[a["source"]]:
                    continue
                saved = "".join((packages / sources[a["source"]]["snapshot"]).read_text(encoding="utf-8").split())
                for sentence in a["text"].split("。"):
                    self.assertIn("".join(sentence.split()), saved, a["id"])


class SnowTriggers(unittest.TestCase):
    """Which questions bring up the safety lines of jp.bousai.snow. The rule
    is the app's: one word from every group, anywhere in the question."""

    CAR, GENERATOR, AVALANCHE = "snow-car-exhaust", "generator-never-indoors", "avalanche-sign-stay-away"

    @classmethod
    def setUpClass(cls):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.snow.json").read_text(encoding="utf-8"))
        cls.alerts = manifest["alerts"]

    def shown(self, question):
        def match(groups):
            return bool(groups) and all(
                any(w.strip() and (w in question or w in question.lower()) for w in g) for g in groups)
        return [a["id"] for a in self.alerts if match(a["all"]) or match(a["all_en"])]

    def test_the_package_has_these_lines(self):
        self.assertEqual([a["id"] for a in self.alerts], [self.CAR, self.GENERATOR, self.AVALANCHE])

    def test_questions_that_need_a_line(self):
        for line, questions in {
            self.CAR: ("車が雪で動けなくなったら？", "雪で動けない車の中で寝ても大丈夫？",
                       "吹雪で車が止まっています。暖房のためにエンジンをかけていてもいいですか？",
                       "雪の中で暖房をつけて車で寝てもいい？", "吹雪の中、車内で救助を待っています", "雪で車が抜け出せない",
                       "雪の中の車で一酸化炭素中毒が心配", "雪で車内の排ガスが心配", "雪で車の排気が心配",
                       "Carbon monoxide risk in my car in snow",
                       "My car is stuck in the snow. What should I do?", "My van is stuck in snow",
                       "I'm stranded on a snowy road in my car",
                       "Can I sleep in my car in the snow with the heater on?",
                       "We are waiting in the car in a snowstorm. Is it safe to run the engine for heat?"),
            self.GENERATOR: ("停電中に発電機を家の中で使える？", "発電機を車の中で使ってもいい？", "発電機はどこに置けばいい？",
                             "発電器を室内で使える？", "ジェネレーターを車の中で使ってもいい？",
                             "Can I use a generator in my car or tent?", "Can I run a generator in the garage?"),
            self.AVALANCHE: ("雪崩の前兆は？", "雪崩の予兆は？", "家の裏の斜面の雪にひびが入っています",
                             "雪崩の前兆を見つけました。近くで確認してもいい？",
                             "There are cracks in the snow on the slope behind my house",
                             "I think I see signs of an avalanche. Should I go closer to check?",
                             "Is this a sign of an avalanche?", "Signs of an avalanche",
                             "Is this an avalanche sign", "Is that an avalanche warning sign", "sign of an avalanche",
                             "What are the warning signs on a snowy slope?",
                             "Snow is rolling down the slope. Is that a sign?"),
        }.items():
            for q in questions:
                self.assertEqual(self.shown(q), [line], q)

    def test_words_that_bring_up_a_line_alone(self):
        # Each question fails when its word is taken out of the manifest.
        for line, questions in {
            self.CAR: ("雪の日に車で暖房", "雪の日に車でヒーター", "雪の日に車でアイドリング", "雪の日に車で寝る", "雪の日に車で眠る",
                       "Cars in snow with the heater on", "Snow is heavy, can I sleep in the car",
                       "Sleeping in a car! Snow", "Our SUV is idling in the snow", "My car in snow, heater on",
                       "My car in snow, heating on", "My car in snow, can I sleep", "My car idling in snow",
                       "My car in snow, waiting for rescue"),
            self.GENERATOR: ("ジェネレータを室内で使える？",),
            self.AVALANCHE: ("雪の斜面の前ぶれ", "斜面の雪にシワ", "斜面の雪にヒビ"),
        }.items():
            for q in questions:
                self.assertEqual(self.shown(q), [line], q)

    def test_questions_that_need_no_line(self):
        for q in ("雪の日に車で出かける前に何を準備する？", "東京で少し雪が積もっただけでも車は危ない？", "雪崩に巻き込まれたら？",
                  "表層雪崩と全層雪崩の違いは？", "地震で壁にひびが入った", "水道管が凍って水が出ません", "除雪機に雪が詰まりました",
                  "What should I do if I am caught in an avalanche?", "What should I prepare before driving in snow?",
                  "Snow is blocking the exhaust of my water heater",
                  "雪の日の暖房の節電", "雪で救助を呼ぶには", "雪道で車を運転するコツ", "登山で雪の中で寝る",
                  "雪で家の中の一酸化炭素が心配",
                  "How do I drive a car in snow?", "Is my car insurance valid for snow damage?",
                  # "sign" is matched as a word, not inside another word:
                  "No phone signal on a snowy mountain. How do I call for help?",
                  "Which jacket is designed for snow on a mountain slope?",
                  "Who designs avalanche barriers?",
                  "Can I resign my ski lesson if the snow slope is closed?",
                  # " van" has a leading space for this:
                  "Do I need advance tickets for the snow festival bus with heating?"):
            self.assertEqual(self.shown(q), [], q)

    def test_known_wrong_hits(self):
        # 電車, 救急車, 車椅子 and 除雪車 contain 車, and a rule cannot leave
        # a word out. Accepted.
        for q in ("電車が雪で動けなくなりました", "雪で救急車の救助が遅れる", "車椅子で雪の中、救助を待つ", "除雪車の排ガス"):
            self.assertEqual(self.shown(q), [self.CAR], q)
        # "avalanche sign" and "avalanche warning sign" are there for questions that
        # end without a question mark. Still about avalanches: accepted.
        self.assertEqual(self.shown("Is there an avalanche warning signal?"), [self.AVALANCHE])
        # A road sign is a sign too.
        self.assertEqual(self.shown("Where is the sign for the closed mountain road? Snow is falling"), [self.AVALANCHE])


class CoreTriggers(unittest.TestCase):
    """Which questions bring up the two lines on heat stroke and on a person
    buried by an avalanche in jp.bousai.core. Same rule as SnowTriggers."""

    HEAT, BURIED = "heatstroke-call-ambulance", "avalanche-buried-dig-out"

    @classmethod
    def setUpClass(cls):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.core.json").read_text(encoding="utf-8"))
        cls.alerts = manifest["alerts"]

    shown = SnowTriggers.shown

    def test_questions_that_need_a_line(self):
        for line, questions in {
            self.HEAT: (
                "熱中症の応急手当は？", "熱中症かも", "日射病になったらどうする", "暑い部屋で母がぐったりしている", "炎天下で人が倒れた", "暑くてめまいがする",
                "暑さで吐き気がする", "子どもが暑い車の中で意識がない", "熱中症を防ぐには？", "What are the signs of heat stroke?",
                "Someone collapsed in the heat", "I feel dizzy, it is very hot today",
                "My father is confused after working in the heat", "It's hot. My child is throwing up",
                "Heatstroke first aid", "heat exhaustion treatment", "He passed out during the heat wave",
                "It is so hot and she has a headache", "My mom fainted because of the heat",
                "Is it the heat? He is dizzy", "He collapsed from heat",
                "I've been working outside in this heat and feel dizzy", "My child has heat cramps",
                "My kid was left in a hot car and won't wake up", "避難所が暑くて祖母が呼びかけに反応しない", "暑くて立てない",
                "暑くて気持ち悪い", "蒸し暑い体育館でふらつく人がいる", "暑い場所で足がつった", "暑い部屋で父が気を失った",
                "暑い日の登山中、仲間の受け答えがおかしく、汗が止まっています。どうすればいいですか？",
                "暑い体育館で祖父の受け答えがはっきりしない", "炎天下で作業していた同僚の汗が止まった", "暑くて汗が止まらない",
            ),
            self.BURIED: (
                "雪崩で友人が埋まった", "仲間が雪崩に巻き込まれた", "雪崩に埋もれた人を探すには", "バックカントリーで雪崩に巻き込まれた仲間を探すとき、最初にすることは何ですか？",
                "なだれで人が生き埋めになった", "雪崩の下敷きになった人の助け方", "雪崩で人が見えなくなった",
                "A friend was buried by an avalanche. What do we do first?",
                "Someone is under the snow after an avalanche",
                "How do we dig out a person after an avalanche?", "My partner was caught in an avalanche",
                "My husband was swept away by an avalanche", "夫が雪崩に巻き込まれた", "雪崩で人が流された", "雪崩に巻き込まれた人を助けるには",
                "My dad got caught in an avalanche", "Avalanche! My wife is missing",
                "My son is trapped in an avalanche", "My brother is under an avalanche",
                "How to rescue avalanche victims", "A skier was caught by an avalanche", "雪崩に人が巻き込まれました",
                "雪崩に飲まれた人がいる", "雪崩で妻の姿が見えない", "雪崩で彼がいなくなった",
            ),
        }.items():
            for q in questions:
                self.assertEqual(self.shown(q), [line], q)

    def test_questions_that_need_no_line(self):
        for q in (
                "車のエンジンがオーバーヒートした", "My car engine is overheating", "暑い日の水の備蓄", "エアコンの電気代", "暑い時期の食中毒",
                "Can I keep food in a hot car?", "How do I get hot water in a power cut?", "地震で人が倒れている",
                "頭痛薬は備蓄する？", "The heater makes me dizzy", "暑いので冷房をつけたい", "嘔吐したときの水分",
                "My stove is hot, what now?", "低体温症の体温は？", "寒くて意識がない", "雪崩で道路が通れない", "雪崩注意報が出ました",
                "暑い避難所で過ごすには", "Is this a shot, I feel faint", "I need a flu shot. My arm has a cramp",
                "避難所の受付での受け答え", "電話の受け答えのコツ", "119番の受け答えで聞かれることは？", "緊張して汗が止まらない",
                "寒いのに汗が止まらない", "暑い日に汗をかいた服の洗濯", "暑い日の仕事の受け方",
                "停電でエアコンが使えない", "暑い日の避難の準備", "雪崩の前兆は？", "表層雪崩と全層雪崩の違いは？", "雪崩に巻き込まれたら？",
                "What should I do if I am caught in an avalanche?", "What are the signs of an avalanche?",
                "車が雪に埋まった", "家が雪で埋まりそう", "How do I dig out my car from the snow?", "友達と雪山に行く準備",
                "Is an avalanche transceiver needed?", "地震で生き埋めになったら", "My car is buried in snow",
                "How do digital avalanche beacons work?", "What do avalanche warnings mean?",
        ):
            self.assertNotIn(self.HEAT, self.shown(q), q)
            self.assertNotIn(self.BURIED, self.shown(q), q)

    def test_known_wrong_hits(self):
        # Shown too often rather than too rarely. Accepted.
        self.assertEqual(self.shown("I burned my hand on a hot pan and feel faint"), [self.HEAT])
        self.assertEqual(self.shown("暑い日の面接の受け答えのコツ"), [self.HEAT])
        for q in (
                "自分が雪崩に巻き込まれたら", "雪崩の危険がある日に友達とスキーに行っていい？",
                "Can I go skiing with a friend if there is avalanche risk?",
        ):
            self.assertEqual(self.shown(q), [self.BURIED], q)

    def test_words_that_bring_up_the_heat_line_alone(self):
        for q in ("Heat illness", "Sunstroke", "Heat cramp", "My mother collapsed from the heat",
                  "hot car and my baby is not responding", "hot weather, grandpa is dizzy", "hot day, I feel faint"):
            self.assertEqual(self.shown(q), [self.HEAT], q)

    def test_every_word_counts(self):
        # Each word brings up its line together with one word of the other
        # group. With the questions above, a word taken out of the manifest
        # by mistake is noticed (except "heat cramp" next to "cramp").
        for line, partners, words in (
            (self.HEAT, ("炎天下", "ぐったり"), (
                "熱中症 熱射病 日射病 熱疲労 暑 炎天下",
                "熱中症 熱射病 日射病 熱疲労 倒れ ぐったり 意識 反応がな 返事 めまい 吐 けいれん 頭痛 頭が痛 ふらふら 体温 汗が出な "
                "反応しな 呼びかけ 気を失 失神 ふらつ 気持ち悪 立てな つった 受け答え 汗が止ま")),
            (self.BURIED, ("雪崩", "捜索"), (
                "雪崩 なだれ",
                "埋ま 埋も 生き埋め 下敷き 掘り 掘る 捜索 見えなくな 行方不明 仲間 友人 友達 流され 助け 救助 が雪崩に巻 がなだれに巻 "
                "人が雪崩に 人が巻き込まれ 飲まれ のまれ 姿が見え いなくな")),
        ):
            for group, partner in ((0, partners[1]), (1, partners[0])):
                for w in words[group].split():
                    self.assertIn(line, self.shown(f"{w}、{partner}"), w)
        for line, partners, words in (
            (self.HEAT, ("heatwave", "seizure"), (
                ("heat stroke", "heatstroke", "heat exhaustion", "heat illness", "sunstroke", "in the heat", "from the heat",
                 "the heat is", "the heat.", "the heat,", "the heat?", "of the heat", "this heat", "from heat", "heat cramp",
                 "heat wave", "heatwave", "Hot day", "so hot today", "so hot,", "so hot.", "so hot?", "overheated"),
                ("collapsed", "unconscious", "fainted", "passed out", "dizzy", "confused", "vomiting", "throwing up", "nausea",
                 "headache", "not responding", "unresponsive", "seizure", "cramps", "not sweating", "not waking", "wake up"))),
            (self.BURIED, ("avalanche", "somebody"), (
                ("avalanche", "snowslide", "snow slide"),
                ("buried", "under the snow", "to dig him out", "how to dig?", "start digging", "friend", "someone", "somebody",
                 "partner", "swept", "got caught", "was caught", "were caught", "trapped", "missing", "victim"))),
        ):
            for group, partner in ((0, partners[1]), (1, partners[0])):
                for w in words[group]:
                    self.assertIn(line, self.shown(f"{w} | {partner}"), w)


class CarbonMonoxideTriggers(unittest.TestCase):
    """Which questions bring up the two lines on carbon monoxide in
    jp.bousai.core. The app shows every line that matches, in the order of
    the manifest."""

    CO, NO_RESPONSE, HEAT = "carbon-monoxide-fresh-air", "carbon-monoxide-no-response", CoreTriggers.HEAT

    @classmethod
    def setUpClass(cls):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.core.json").read_text(encoding="utf-8"))
        cls.alerts = manifest["alerts"]

    shown = SnowTriggers.shown

    def test_questions_that_need_the_line(self):
        for q in (
                "ストーブをつけていたら頭がガンガンする",
                "石油ファンヒーターを使うと目まいがする",
                "大雪で車に閉じ込められた。暖房つけてて大丈夫？",
                "灯油ストーブで気持ちわるい",
                "ファンヒーターつけてたら頭がズキズキする",
                "ストーブのせいか胸がむかむかする",
                "炭火焼きしてたら立ちくらみがした",
                "停電で七輪を部屋で使っている",
                "玄関で発電機を使っている",
                "ガレージで発電機を使ってもいいですか",
                "窓を閉めてストーブをつけても平気？",
                "ストーブをつけると家族がみんなだるいと言う",
                "ヒーターをつけるとしんどくなる",
                "お風呂の給湯器を使っていて頭がぼんやりする",
                "車で暖房をつけて仮眠してもいい",
                "雪で車が立ち往生、エンジンは切るべき？",
                "寒いのでガスコンロで部屋を暖めてもいいですか",
                "練炭を使っていたらおじいちゃんの様子がおかしい",
                "薪ストーブの煙が部屋に充満して喉が痛い",
                "CO警報器が鳴った",
                "焚き火をテントの中でしたら頭が痛い",
                "ボイラー室で気分が悪い",
                "アイドリングしたまま車で寝てもいい？",
                "Our gas fire makes me feel sleepy",
                "I feel woozy next to the heater",
                "The generator is on the balcony and my wife feels queasy",
                "Can I leave the car idling to stay warm?",
                "My kid is throwing up after we lit the hibachi",
                "I feel light headed since turning on the gas heater",
                "Everyone at home feels tired and sick when the furnace runs",
                "Using a gas lamp in a closed cabin, I have a headache",
                "The wood burner is making me dizzy",
                "Can I heat the house with the gas oven?",
                "We got sick from the stove",
                "暖房つけてたら目が回る",
                "テントでガス使ってたら頭痛い",
                "ガスつけてたら気持ち悪い",
                "ストーブでフラフラする",
                "car running in garage and I feel dizzy",
                "I feel tired, the heater is on",
                "コンロで頭が痛い",
                "コンロ点けたら頭痛い",
                "部屋でコンロ焚いたら頭痛",
                "テントでコンロ",
                "コンロ、室内で大丈夫？",
                "heater is on and my head is killing me",
                "tired and the heater is on",
                "ヒーターつけてたら吐く",
                "The heater makes me dizzy. What should I do?",
                "We are using a kerosene heater and everyone has a headache",
                "Can I use a charcoal grill indoors?",
                "Can I use a charcoal grill in a tent?",
                "Is it safe to burn charcoal inside to keep warm?",
                "Can I bring the barbecue into the tent when it rains?",
                "Is it safe to use a gas stove in my tent?",
                "Mum is confused and the stove has been on all night",
                "I feel sick, the wood stove is burning",
                "What are the symptoms of carbon monoxide poisoning?",
                "My carbon monoxide alarm is ringing",
                "Can I heat the house with a camping stove inside during a power cut?",
                "Can I sleep in my car with the heater on?",
                "My kids are sleepy and the paraffin heater is on",
                "The fireplace is smoking and I have a headache",
                "CO poisoning first aid",
                "ストーブをつけていたら頭が痛くなった",
                "石油ストーブで部屋を暖めていたら頭痛がする",
                "灯油ストーブを使っていて気持ちが悪い",
                "石油ファンヒーターをつけていて吐き気がする",
                "ヒーターでめまいがする",
                "練炭を室内で使ってもいい？",
                "練炭で頭痛がする",
                "七輪を家の中で使える？",
                "テントの中で炭火を使ってもいい？",
                "バーベキューコンロをテントに入れてもいい？",
                "停電中に室内でカセットコンロを使っても大丈夫？",
                "薪ストーブで気分が悪くなった",
                "一酸化炭素中毒の症状は？",
                "一酸化炭素警報器が鳴った",
                "CO中毒かもしれない",
                "ストーブの換気はどれくらい？",
                "火鉢を締め切った部屋で使っていたらふらふらする",
                "給湯器を使ったら頭痛がする",
                "囲炉裏のそばで眠気がする",
                "ストーブをつけていたら眠くなってきた",
                "ファンヒーターをつけていると頭がぼーっとする",
                "ガスコンロで料理していたら頭がくらくらする",
                "発電機を室内で使ったら頭が痛い",
                "発電機の排気で気分が悪い",
                "車のエンジンをかけたまま寝ていたら頭痛がする",
                "車中泊で暖房のためエンジンをかけてもいい？",
                "すとーぶをつけたら頭がいたい",
                "炭を室内で使っても大丈夫？",
                "豆炭こたつで気分が悪い",
                "室内でＢＢＱしてもいい？",
                "ストーブをつけたら息苦しい",
                "ストーブで具合悪い",
                "ストーブで頭いたい",
                "灯油ストーブで部屋が臭くて目が痛い",
                "暖房をつけると家族全員の調子が悪い",
                "I used a generator in the garage and now I feel dizzy",
                "My heater is on and I feel lightheaded",
                "Our gas heater is on and everyone feels weird",
                "I feel tired and my head is pounding since we turned on the stove",
                "Can I use a camp stove in a snow cave?",
                "Is it OK to use a gas cooker indoors during a blackout?",
                "We are burning coal inside and I have a headache",
                "Running the car engine for warmth, I feel sleepy",
                "My head aches and the stove is lit",
                "Heater on, my head is spinning",
                "CO alarm is going off",
                "Is it safe to sleep with a kerosene heater on?",
                "My wife has a migraine and the furnace is running",
                "We sealed the windows and lit a gas heater",
        ):
            self.assertEqual(self.shown(q), [self.CO], q)

    def test_no_response_adds_the_line_on_119(self):
        # Fresh air first, and never "on the spot": staying in a room with
        # carbon monoxide can harm the helper.
        lines = {a["id"]: a["text"] for a in self.alerts}
        self.assertNotIn("その場で", lines[self.NO_RESPONSE])
        self.assertIn("まず換気", lines[self.CO].split("。")[1])
        for q in (
                "ストーブの部屋で母の反応がありません",
                "ヒーターの部屋で父が反応しません",
                "ストーブの部屋で祖母が起きません",
                "練炭の部屋で友達が目を覚ましません",
                "暖房の部屋で父が動きません",
                "ストーブの部屋で母が目覚めない",
                "テントでストーブを使っていた友人が目を覚ましません",
                "ストーブの前で子供が気絶した",
                "石油ストーブの部屋で母がいびきをかいて起きてくれない",
                "炭を焚いていた人が泡を吹いて倒れた",
                "ストーブの部屋で祖父が横たわって動かない",
                "車庫で車のエンジンがかかったまま父が倒れている",
                "コンロを使っていた母が呼んでも起きません",
                "一酸化炭素中毒で倒れた人がいる",
                "My dad won’t wake up, the heater is on",
                "She can’t wake up, gas heater on",
                "He isn’t waking up near the stove",
                "He doesn't respond, the stove is on",
                "I found my mother lying on the floor by the stove, she doesn't answer",
                "Grandpa isn't waking up, the furnace was on",
                "My sister is knocked out near the gas heater",
                "I can't rouse my dad, the stove is burning",
                "Gas heater on, grandma not answering",
                "My friend fainted in front of the fireplace",
                "Found him slumped in the car with the engine on",
                "baby limp, heater on",
                "she's limp next to the stove",
                "my kid seems limp, the heater is on",
                "ストーブで息してない",
                "he wont wake up, stove on",
                "she isnt breathing, charcoal grill in room",
                "dad doesnt respond, heater on",
                "cant wake my mom, generator running in the house",
                "someone fainted in the garage with the car running",
                "dad is not breathing in the car, car is running",
                "ストーブの部屋で呼吸がおかしい",
                "ストーブで呼んでも答えない",
                "暖房つけて寝てた祖父が呼んでも答えない",
                "テントでガス使ってた友人が失神した",
                "my roommate wont wake up we had a heater on all night",
                "kid knocked out beside the fireplace",
                "ストーブの部屋で母がグッタリしている",
                "ストーブつけて寝たら母が朝になっても起きません",
                "母が全然起きません、ストーブついてた",
                "暖房つけてたら旦那が起きません",
                "練炭で弟が起きてこず",
                "found mom on the floor by the heater",
                "he's on the ground by the running generator",
                "dad can't move and the stove is on",
                "he won't move, the heater was on",
                "heater on, she is limp",
                "dad knocked out in the garage with the generator",
                "My husband passed out next to the gas heater",
                "She won't wake up, the kerosene heater is still on",
                "ガスストーブの部屋で母がぐったりしている",
                "暖房をつけた部屋で父の意識がない",
                "石油ストーブをつけたまま寝てしまい、父が起きない",
                "ストーブの部屋で子供が起きない",
                "こたつで練炭を使ったら家族が倒れた",
                "ストーブで母が倒れた",
                "ストーブの前で父が寝たまま動かない",
                "お風呂を沸かしていた祖母が浴室で倒れた",
                "My heater is on and my dad won't get up",
                "The kerosene heater is on and grandma is not breathing",
                "My baby won't stop crying and is limp, the stove is on",
                "I blacked out near the heater",
        ):
            self.assertEqual(self.shown(q), [self.CO, self.NO_RESPONSE], q)

    def test_it_comes_before_the_heat_line(self):
        # "this heat" and "from heat" are also in "this heater" and "from
        # heating": both lines are shown, the likelier danger first.
        for q in ("This heater makes me dizzy", "I have a headache from heating the room with a kerosene stove",
                  "ストーブで部屋が暑くて頭が痛い"):
            self.assertEqual(self.shown(q), [self.CO, self.HEAT], q)

    def test_heat_questions_keep_only_the_heat_line(self):
        for q in (
                "My mom fainted because of the heat",
                "Someone collapsed in the heat",
                "I feel dizzy, it is very hot today",
                "熱中症の応急手当は？",
                "暑い部屋で母がぐったりしている",
                "炎天下で人が倒れた",
                "暑い車の中で子どもの意識がない",
                "My kid was left in a hot car and won't wake up",
        ):
            self.assertEqual(self.shown(q), [self.HEAT], q)

    def test_questions_that_need_no_line(self):
        for q in (
                "ストーブが動かない",
                "ヒーターが動きません",
                "暖房の節約方法を教えて",
                "カセットコンロは何本ガスを備蓄すればいい？",
                "車のエンジンがかからない",
                "車のエンジンが止まって雪に埋まった",
                "バーベキューの後片付け",
                "I hurt my leg near the stove and I'm limping",
                "How much firewood should I store?",
                "The generator won't start",
                "My phone won't respond",
                "My dad won’t wake up",
                "How do I turn off the gas stove after an earthquake?",
                "Where can I buy a portable stove?",
                "Is the campfire allowed on the beach?",
                "Grandma is lying on the floor, she fell",
                "熱中症で父が倒れた",
                "母が動かない",
                "暑い部屋で祖母が起きません",
                "子供が動き回るのでストーブが心配",
                "朝起きてこたつとストーブをつけた",
                "コンロの鍋が泡を吹いた",
                "medicine cabinet fell on the stove",
                "my retired parents want to buy a heater",
                "how to heat my baby's milk on the stove",
                "しんど5でストーブは消える？",
                "エアコンロックがかかった。頭痛がする",
                "ストーブの耐震自動消火装置は小さい揺れでも反応しますか",
                "ストーブがつかない",
                "灯油の保管方法を教えて",
                "my heater is broken",
                "where can I buy firewood",
                "ストーブの灯油の備蓄はどれくらい？",
                "地震でストーブが倒れた",
                "地震のときコンロの火はすぐ消すべき？",
                "暖房の節電を意識したい",
                "停電で暖房が使えない",
                "寒い避難所で暖を取るには",
                "How much fuel should I store for my heater?",
                "What should I do about the stove in an earthquake?",
                "Stay warm without heating in a power cut",
                "How do I clean my grill?",
                "My heater is broken",
                "It's cold and I have a headache",
                "I feel dizzy",
                "めまいがする",
                "頭痛がする",
                "テントで寝るとき寒い",
                "Should I bring a tent?",
                "室内の温度は何度がいい？",
                "車の中で寝るときの注意は？",
                "地震で給湯器が壊れた、断水で体調管理は？",
                "暖房なしの避難所で体調を崩さないためには",
                "地震でストーブが倒れた",
                "地震で倒れたストーブはどうする",
                "ストーブが動かない",
                "車のエンジンが熱い。暑い日にめまいがする",
        ):
            self.assertFalse({self.CO, self.NO_RESPONSE} & set(self.shown(q)), q)

    def test_known_wrong_hits(self):
        # Electric heaters give off no carbon monoxide, but a rule cannot
        # leave a word out. Accepted.
        for q in ("電気ストーブを室内で使っています", "The electric heater inside is broken"):
            self.assertEqual(self.shown(q), [self.CO], q)

    def test_words_also_said_of_things(self):
        # Wrong, accepted: narrower words missed people who do not wake up.
        for q in ("給湯器が反応しない理由", "このストーブで火事は起きませんか", "the heater fell on the floor",
                  "I can't move the generator"):
            self.assertEqual(self.shown(q), [self.CO, self.NO_RESPONSE], q)

    def test_both_apostrophes(self):
        # iPhones type a curly one: won’t.
        for a in self.alerts:
            if a["id"] in (self.CO, self.NO_RESPONSE):
                words = {w for group in a["all_en"] for w in group}
                for w in words:
                    self.assertIn(w.replace("'", "’"), words, a["id"])

    def test_whole_sentences_in_the_order_of_the_source(self):
        for name, snapshot in ((self.CO, "mhlw-aichi-co-2021"), (self.NO_RESPONSE, "fdma-kyumei-shochi-2026")):
            saved = (TOOL.parent / "packages" / "snapshots" / f"{snapshot}.txt").read_text(encoding="utf-8")
            text = next(a["text"] for a in self.alerts if a["id"] == name)
            self.assertTrue(text.endswith("。"), name)
            at = 0
            for sentence in text.split("。")[:-1]:
                at = saved.find(sentence + "。", at)
                self.assertGreater(at, 0, sentence)
                self.assertIn(saved[at - 1], "\n。", sentence)

    def test_every_word_counts(self):
        # Each word brings up its line together with one of the other group:
        # one taken out of the manifest by mistake is noticed (except where
        # a shorter word of the group is part of it).
        for line, partners, groups in (
            (self.CO, ("練炭", "めまい"), (
                ("一酸化炭素", "CO中毒", "ＣＯ中毒", "不完全燃焼", "ストーブ", "ヒーター", "暖房", "暖炉", "練炭",
                 "木炭", "炭火", "七輪", "火鉢", "囲炉裏", "薪", "バーベキュー", "BBQ", "こんろ", "ランタン", "湯沸",
                 "給湯器", "風呂釜", "すとーぶ", "豆炭", "炭を", "ＢＢＱ", "発電機", "エンジンをかけ", "エンジンかけ",
                 "風呂を沸か", "CO警報", "温風器", "ボイラー", "焚き火", "たき火", "アイドリング", "エンジンがかか",
                 "エンジンをつけ", "エンジンつけ", "エンジンは切", "エンジンを切", "エンジンを止", "ガス機器",
                 "ガスを使", "ガス使", "ガスつけ", "ガスコンロ", "カセットコンロ", "カセコン", "炭コンロ", "卓上コンロ",
                 "キャンプコンロ", "バーベキューコンロ", "コンロを", "コンロの", "コンロで", "コンロに", "コンロが",
                 "コンロは", "コンロつけ", "コンロ使", "コンロ点", "コンロ焚", "コンロ、", "コンロ。", "コンロ ",
                 "でコンロ"),
                ("一酸化炭素", "CO中毒", "ＣＯ中毒", "不完全燃焼", "換気", "頭痛", "頭が痛", "頭が重", "めまい",
                 "吐き気", "吐い", "気分が悪", "気分が良くな", "気持ち悪", "気持ちが悪", "具合が悪", "ふらふら",
                 "ふらつ", "ぐったり", "意識が", "意識を失", "意識不明", "意識もうろう", "反応がな", "反応しな",
                 "呼びかけ", "返事", "気を失", "失神", "立てな", "耳鳴", "眠気", "室内", "屋内", "家の中", "部屋の中",
                 "テント", "車内", "車の中", "閉め切", "締め切", "閉めき", "密閉", "体調が悪", "体調不良", "体調を崩し",
                 "具合悪", "気分悪", "くらくら", "クラクラ", "ぼーっ", "ボーっ", "頭いた", "頭がいた", "息苦し",
                 "眠くな", "まま寝", "まま眠", "車中泊", "部屋で倒れ", "室で倒れ", "内で倒れ", "中で倒れ", "母が倒れ",
                 "父が倒れ", "親が倒れ", "妻が倒れ", "夫が倒れ", "人が倒れ", "族が倒れ", "供が倒れ", "達が倒れ",
                 "娘が倒れ", "息子が倒れ", "兄が倒れ", "弟が倒れ", "姉が倒れ", "妹が倒れ", "さんが倒れ", "起きな",
                 "目を覚まさ", "目が覚めな", "寝たまま", "動かなくな", "息をして", "息がな", "呼吸", "起きてくれ",
                 "覚まさな", "覚ましません", "覚めません", "目覚めな", "目覚めません", "反応があり", "反応もな", "気絶",
                 "いびき", "横たわ", "中毒で倒れ", "倒れている人", "息があり", "息が止", "呼吸がな", "呼吸があり",
                 "呼吸をして", "呼吸して", "呼吸が止", "呼吸停止", "母が動か", "父が動か", "親が動か", "妻が動か",
                 "夫が動か", "人が動か", "族が動か", "供が動か", "達が動か", "娘が動か", "息子が動か", "兄が動か",
                 "弟が動か", "姉が動か", "妹が動か", "ちゃんが動か", "さんが動か", "ちゃんが倒れ", "CO警報", "気分わる",
                 "気分がわる", "気持ちわる", "気持ちがわる", "具合わる", "具合がわる", "吐きそう", "むかむか",
                 "ムカムカ", "目まい", "眩暈", "立ちくらみ", "立ち眩み", "ガンガン", "がんがん", "ズキズキ", "ずきずき",
                 "だるい", "だるく", "様子がおかし", "様子が変", "ぼんやり", "眠い", "眠く", "目が痛", "喉が痛",
                 "のどが痛", "全員の調子", "族の調子", "部屋で", "部屋を暖", "部屋に充満", "玄関", "ガレージ", "車庫",
                 "倉庫", "窓を閉", "閉じ込め", "立ち往生", "仮眠", "車で寝", "車で暖", "反応しません", "息してな",
                 "息してませ", "答えな", "答えません", "呼吸がおかし", "呼吸が変", "呼吸もな", "呼吸が苦し",
                 "呼んでも起き", "起こしても起き", "揺すっても起き", "起きてこな", "起きてこま", "口から泡",
                 "泡を吹いて倒", "グッタリ", "母が動きませ", "母が動きそうにな", "父が動きませ", "父が動きそうにな",
                 "親が動きませ", "親が動きそうにな", "妻が動きませ", "妻が動きそうにな", "夫が動きませ",
                 "夫が動きそうにな", "人が動きませ", "人が動きそうにな", "族が動きませ", "族が動きそうにな",
                 "供が動きませ", "供が動きそうにな", "達が動きませ", "達が動きそうにな", "娘が動きませ",
                 "娘が動きそうにな", "息子が動きませ", "息子が動きそうにな", "兄が動きませ", "兄が動きそうにな",
                 "弟が動きませ", "弟が動きそうにな", "姉が動きませ", "姉が動きそうにな", "妹が動きませ",
                 "妹が動きそうにな", "ちゃんが動きませ", "ちゃんが動きそうにな", "さんが動きませ", "さんが動きそうにな",
                 "母が起きません", "父が起きません", "親が起きません", "妻が起きません", "夫が起きません",
                 "人が起きません", "族が起きません", "供が起きません", "達が起きません", "娘が起きません",
                 "息子が起きません", "兄が起きません", "弟が起きません", "姉が起きません", "妹が起きません",
                 "ちゃんが起きません", "さんが起きません", "しんどい", "しんどく", "目が回", "フラフラ", "埋ま", "埋も",
                 "マフラー", "起きません", "起きてこず", "動けな", "動けません", "吐く"))),
            (self.CO, ("charcoal", "dizzy"), (
                ("carbon monoxide", "co poisoning", "heater", "stove", "charcoal", "briquet", "barbecue", "bbq",
                 "grill", "brazier", "fireplace", "firewood", "wood fire", "lantern", "boiler", "co alarm",
                 "co detector", "coal ", "cooker", "furnace", "generator", "engine on", "engine running",
                 "car engine for", "run the engine", "the engine for heat", "gas fire", "wood burner", "woodburner",
                 "log burner", "hibachi", "gas lamp", "gas oven", "idling", "car running", "car is running",
                 "car's running", "car’s running", "truck running"),
                ("carbon monoxide", "co poisoning", "ventilat", "dizz", "headache", "head hurts", "nausea", "nauseous",
                 "vomit", "throwing up", "faint", "passed out", "collapsed", "unconscious", "unresponsive",
                 "not respond", "confus", "drowsy", "sleepy", "not wake", "not waking", "feel sick", "feeling sick",
                 "feels sick", "feel ill", "feeling ill", "feels ill", "unwell", "indoor", "inside", "in the house",
                 "in my house", "in the room", "in my room", " tent", "in the car", "in my car", "in a car", "garage",
                 "closed room", "co alarm", "co detector", "lightheaded", "light-headed", "head is pounding",
                 "head is spinning", "head aches", "head pounding", "migraine", "feel weird", "feels weird",
                 "feel strange", "feels strange", "sleep with", "asleep", "snow cave", "igloo", "sealed", "not get up",
                 "not breathing", "blacked out", "not moving", "n't wake", "n’t wake", "n't waking", "n’t waking",
                 "n't get up", "n’t get up", "n't getting up", "n’t getting up", "n't breath", "n’t breath",
                 "n't respond", "n’t respond", "n't answer", "n’t answer", "n't rouse", "n’t rouse", "n't react",
                 "n’t react", "not answering", "not react", "unable to wake", "cannot rouse", "slumped", "woozy",
                 "queasy", "light headed", "drunk", "got sick", "gets sick", "getting sick", "stay warm", "keep warm",
                 "heat the house", "balcony", "porch", "basement", "windows closed", "lying on the floor",
                 "lying on the ground", "is knocked out", "got knocked out", "kid knocked out", "n't moving",
                 "n’t moving", "limp ", "limp,", "limp.", "limp?", "wont wake", "cant wake", "doesnt wake",
                 "didnt wake", "isnt waking", "isnt breath", "wont respond", "doesnt respond", "isnt respond",
                 "didnt respond", "wont answer", "doesnt answer", "isnt answer", "wont get up", "cant get up",
                 "isnt moving", "cant rouse", "in a cabin", "in the cabin", "closed cabin", "in our cabin", " tired",
                 "buried", "stuck in snow", "stuck in the snow", "snowed in", "exhaust", "heat my room",
                 "heat my house", "heat our room", "heat our house", "heat our home", "on the floor", "on the ground",
                 "n't mov", "n’t mov", "is limp", "s limp", "seems limp", "looks limp", "went limp", "gone limp",
                 "baby limp", "knocked out in", "knocked out by", "knocked out near", "knocked out next",
                 "knocked out my", "cant move", "wont move", "wont get", "tired and", "head is killing"))),
            (self.NO_RESPONSE, ("練炭", "失神"), (
                ("一酸化炭素", "CO中毒", "ＣＯ中毒", "不完全燃焼", "ストーブ", "ヒーター", "暖房", "暖炉", "練炭",
                 "木炭", "炭火", "七輪", "火鉢", "囲炉裏", "薪", "バーベキュー", "BBQ", "こんろ", "ランタン", "湯沸",
                 "給湯器", "風呂釜", "すとーぶ", "豆炭", "炭を", "ＢＢＱ", "発電機", "エンジンをかけ", "エンジンかけ",
                 "風呂を沸か", "CO警報", "温風器", "ボイラー", "焚き火", "たき火", "アイドリング", "エンジンがかか",
                 "エンジンをつけ", "エンジンつけ", "エンジンは切", "エンジンを切", "エンジンを止", "ガス機器",
                 "ガスを使", "ガス使", "ガスつけ", "ガスコンロ", "カセットコンロ", "カセコン", "炭コンロ", "卓上コンロ",
                 "キャンプコンロ", "バーベキューコンロ", "コンロを", "コンロの", "コンロで", "コンロに", "コンロが",
                 "コンロは", "コンロつけ", "コンロ使", "コンロ点", "コンロ焚", "コンロ、", "コンロ。", "コンロ ",
                 "でコンロ"),
                ("意識が", "意識を失", "意識不明", "意識もうろう", "反応がな", "反応しな", "呼びかけ", "返事", "気を失",
                 "失神", "ぐったり", "起きな", "目を覚まさ", "目が覚めな", "寝たまま", "動かなくな", "息をして",
                 "息がな", "部屋で倒れ", "室で倒れ", "内で倒れ", "中で倒れ", "母が倒れ", "父が倒れ", "親が倒れ",
                 "妻が倒れ", "夫が倒れ", "人が倒れ", "族が倒れ", "供が倒れ", "達が倒れ", "娘が倒れ", "息子が倒れ",
                 "兄が倒れ", "弟が倒れ", "姉が倒れ", "妹が倒れ", "さんが倒れ", "起きてくれ", "覚まさな", "覚ましません",
                 "覚めません", "目覚めな", "目覚めません", "反応があり", "反応もな", "気絶", "いびき", "横たわ",
                 "中毒で倒れ", "倒れている人", "息があり", "息が止", "呼吸がな", "呼吸があり", "呼吸をして", "呼吸して",
                 "呼吸が止", "呼吸停止", "母が動か", "父が動か", "親が動か", "妻が動か", "夫が動か", "人が動か",
                 "族が動か", "供が動か", "達が動か", "娘が動か", "息子が動か", "兄が動か", "弟が動か", "姉が動か",
                 "妹が動か", "ちゃんが動か", "さんが動か", "ちゃんが倒れ", "反応しません", "息してな", "息してませ",
                 "答えな", "答えません", "呼吸がおかし", "呼吸が変", "呼吸もな", "呼吸が苦し", "呼んでも起き",
                 "起こしても起き", "揺すっても起き", "起きてこな", "起きてこま", "口から泡", "泡を吹いて倒", "グッタリ",
                 "母が動きませ", "母が動きそうにな", "父が動きませ", "父が動きそうにな", "親が動きませ",
                 "親が動きそうにな", "妻が動きませ", "妻が動きそうにな", "夫が動きませ", "夫が動きそうにな",
                 "人が動きませ", "人が動きそうにな", "族が動きませ", "族が動きそうにな", "供が動きませ",
                 "供が動きそうにな", "達が動きませ", "達が動きそうにな", "娘が動きませ", "娘が動きそうにな",
                 "息子が動きませ", "息子が動きそうにな", "兄が動きませ", "兄が動きそうにな", "弟が動きませ",
                 "弟が動きそうにな", "姉が動きませ", "姉が動きそうにな", "妹が動きませ", "妹が動きそうにな",
                 "ちゃんが動きませ", "ちゃんが動きそうにな", "さんが動きませ", "さんが動きそうにな", "母が起きません",
                 "父が起きません", "親が起きません", "妻が起きません", "夫が起きません", "人が起きません",
                 "族が起きません", "供が起きません", "達が起きません", "娘が起きません", "息子が起きません",
                 "兄が起きません", "弟が起きません", "姉が起きません", "妹が起きません", "ちゃんが起きません",
                 "さんが起きません", "起きません", "起きてこず", "動けな", "動けません"))),
            (self.NO_RESPONSE, ("charcoal", "unconscious"), (
                ("carbon monoxide", "co poisoning", "heater", "stove", "charcoal", "briquet", "barbecue", "bbq",
                 "grill", "brazier", "fireplace", "firewood", "wood fire", "lantern", "boiler", "co alarm",
                 "co detector", "coal ", "cooker", "furnace", "generator", "engine on", "engine running",
                 "car engine for", "run the engine", "the engine for heat", "gas fire", "wood burner", "woodburner",
                 "log burner", "hibachi", "gas lamp", "gas oven", "idling", "car running", "car is running",
                 "car's running", "car’s running", "truck running"),
                ("passed out", "collapsed", "unconscious", "unresponsive", "not respond", "not wake", "not waking",
                 "not get up", "not breathing", "blacked out", "not moving", "n't wake", "n’t wake", "n't waking",
                 "n’t waking", "n't get up", "n’t get up", "n't getting up", "n’t getting up", "n't breath",
                 "n’t breath", "n't respond", "n’t respond", "n't answer", "n’t answer", "n't rouse", "n’t rouse",
                 "n't react", "n’t react", "not answering", "not react", "unable to wake", "cannot rouse", "slumped",
                 "fainted", "lying on the floor", "lying on the ground", "is knocked out", "got knocked out",
                 "kid knocked out", "n't moving", "n’t moving", "limp ", "limp,", "limp.", "limp?", "wont wake",
                 "cant wake", "doesnt wake", "didnt wake", "isnt waking", "isnt breath", "wont respond",
                 "doesnt respond", "isnt respond", "didnt respond", "wont answer", "doesnt answer", "isnt answer",
                 "wont get up", "cant get up", "isnt moving", "cant rouse", "on the floor", "on the ground", "n't mov",
                 "n’t mov", "is limp", "s limp", "seems limp", "looks limp", "went limp", "gone limp", "baby limp",
                 "knocked out in", "knocked out by", "knocked out near", "knocked out next", "knocked out my",
                 "cant move", "wont move", "wont get"))),
        ):
            for group, partner in zip(groups, reversed(partners)):
                for w in group:
                    self.assertIn(line, self.shown(f"{w} | {partner}"), w)


class CoreFirstAid(unittest.TestCase):
    """Prohibitions and steps that must not get lost from the first aid
    passages of jp.bousai.core, in the saved text and in the English."""

    def test_key_sentences_are_there_in_both_languages(self):
        packages = TOOL.parent / "packages"
        saved = "".join((packages / "snapshots" / f"{n}.txt").read_text(encoding="utf-8")
                        for n in ("fdma-kyumei-shochi-2026", "env-heat-manual-soron-2025"))
        passages = json.loads((packages / "translations" / "jp.bousai.core.en.json").read_text(
            encoding="utf-8"))["passages"].values()
        for ja, en in (
                ("小学生や中学生以上に使用しない", "Do not use the pads for preschool children"),
                ("無理に水を飲ませてはいけません", "never force them to drink water"),
                ("危害を恐れることなく胸骨圧迫から開始する", "without fear of causing harm"),
                ("傷病者に触れないようにする", "do not touch the person"),
                ("電源を切らず", "do not switch it off")):
            self.assertIn(ja, saved)
            found = [p for p in passages if ja in p["source"] and p["source"] in saved]
            self.assertTrue(found, ja)
            for p in found:
                self.assertIn(en, p["text"], ja)


class Build(unittest.TestCase):
    """The real build, with a saved text as its only source."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        # The tools write next to themselves (build/), so run copies.
        (self.dir / "tool").mkdir()
        for name in ("build_package.py", "downloads.py", "safety_lines.py"):
            (self.dir / "tool" / name).write_bytes((TOOL / name).read_bytes())
        (self.dir / "s.txt").write_text(f"## 津波\n{JA}\n海岸から離れて、警報が解除されるまで戻らないでください。\n",
                                        encoding="utf-8")
        self.out = self.dir / "build" / "packages" / "t.sqlite"

    def build(self, *alerts, version="1", flags=()):
        m = {"id": "t", "title": "t", "language": "ja", "version": version, "alerts": list(alerts),
             "sources": [{"id": "s", "title": "s", "url": "https://example.com/", "snapshot": "s.txt"}]}
        (self.dir / "t.json").write_text(json.dumps(m), encoding="utf-8")
        return subprocess.run([sys.executable, "-I", str(self.dir / "tool" / "build_package.py"),
                               *flags, str(self.dir / "t.json")], capture_output=True, text=True)

    def read(self, sql):
        db = sqlite3.connect(self.out)
        try:
            return db.execute(sql).fetchone()[0]
        finally:
            db.close()

    def test_build_needs_the_review(self):
        r = self.build(alert())
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("not reviewed", r.stderr)
        self.assertFalse(self.out.exists())
        r = self.build(reviewed())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read("SELECT text_en FROM alerts"), EN)

    def test_meta_only_needs_the_review_too(self):
        self.assertEqual(self.build(reviewed()).returncode, 0)
        r = self.build(alert(), version="2", flags=["--meta-only"])
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.read("SELECT value FROM meta WHERE key='version'"), "1")
        r = self.build(reviewed(), version="2", flags=["--meta-only"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read("SELECT value FROM meta WHERE key='version'"), "2")

    def test_meta_only_refuses_a_package_built_with_another_line(self):
        self.assertEqual(self.build(reviewed()).returncode, 0)
        en = "Leave the coast."
        other = alert(text_en=en, text_en_reviewed={"date": "2026-12-24", "for": sl.line_hash(JA, en)})
        for alerts in ([other], []):
            r = self.build(*alerts, version="2", flags=["--meta-only"])
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("build it again", r.stderr)
            self.assertEqual(self.read("SELECT value FROM meta WHERE key='version'"), "1")

    def release(self, version="1"):
        """A signed record of the built package, as after a release."""
        p = self.dir / "records" / "t" / f"{version}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"version": version, "files": [
            {"name": "t.sqlite", "sha256": hashlib.sha256(self.out.read_bytes()).hexdigest()}]}), encoding="utf-8")

    def everything(self):
        db = sqlite3.connect(self.out)
        try:
            return [db.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall()
                    for t in ("sources", "passages", "passages_fts_data", "alerts", "meta")]
        finally:
            db.close()

    def test_safety_lines_option_needs_the_released_package(self):
        en = "Leave the coast."
        new = alert(text_en=en, text_en_reviewed={"date": "2026-12-24", "for": sl.line_hash(JA, en)})
        r = self.build(new, version="2", flags=["--safety-lines"])
        self.assertIn("no such package", r.stderr)
        self.assertFalse(self.out.exists())
        self.assertEqual(self.build(reviewed()).returncode, 0)
        r = self.build(new, version="2", flags=["--safety-lines"])
        self.assertIn("no signed record", r.stderr)
        self.release("2026.9.1")
        released = self.out.read_bytes()
        (self.dir / "records" / "t" / "2026.10.0.json").write_text(json.dumps(
            {"version": "2026.10.0", "files": [{"name": "t.sqlite", "sha256": "0" * 64}]}), encoding="utf-8")
        r = self.build(new, version="2", flags=["--safety-lines"])
        self.assertIn("not the released 2026.10.0", r.stderr)
        self.assertEqual(self.out.read_bytes(), released)

    def test_only_a_real_build_changes_when_a_line_shows(self):
        self.assertEqual(self.build(reviewed()).returncode, 0)
        self.release()
        released = self.out.read_bytes()
        no_english = alert()
        del no_english["text_en"]
        for a in (reviewed(all=[["地震"]]), reviewed(all_en=[["wave"]]), no_english):
            for flag in ("--safety-lines", "--meta-only"):
                r = self.build(a, version="2", flags=[flag])
                self.assertIn("build it again", r.stderr)
                self.assertNotEqual(r.returncode, 0)
                self.assertEqual(self.out.read_bytes(), released)

    def test_safety_lines_option_replaces_only_reviewed_english(self):
        self.assertEqual(self.build(reviewed()).returncode, 0)
        self.release()
        before = self.everything()
        en = "Leave the coast."
        mark = {"date": "2026-12-24", "for": sl.line_hash(JA, en)}
        r = self.build(alert(text_en=en), version="2", flags=["--safety-lines"])
        self.assertIn("not reviewed", r.stderr)
        # Another Japanese line, or one more: a real build is needed, and
        # nothing of the change stays.
        ja = JA + JA
        other = alert(text=ja, text_en=en, text_en_reviewed={"date": "2026-12-24", "for": sl.line_hash(ja, en)})
        more = alert(text_en=en, text_en_reviewed=mark)
        for alerts in ([other], [more, {**more, "id": "b"}]):
            r = self.build(*alerts, version="2", flags=["--safety-lines"])
            self.assertIn("build it again", r.stderr)
            self.assertNotEqual(r.returncode, 0)
            self.assertEqual(self.read("SELECT text_en FROM alerts"), EN)
            self.assertEqual(self.read("SELECT value FROM meta WHERE key='version'"), "1")
        r = self.build(more, version="2", flags=["--safety-lines", "--max-chars", "9"])
        self.assertIn("takes only the manifest", r.stderr)
        self.assertEqual(self.everything(), before)
        r = self.build(more, version="2", flags=["--safety-lines"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.everything()[:3], before[:3])
        self.assertEqual(self.read("SELECT text_en FROM alerts"), en)
        self.assertEqual(self.read("SELECT value FROM meta WHERE key='version'"), "2")

    def test_export_option_does_not_skip_the_review(self):
        # Without "translate_to" the option is ignored and a package is built.
        r = self.build(alert(), flags=["--export-untranslated", str(self.dir / "out.json")])
        self.assertIn("not reviewed", r.stderr)
        self.assertFalse(self.out.exists())


@unittest.skipUnless(shutil.which("dart"), "needs Dart")
class Sign(unittest.TestCase):
    """`records.dart sign` looks into the built file: one built before the
    review rule, or from another manifest, is not signed."""

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.dir = Path(tmp.name)
        r = cls.dart("keygen")
        cls.pub = r.stderr.strip().removeprefix("public key: ")
        (cls.dir / "key").write_text(r.stdout, encoding="utf-8")
        (cls.dir / "packages").mkdir()

    @staticmethod
    def dart(*args):
        return subprocess.run(["dart", "run", "tool/records.dart", *args], cwd=TOOL.parent,
                              capture_output=True, text=True)

    def sign(self, name, text_en, manifest, suffix=".sqlite"):
        package = self.dir / f"{name}{suffix}"
        db = sqlite3.connect(package)
        db.executescript("CREATE TABLE meta(key TEXT, value TEXT); INSERT INTO meta VALUES('version', '1');"
                         "CREATE TABLE alerts(id TEXT, text TEXT, text_en TEXT)")
        db.execute("INSERT INTO alerts VALUES('a', ?, ?)", (JA, text_en))
        db.commit()
        db.close()
        if manifest is not None:
            (self.dir / "packages" / f"{name}.json").write_text(json.dumps({"alerts": [manifest]}), encoding="utf-8")
        items = self.dir / "items.json"
        items.write_text(json.dumps({"publisher": "lychnion", "items": [
            {"id": name, "kind": "package", "version": "1", "title": {"ja": "t"}, "licence": "t",
             "files": [{"name": f"{name}.sqlite", "path": str(package)}]}]}), encoding="utf-8")
        r = self.dart("sign", "--key", str(self.dir / "key"), "--public-key", self.pub,
                      "--items", str(items), "--records", str(self.dir / "records"), name)
        self.assertEqual((self.dir / "records" / name / "1.json").exists(), r.returncode == 0)
        return r

    def test_only_reviewed_lines_are_signed(self):
        r = self.sign("reviewed", EN, reviewed())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        r = self.sign("unreviewed", EN, alert())
        self.assertIn("not reviewed", r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0)
        r = self.sign("renamed", EN, alert(), suffix=".db")
        self.assertIn("not reviewed", r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0)
        r = self.sign("stale", "An older text.", reviewed())
        self.assertIn("build it again", r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0)

    def test_without_a_manifest_only_japanese_lines_are_signed(self):
        r = self.sign("other-en", EN, None)
        self.assertIn("without a review", r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0)
        r = self.sign("other-ja", None, None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
