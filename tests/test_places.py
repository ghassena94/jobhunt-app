"""Which places of a job fit the Profile — one matcher for the alert filter (`rules.wanted`) and Today
(`CandidateProfile.fits_location`): a city under its other spellings (Munich / München / Muenchen), whole words only
("Essen" is not "Hessen"), and remote only in the Profile's country."""
import pytest

from jobhunt.candidate import CandidateProfile
from jobhunt.mailalerts.parse import AlertJob
from jobhunt.mailalerts.rules import wanted
from tests.helpers import add_job, fresh, section


def job(location: str, title: str = "Werkstudent Data (m/w/d)") -> AlertJob:
    return AlertJob("linkedin", title, "Acme", location, "https://example.com/1", "li:1")


def both(profile: CandidateProfile, location: str) -> tuple[bool, bool]:
    """(alert filter, Today) for one location."""
    return (wanted(job(location), profile.places, profile.remote, profile.remote_country),
            profile.fits_location(location))


@pytest.mark.parametrize("place, location", [
    ("Munich", "München, Bayern, Deutschland"), ("München", "Munich, Bavaria, Germany"), ("Munich", "Muenchen"),
    ("Muenchen", "München"), ("munich", "Munchen"), ("Cologne", "Köln"), ("Köln", "Cologne, North Rhine-Westphalia"),
    ("Nuremberg", "Nürnberg, Bayern"), ("Nürnberg", "Nuremberg"), ("Vienna", "Wien, Österreich"), ("Wien", "Vienna"),
    ("Düsseldorf", "Dusseldorf"), ("Dusseldorf", "Düsseldorf, Nordrhein-Westfalen"), ("Frankfurt am Main", "Frankfurt am Main, Hessen")])
def test_a_city_matches_its_other_spellings_in_the_alert_filter_and_in_today(place, location):
    profile = CandidateProfile(places=(place,), remote=False)
    assert both(profile, location) == (True, True)
    assert profile.place_in(location) == place


@pytest.mark.parametrize("place, location", [
    ("Essen", "Frankfurt am Main, Hessen, Deutschland"), ("Halle", "Hallein, Salzburg"), ("Ulm", "Neu-Ulmer Straße, Berlin"),
    ("Köln", "Köllnitz"), ("Wien", "Wiener Neustadt"), ("Munich", "Münchenbernsdorf")])
def test_a_city_matches_whole_words_only(place, location):
    assert both(CandidateProfile(places=(place,), remote=False), location) == (False, False)


@pytest.mark.parametrize("country, location, fits", [
    ("Germany", "Remote", True), ("Germany", "Deutschland", True), ("Germany", "Germany (Remote)", True),
    ("Germany", "Deutschlandweit", True), ("Germany", "Homeoffice, Deutschland", True),
    ("Austria", "Remote, Germany", False), ("Austria", "Deutschlandweit", False), ("Austria", "Remote, Österreich", True),
    ("Deutschland", "Remote, Germany", True), ("Deutschland", "Remote, Österreich", False),
    ("Germany", "Remote, Netherlands", False), ("Germany", "Berlin", False), ("Germany", "Remote? kein Homeoffice", False)])
def test_remote_counts_only_in_the_profiles_country(country, location, fits):
    profile = CandidateProfile(places=("Hamburg",), remote=True, remote_country=country)
    assert both(profile, location) == (fits, fits)


def test_no_remote_keeps_no_remote_job():
    assert both(CandidateProfile(places=("Hamburg",), remote=False), "Remote, Germany") == (False, False)


def test_no_cities_and_no_remote_means_anywhere_as_the_profile_says():
    profile = CandidateProfile(places=(), remote=False)
    assert profile.where() == "anywhere"
    for location in ("Berlin", "Wien, Österreich", "Remote, Germany", ""):
        assert both(profile, location) == (True, True)


def test_no_cities_but_remote_keeps_only_remote_jobs():
    profile = CandidateProfile(places=(), remote=True)
    assert both(profile, "Berlin") == (False, False) and both(profile, "Remote, Germany") == (True, True)


def test_today_offers_a_muenchen_job_to_a_munich_profile(client):
    client.put("/api/settings", json={"alert_places": ["Munich"], "alert_remote": False, "max_hours": 20})
    fresh(client)
    add_job(client, "Umlaut GmbH", location="München")
    add_job(client, "Ascii GmbH", location="Muenchen, Bayern")
    add_job(client, "Hessen GmbH", location="Frankfurt, Hessen")
    assert sorted(i["company"] for i in section(client, "start")) == ["Ascii GmbH", "Umlaut GmbH"]
