"""The documents a posting asks for (`posting.documents.required_documents`): needed, optional, for later or not
needed, each word belonging to the document it stands with. Pure."""
import pytest

from jobhunt.posting.documents import required_documents

# ---- needed, optional, for later or not needed ---------------------------------------------------------------------

def documents(text):
    from jobhunt.posting.documents import required_documents
    return {d["key"]: d["status"] for d in required_documents(text)}


@pytest.mark.parametrize("text, status", [
    ("Bitte sende uns deinen Lebenslauf, Zeugnisse (z.B. Abitur, Bachelor) und ggf. ein Anschreiben.",
     {"cv": "needed", "certificates": "needed", "cover_letter": "optional"}),
    ("Unterlagen: Lebenslauf, Anschreiben (optional), Notenspiegel.", {"cv": "needed", "cover_letter": "optional", "transcript": "needed"}),
    ("Please send your CV and, if available, references.", {"cv": "needed", "references": "optional"}),
    ("Please apply with your CV and work samples if available.", {"cv": "needed", "portfolio": "optional"}),
    ("Lebenslauf genügt. Anschreiben und Zeugnisse sind keine Pflicht.", {"cv": "needed", "cover_letter": "optional", "certificates": "optional"}),
    ("Send us your CV. A cover letter is nice to have.", {"cv": "needed", "cover_letter": "optional"}),
    ("Ein Motivationsschreiben ist freiwillig, der Lebenslauf nicht.", {"cover_letter": "optional", "cv": "needed"}),
    ("Bewirb dich mit Lebenslauf. Die Immatrikulationsbescheinigung reicht später.", {"cv": "needed", "enrolment": "later"}),
    ("Please send your CV; the certificate of enrolment can be handed in later.", {"cv": "needed", "enrolment": "later"}),
    ("Deine Immatrikulationsbescheinigung kannst du gerne nachreichen, den Lebenslauf brauchen wir jetzt.", {"enrolment": "later", "cv": "needed"}),
    ("Ein Anschreiben ist nicht nötig, dein CV reicht.", {"cover_letter": "not_needed", "cv": "needed"}),
    ("Sende uns deinen Lebenslauf (gerne auch ohne Anschreiben).", {"cv": "needed", "cover_letter": "not_needed"}),
])
def test_a_document_is_needed_optional_for_later_or_not_needed(text, status):
    assert documents(text) == status


def test_only_a_needed_document_counts_as_needed_and_the_label_says_the_rest(client):
    from jobhunt.posting.documents import required_documents
    rows = {d["key"]: d for d in required_documents("Lebenslauf, Anschreiben (optional). Die Immatrikulationsbescheinigung reicht später. Kein Foto, keine Referenzen.")}
    assert [(k, d["needed"]) for k, d in rows.items()] == [("cv", True), ("cover_letter", False), ("enrolment", False)]
    assert rows["cover_letter"]["label"] == "Cover letter (Anschreiben) — optional"
    assert rows["enrolment"]["label"] == "Certificate of enrolment (Immatrikulationsbescheinigung) — can be handed in later"


@pytest.mark.parametrize("text, needed", [
    ("Ein Anschreiben ist nicht nötig, dein CV reicht.", {"cv": True, "cover_letter": False}),
    ("A cover letter is not required but a CV is.", {"cv": True, "cover_letter": False}),
    ("Anschreiben nicht vergessen! Ohne Lebenslauf geht es nicht.", {"cv": True, "cover_letter": True}),
    ("We do not require a cover letter.", {"cover_letter": False}),
    ("Wir verzichten bewusst auf Anschreiben und Zeugnisse.", {"cover_letter": False, "certificates": False}),
    ("Sende uns dein Anschreiben und kein Foto.", {"cover_letter": True}),
])
def test_what_is_not_needed(text, needed):
    assert {d["key"]: d["needed"] for d in required_documents(text)} == needed


@pytest.mark.parametrize("text, status", [
    ("Bitte sende uns deinen Lebenslauf plus Zeugnisse.", {"cv": "needed", "certificates": "needed"}),
    ("Please send your CV plus a cover letter.", {"cv": "needed", "cover_letter": "needed"}),
    ("Bitte sende deinen Lebenslauf (optional mit Foto) und ein Anschreiben.", {"cv": "needed", "cover_letter": "needed"}),
    ("Schick uns deinen Lebenslauf, später lernen wir uns im Gespräch kennen.", {"cv": "needed"}),
    ("Please send your CV, later we will invite you to a call.", {"cv": "needed"}),
    ("We will later review your CV and get back to you.", {"cv": "needed"}),
    ("Dein Lebenslauf kann auch später aktualisiert werden.", {"cv": "needed"}),
    ("Das Anschreiben ist bei uns kein Muss.", {"cover_letter": "optional"}),
    ("A cover letter is a plus.", {"cover_letter": "optional"}),
    ("Zeugnisse kannst du später nachreichen.", {"certificates": "later"}),
])
def test_optional_and_later_belong_to_the_document(text, status):
    assert {d["key"]: d["status"] for d in required_documents(text)} == status
