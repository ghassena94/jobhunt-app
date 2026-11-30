"""T170 — the clock of a scripted session: `JOBHUNT_NOW` makes the process's clock stand at one moment, so that the
smoke script and the screenshots can show a Friday (the week's review) and an interview "in three days" on any day.
Without the variable the clock is the real one."""
from datetime import datetime, timezone

import pytest

from jobhunt.clock import clock_from_env, utc_now


def test_the_clock_stands_where_the_environment_says():
    clock = clock_from_env({"JOBHUNT_NOW": "2026-12-04T10:00:00+00:00"})
    assert clock() == clock() == datetime(2026, 12, 4, 10, 0, tzinfo=timezone.utc)


def test_without_the_variable_the_clock_is_the_real_one():
    assert clock_from_env({}) is utc_now and clock_from_env({"JOBHUNT_NOW": ""}) is utc_now


@pytest.mark.parametrize("bad", ["tomorrow", "2026-12-04T10:00:00", "2026-13-01T00:00:00+00:00"])
def test_a_moment_that_is_none_or_has_no_zone_is_refused(bad):
    with pytest.raises(ValueError):
        clock_from_env({"JOBHUNT_NOW": bad})
