"""The people of a posting (`contacts`): who is a contact, which contact a typed name is, and a greeting with the
contact's surname. Pure."""
import pytest

from jobhunt.contacts import extract_contacts, match_contact, surname_greeting

# ---- who is a contact ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, name", [
    ("Ansprechpartnerin: Frau Özlem Yılmaz | Recruiting", "Frau Özlem Yılmaz"),
    ("Kontakt: Jana van der Berg, Recruiterin", "Jana van der Berg"),
    ("Your contact: Łukasz Żółkowski (Talent Acquisition)", "Łukasz Żółkowski"),
    ("Ansprechpartner: Herr von der Heide, Tel. 030 1234", "Herr von der Heide"),
    ("Hiring Manager: María José de la Cruz", "María José de la Cruz"),
    ("Recruiter: Søren Ångström, soren@northwind.example", "Søren Ångström"),
    ("Ansprechpartnerin: Çağla Öztürk-Şahin", "Çağla Öztürk-Şahin"),
])
def test_names_with_other_letters_and_particles(text, name):
    from jobhunt.contacts import extract_contacts
    assert [c["name"] for c in extract_contacts(text) if c["name"]] == [name]


@pytest.mark.parametrize("text", [
    "Contact Us Today! Apply Now", "Kontakt: Berlin Mitte, Friedrichstraße 1", "Kontakt: Deutsche Bahn AG",
    "Get in touch with Machine Learning Operations", "Recruiter Python Developer wanted. Contact Software Engineering Berlin",
])
def test_these_name_nobody(text):
    assert [c["name"] for c in extract_contacts(text) if c["name"]] == []


def test_a_name_with_an_apostrophe_after_a_role():
    assert extract_contacts("Hiring Manager: Sarah O'Connor")[0]["name"] == "Sarah O'Connor"


def test_a_one_word_contact_is_not_everybody_whose_name_ends_in_it():
    assert match_contact("Max Jana", [{"name": "Jana", "email": "jana@x.example"}]) is None
    assert match_contact("Frau Weber", [{"name": "Weber", "email": "w@x.example"}])["email"] == "w@x.example"


# ---- a greeting with the contact's name ----------------------------------------------------------------------------

@pytest.mark.parametrize("greeting, contact, said", [
    ("Sehr geehrte Frau Özlem,", "Frau Özlem Yılmaz", "Sehr geehrte Frau Yılmaz,"),
    ("Sehr geehrte Frau Jana,", "Jana van der Berg", "Sehr geehrte Frau van der Berg,"),
    ("Dear Ms. Jana,", "Jana van der Berg", "Dear Ms. van der Berg,"),
    ("Sehr geehrte Frau Dr. Jana,", "Frau Dr. Jana Weber", "Sehr geehrte Frau Dr. Weber,"),
    ("Sehr geehrte Frau Yılmaz,", "Frau Özlem Yılmaz", "Sehr geehrte Frau Yılmaz,"),
    ("Sehr geehrte Frau Özlem Yılmaz,", "Frau Özlem Yılmaz", "Sehr geehrte Frau Özlem Yılmaz,"),
    ("Liebe Özlem,", "Frau Özlem Yılmaz", "Liebe Özlem,"),                    # du: a first name is how one says it
    ("Sehr geehrte Frau Weber,", "", "Sehr geehrte Frau Weber,"),
])
def test_a_greeting_never_says_frau_and_a_first_name(greeting, contact, said):
    from jobhunt.contacts import surname_greeting
    assert surname_greeting(greeting, [contact]) == said


@pytest.mark.parametrize("greeting, names_", [
    ("Sehr geehrter Herr Martin,", ["Peter Martin", "Martin Schulz"]), ("Dear Mr. Kim,", ["Kim Lee", "Frau Kim"]),
])
def test_a_greeting_with_a_family_name_stays(greeting, names_):
    assert surname_greeting(greeting, names_) == greeting
