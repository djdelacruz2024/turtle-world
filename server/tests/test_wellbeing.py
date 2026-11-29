"""Long-run wellbeing: simulate weeks of his life and check the emotion design holds up.

These guard the core promise: a small world must not make him miserable or obsessive.
If a tuning change breaks one of these, the change is wrong, not the test.
"""

from statistics import mean

import pytest

from app.inner.simulate import live

DAYS = 14
SEEDS = [1, 2, 6, 8]  # a spread of personalities, including the least sociable and most open


@pytest.fixture(scope="module", params=SEEDS)
def life(request: pytest.FixtureRequest):
    return live(DAYS, request.param)


def test_mood_stays_healthy_on_his_own(life) -> None:
    assert life.mean_mood > 0.15
    assert min(life.daily_mood()) > -0.15  # bad days are allowed; bad weeks aren't


def test_no_downward_spiral(life) -> None:
    # A brand-new world has a honeymoon (everything is fresh), then he settles. What must
    # never happen is a sustained bad stretch: every 4-day window stays in healthy territory.
    daily = life.daily_mood()
    windows = [mean(daily[i : i + 4]) for i in range(len(daily) - 3)]
    assert min(windows) > 0.1
    assert mean(daily[-4:]) > 0.1


def test_rarely_sad(life) -> None:
    assert life.fraction(life.hourly_sadness, 0.5) < 0.1


def test_friends_keep_loneliness_in_check(life) -> None:
    assert life.fraction(life.hourly_loneliness, 0.5) < 0.75


def test_boredom_drives_him_rather_than_trapping_him(life) -> None:
    assert life.fraction(life.hourly_boredom, 0.6) < 0.15


def test_variety_no_single_activity_takes_over(life) -> None:
    share = life.awake_share()
    assert max(share.values()) < 0.5
    assert sum(v >= 0.05 for v in share.values()) >= 5  # several real pastimes


def test_sleeps_every_night(life) -> None:
    assert life.activities["sleep"] >= DAYS - 1


def test_develops_skills_and_favorite_places(life) -> None:
    assert any(level >= 2 for level in life.skills.values())
    assert life.favorites
