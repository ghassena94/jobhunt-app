"""Where a sentence of a posting ends (`posting.sentences`): abbreviations, ordinals and single capitals end none;
long texts are split in linear time. Pure."""
import time

from jobhunt.posting.sentences import sentences, spans

# ---- where a sentence of a posting ends ----------------------------------------------------------------------------

def test_an_abbreviation_or_an_ordinal_ends_no_sentence():
    from jobhunt.posting.sentences import sentences
    assert sentences("Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur) und ggf. ein Anschreiben. Wir melden uns bzw. rufen an!") == [
        "Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur) und ggf. ein Anschreiben.", "Wir melden uns bzw. rufen an!"]
    assert sentences("Start zum 1. März 2027, ca. 20 Std. pro Woche, d.h. zwei Tage. Ref. Nr. 12 bitte angeben.") == [
        "Start zum 1. März 2027, ca. 20 Std. pro Woche, d.h. zwei Tage.", "Ref. Nr. 12 bitte angeben."]
    assert sentences("Send your CV, e.g. as a PDF, i.e. one file. We use Python, SQL etc. Dr. Weber answers questions.") == [
        "Send your CV, e.g. as a PDF, i.e. one file.", "We use Python, SQL etc.", "Dr. Weber answers questions."]
    assert sentences("Tools u. a. Python\numbrochen. Ende\n\nNeuer Absatz ohne Punkt") == ["Tools u. a. Python umbrochen.", "Ende", "Neuer Absatz ohne Punkt"]
    assert sentences("Wir wurden 2019 gegründet. Heute sind wir 40.") == ["Wir wurden 2019 gegründet.", "Heute sind wir 40."]
    assert sentences("") == []


def test_sentence_ends_after_a_single_capital_and_before_a_word_that_begins_like_a_month():
    assert sentences("Führerschein Klasse B. Bitte sende uns deinen Lebenslauf.") == ["Führerschein Klasse B.", "Bitte sende uns deinen Lebenslauf."]
    assert sentences("Wir sind ein Team von 12. Marketing ist unser Fach.") == ["Wir sind ein Team von 12.", "Marketing ist unser Fach."]
    assert sentences("z. B. Python. Dr. J. Weber kommt am 3. März.") == ["z. B. Python.", "Dr. J. Weber kommt am 3. März."]


def test_sentences_of_a_long_text_in_linear_time():
    started = time.perf_counter()
    assert len(spans("a. " * 60_000)) > 0
    assert time.perf_counter() - started < 2.0
