"""Independent review 3 — "an older name of the same file is removed" removed other files.

`is_upload_name` took every `…_CV_….pdf` for an older name of the CV: the letter of a company with "CV" in
its name (`Example_Alex_Cover_Letter_CV_Library.pdf`) and a PDF the user had put into the folder
(`My_CV_old.pdf`, `CV_English.pdf`) were deleted by the next Save of the CV."""
import pytest

from jobhunt.uploadnames import replaces, upload_names
from tests.conftest import make_client, make_deps
from tests.test_api_cv import make_cv
from tests.test_api_leads import lead_of
from tests.test_applications import FOLDER, MUELLER


def test_only_the_same_candidates_file_of_the_same_kind_is_an_older_name():
    names = upload_names("Alex Example", "CV-Library Ltd", "en")
    assert names.cv == "Example_Alex_CV_CV_Library.pdf" and names.letter == "Example_Alex_Cover_Letter_CV_Library.pdf"
    assert not replaces(names.cv, names.letter, "cv") and not replaces(names.letter, names.cv, "letter")
    assert replaces(names.cv, "Example_Alex_CV_Old_Name.pdf", "cv") and replaces(names.cv, "Example_Alex_CV.pdf", "cv")
    assert replaces(names.letter, "Example_Alex_Anschreiben_CV_Library.pdf", "letter")
    for other in ("My_CV_old.pdf", "CV_English.pdf", "Smith_Jo_CV_CV_Library.pdf", "cv.pdf", "Example_Alex_CVX.pdf",
                  "Example_Alex_CV_x.tex", "../Example_Alex_CV_x.pdf", names.cv):
        assert not replaces(names.cv, other, "cv"), other
    assert not replaces(names.letter, "Anschreiben_Entwurf.pdf", "letter")
    german = upload_names("Alex Example", "Anschreiben AG", "de")
    assert not replaces(german.letter, german.cv, "letter") and not replaces(german.cv, german.letter, "cv")


def test_saving_the_cv_again_keeps_the_letter_and_the_users_own_files(client, deps):
    lead = lead_of(client, MUELLER)
    version = make_cv(client, lead["id"], category="hybrid")
    assert client.post(f"/api/cv-versions/{version['id']}/save").status_code == 200
    folder = deps.paths.cv_repo / "application_cvs" / FOLDER
    for name in ("My_CV_old.pdf", "CV_English.pdf", "Example_Alex_Cover_Letter_CV_Partners.pdf", "Zeugnis_Anschreiben_alt.pdf"):
        (folder / name).write_bytes(b"%PDF-1.4 mine")
    (folder / "Example_Alex_CV_Former_Name.pdf").write_bytes(b"%PDF-1.4 the app's, under an older company name")
    assert client.post(f"/api/cv-versions/{version['id']}/save").status_code == 200
    left = {p.name for p in folder.iterdir()}
    assert {"My_CV_old.pdf", "CV_English.pdf", "Example_Alex_Cover_Letter_CV_Partners.pdf", "Zeugnis_Anschreiben_alt.pdf",
            "Example_Alex_CV_Mueller_Soehne.pdf"} <= left
    assert "Example_Alex_CV_Former_Name.pdf" not in left
