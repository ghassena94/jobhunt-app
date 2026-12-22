"""`cv.plaintext` — the tokeniser the Reformulate check reads numbers and words with (ported from the tests of the
fact check, which used the same functions)."""
import pytest

from jobhunt.cv.plaintext import number_words, numbers, plain, visible, words


@pytest.mark.parametrize("text, found", [
    ("reducing manual effort by ninety percent and saving twenty hours a week", [("ninety", "90"), ("twenty", "20")]),
    ("over five years", [("five", "5")]),
    ("for a dozen teams, doubling throughput", [("dozen", "~dozen"), ("doubling", "~double")]),
    ("for hundreds of users, a tenfold gain", [("hundreds", "~hundreds"), ("tenfold", "~manifold")]),
    ("cutting manual effort in half", [("half", "~half")]),
    ("tickets by ¾", [("¾", "¾")]),
])
def test_english_number_words(text, found):
    assert number_words(text) == found


@pytest.mark.parametrize("text, found", [
    ("zwanzig Mitarbeiter unterstützt", [("zwanzig", "20")]),
    ("Durchsatz verdoppelt", [("verdoppelt", "~double")]),
    ("fünfundzwanzig Abläufe automatisiert", [("fünfundzwanzig", "25")]),
    ("einundzwanzig Berichte", [("einundzwanzig", "21")]),
])
def test_german_number_words(text, found):
    assert number_words(text) == found


def test_one_and_ein_are_articles_not_numbers():
    assert number_words("one team, ein Team") == []


def test_a_number_behind_an_underscore_is_still_a_number():
    assert numbers("reducing manual effort by _90%.") == [("90%", "90", True)]


def test_percent_with_and_without_a_space_is_one_token():
    assert numbers("by **50 %** and 50%") == [("50%", "50", True), ("50%", "50", True)]


def test_a_version_or_a_word_with_digits_inside_is_not_a_number():
    assert numbers("S3 and Python3") == []


def test_signs_nobody_sees_do_not_split_a_word():
    assert visible("Kuber­netes and Kuber​netes") == "Kubernetes and Kubernetes"
    assert plain("**Ku­bernetes**") == "Kubernetes"
    assert [w for w, _ in words("CI/CD and AI-driven")] == ["CI", "CD", "and", "AI", "driven"]
