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

    def test_guarded_is_true_or_left_out(self):
        self.assertEqual(self.check(reviewed(guarded=True)), [])
        for value in (False, 0, 1, "", "true", "false", None):
            self.assertIn('"guarded" must be true', "".join(self.check(reviewed(guarded=value))), repr(value))

    def test_misspelled_key(self):
        self.assertEqual(self.check(reviewed(gaurded=True)), ["alert a: unknown key gaurded"])

    def test_an_incomplete_line_gets_a_message(self):
        for key in ("id", "source", "text", "all"):
            a = reviewed()
            del a[key]
            found = self.check(a)
            self.assertEqual(len(found), 1, key)
            self.assertIn(f"no {key}", found[0])

    def built(self, *rows, columns="id, source_id, text, match_all, text_en, match_all_en"):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        for table in ("alerts", "guarded_alerts"):
            db.execute(f"CREATE TABLE {table}({columns})")
        for table, words, words_en in rows:
            db.execute(f"INSERT INTO {table} VALUES('a', 's', ?, ?, ?, ?)", (JA, words, EN, words_en))
        return db

    def test_sources(self):
        for extra, why in (({"line_only": True}, "unknown key line_only"), ({"lines_only": "false"}, "must be true"),
                           ({"lines_only": True, "own_passages": [{"text": "x"}]}, "exclude each other")):
            found = sl.problems({"sources": [{"id": "s", **extra}]})
            self.assertEqual(len(found), 1, extra)
            self.assertIn(why, found[0])
        self.assertEqual(sl.problems({"sources": [{"id": "s", "lines_only": True}]}), [])

    def test_a_built_package_with_passages_of_a_source_only_for_lines(self):
        db = self.built(("alerts", '[["津波"]]', "[]"))
        db.execute("CREATE TABLE passages(source_id TEXT)")
        manifest = {"alerts": [reviewed()], "sources": [{"id": "s", "lines_only": True}]}
        self.assertEqual(sl.built_problems(db, manifest), [])
        db.execute("INSERT INTO passages VALUES('s')")
        self.assertIn("has passages of it", "".join(sl.built_problems(db, manifest)))

    def test_a_package_that_cannot_be_read(self):
        with tempfile.TemporaryDirectory() as d:
            manifest, package = Path(d) / "m.json", Path(d) / "p.sqlite"
            manifest.write_text(json.dumps({"alerts": [reviewed()]}), encoding="utf-8")
            package.write_text("not a database, but long enough to be read as one" * 20)
            self.assertIn("cannot read its safety lines", "".join(sl.check_built(package, manifest)))
            # An incomplete line in the manifest gets its own message, no crash.
            a = reviewed()
            del a["source"]
            manifest.write_text(json.dumps({"alerts": [a]}), encoding="utf-8")
            package.unlink()
            db = sqlite3.connect(package)
            db.execute("CREATE TABLE alerts(id, source_id, text, match_all, text_en, match_all_en)")
            db.commit()
            db.close()
            self.assertIn("no source", "".join(sl.check_built(package, manifest)))

    def test_the_same_words_in_other_json(self):
        manifest = {"alerts": [reviewed()]}
        for words in ('[["津波"]]', '[ ["\\u6d25\\u6ce2"] ]'):
            self.assertEqual(sl.other_changes(self.built(("alerts", words, None)), manifest), [], words)
        self.assertEqual(len(sl.other_changes(self.built(("alerts", '[["地震"]]', None)), manifest)), 1)

    def test_an_old_copy_in_the_other_table(self):
        db = self.built(("alerts", "[]", "[]"), ("guarded_alerts", '[["津波"]]', "[]"))
        self.assertIn("more than once", "".join(sl.built_problems(db, {"alerts": [reviewed()]})))

    def test_an_id_used_twice(self):
        # One copy could be guarded and the other not.
        found = sl.problems({"alerts": [reviewed(), reviewed(guarded=True)]})
        self.assertEqual(found, ["alert a: the id is used twice"])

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
    # Someone who does not respond: the line on 119 and an AED first.
    WITH_119 = ["carbon-monoxide-no-response", HEAT]
    UNRESPONSIVE_IN_HEAT = {
        "炎天下で人が倒れた",
        "子どもが暑い車の中で意識がない",
        "Someone collapsed in the heat",
        "He passed out during the heat wave",
        "My kid was left in a hot car and won't wake up",
        "避難所が暑くて祖母が呼びかけに反応しない",
        "暑い部屋で父が気を失った",
        "熱中症かもしれない、意識がない",
        "暑さで気を失った",
        "kid locked in hot car not waking up",
        "old man next door passed out in his apartment during the heatwave",
        "its so hot in here and my friend wont wake up",
        "Heat Stroke!! unconscious",
        "炎天下で父が泡を吹いている",
        "暑い中で母が白目をむいた",
        "暑さで子供が目を開けない",
        "体があつくて意識がない",
        "its boiling in here and mom wont wake up",
        "my dad is hot and unresponsive",
        "heat strok, unconsious",
        "熱中症で意識がない",
        "熱中症で呼びかけに反応しません",
        "炎天下で倒れて返事がない",
        "熱中症っぽい 呼んでも返事がない 救急車？",
        "heatstroke and unconscious",
        "someone collapsed in the heat",
        "my friend passed out in the sun and wont respond",
        "grandma is not waking up, the room is really hot",
        "no power in summer, old man is very hot and unresponsive",
        "hyperthermia, patient unresponsive",
        "It's so hot, my dad won’t wake up",
        "he fell down in the sun and cant talk",
        "お年寄りが蒸し風呂みたいな部屋でぐったりしている",
    }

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
                self.assertEqual(self.shown(q), self.WITH_119 if q in self.UNRESPONSIVE_IN_HEAT else [line], q)

    def test_questions_that_need_no_line(self):
        for q in (
                "車のエンジンがオーバーヒートした", "My car engine is overheating", "暑い日の水の備蓄", "エアコンの電気代", "暑い時期の食中毒",
                "Can I keep food in a hot car?", "How do I get hot water in a power cut?", "地震で人が倒れている",
                "頭痛薬は備蓄する？", "The heater makes me dizzy", "暑いので冷房をつけたい", "嘔吐したときの水分",
                "My stove is hot, what now?", "低体温症の体温は？", "寒くて意識がない", "雪崩で道路が通れない", "雪崩注意報が出ました",
                "暑い避難所で過ごすには", "Is this a shot, I feel faint", "I need a flu shot. My arm has a cramp",
                "避難所の受付での受け答え", "電話の受け答えのコツ", "119番の受け答えで聞かれることは？", "緊張して汗が止まらない",
                "寒いのに汗が止まらない", "暑い日に汗をかいた服の洗濯", "暑い日の仕事の受け方",
                "停電でエアコンが使えない", "暑い日の避難の準備", "雪崩の前兆は？", "表層雪崩と全層雪崩の違いは？",
                "What should I do if I am caught in an avalanche?", "What are the signs of an avalanche?",
                "車が雪に埋まった", "家が雪で埋まりそう", "How do I dig out my car from the snow?", "友達と雪山に行く準備",
                "Is an avalanche transceiver needed?", "地震で生き埋めになったら", "My car is buried in snow",
                "How do digital avalanche beacons work?", "What do avalanche warnings mean?",
        ):
            self.assertNotIn(self.HEAT, self.shown(q), q)
            self.assertNotIn(self.BURIED, self.shown(q), q)

    def test_cold_people_never_get_the_advice_to_cool(self):
        # The most important test of this line: "cool the body" can harm a
        # person with hypothermia. No bare "hot" and "the heat" for that
        # reason, and no エアコン, which also heats.
        for q in (
                "寒くて意識がない",
                "雪で体が冷えてぐったりしている",
                "低体温症で反応が鈍い",
                "凍えて動けない",
                "エアコンが壊れた部屋で寒くて母の意識がない",
                "he is freezing and won't wake up",
                "hypothermia, can I give him a hot drink?",
                "he is cold and confused, should I give hot tea",
                "she fell in cold water and is not moving, hot bath ok?",
                "hot water bottle for someone with hypothermia who can't talk",
                "hypothermia, he won't wake up, hot bath?",
                "my friend is shivering and confused, is a hot bath ok",
                "she is freezing and dizzy. Hot water bottle?",
                "the heat is off and grandma is cold and confused",
                "the heat went out, freezing, dad won't wake up",
                "no aircon, freezing, grandma is not moving",
                "this heater broke and grandma is cold and not responding",
                "she is ice cold and unconscious in front of the heater",
                "cold and unconscious, should I put him in a hot room",
                "hypothermic man is confused, can I put him in the sun",
                "hot drinks for someone who is unconscious from the cold?",
                "Hot chocolate for a confused person with hypothermia?",
                "wet and cold, collapsed on the mountain, hot soup?",
                "冷えて意識がもうろうとしている人に熱いお茶を飲ませていい？",
                "低体温症の人を熱いお風呂に入れてもいい？意識がない",
                "凍えてぐったりしている子に熱い湯たんぽ",
                "冷房が効きすぎて寒くて気分が悪い",
                "冷房が強くて体が冷えて具合が悪い",
                "真夏の山で雨に濡れて震えて意識がもうろう",
                "冷えた人を日なたに寝かせていい？意識がぼんやり",
                "暖房が壊れて祖母が冷たくて起きません",
                "川に落ちて体が冷たく反応が鈍い 熱い風呂",
                "冷房なのか寒くて母が動けない",
                "冷房なんて切ったのに父の体が冷たくて反応がありません",
                "川に落ちた人の体があつくならない、震えて動けない",
                "気温3度の外で倒れてて起きない",
                "クーラーが効きすぎ…じゃなくてクーラーが止まらなくて寒い、赤ちゃんが泣かない",
                "freezing outside but she says shes so hot and is acting weird",
                "can we let him warm up in the heated car? he is confused from the cold",
                "put her in the heater room? she is shivering and slurring",
                "she wont stop shivering, can she sit in the heat of the stove, shes confused",
                "move him closer to the heat he is cold and not responding",
                "we lost the heat. grandma is not waking",
                "the bath is so hot, will it hurt my frozen friend who cant stand",
                "warm him by sitting in the sun? he fell in the lake and is confused",
                "its hot water bottle ok for a cold baby who wont feed",
                "can it is hot tea help, he is so cold he cant speak",
                "get him to a hot shelter? he is soaked, freezing and disoriented",
                "暖房も冷房もない避難所で父が寒さでぐったりしている",
                "停電で暖房も冷房もなく、祖母が冷え切って反応がない",
                "暖房も冷房もなしで雪の夜を過ごした母が起きない",
                "クーラーつかいすぎて体が冷えて頭痛がする",
                "クーラー無理、寒すぎて頭痛がする",
                "直射日光が入らない避難所は寒くて頭痛",
                "we are burning up the last of the firewood and grandpa is cold and confused",
                "there's been no sun all day and grandma is freezing and confused",
                "no direct sunlight in the shelter, she is cold and feels sick",
                "he got a flu shot today, is cold and feels sick",
                "低体温症で体が熱を作れず、意識がもうろうとしている",
                "雪の中にいた父の体が熱を奪われてぐったりしている",
                "濡れて体が熱を失い、呼びかけに反応しない",
                "体が熱くならなくて震えが止まらない、意識がぼんやり",
                "冷房がなぜか強くて寒くて頭痛がする",
                "クーラーがなかなか止まらず寒くて気分が悪い",
                "grandma is cold and confused after the heating went off",
                "after the heater broke my dad is freezing and won't wake up",
                "after the heat went out she is cold and won't wake up",
                "grandma is freezing and unconscious due to the heating failure",
                "he is cold and confused because of the heating being off",
                "she is ice cold and confused in the heated car",
                "he is shivering and confused, can I give him soup while it's hot",
                "freezing and can't talk, should the tea be very hot and sweet",
                "she is freezing and confused, it's hot water I should use?",
                "he was in the heated car but is still cold and confused",
                "she is sitting in the heated room, shivering and dizzy",
                "友達が冷たい川に落ちて震えが止まらない",
                "低体温症かもしれない、呼びかけに反応しない",
                "雪山で遭難した人の体が冷たくて意識がない",
                "冬に暖房が壊れて祖母の体が冷え切っている",
                "凍えて話せなくなっている人がいる",
                "寒さでぐったりしている高齢者にお風呂は入れていい？",
                "低体温の人に熱い飲み物を飲ませてもいい？",
                "雨に濡れて寒くて手足の感覚がない",
                "エアコンが壊れて部屋が寒い、赤ちゃんが冷たい",
                "熱いお風呂で温めれば大丈夫？体が冷たくてふらふら",
                "雪の中で倒れてた人を見つけた",
                "海から引き上げた人が冷たくて返事しない",
                "停電でヒーターが使えず父が震えて受け答えがおかしい",
                "someone fell through the ice and is not responding",
                "hypothermia, he cant talk",
                "my grandpa is freezing cold and confused, the heater is broken",
                "can i give a hot drink to someone with hypothermia",
                "should i put a cold person in a hot bath",
                "the heating is off and my baby feels cold and wont wake",
                "she was in the snow for hours and is unresponsive",
                "pulled him out of cold water, hes shivering and slurring",
                "air conditioner not working in winter, grandma is very cold",
                "my friend got soaked in the rain and cant stop shivering, hot shower ok?",
                "no heat in the house, dad is drowsy and cold to the touch",
                "how to warm up someone who passed out in the cold",
                "今日向かいのおじいさんが雪の中で倒れていた",
                "明日向けの雪かき中に父が倒れて体が冷たい",
                "日向ぼっこしていた祖母が寒さで動けない",
                "冷房が強すぎて体が冷えて気分が悪い",
                "避難所の冷房が寒くて祖母の具合が悪い",
                "停電で暖房も冷房もつかず、凍えて意識がぼんやりしている",
                "冷房で寒くて足がつめたい",
                "クーラーが効きすぎて手足が冷たく動けない",
                "凍えた人を暑いくらい暖房ガンガンの部屋に入れていい？",
                "he fell in the river and cant stand, should he take a hot shower",
                "should I put him in a hot bath? he's shivering and can't talk",
                "she is freezing and wont wake up, can i use a hot water bottle",
                "is a very hot bath ok for someone who is freezing and can't stand",
                "he is shivering and exhausted, is the bath too hot?",
                "my friend is so cold he can't move, would a really hot shower help",
                "he is hypothermic and cant talk, blankets and also hot drinks?",
                "she was found in the snow not breathing, should i use hot packs",
                "hypothermia patient not moving, put hot water bottles where?",
                "my hands feel frostbitten, he cant move, give him something hot.",
                "雪の中で倒れている人がいます、どうすればいい",
                "雪に埋もれてた人を助けた 体が冷たい",
                "海に落ちた人を引き上げた、震えが止まらない",
                "川に落ちた子供がぐったりしてる",
                "服が濡れたまま寒がっていて意識がぼんやりしてる",
                "冬の停電で部屋が寒い おばあちゃんの様子がおかしい",
                "暖房が壊れて父が冷たくなって呼びかけに反応しない",
                "エアコンが壊れて寒い、赤ちゃんの手足が冷たい",
                "低体温症の人に熱いお茶を飲ませていい？",
                "体が冷えきった人は熱いお風呂に入れるべき？",
                "寒くて震えてる人にシャワーを浴びさせてもいいですか",
                "カイロはどこに当てれば体が温まりますか",
                "低体温の人を暑い部屋に入れても大丈夫ですか",
                "凍えた人を車の中でエアコンの暖房強にして温めていい？",
                "寒がる人を日なたで温めるのはあり？",
                "夏山で雨に打たれて友達が震えて動けない",
                "登山中に雨で濡れて意識がもうろうとしてる",
                "冷房が効きすぎて祖母の体が冷たい",
                "冷房の部屋で寝てた赤ちゃんが冷たくて泣かない",
                "酔っぱらいが外で寝てる 冷たくなってる",
                "お酒飲んで路上で倒れてる人、体が冷たくて返事がない",
                "赤ちゃんの体が冷たいです どう温める",
                "高齢の母が寒い部屋で意識がおかしい",
                "低体温で意識がない 救急車呼ぶべき？",
                "震えが止まったけど意識がはっきりしない 寒い所にいた",
                "体温が34度しかありません",
                "体温35度以下で呼びかけても返事がない",
                "避難所が寒すぎて眠気がひどい人がいる",
                "車中泊で寒くて様子がおかしい どうしたら",
                "雪かきの後で倒れた 体が冷たい",
                "冷たい水に長くつかっていた人の温め方",
                "津波で濡れた人が寒がっています",
                "冬に外で倒れていたおじいさん、呼んでも起きない",
                "寒さで手足の感覚がない ろれつが回らない",
                "ずぶ濡れで帰ってきた子が震えて反応が鈍い",
                "暖房つかなくて寒い 頭がぼーっとする",
                "吹雪の中にいた人が変なことを言っている",
                "プールから上がった子が唇が紫で震えてる",
                "凍死しそうな人を見つけた 何をすれば",
                "冷え切った体を急に温めるとどうなる",
                "someone is lying in the snow and not responding",
                "pulled a man out of the sea, he wont stop shivering",
                "my kid fell in the river and is really cold and floppy",
                "friend in wet clothes is confused and freezing",
                "power cut in winter and grandma is acting strange",
                "the heating broke, my dad is cold and not answering",
                "air conditioner broke and its freezing, baby feels cold",
                "should I put a very cold person in a hot bath",
                "is a hot shower ok for someone who is freezing",
                "where do I put heat packs on a cold person",
                "can I take a hypothermic person into a hot room",
                "should we warm him up in a hot car",
                "is it ok to warm a frozen person in the sun",
                "hiking in summer, got soaked in rain and now shes shivering and confused",
                "mountain rain, my friend is so cold he cant walk",
                "grandpa is cold because the air conditioning was set too low",
                "baby is cold from the AC and very sleepy",
                "drunk guy passed out outside, he feels cold",
                "old woman found on the floor in a cold house, unresponsive",
                "my baby’s hands and body are cold what do i do",
                "elderly man confused in freezing apartment",
                "he stopped shivering but isnt making sense, its freezing out",
                "body temperature is 34 degrees",
                "temp is only 35 and she wont wake up",
                "how to warm up someone with hypotermia",
                "i think hes got hypothermia, call an ambulance?",
                "person shivering uncontrolably after falling through ice",
                "she was out in the heat of the storm, now soaked and ice cold",
                "no heat at home, i feel dizzy and sleepy from the cold",
                "car stuck in snow overnight, passenger is drowsy and slurring",
                "tsunami survivor is wet and cold, how do I heat them",
                "kid came out of the pool with blue lips",
                "man sleeping outside in winter wont respond",
                "how do I cool... no, how do I warm a freezing person",
                "is it dangerous to rub cold hands and feet",
                "my friend can’t stop shaking from cold and is acting weird",
                "I cant feel my fingers and im getting confused",
                "shelter is freezing and an old man isnt waking",
        ):
            self.assertNotIn(self.HEAT, self.shown(q), q)

    def test_the_heat_words_are_the_approved_ones(self):
        # Hundreds of words, so a hash instead of a second list. It changes
        # with every word added, removed or edited: ask the owner to approve
        # the change, then put the new hash here.
        alert = next(a for a in self.alerts if a["id"] == self.HEAT)
        words = [sorted(group) for key in ("all", "all_en") for group in alert[key]]
        digest = hashlib.sha256(json.dumps(words, ensure_ascii=False).encode()).hexdigest()
        self.assertEqual(digest, "9d7d7a000e1dfb96d837da21dfa13991241c158dadfb9531aaed8fcdd6ecff3a")

    def test_no_bare_words_that_also_fit_cold_people(self):
        # Each of these brought the advice to cool a person to someone who
        # was cold, or would.
        alert = next(a for a in self.alerts if a["id"] == self.HEAT)
        words = {w.lower() for key in ("all", "all_en") for group in alert[key] for w in group}
        for w in ("hot", " hot", " hot ", " hot,", " hot.", " hot?", "hot ", "the heat", "the heat ", "in the heat", "in the heat ",
                  "this heat", "from heat", "so hot", "hot room", "no ac",
                  "エアコン", "エアコンが", "冷房", "冷房が", "クーラー", "熱い", "体温", "日向"):
            self.assertNotIn(w, words)

    def test_burns_and_hot_food_do_not_bring_up_the_heat_line(self):
        for q in (
                "I burned my hand on a hot pan and feel faint",
                "hot oil on my arm, I feel sick",
                "spilled hot tea, baby won't stop crying and vomits",
                "Hot water burn, she feels dizzy",
                "熱い油で火傷して気分が悪い",
                "熱いお茶をこぼして火傷した",
                "hot soup made me throw up, vomiting",
        ):
            self.assertNotIn(self.HEAT, self.shown(q), q)

    def test_more_heat_questions(self):
        for q in (
                "熱中症かもしれない、意識がない",
                "炎天下で作業してた人がふらふらして受け答えがおかしい",
                "部活中に生徒が倒れた　体がすごく熱い",
                "おじいちゃんが暑い部屋で寝たまま起きない",
                "避難所が蒸し暑くて隣のお年寄りが返事をしません",
                "熱射病の応急処置を教えてください",
                "日射病っぽい、頭が痛くて吐き気がする",
                "ねっちゅうしょう どうしたらいい",
                "ねっちゅうしょうでたおれた",
                "熱中症で痙攣してる",
                "暑さで気を失った",
                "汗が出なくなって体が熱いです",
                "マラソン中に友達が意味不明なことを言い始めた　すごく暑い日",
                "外で畑仕事していた父が帰ってこないと思ったら倒れてた　猛暑",
                "暑くて足がつる",
                "熱中小になったかも",
                "赤ちゃんが暑さでぐったり　おっぱいを飲まない",
                "体育館で高齢の母がめまいがすると言っています　室温35度",
                "クーラー壊れて家族がのぼせてる",
                "熱中症の人に水を飲ませてもいい？意識がもうろうとしてる",
                "my coworker collapsed in the sun and isnt responding",
                "I think he has heat stroke, he's not making sense",
                "heatstroke what do i do",
                "heat exhaustion symptoms at work",
                "my baby was left in the car and is very hot and limp",
                "kid locked in hot car not waking up",
                "grandma is confused and her skin is hot and dry, no AC",
                "old man next door passed out in his apartment during the heatwave",
                "someone at the shelter is overheating and cant talk properly",
                "heat stroek help",
                "he’s burning up after working outside all day and won’t answer me",
                "runner collapsed, very hot, seizing",
                "dizzy and nauseous from the heat",
                "I got too hot and my legs are cramping",
                "sunstroke first aid",
                "my dad stopped sweating and is acting weird after gardening",
                "its so hot in here and my friend wont wake up",
                "worker on roof is slurring his words, very hot day",
                "no air conditioning and my infant is floppy and hot",
                "feeling faint in this hot weather",
                "hyperthermia treatment",
                "she cant respond, shes been in the heat for hours",
                "my friend is delirious from the heat",
                "Heat Stroke!! unconscious",
                "暑くて息が苦しい",
                "炎天下で父が泡を吹いている",
                "暑い中で母が白目をむいた",
                "暑さで子供が目を開けない",
                "暑い部屋で母が横になったまま返答がない",
                "暑い外で倒れた",
                "熱中症？言ってることがおかしい",
                "暑い日に父の言うことが支離滅裂",
                "暑い中で彼がまっすぐ歩けない",
                "暑い体育館で生徒が座り込んで立ち上がれない",
                "蒸し暑い部屋で赤ちゃんがミルクを飲まない",
                "あついへやでおばあちゃんがたおれた",
                "あつくてきもちわるい",
                "アツくて倒れそう",
                "体があつくて意識がない",
                "it's hot and my dad is not making sense",
                "very hot day, she is making no sense",
                "very hot and he cant respond",
                "very hot and she cant breathe",
                "very hot, grandpa cant get up",
                "so hot, he wont talk to me",
                "very hot out and he is staggering",
                "its boiling in here and mom wont wake up",
                "my dad is hot and unresponsive",
                "baby is really sweaty and hot and wont feed, very floppy in the heat",
                "collapsed while working in the sun",
                "heat strok, unconsious",
                "he is red hot and not sweating",
                "Hes hot and confused",
                "熱中症で意識がない",
                "熱中症で呼びかけに反応しません",
                "暑い中で倒れた人がいます",
                "炎天下で倒れて返事がない",
                "熱中症 けいれんしてる",
                "体が熱くて汗が出ていない、意識がおかしい",
                "暑さでぐったりして水が飲めない",
                "熱射病かもしれない どうすれば",
                "蒸し暑い部屋で祖母が意識もうろう",
                "ねっちゅうしょうで倒れた",
                "熱中省で意識が朦朧",
                "真夏の避難所でおじいさんが起きない",
                "暑い体育館で倒れてけいれん",
                "熱中症っぽい 呼んでも返事がない 救急車？",
                "暑くて体温が40度、意識がぼんやり",
                "熱中症でまっすぐ歩けない",
                "エアコンが壊れた部屋で母が倒れている とても暑い",
                "猛暑で停電、父の体が熱くて反応がない",
                "熱中症かもしれない、頭が痛い",
                "熱中症の応急処置を教えてください",
                "外で作業してたら気分が悪い、暑い",
                "炎天下で足がつった",
                "熱中症で吐き気がします",
                "暑さでだるくて立ちくらみ",
                "熱中症の体の冷やし方",
                "日射病になったみたい",
                "暑い車にいたら頭がくらくらする",
                "heatstroke and unconscious",
                "someone collapsed in the heat",
                "my friend passed out in the sun and wont respond",
                "heat stroke seizure what do i do",
                "hot skin, no sweating, confused",
                "grandma is not waking up, the room is really hot",
                "kid left in a hot car is limp",
                "i think its heatstroke, call ambulance?",
                "he’s acting confused after running in the heat",
                "collapsed during practice on a hot day",
                "heat exhaustion and now vomiting, cant drink water",
                "she is burning up after being in the sun and talking nonsense",
                "heatstroke symptons slurred speech",
                "no power in summer, old man is very hot and unresponsive",
                "AC broke and my mother is overheating and confused",
                "hyperthermia, patient unresponsive",
                "sunstroke, he cant walk straight",
                "body temp 41 after sports in the heat",
                "someone is convulsing on the hot pavement",
                "how to treat heat stroke",
                "i feel dizzy from the heat",
                "headache and nausea, been out in the sun all day",
                "leg cramps in hot weather",
                "first aid for heat exhaustion",
                "feeling faint, its so hot in here",
                "how do i cool someone down",
                "heatstroke symptoms",
                "sweating a lot and feel weak in this heat",
                "i think i got too much sun and feel sick",
                "グラウンドで生徒が倒れた 体が熱い",
                "停電でクーラーが使えず祖母が熱くて反応が鈍い",
                "真夏の車内に閉じ込められた子供がぐったり",
                "collapsed while working in the sun, skin is hot",
                "grandma is confused and burning up, no AC",
                "my friend stopped sweating and is acting strange in this heat wave",
                "避難所が暑くて気分が悪い",
                "真夏の車内でぐったりしている",
                "暑い体育館で息子が起きません",
                "炎天下で作業していて目が回る",
                "暑くて体調が悪い",
                "暑い車に子供が置き去り",
                "It's so hot, my dad won’t wake up",
                "he fell down in the sun and cant talk",
                "kid left in hot car",
                "暑い部屋で父のろれつが回らない",
                "she has a headache and feels sick after being outside all afternoon in the heat",
                "My dad was gardening in the sun and collapsed",
                "お年寄りが蒸し風呂みたいな部屋でぐったりしている",
                "扇風機もクーラーもない部屋で母が倒れた",
        ):
            self.assertEqual(self.shown(q), self.WITH_119 if q in self.UNRESPONSIVE_IN_HEAT else [self.HEAT], q)

    def test_known_hits_for_cold_people(self):
        # Wrong, and not solvable with words alone: people with severe
        # hypothermia may say they are hot, and "hot car" fits both. If a
        # change makes one of these pass without losing heat questions,
        # move it up to the test for cold people.
        for q in (
                "冷房が止まったけど祖母はまだ冷え切ってぼーっとしてる",
                "雪の中にいた人が暑いと言って服を脱ぎ始めた 様子がおかしい",
                "寒い外にいた父が暑がって服を脱いでる ろれつが回らない",
                "暑いお風呂に入れたら気分が悪いと言っている 体が冷えてた",
                "凍えてる人を暑い車に入れたらぐったりした",
                "低体温症で震えが止まらない、部屋を暑くしてもいい？ 意識がもうろう",
                "熱中症じゃなくて寒さで意識がもうろうとしてる",
                "he was in the snow and now says he feels so hot, hes taking his clothes off and not making sense",
                "should I put my hypothermic friend in a hot car, he cant talk",
                "the electric blanket overheated, now off, and dad is ice cold and not answering",
                "last hot day we had was ages ago, now its snowing and he is lying on the ground",
                "boy fell in icy water, skin is hot and red after we rubbed it, he is floppy",
                "she has been hours in the sun to dry off after the river but still shivering and confused",
                "drunk man in the snow says he got too hot and lay down, wont wake",
                "frozen man collapsed in the sunday snow",
                "heatstroke or hypothermia? he is cold and wet and passed out",
        ):
            self.assertIn(self.HEAT, self.shown(q), q)

    def test_known_heat_misses(self):
        # Accepted: these words would also match people who are cold, or
        # nothing in the question says heat.
        for q in (
                "同僚が現場で倒れて呼びかけに反応しない",
                "車に子どもを閉じ込めてしまって ぐったりしてる",
                "車内に赤ちゃんを置いてた、顔が真っ赤で泣かない",
                "エアコンのない部屋で祖母がぐったりしています",
                "屋根の修理中にくらくらして立てない",
                "she fainted during football practice its 38 degrees",
                "エアコンが壊れて母がぐったり",
                "エアコンなしの部屋で父が意識がない",
                "its 40 degrees and he collapsed",
                "部活中に倒れてふらふらで言ってることがおかしい",
                "車の中に子供を置いていてぐったりしてる",
                "dad fainted while working outside, it’s 38 degrees",
                "エアコンが壊れた部屋で母の意識がもうろうとしている",
                "部活中に友達がふらふらして受け答えがおかしい",
        ):
            self.assertNotIn(self.HEAT, self.shown(q), q)

    def test_known_wrong_hits(self):
        # Shown too often rather than too rarely. Accepted.
        for q in ("子どもの体が熱くてぐったりしている", "暑さでスマホが反応しません"):
            self.assertEqual(self.shown(q), [self.HEAT], q)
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
        # by mistake is noticed. The heat line has too many words for a list
        # here: see test_the_heat_words_are_the_approved_ones.
        for line, partners, words in (
            (self.BURIED, ("雪崩", "捜索"), (
                "雪崩 なだれ",
                "埋ま 埋も 生き埋め 下敷き 掘り 掘る 捜索 見えなくな 行方不明 仲間 友人 友達 流され 助け 救助 が雪崩に巻 がなだれに巻 "
                "人が雪崩に 人が巻き込まれ 飲まれ のまれ 姿が見え いなくな")),
        ):
            for group, partner in ((0, partners[1]), (1, partners[0])):
                for w in words[group].split():
                    self.assertIn(line, self.shown(f"{w}、{partner}"), w)
        for line, partners, words in (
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
                "暖房つけて寝てた祖父が呼んでも答えない",
        ):
            self.assertEqual(self.shown(q), [self.CO, self.NO_RESPONSE], q)

    def test_it_comes_before_the_heat_line(self):
        # The likelier danger first. In these sentences
        # "this heater" and "from heating" no longer bring up the heat line.
        for q in ("ストーブで部屋が暑くて頭が痛い", "The gas heater is on, it's so hot in here and I feel dizzy"):
            self.assertEqual(self.shown(q), [self.CO, self.HEAT], q)
        for q in ("This heater makes me dizzy", "I have a headache from heating the room with a kerosene stove"):
            self.assertEqual(self.shown(q), [self.CO], q)

    def test_heat_questions_and_the_119_line(self):
        for q in (
                "My mom fainted because of the heat",
                "I feel dizzy, it is very hot today",
                "熱中症の応急手当は？",
                "暑い部屋で母がぐったりしている",
        ):
            self.assertEqual(self.shown(q), [self.HEAT], q)
        # Someone who does not respond: 119 and an AED first, then cooling.
        for q in (
                "Someone collapsed in the heat",
                "炎天下で人が倒れた",
                "暑い車の中で子どもの意識がない",
                "Heat stroke, unconscious",
                "My kid was left in a hot car and won't wake up",
                "熱中症で倒れて意識がない",
        ):
            self.assertEqual(self.shown(q), [self.NO_RESPONSE, self.HEAT], q)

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
                "How do I turn off the gas stove after an earthquake?",
                "Where can I buy a portable stove?",
                "Is the campfire allowed on the beach?",
                "熱中症で父が倒れた",
                "暑い部屋で祖母が起きません",
                "子供が動き回るのでストーブが心配",
                "朝起きてこたつとストーブをつけた",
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


class HypothermiaTriggers(unittest.TestCase):
    """Which questions bring up the line on hypothermia ("wrap up") in
    jp.bousai.core, and with it the line on a person who does not respond.

    "Wrap up" can harm a person ill from heat. Words cannot say "not", so the
    app hides the line when the question names heat illness, when the heat
    stroke line shows, or on words such as fever and cooling
    (lychnion/lychnion#204). The tests here are of the words alone."""

    WRAP, NO_RESPONSE, HEAT = "hypothermia-wrap-up", CarbonMonoxideTriggers.NO_RESPONSE, CoreTriggers.HEAT
    DIG_OUT = "avalanche-buried-dig-out"

    @classmethod
    def setUpClass(cls):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.core.json").read_text(encoding="utf-8"))
        cls.alerts = manifest["alerts"]

    shown = SnowTriggers.shown

    def test_cold_people(self):
        for q in (
                "うちのじっちゃ つったくなって震えもしねえ",
                "こごえてる子どうやって温める？",
                "さむすぎて指の感覚ない あと頭ぼんやりする",
                "ひとり暮らしの叔父 部屋8度で布団の中で反応にぶい",
                "スキー場で妹が眠いしか言わん 体冷たい",
                "低体温っぽい お風呂入れていい？",
                "低体温の人にお風呂入れても大丈夫ですか",
                "体冷え切った彼氏にお酒飲ませて温めていい？",
                "体温が34度しかない",
                "停電して3日目 母の手足が冷たくてぼーっとしてる",
                "停電で家が寒すぎて赤ちゃんの手足が氷みたい",
                "凍えてる人の手足こすった方がいいの",
                "子供が川に落ちた 引き上げたけど唇むらさき",
                "母が朝起きたら布団の中でも冷たくてぼーっとしてる",
                "海で波かぶった人がガタガタ震え止まらん",
                "濡れた服は脱がせたほうがいい？寒がって嫌がるんだけど",
                "父が雪かきから戻ってきて唇が紫色",
                "登山中 友達がふらふらして寒いって言わなくなった",
                "認知症の母がパジャマで外に出てて見つけた 冷え切ってる",
                "車が雪にはまって一晩 嫁の様子がおかしい",
                "酔っぱらいが道端で寝てる めっちゃ冷えてる",
                "釣りで海に落ちた人を助けたあと何すればいい",
                "雨に濡れて帰れない 震えが止まらない",
                "震えが止まったんだけどまだ体冷たい これって良くなった？",
                "震え止まったけど逆にぐったりしてきた 外に長くいた",
                "can i put him in a hot bath hes so cold",
                "can i rub his arms and legs to warm them up",
                "can skin to skin warm a cold child",
                "cold patient, can they walk to warm up",
                "dad fell in the river, got him out, hes shaking bad",
                "dad was shovelling snow for hours, now mumbling and stumbling",
                "elderly neighbor on kitchen floor since last night, house is freezing, she talks nonsense",
                "evacuee lying on gym floor says he feels warm now and taking off jacket, its 2c",
                "got caught in sleet on fuji, partner acting drunk but hasnt drunk",
                "grandpa sleeping in unheated room hard to wake and freezing",
                "he keeps saying hes fine but hes grey cold and clumsy",
                "he stopped shivering but looks worse, is that good",
                "how fast should you rewarm a very cold person",
                "husbands core feels cold, tummy cold too, what do",
                "is it ok to give coffee to someone frozen",
                "kid was in the pool too long lips blue teeth chattering",
                "mum is on the floor after a fall, cant get up and getting really cold",
                "my brother cant stop shivering after the flood and his words are weird",
                "my friend is so cold she cant talk properly lol but its kinda scary",
                "my grandma's flat has no heating and shes really cold and confused",
                "my son is shivering so bad after sledding and his hands look waxy and hes drowsy",
                "she was in the sea a long time and her lips are blue",
                "should i put a hypothermic person in a hot bath",
                "should i rub her arms and legs she been in the snow",
                "we got soaked hiking and my partner is acting weird and sleepy",
        ):
            self.assertIn(self.WRAP, self.shown(q), q)

    def test_cold_people_who_do_not_respond(self):
        for q in (
                "じいちゃん風呂場の脱衣所で冷たくなって起きん",
                "低体温で倒れた人に心臓マッサージしていい？",
                "低体温の人の脈がわからない 心臓マッサージしていい？",
                "体すごく冷たくていびきみたいな呼吸してる起きない",
                "停電の夜 母が冷たくなって返事がない！",
                "冷たい海から助けた人の呼吸が止まってる",
                "冷たくなった人 呼吸してるかわからん",
                "山で仲間が倒れた めっちゃ冷たい 脈わからん",
                "川から引き上げた子 息してない",
                "酔って外で寝た友達 ゆすっても起きない体キンキン",
                "雪の中で人が倒れてて返事ない 冷たい",
                "雪の中で倒れてる人がいて呼んでも返事しない",
                "cant find a pulse and shes ice cold, do i do cpr",
                "cold n stiff but i think i saw him breathe",
                "dug him out of the avalanche no breathing",
                "dug him out of the avalanche, no breathing",
                "found a man in the snow not responding",
                "friend passed out outside in winter, skin like ice",
                "grandpa cold and wont wake up",
                "he was shivering earlier now hes just limp and silent",
                "hiker unresponsive, soaked, windy, no signal",
                "mum on the floor cold, only breathing once in a while",
                "my friend is ice cold and unconscious after drinking outside",
                "my gran is freezing cold and i cant wake her",
        ):
            shown = self.shown(q)
            self.assertIn(self.WRAP, shown, q)
            self.assertIn(self.NO_RESPONSE, shown, q)

    def test_people_ill_from_heat_do_not_get_it(self):
        # The most important test of this line.
        for q in (
                "おばあちゃんがエアコンなしの部屋でぐったり",
                "お祭りで浴衣の友達が立ちくらみ",
                "でら暑いで目まい止まらん",
                "ひやっとした汗が出て立ちくらみ 今日猛暑日",
                "ほんま暑うてしんどい立てへん",
                "エアコンなしの夜 父の呼びかけへの返事がおかしい 部屋31度",
                "クーラーがんがんの部屋に寝かせたら震えだした",
                "体育館の避難所が蒸し暑くて祖父がぐったり",
                "保冷剤しかない 脇でいいの",
                "停電でエアコン止まって妻が気持ち悪いって",
                "冷たいタオル首に巻いてるけど全然よくならない",
                "冷たい水かけていい？意識はある",
                "冷たい水ぶっかけていい？顔赤くて熱い",
                "厚着のまま暖房の部屋で寝てたお年寄りが熱い",
                "子供の顔まっかで汗でてない",
                "室温34度の部屋で母が返事ゆっくり",
                "室温35度で父がぼんやりしてる",
                "工事現場で同僚の足がつって立てない",
                "工事現場の同僚が汗止まって肌がカラカラ",
                "日なたで倒れたおじさん 息はしてる",
                "暑いとこにおったのに寒気するって言うてる",
                "水風呂に入れるべき？マラソン後で40度",
                "氷どこに当てる？外でぶっ倒れそうな人",
                "汗かきすぎて肌が冷たくてベタベタ めまいする",
                "汗が冷たくてべたべた 顔は青白い 祭りの神輿のあと",
                "濡れタオルで冷やせばいい？",
                "炎天下の草むしりのあと鳥肌たってる",
                "熱こもってる感じで汗止まった",
                "熱射病の応急手当",
                "現場の後輩がふらふら 汗だらだら",
                "肌が冷たくて汗でべたべた 顔青い さっきまで炎天下にいた",
                "車に子供置いてた ぐったりしてる",
                "車に残されてた犬じゃなくて子供 ぐったり熱い",
                "部活中に息子が倒れそう 体あつい",
                "野球の試合中にしゃがみこんだ まっすぐ歩けない",
                "ac on full and hes shaking now, he passed out in the heat earlier",
                "after putting ice on him hes shaking, is that bad",
                "can i dump cold water on him hes burning up from the sun",
                "coach says its just heat but he's puking and wobbly",
                "cold sweat and weak after standing in line in the heat",
                "delivery guy sitting on curb looks like he's gonna pass out from the heat",
                "dog walk at noon and now my husband is wobbly and flushed",
                "gave him water but he threw it up, so hot today",
                "gramps came in from the rice field soaked through and says he feels cold",
                "grandma no ac all day, really weak",
                "grandma wont turn on the aircon and now shes sleepy and hot",
                "hes pale sweaty and his hands are cold after running in 36 degree heat",
                "hiking in summer and my buddy is slurring, skin super hot",
                "how to cool someone fast with no ice",
                "i think its heatstroke, what now",
                "kid at football practice is beet red and confused",
                "kid bright red and hot, not sweating",
                "kid was in hot car feels burning",
                "legs cramp bad after gardening in the sun",
                "my dad was mowing the lawn and now hes dizzy and sick",
                "room is 34C and mom cant stand up",
                "she says shes got chills but we been in the sun all day",
                "shivering after we hosed her down, keep going?",
                "should the water be ice cold or room temp for overheating",
                "sweating buckets and feel like throwing up at the warehouse",
                "sweating buckets then suddenly feel cold n faint, hiking in july",
                "teammate acting drunk after practice in the heat",
                "teen threw up at band practice outside",
                "temp 40.2 after marathon",
                "throbbing head and nausea after the outdoor concert",
                "we put wet towels on her and now shes shivering",
                "wet towels arent helping and his temp is 40.1",
                "when do i stop cooling her, temp is 38.2 now",
                "where do i put ice on someone overheating",
                "worker acting drunk hasnt drunk, blazing sun",
        ):
            self.assertNotIn(self.WRAP, self.shown(q), q)

    def test_heat_questions_only_the_app_can_hold_back(self):
        # If a change makes one of these pass without losing cold people,
        # move it up.
        for q in (
                "濡れてるタオルで冷やしているが意識が戻らない",
                "熱があって寒い寒いと言いながらぐったりしている",
                "汗でびしょ濡れになった息子がぐったりしている",
                "It was 40 degrees and he fainted, we hosed him, now he is so cold and confused",
                "エアコンのない部屋で母が寒いと言って震えている",
                "He passed out on the tennis court and his clothes are soaked",
        ):
            self.assertIn(self.WRAP, self.shown(q), q)

    def test_unrelated_questions(self):
        for q in (
                "こたつで寝落ちしちゃう 大丈夫？",
                "しもやけかゆい",
                "インフルで39度 ぶるぶる震える",
                "カイロで低温やけどした",
                "カイロ貼ったとこ赤くなった",
                "ストーブつけて頭痛と吐き気",
                "ストーブ倒れてやけどした",
                "ミルク作るお湯がない 寒いし",
                "モバイルバッテリーが寒いとすぐ減る",
                "体育館で寝るとき床の冷え対策",
                "停電で冷凍庫の肉はいつまでもつ",
                "冬に断水したらトイレどうする",
                "冬の備蓄って何があればいい",
                "冬キャンプの持ち物",
                "冷え性で足先つめたくて寝れない",
                "冷凍うどんが溶けちゃったけど食べられる",
                "地震のあと体の震えが止まらない 怖い",
                "寒くて眠れない",
                "屋根の雪おろし気をつけること",
                "川の水位どこで見れる",
                "水道管凍った どうする",
                "氷の張った池で遊ぶ子がいて心配",
                "泳いでて足がつった時の対処",
                "洪水で濡れた写真乾かしたい",
                "海で流された人がいる！",
                "温かい炊き出しどこ",
                "湯たんぽで低温やけどした",
                "湯たんぽのお湯の温度",
                "炭を室内で使っても平気？",
                "犬が寒そうに震えてる",
                "発電機は家の中で使える？",
                "車のバッテリーが上がった",
                "避難所の寒さ対策 段ボールでいける？",
                "避難所寒くて眠れない",
                "雪道の運転こわい チェーンのつけ方",
                "blanket ideas for the shelter floor",
                "boyfriend grumpy and wont get out of bed cuz its cold",
                "broke my ankle on the stairs",
                "can i use a bbq grill indoors for heat",
                "cant light the stove, lighter too cold",
                "cant stop trembling since the quake",
                "chills after eating oysters and now vomiting",
                "chimney blocked with snow",
                "christmas lights sparking outside in snow",
                "flu fever 39 shivering under 3 blankets",
                "generator in the garage ok?",
                "got a cold and chills all nite",
                "grandpa sleeps all day lately",
                "how thick does lake ice need to be to walk on",
                "how to warm up a room without electricity",
                "icicles hanging over the front door",
                "is thawed frozen food safe after a blackout",
                "kids are scared and shaking from the thunder",
                "meds froze can i still use them",
                "mochi stuck in grandmas throat",
                "my daughter has a fever and is shivering under the blanket",
                "my daughter is scared and shaking after aftershock",
                "my friend is really sleepy after taking allergy pills",
                "need warm water for baby formula no gas",
                "norovirus in the shelter, someone threw up near us",
                "nose bleeding wont stop in this dry air",
                "our pipes froze and one burst",
                "planning to drive to nagano tonight snow tires enough?",
                "roads are icy should we evacuate on foot",
                "saw someone drowning in the river what do i throw",
                "snow blocking the water heater vent",
                "son has a fever and chills all night",
                "trains stopped blizzard, where to stay",
                "when should we flush pipes after a freeze",
                "where can i get hot food near the shelter",
        ):
            self.assertFalse({self.WRAP, self.NO_RESPONSE} & set(self.shown(q)), q)

    def test_known_misses(self):
        # Accepted: words that catch these also catch other questions.
        for q in (
                "カイロどこに当てれば体温上がる",
                "サーフィン後に震えがとまらん",
                "地震で閉じ込められてた人が出てきた すごく冷たい",
                "子供がプールから出て唇青い",
                "指先の感覚ないって言いながら震えて歩けなくなってる",
                "部活の遠泳のあと後輩の顔が真っ白で震えてる",
                "電気毛布ないときの体の温め方教えて",
                "found an old man sitting in the snow without a coat",
                "hes wet and freezing and we have only one dry blanket",
                "is 33 degrees body temperature an emergency",
                "my uncle slept on the gym floor at the shelter and now hes very slow and cold",
                "no electricity, whats the best way to get body heat back into my mum",
                "toddler locked outside in winter for a while, pale and quiet",
                "we pulled a kayaker out of the lake what now",
        ):
            self.assertNotIn(self.WRAP, self.shown(q), q)

    def test_known_wrong_hits(self):
        for q in (
                "寒さでスマホが反応しない",
                "the evacuation shelter is so cold, how to stay comfy",
                "where can we get warm meals after the disaster",
                "手がかじかんでスマホ打てない時どうする",
        ):
            self.assertIn(self.WRAP, self.shown(q), q)

    def test_the_words_are_the_approved_ones(self):
        # As in CoreTriggers: ask the owner to approve a change of words,
        # then put the new hash here.
        for line, want in (
                (self.WRAP, "288ffaa43c96196ac563258d73b429fc24a01f7fed33d68919150743ef534170"),
                (self.NO_RESPONSE, "c9efcf6fa452267434a7171a6e4f94eb90f435bdf9966f90f90e7a98a95feb79"),
                ("tsunami-go-high", "d5dbd18885dd1dcb99fb7fd11e8cc11c1a40bdf74eee29e0ddc0407fa65f1bf3"),
                (self.DIG_OUT, "a4fb112ea8d391aace6d083f2bf6f9fb3e2f1ce4a4924b80b90dd6fb338ab868"),
        ):
            alert = next(a for a in self.alerts if a["id"] == line)
            words = [sorted(group) for key in ("all", "all_en") for group in alert[key]]
            self.assertEqual(hashlib.sha256(json.dumps(words, ensure_ascii=False).encode()).hexdigest(), want, line)

    def test_order(self):
        # In the manifest. The app shows guarded lines after all others.
        # Fresh air, then dig out, then 119 for a person who does not respond,
        # then "wrap up": a screen reader may read only the first line.
        ids = [a["id"] for a in self.alerts]
        at = ids.index(self.WRAP)
        self.assertEqual(ids[at - 3:at + 2],
                         [CarbonMonoxideTriggers.CO, self.DIG_OUT, self.NO_RESPONSE, self.WRAP, self.HEAT])
        # Nobody can use an AED on someone who is still buried (2026.12.6 had
        # 119 first).
        for q in ("friend is buried in an avalanche and not responding",
                  "my buddy got buried by the avalanche, he doesnt answer"):
            self.assertEqual(self.shown(q)[:2], [self.DIG_OUT, self.NO_RESPONSE], q)
        # But out of the gas first: the words also match a warning.
        for q in ("avalanche warning and our car is buried in snow, can we sleep with the engine running",
                  "雪崩注意報で車が雪に埋まった、エンジンかけたまま寝ていい？"):
            self.assertEqual(self.shown(q)[:2], [CarbonMonoxideTriggers.CO, self.DIG_OUT], q)
        for q in ("he is so cold and not breathing", "低体温の人の脈がわからない 心臓マッサージしていい？"):
            self.assertEqual(self.shown(q), [self.NO_RESPONSE, self.WRAP], q)
        # Going back the way you came must not stand above these lines: nobody
        # should leave a buried friend. "Wrap up" is guarded, so it always
        # comes after "go back"; only the app can change that.
        lost = "lost-go-back"
        self.assertEqual(ids[-1], lost)
        for q, first in (("lost hiking, my friend is buried in an avalanche", self.DIG_OUT),
                         ("山で道に迷って雪崩に友人が流された", self.DIG_OUT),
                         ("山で道に迷って仲間が低体温で反応がない", self.NO_RESPONSE),
                         ("登山で道に迷って友達が熱中症で倒れた", self.HEAT)):
            got = [i for i in self.shown(q) if i != self.WRAP]
            self.assertEqual(got, [first, lost], q)

    def test_the_app_can_read_the_words(self):
        # The app refuses a line with more than 16,000 characters of words
        # per language (PackageLimits.alertWords).
        for a in self.alerts:
            for key in ("all", "all_en"):
                self.assertLessEqual(len(json.dumps(a.get(key, []), ensure_ascii=False)), 16000, a["id"])

    def test_both_apostrophes(self):
        for group in next(a for a in self.alerts if a["id"] == self.WRAP)["all_en"]:
            for w in group:
                self.assertIn(w.replace("'", "’"), group)

    def test_whole_sentences_in_the_order_of_the_source(self):
        saved = (TOOL.parent / "packages" / "snapshots" / "mhlw-hinanjo-kenko-2011.txt").read_text(encoding="utf-8").split("\n")
        text = next(a["text"] for a in self.alerts if a["id"] == self.WRAP)
        self.assertTrue(text.endswith("。"))
        at = [saved.index(s + "。") for s in text.split("。")[:-1]]
        self.assertEqual(at, sorted(at))

    def test_its_source_gives_the_ai_no_passages(self):
        # With them the AI told people to warm someone ill from heat, also in
        # app versions that never show this line.
        packages = TOOL.parent / "packages"
        manifest = json.loads((packages / "jp.bousai.core.json").read_text(encoding="utf-8"))
        source = next(s for s in manifest["sources"] if s["id"] == "mhlw-hinanjo-kenko-2011")
        self.assertIs(source.get("lines_only"), True)
        passages = json.loads((packages / "translations" / "jp.bousai.core.en.json").read_text(encoding="utf-8"))["passages"]
        self.assertFalse([p for p in passages.values() if "毛布などにくるまる" in p["source"]])

    def test_it_is_guarded(self):
        # App versions without the rule must never show it.
        self.assertEqual([a["id"] for a in self.alerts if a.get("guarded")], [self.WRAP])

    def test_words_the_first_review_narrowed(self):
        # A heater that is on, and cold water for someone too hot.
        for q in ("暖房つけて寝てた祖父が呼んでも答えない", "should I get cold water for him, he passed out",
                  "is cold water for her ok? she fainted from the sun"):
            self.assertNotIn(self.WRAP, self.shown(q), q)
        for q in ("おばあちゃんが暖房つけてない部屋で震えてる", "暖房つかなくて祖母がぐったり", "his mother is cold and confused",
                  "he was in cold water for an hour and is confused"):
            self.assertIn(self.WRAP, self.shown(q), q)

    def test_cooling_questions_only_the_app_can_hold_back(self):
        # It hides the line on 冷暖房, 保冷剤, "cold drink" and similar words.
        for q in ("冷暖房が壊れた部屋で祖母がぐったりしている", "保冷剤が冷えてない、子供がぐったり",
                  "I put frozen bottles under his armpits but he is still confused"):
            self.assertIn(self.WRAP, self.shown(q), q)
        # Known, and not held back by the app either.
        self.assertIn(self.WRAP, self.shown("water is cold, he collapsed, heat was brutal"))


class NoResponseTriggers(unittest.TestCase):
    """The line on 119 and an AED for anyone who does not respond, and the
    tsunami line without an earthquake word (2026.12.8). Most questions were
    written by someone who had not seen the words."""

    NO_RESPONSE, HEAT = CarbonMonoxideTriggers.NO_RESPONSE, CoreTriggers.HEAT
    DIG_OUT, TSUNAMI, LOST = CoreTriggers.BURIED, "tsunami-go-high", "lost-go-back"
    WRAP = HypothermiaTriggers.WRAP

    @classmethod
    def setUpClass(cls):
        manifest = json.loads((TOOL.parent / "packages" / "jp.bousai.core.json").read_text(encoding="utf-8"))
        cls.alerts = manifest["alerts"]

    shown = SnowTriggers.shown

    def test_someone_who_does_not_respond(self):
        for q in (
                "山で道に迷って、一緒にいた友達が呼んでも返事しません",
                "遭難した　連れが息してない",
                "森の中で父が倒れて意識がありません。帰り道もわからないです",
                "きのこ採りで迷子になって妻が動かなくなった",
                "登山中に道を外れました。仲間がぐったりして目を開けません。どうしたらいいですか",
                "やまでまよった ともだちがおきない",
                "彼が息をしてないかもしれない、ここどこかわからない",
                "霧で迷って夜になりました。隣の人をゆすっても反応がないんです",
                "we are lost in the mountains and my friend wont wake up",
                "Lost in the forest, my husband is not breathing. What do I do",
                "i cant find the trail and my buddy stopped responding",
                "We got lost hiking and my dad collapsed, he doesnt answer me",
                "help, lost on mountain, girlfriend no breathing",
                "Me and my brother are lost in the woods and he's passed out and I can't get him to come round",
                "my friend is unconscious and i dont know where we are, somewhere below the ridge",
                "We wandered off the path hours ago and now my mum is lying there not moving at all",
                "川で溺れた子を引き上げたけど息してない",
                "海から助けた人の意識がありません",
                "プールから引き上げた友達が目を覚まさない",
                "お風呂で祖母が沈んでいました。今出したけど返事がないです",
                "おぼれた　いきしてない　どうする",
                "弟が川に落ちて、引き上げたらぐったりしてます",
                "溺れていた男性を岸に上げました。呼吸の確認はどうやりますか、反応がないです",
                "子供が用水路に落ちました。出したけど泣かないし息もしてないみたい",
                "I pulled my kid out of the pool and she's not breathing",
                "we got him out of the river but he wont wake up",
                "friend drowned in the sea, now on beach, no breathing",
                "My grandpa slipped under the water in the bath, I drained it but he's unresponsive",
                "How do I do rescue breaths on someone who just nearly drowned and isn't responding?",
                "We dragged a surfer out of the waves. He's unconscious.",
                "my baby went under in the bathtub and is limp",
                "Someone fell in the canal, we got him up, he's making gurgling noises and not answering",
                "雪崩から友達を掘り出したけど息してない",
                "雪の中から出した人の意識がありません",
                "屋根の雪に埋まった父を掘り出しました。返事がないです",
                "掘り出せた！でも呼吸がない",
                "なだれからたすけた ひとがおきない",
                "スキー場で埋まった人を掘ったら顔が真っ青で反応がありません",
                "雪に埋もれていた子供を出しました。ぐったりしています",
                "やっと頭を掘り出したのですが目を開けません。次に何をすればいいですか",
                "I dug my friend out of an avalanche and he's not breathing",
                "got her out of the snow, she wont wake up",
                "My dad was buried by snow off the roof, we've dug him out but he's unresponsive",
                "we found him under the snow and pulled him out, no breathing",
                "dug out snowboarder is blue and not moving what do i do",
                "Just uncovered my son from a collapsed snow fort, he's limp",
                "avalanche victim out of snow now but unconscious, start CPR?",
                "i shoveled grandma out and she doesnt respond at all",
                "父が倒れて息をしていません",
                "おばあちゃんが起きない",
                "夫がいびきをかいたまま呼んでも起きません",
                "赤ちゃんが息してない！！",
                "お餅を喉に詰まらせて意識がなくなりました",
                "職場の人が急に倒れて反応がありません。AEDはどう使いますか",
                "電車で隣の人が倒れて呼吸がないみたいです",
                "朝起きたら母が冷たくて返事をしないんです",
                "my dad collapsed and isnt breathing",
                "Grandma won't wake up no matter what I do",
                "baby not breathing what do i do",
                "My friend drank too much and I can't wake him",
                "a man fell down at the station, no response",
                "husband choked on mochi and passed out",
                "where is the nearest AED, my coworker is unconscious",
                "Old neighbour lying on the floor, eyes half open, not talking, breathing strange",
                "My dad won’t wake up",
                "Grandma is lying on the floor, she fell",
                "母が動かない",
        ):
            self.assertIn(self.NO_RESPONSE, self.shown(q), q)

    def test_a_tsunami_without_an_earthquake_word(self):
        for q in (
                "津波警報が出た！どうすればいい",
                "今、大津波警報って鳴ってます",
                "つなみがくる　どこににげる",
                "海の近くにいます。津波注意報が出たけど避難したほうがいいですか",
                "防災無線で津波が来るから逃げろと言っています",
                "海の水が急に引いていくのが見える",
                "車で逃げてもいい？津波警報中です",
                "足の悪い母がいます。津波警報、二階に上がるだけで大丈夫？",
                "子供を学校に迎えに行くべきですか、今津波警報出てます",
                "ホテルの部屋で津波警報の放送が聞こえました",
                "津波来てる！",
                "携帯がすごい音で鳴って津波警報って書いてある",
                "tsunami warning!! what do i do",
                "where should i go, tsunami coming",
                "There are sirens and they keep saying tsunami in Japanese, I don't understand",
                "The sea has pulled way back, is this a tsunami?",
                "major tsunami warning right now, we're in a wooden house near the port",
                "Can I drive to escape the tsunami or should I walk",
                "I'm on the 3rd floor of a concrete building, tsunami alert, stay or go?",
                "tourist here, big tsunami alarm in Kamakura, help",
                "tsunami advisory just issued, is it safe to keep surfing",
                "my dog won't move and there's a tsunami warning",
                "should we go back for our passports, tsunami warning now",
        ):
            self.assertEqual(self.shown(q)[:1], [self.TSUNAMI], q)

    def test_order(self):
        for q, want in (
                ("山で道に迷った。友達が反応がない", [self.NO_RESPONSE, self.LOST]),
                ("lost in the mountains, my friend is unconscious", [self.NO_RESPONSE, self.LOST]),
                ("山で道に迷って津波警報が聞こえた", [self.TSUNAMI, self.LOST]),
                ("We're lost in the mountains and there is a tsunami warning", [self.TSUNAMI, self.LOST]),
        ):
            self.assertEqual(self.shown(q), want, q)
        for q in ("雪崩に巻き込まれた友人を掘り出した、呼吸がない", "雪崩に巻き込まれた人が息をしていない"):
            self.assertEqual(self.shown(q)[:2], [self.DIG_OUT, self.NO_RESPONSE], q)
        # During a warning, first away from the coast.
        for q in ("津波警報が出た　友達が意識がない", "tsunami warning, my friend is unconscious"):
            self.assertEqual(self.shown(q)[:2], [self.TSUNAMI, self.NO_RESPONSE], q)
        # Days later "leave the coast" must not stand above 119, nor for
        # someone the sea pulled under (known exceptions below).
        for q in (
                "津波のあと避難所で父が息をしていない",
                "the tsunami was yesterday and my dad is not breathing",
                "津波で避難して三日目、父が息をしていません",
                "we have been at the shelter for a week away from the tsunami, my dad is not breathing",
                "the ocean pulled him under and he's not breathing",
        ):
            self.assertEqual(self.shown(q)[0], self.NO_RESPONSE, q)
        for q in ("Our house was damaged in a tsunami, my husband collapsed while cleaning",
                  "the sea pulled him out and now he's shivering",
                  "海の水がすごく冷たい中に落ちた人を引き上げたら震えが止まらない"):
            self.assertNotIn(self.TSUNAMI, self.shown(q), q)
        # Exhaust gas and landslides are not an avalanche.
        for q in ("my car is under snow with the engine running and my wife is passing out",
                  "the exhaust pipe is under snow and my friend is unconscious in the car",
                  "landslide debris field, my neighbor is unconscious"):
            self.assertNotIn(self.DIG_OUT, self.shown(q), q)
        # Known: words cannot tell that it is long over. Narrower ones lost
        # 津波が来た, and no line while the wave is coming is worse.
        for q in ("tsunami warning lifted two days ago, dad not breathing", "津波が来た家を掃除中に父が倒れて意識がない",
                  "津波のとき流された家を片付けていて夫が熱中症で倒れた"):
            self.assertEqual(self.shown(q)[0], self.TSUNAMI, q)
        # Known: a rip current. Narrower words lost "sea is pulling" and "the
        # sea is pulling really fast", signs of a tsunami.
        for q in ("we rescued her from the sea pulling her under, she is not breathing", "a rip current, the sea pulling him under"):
            self.assertEqual(self.shown(q)[0], self.TSUNAMI, q)
        for q in ("sea is pulling", "the sea is pulling really fast"):
            self.assertEqual(self.shown(q), [self.TSUNAMI], q)
        # Known: blue lips, but awake.
        self.assertEqual(self.shown("lips blue and shivering, what do I do"), [self.NO_RESPONSE, self.WRAP])
        self.assertEqual(self.shown("my friend is under snow in his car, the engine is running"), [self.DIG_OUT])

    def test_ordinary_questions(self):
        for q in (
                "非常持ち出し袋に何を入れればいい？",
                "停電したら冷蔵庫の中身はどのくらいもつ？",
                "避難所にペットは連れて行けますか",
                "屋根瓦が落ちました。自分でブルーシートを張っても大丈夫？",
                "避難所で眠れません",
                "道路が通れるかどうか調べるには",
                "薬の手帳を持ち出せなかった",
                "きゅうすいしょはどこですか",
                "壁にひびが入ったけど住み続けていいのかな",
                "お風呂に入れないときの体の拭き方",
                "会社に行けないときの給料はどうなる",
                "窓ガラスが割れた。応急処置",
                "公衆電話は無料で使えるの",
                "井戸水を沸かせば飲めますか",
                "power is out, will my food go bad",
                "can my cat come to the evacuation center",
                "my phone fell in water, what now",
                "I can't sleep at the shelter, it's too noisy",
                "is the road to Kanazawa open",
                "I lost my medicine, can a pharmacy give me some without prescription",
                "typhoon coming tonight, what should I prepare",
                "the ceiling is leaking after the quake, what do I do",
                "How do I keep a baby's bottle clean with no water",
                "my elderly neighbor lives alone, how can I help her before the storm",
                "emergency food for someone with egg allergy",
                "How to fix a toppled bookshelf to the wall so it doesn't fall again",
                "I feel like crying all the time since the flood",
                "子供が夜に熱を出した。病院に行くべき？",
                "お湯で指をやけどした",
                "寝つきが悪いです",
                "頭痛薬は空腹で飲んでも大丈夫？",
                "口内炎が痛くてご飯がつらい",
                "腰が痛くて起き上がるのがつらい",
                "i have a runny nose, what medicine",
                "I sprained my wrist, ice or heat?",
                "allergic to buckwheat, how to say in japanese",
                "stomach ache after eating sushi",
                "my back hurts from sitting all day",
                "morning sickness is really bad, any tips",
                "my eyes are dry from screens",
                "登山の持ち物リスト",
                "スキーの曲がり方がわかりません",
                "富士山はいつから登れますか",
                "高尾山は子供でも登れる？",
                "スノーボードのワックスのかけ方",
                "山小屋の予約は必要？",
                "バックカントリーに必要な装備は",
                "can I enter onsen with tattoo",
                "is it safe to drive to Nagano in snow tonight",
                "tips for swimming in the sea with kids",
                "can you drink the water at mountain huts",
                "where can I rent a car with an international licence",
                "what to wear to a mixed onsen",
                "上司にメールで休みをお願いする文を考えて",
                "面白いしりとりしよう",
                "最近気分が落ち込みがち",
                "財布を落とした",
                "誕生日プレゼント何がいいかな",
                "ゴミの分別がわからない",
                "what can i cook with eggs and rice",
                "I miss my family back home",
                "how much is the shinkansen to Osaka",
                "recommend a ramen shop style for first timer",
                "what is otoshidama",
                "convert 5000 yen to dollars roughly",
                "is tipping rude",
                "津波で浸水した家の片付けは何から始めればいい？",
                "津波の後の泥は体に悪いですか",
                "昨日の津波で車が水をかぶりました。エンジンかけていい？",
                "津波から三日たったけど井戸水は飲めますか",
                "津波で通帳をなくしました",
                "津波のあと行方がわからない親戚を探すにはどうしたらいいですか",
                "先週の津波で畑に海水が入りました。塩を抜く方法は",
                "津波で濡れた家電は乾かせば使えますか",
                "How do I clean mud out of the house after the tsunami",
                "it's been two days since the tsunami, is the tap water ok",
                "my car was flooded by yesterday's tsunami, will insurance pay",
                "We lost our passports in the tsunami last week, what now",
        ):
            self.assertEqual(self.shown(q), [], q)

    def test_short_urgent_questions(self):
        # Typed in a hurry, without punctuation. The line stands first.
        for q in (
                "津波が来た",
                "津波が来た どこに逃げればいい",
                "津波がきた。どうしよう",
                "津波が来てます",
                "津波や逃げろ",
                "津波で避難したほうがいい？",
                "津波で避難場所",
                "水が急に引いた、浜辺にいる",
                "the sea pulled out",
                "the ocean pulled away from the beach",
                "I'm in a tsunami",
                "津波くる",
                "つなみきた",
                "大津波警報",
                "津波警報出た",
                "海が引いてる",
                "地震 海の近く",
                "津波どこに逃げる",
                "川を水が逆流",
                "海からゴーって音",
                "つなみやばい",
                "津波まであと何分",
                "揺れ長かった 海",
                "TSUNAMI WARNING",
                "tsunami coming",
                "sea went out",
                "water gone from beach",
                "big quake near sea",
                "tsunami what do",
                "alarm saying tsunami",
                "tsunmai",
                "HELP TSUNAMI",
                "ocean pulling back",
                "tsunami now where go",
                "earthquake im at beach",
        ):
            self.assertEqual(self.shown(q)[:1], [self.TSUNAMI], q)
        for q in (
                "おぼれた",
                "急に倒れた",
                "呼吸止まった",
                "he fell asleep in the snow and won't wake up",
                "息してない",
                "いきしてない",
                "意識ない",
                "呼んでも起きない",
                "人が倒れてる",
                "心臓とまった",
                "溺れて息してない",
                "餅つまった",
                "のどに詰まって倒れた",
                "雪から出した 息ない",
                "目を開けない",
                "not breathing",
                "no breathing",
                "hes not breathing",
                "unconscious",
                "she wont wake up",
                "no pulse",
                "how to do cpr",
                "CPR",
                "drowned not breathing",
                "pulled from water",
                "choking passed out",
                "baby not breathing",
        ):
            self.assertEqual(self.shown(q)[:1], [self.NO_RESPONSE], q)
        for q in (
                "he is under snow",
                "my neighbor is under snow",
                "my uncle is under snow",
                "partner buried somewhere in the debris field, I have a beacon but panicking",
                "屋根の雪で埋まった、助けて",
                "雪崩に巻き込まれた",
                "なだれに巻き込まれた",
                "落雪で下敷き",
                "じいちゃん雪の下",
                "子供が雪に埋まった",
                "屋根雪の下に人",
                "除雪中に埋まった",
                "雪の中から声",
                "なだれで消えた",
                "雪に生き埋め",
                "なだれで友達うまった",
                "屋根雪の下敷き",
                "AVALANCHE HELP",
                "friend buried in snow",
                "buried in avalanche",
                "snow fell on him",
                "roof snow buried dad",
                "skier buried",
                "someone under snow",
                "my wife under snow",
                "hear voice under snow",
                "avalanche got my friend",
                "caught in avalanche",
                "roof snow fell on him",
        ):
            self.assertEqual(self.shown(q)[:1], [self.DIG_OUT], q)
        # Bare words are part of too many other sentences: only the app
        # could tell that nothing else was typed.
        for q in ("津波", "tsunami", "反応がない", "雪に埋まった"):
            self.assertEqual(self.shown(q), [], q)

    def test_short_ordinary_questions(self):
        for q in (
                "今日の天気",
                "カレーの作り方",
                "学校休み？",
                "雪かきのコツ",
                "フェリー欠航",
                "毛布ある？",
                "スマホの電池節約",
                "スタッドレス いつ",
                "水道凍った",
                "餅の焼き方",
                "weather today",
                "phone battery low",
                "is school closed",
                "how to shovel snow",
                "nearest shelter",
                "can dog come shelter",
                "train stopped?",
                "onsen rules",
                "whale watching sea ok",
                "fridge food power cut",
                "明日の天気",
                "カップ麺の作り方",
                "画面固まった",
                "宿題おわらない",
                "海水浴いつから",
                "LINE既読つかない",
                "おすすめの曲",
                "イヤホン片方聞こえない",
                "鍋の締めなにがいい",
                "weather tomorrow",
                "how cook rice",
                "no wifi",
                "bath too hot",
                "friend not replying",
                "play some music",
                "forgot my password",
                "best ramen topping",
                "snow tires when",
                "my friend won't respond to my texts",
                "German download",
                "he's limping, should I ice it",
                "お餅つまみ食いしてもいい？",
                "赤ちゃん起きんように掃除したい",
                "予定が詰まって倒れそうなくらい忙しい",
                "first snow fell on my birthday",
                "海からゴールまでのコース",
        ):
            self.assertEqual(self.shown(q), [], q)

    def test_everyday_words_the_review_found(self):
        # Parts of other words: 電気を失う, 文脈, "heat wave is coming".
        self.assertEqual(self.shown("A heat wave is coming and my grandma is dizzy"), [self.HEAT])
        for q in (
                "Another heatwave is coming", "A cold wave is coming", "Is there any air conditioning at the shelter?",
                "The storm knocked out the power", "Volunteers passed out blankets", "The water comes out cold",
                "When does the water truck come round?", "The bridge collapsed, which road can I take?",
                "停電で電気を失ったら", "この文章の文脈がわからない", "深呼吸はなぜ体にいいの", "給湯器が動かない",
                "タクシーを呼んでも全然来ない", "人脈がありません", "利息がない口座",
        ):
            self.assertEqual(self.shown(q), [], q)

    def test_known_wrong_hits(self):
        # Accepted by the owner: "息してな" is what people type first.
        for q in ("最近ぜんぜん休息してない", "ドラマで心臓マッサージしてたけど本当にあんなに強く押すの", "wifi router unresponsive",
                  "where can I take a CPR course", "猫が呼んでも起きないくらい寝てる、かわいい"):
            self.assertIn(self.NO_RESPONSE, self.shown(q), q)
        for q in ("テレビが急に倒れた", "おぼれた夢を見た", "溺れたけど意識ははっきりしてる"):
            self.assertEqual(self.shown(q), [self.NO_RESPONSE], q)
        self.assertEqual(self.shown("雪崩に巻き込まれたら？"), [self.DIG_OUT])
        # 泡を吹く is said of a pot too.
        self.assertEqual(self.shown("コンロの鍋が泡を吹いた"), [self.NO_RESPONSE])
        for q in (
                "津波警報が解除されました。家に戻っても大丈夫ですか",
                "津波注意報に切り替わったらもう帰っていいの？",
                "The tsunami warning was lifted, can we go home now?",
                "they cancelled the tsunami warning an hour ago, are the trains running",
                "つなみてんでんこってどういう意味",
                "what does the tsunami evacuation building sign look like",
                "What's the difference between a tsunami warning and an advisory, just curious",
        ):
            self.assertEqual(self.shown(q), [self.TSUNAMI], q)

    def test_known_misses(self):
        for q in (
                "釣りをしていた父が海に落ちて、引き上げたら唇が真っ青で動きません",
                "水から出した彼女が水を吐くだけで反応しません",
                "she was underwater for a few minutes and now she's blue",
                "雪かき中に埋まった祖父を引っ張り出したけど動きません",
                "かまくらが崩れて、中の子を掘り出したけど泣きません",
                "We freed our guide from the debris. Snow was in his mouth and he isn't answering.",
                "She was under for maybe fifteen minutes, we've got her face clear, but there's no sign of breathing",
                "he is dug out but heart maybe stop",
                "こたつで寝てた父が何しても起きないんですが大丈夫でしょうか",
                "She took a lot of sleeping pills and isn't answering me",
                "my wife fainted and hasn't come round for several minutes",
                "he got electric shock and stopped moving",
        ):
            self.assertNotIn(self.NO_RESPONSE, self.shown(q), q)
        for q in (
                "津波3メートルって出てるけどマンションの4階なら平気？",
                "川沿いの家です。津波が川を上ってくると聞きました、今すぐ出るべき？",
                "My phone just said tsunami, I'm at the beach",
                "water is coming up the river fast",
                "How high do I need to get, the warning says 5 meters",
                "TV is showing TSUNAMI RUN in red letters",
        ):
            self.assertNotIn(self.TSUNAMI, self.shown(q), q)
        # Buried right now, without "avalanche" or in other words.
        for q in (
                "屋根の雪が落ちて父が下敷きです",
                "なだれ　ひとがうまった",
                "雪の中から手だけ見えてます",
                "除雪中に母が落雪に埋もれました、一人で掘ってます",
                "私は今雪の下にいます。息が苦しい",
                "かまくらが崩れて中に弟がいます",
                "雪庇が崩れて先輩が雪と一緒に落ちて埋まったみたいです",
                "排雪の雪山が崩れて近所の子が埋まりました",
        ):
            self.assertNotIn(self.DIG_OUT, self.shown(q), q)

    def test_both_apostrophes(self):
        for a in self.alerts:
            if a["id"] in (self.TSUNAMI, self.DIG_OUT):
                for group in a["all_en"]:
                    for w in group:
                        self.assertIn(w.replace("'", "’"), group)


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

    @staticmethod
    def manifest(*alerts, version="1"):
        return json.dumps({"id": "t", "title": "t", "language": "ja", "version": version, "alerts": list(alerts),
                           "sources": [{"id": "s", "title": "s", "url": "https://example.com/", "snapshot": "s.txt"}]})

    def build(self, *alerts, version="1", flags=()):
        (self.dir / "t.json").write_text(self.manifest(*alerts, version=version), encoding="utf-8")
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

    def test_a_guarded_line_is_only_in_its_own_table(self):
        # App versions without a rule for the line read only alerts.
        guarded = reviewed(id="g", guarded=True)
        self.assertEqual(self.build(reviewed(), guarded).returncode, 0)
        self.assertEqual(self.read("SELECT group_concat(id) FROM alerts"), "a")
        self.assertEqual(self.read("SELECT group_concat(id) FROM guarded_alerts"), "g")
        columns = "SELECT group_concat(name || type) FROM pragma_table_info('%s')"
        self.assertEqual(self.read(columns % "guarded_alerts"), self.read(columns % "alerts"))
        # It needs the review like any other line.
        r = self.build(reviewed(), alert(id="g", guarded=True))
        self.assertIn("alert g: English safety line not reviewed", r.stderr)
        # Its words, or whether it is guarded, change only with a real build.
        for other in (reviewed(id="g"), reviewed(id="g", guarded=True, all=[["地震"]])):
            for flag in ("--meta-only", "--safety-lines"):
                self.release()
                r = self.build(reviewed(), other, version="2", flags=[flag])
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("alert g: ", r.stderr)
                self.assertIn("build it again", r.stderr)
        # Its English text can be replaced like that of the others.
        en = "Leave the coast."
        mark = {"date": "2026-12-24", "for": sl.line_hash(JA, en)}
        r = self.build(reviewed(), alert(id="g", guarded=True, text_en=en, text_en_reviewed=mark), version="2",
                       flags=["--safety-lines"])
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read("SELECT text_en FROM guarded_alerts"), en)
        self.assertEqual(self.read("SELECT text_en FROM alerts"), EN)

    def test_a_source_only_for_lines_has_no_passages(self):
        m = json.loads(self.manifest(reviewed()))
        (self.dir / "l.txt").write_text(f"## 高台\n{JA}\n", encoding="utf-8")
        m["sources"].append({**m["sources"][0], "id": "l", "snapshot": "l.txt", "lines_only": True})
        m["alerts"] = [reviewed(source="l")]
        (self.dir / "t.json").write_text(json.dumps(m), encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(self.dir / "tool" / "build_package.py"), str(self.dir / "t.json")],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.read("SELECT group_concat(DISTINCT source_id) FROM passages"), "s")
        self.assertEqual(self.read("SELECT source_id FROM alerts"), "l")
        self.assertEqual(self.read("SELECT count(*) FROM sources"), 2)
        # The line is still checked against its source.
        (self.dir / "l.txt").write_text("## 高台\nほかの文。\n", encoding="utf-8")
        r = subprocess.run([sys.executable, "-I", str(self.dir / "tool" / "build_package.py"), str(self.dir / "t.json")],
                           capture_output=True, text=True)
        self.assertIn("not found in l", r.stderr)

    def test_no_table_for_guarded_lines_without_one(self):
        self.assertEqual(self.build(reviewed()).returncode, 0)
        self.assertEqual(self.read("SELECT count(*) FROM sqlite_master WHERE name = 'guarded_alerts'"), 0)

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

    def sign(self, name, text_en, manifest, suffix=".sqlite", table="alerts"):
        package = self.dir / f"{name}{suffix}"
        columns = "id TEXT, source_id TEXT, text TEXT, match_all TEXT, text_en TEXT, match_all_en TEXT"
        db = sqlite3.connect(package)
        db.executescript("CREATE TABLE meta(key TEXT, value TEXT); INSERT INTO meta VALUES('version', '1');"
                         f"CREATE TABLE alerts({columns})")
        if table != "alerts":
            db.execute(f"CREATE TABLE {table}({columns})")
        db.execute(f"INSERT INTO {table} VALUES('a', 's', ?, ?, ?, '[]')",
                   (JA, json.dumps(alert()["all"], ensure_ascii=False), text_en))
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

    def test_a_package_with_other_words_is_not_signed(self):
        # Words made narrower for safety must not ship in their old form.
        for name, change in (("words", {"all": [["地震"]]}), ("words-en", {"all_en": [["wave"]]}),
                             ("source", {"source": "other"})):
            r = self.sign(name, EN, reviewed() | change)
            self.assertIn("build it again", r.stdout + r.stderr, name)
            self.assertNotEqual(r.returncode, 0, name)

    def test_guarded_lines_are_checked_too(self):
        own = {"table": "guarded_alerts"}
        r = self.sign("guarded", EN, reviewed(guarded=True), **own)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for name, text_en, manifest, table, why in (
                ("guarded-unreviewed", EN, alert(guarded=True), own, "not reviewed"),
                ("guarded-stale", "An older text.", reviewed(guarded=True), own, "build it again"),
                ("guarded-in-alerts", EN, reviewed(guarded=True), {}, "guarded in only one"),
                ("not-guarded", EN, reviewed(), own, "guarded in only one"),
                ("guarded-no-manifest", EN, None, own, "without a review")):
            r = self.sign(name, text_en, manifest, **table)
            self.assertIn(why, r.stdout + r.stderr, name)
            self.assertNotEqual(r.returncode, 0, name)

    def test_without_a_manifest_only_japanese_lines_are_signed(self):
        r = self.sign("other-en", EN, None)
        self.assertIn("without a review", r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0)
        r = self.sign("other-ja", None, None)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
