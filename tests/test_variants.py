"""Which Bank bullets make the same point: detected (`words.same_point`), shown in Settings,
and overruled by markers in master_cv.tex. Pure for the profile, over HTTP for the health route."""
import pytest

from jobhunt.profile import ProfileError, load_profile, variant_groups
from jobhunt.prompts import bank_json
from tests.conftest import bank_id
from tests.helpers import ACME, BSC, INITECH

MIGRATION = "Supported the migration from **Odoo 16 to Odoo 18**"
MIGRATED = "Migrated and standardized ERP systems"
COURSEWORK_ALT = r"\item Advanced coursework in \textbf{Distributed Systems, Cloud Computing, Functional Programming, Data Science}."
MIGRATED_ITEM = r"\item Migrated and standardized ERP systems, enabling seamless integration across departments."


def edit_bank(cv_repo, old: str, new: str) -> None:
    path = cv_repo / "master_cv.tex"
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new), encoding="utf-8")


def groups(profile) -> list[tuple[str, list[str], str]]:
    return [(g["entry_id"], [t[:12] for t in g["texts"]], g["source"]) for g in variant_groups(profile)]


def test_fixture_bank_shows_its_three_detected_groups(cv_repo):
    profile = load_profile(cv_repo, "technical")
    assert groups(profile) == [
        (BSC, ["Coursework: ", "Advanced cou"], "detected"),
        (ACME, ["Fixed produc", "Fixed produc"], "detected"),
        (INITECH, ["Automated wo", "Implemented "], "detected"),
    ]
    assert variant_groups(profile)[0]["ids"] == [bank_id(profile, BSC, "Coursework:"), bank_id(profile, BSC, "Advanced coursework")]


def test_marked_pair_is_a_variant_although_the_words_differ(cv_repo):
    assert load_profile(cv_repo, "technical").same_point(
        bank_id(load_profile(cv_repo, "technical"), INITECH, MIGRATION),
        bank_id(load_profile(cv_repo, "technical"), INITECH, MIGRATED)) is False
    edit_bank(cv_repo, MIGRATED_ITEM, MIGRATED_ITEM + "\n% variant-of: Supported the migration from Odoo 16")
    profile = load_profile(cv_repo, "technical")
    first, second = bank_id(profile, INITECH, MIGRATION), bank_id(profile, INITECH, MIGRATED)
    assert profile.same_point(first, second) is True and profile.same_point(second, first) is True
    assert (INITECH, ["Supported th", "Migrated and"], "marked") in groups(profile)
    assert len(groups(profile)) == 4

    bank = {b["id"]: b for e in bank_json(profile)["entries"] for b in e["bullets"]}
    assert bank[second]["variant_of"] == [first] and second in bank[first]["variant_of"]      # the AI is told


def test_look_alike_can_be_declared_distinct(cv_repo):
    edit_bank(cv_repo, COURSEWORK_ALT, COURSEWORK_ALT + "\n% not-a-variant")
    profile = load_profile(cv_repo, "technical")
    base, alternative = bank_id(profile, BSC, "Coursework:"), bank_id(profile, BSC, "Advanced coursework")
    assert profile.same_point(base, alternative) is False
    assert [g[0] for g in groups(profile)] == [ACME, INITECH]


def test_not_a_variant_can_name_the_one_bullet_it_is_distinct_from(cv_repo):
    edit_bank(cv_repo, COURSEWORK_ALT, COURSEWORK_ALT + "\n% not-a-variant: Coursework: Distributed Systems")
    profile = load_profile(cv_repo, "technical")
    assert profile.same_point(bank_id(profile, BSC, "Coursework:"), bank_id(profile, BSC, "Advanced coursework")) is False


@pytest.mark.parametrize("marker, reason", [
    ("% variant-of: No bullet starts like this", "no other bullet of this entry starts with"),
    ("% variant-of:", "needs the first words"),
    ("% variant-of: Migrated and standardized", "no other bullet of this entry starts with"),       # itself
])
def test_marker_that_points_nowhere_is_an_error_with_file_and_line(cv_repo, marker, reason):
    edit_bank(cv_repo, MIGRATED_ITEM, MIGRATED_ITEM + "\n" + marker)
    with pytest.raises(ProfileError) as error:
        load_profile(cv_repo, "technical")
    assert reason in error.value.reason and error.value.line > 0 and error.value.file.endswith("master_cv.tex")


def test_other_comments_in_an_entry_are_still_ignored(cv_repo):
    edit_bank(cv_repo, MIGRATED_ITEM, MIGRATED_ITEM + "\n% TODO: quantify this\n% variant of nothing, just a note")
    assert len(groups(load_profile(cv_repo, "technical"))) == 3


def test_settings_health_lists_the_groups_per_category(client, cv_repo):
    edit_bank(cv_repo, MIGRATED_ITEM, MIGRATED_ITEM + "\n% variant-of: Supported the migration")
    technical = client.get("/api/settings/health").json()["profiles"][0]
    assert [(g["entry"], g["source"], len(g["texts"])) for g in technical["variant_groups"]] == [
        ("Example University · B.Sc. Computer Science", "detected", 2),
        ("Working Student Engineering Support · Acme Motors", "detected", 2),
        ("Working Student: Technical Project Manager · Initech GmbH", "marked", 2),
        ("Working Student: Technical Project Manager · Initech GmbH", "detected", 2),
    ]
    assert technical["variant_groups"][2]["texts"][1].startswith("Migrated and standardized ERP systems")
