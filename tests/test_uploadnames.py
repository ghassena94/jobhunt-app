"""T69 — the names a recruiter expects on the two PDFs. Pure."""
import re

import pytest

from jobhunt.uploadnames import company_part, header_name, name_part, upload_names

SAFE = re.compile(r"^[A-Za-z0-9]+(?:_[A-Za-z0-9]+)*\.pdf$")


def test_last_name_first_then_the_kind_then_the_company():
    names = upload_names("Ghassen Aicha", "Siemens AG", "de")
    assert names.cv == "Aicha_Ghassen_CV_Siemens.pdf"
    assert names.letter == "Aicha_Ghassen_Anschreiben_Siemens.pdf"
    assert upload_names("Ghassen Aicha", "Siemens AG", "en").letter == "Aicha_Ghassen_Cover_Letter_Siemens.pdf"
    assert upload_names("Ghassen Aicha", "Siemens AG", "en").cv == "Aicha_Ghassen_CV_Siemens.pdf"


def test_the_name_is_the_one_of_the_cv_header_not_a_constant():
    assert header_name(r"\name{\Large GHASSEN AICHA}" "\n\\address{x}") == "Ghassen Aicha"
    assert header_name(r"\name{Alex Example}") == "Alex Example"
    assert header_name(r"\name{\textbf{Anna-Lena} Müller}") == "Anna-Lena Müller"
    assert header_name("no header") == ""
    assert upload_names(header_name(r"\name{\Large ALEX EXAMPLE}"), "Acme", "en").cv == "Example_Alex_CV_Acme.pdf"


def test_names_with_several_first_names_particles_and_umlauts():
    assert name_part("Anna Maria Müller") == "Mueller_Anna_Maria"
    assert name_part("Ludwig van Beethoven") == "van_Beethoven_Ludwig"
    assert name_part("Ursula von der Leyen") == "von_der_Leyen_Ursula"
    assert name_part("Anna-Lena Weiß") == "Weiss_Anna_Lena"
    assert name_part("Cher") == "Cher"
    assert name_part("José Ñandú") == "Nandu_Jose"
    assert name_part("") == "" and name_part("  ") == ""


def test_company_without_its_legal_form_and_with_umlauts_written_out():
    assert company_part("Müller & Söhne GmbH") == "Mueller_Soehne"
    assert company_part("Siemens Healthineers AG") == "Siemens_Healthineers"
    assert company_part("Initech GmbH & Co. KG") == "Initech"
    assert company_part("Verein für Daten e.V.") == "Verein_fuer_Daten"
    assert company_part("Acme Inc.") == "Acme" and company_part("Wingtip Ltd") == "Wingtip"
    assert company_part("AG") == "AG"                               # nothing but a legal form: it is the name
    assert company_part("SAP SE") == "SAP"
    assert company_part("Deutsche Gesellschaft für Internationale Zusammenarbeit (GIZ) GmbH") == \
        "Deutsche_Gesellschaft_fuer"                                 # at most 40 characters, cut at a word


@pytest.mark.parametrize("hostile", ["../../etc/passwd", "a/b\\c", ".hidden", "-rf", "con\nsole", "x\x00y", "..", "", "   ",
                                     "a" * 300, "日本語", "$(rm -rf ~)", "%s%n", "C:\\Windows", "name.pdf.exe", "~", "*?<>|\":"])
def test_no_input_makes_a_path_or_an_empty_part(hostile):
    for names in (upload_names(hostile, hostile, "de"), upload_names("Ghassen Aicha", hostile, "en"),
                  upload_names(hostile, "Siemens", "de")):
        for name in (names.cv, names.letter):
            assert SAFE.match(name), name
            assert len(name) <= 120
            assert "__" not in name and not name.startswith(("_", ".", "-"))


def test_missing_name_or_company_leaves_the_part_out():
    assert upload_names("", "Siemens AG", "de").cv == "CV_Siemens.pdf"
    assert upload_names("", "Siemens AG", "de").letter == "Anschreiben_Siemens.pdf"
    assert upload_names("Ghassen Aicha", "", "en").letter == "Aicha_Ghassen_Cover_Letter.pdf"
    assert upload_names("", "", "en").cv == "CV.pdf"
    assert upload_names("Ghassen Aicha", "Siemens", "fr").letter == "Aicha_Ghassen_Cover_Letter_Siemens.pdf"   # unknown → English
