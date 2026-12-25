"""Rank, streaks and achievements."""

from datetime import date, datetime, timedelta

import pytest

from skydeck.flight.career import ACHIEVEMENTS, RANKS, career, careers

FIRST = datetime(2026, 3, 1, 12).astimezone()
TODAY = date(2026, 3, 1)


def flight(number, day=0, hours=1.0, **changes):
    return {
        "id": f"f{number}", "started_at": (FIRST + timedelta(days=day, minutes=number)).isoformat(),
        "aircraft": "A320", "departure": "VIDP", "arrival": "VABB", "air_s": hours * 3600,
        "distance_nm": 600.0, "complete": True, "rostered": False,
        "operation": "", "operation_name": "Personal", **changes,
    }  # fmt: skip


def landing(number, score=85, stable=1000, **changes):
    return {
        "id": number, "flight_id": f"f{number}", "airport": "VABB", "score": score,
        "crosswind_kt": 3.0, "approach_stable_ft": stable, **changes,
    }  # fmt: skip


def earned(result):
    return {a["id"]: a["earned_on"] for a in result["achievements"] if a["earned_on"]}


def test_an_empty_logbook():
    result = career([], [], TODAY)
    assert (result["rank"], result["streak_days"], earned(result)) == ("Cadet", 0, {})
    assert result["next_rank"] == {"title": "Second officer", "hours": 5}


@pytest.mark.parametrize(
    ("hours", "rank"), [(4.99, "Cadet"), (5, "Second officer"), (119, "Senior first officer")]
)
def test_rank_follows_the_hours(hours, rank):
    assert career([flight(1, hours=hours)], [], TODAY)["rank"] == rank


def test_the_highest_rank_has_no_next_one():
    result = career([flight(1, hours=RANKS[-1][0])], [], TODAY)
    assert (result["rank"], result["next_rank"]) == ("Fleet captain", None)


def test_flights_that_did_not_end_do_not_count():
    assert career([flight(1, hours=50, complete=False)], [landing(1)], TODAY)["flights"] == 0


@pytest.mark.parametrize(("late", "streak"), [(0, 3), (1, 3), (2, 0)])
def test_streak_ends_after_a_day_without_a_flight(late, streak):
    # Two flights on one day count once, and the gap after day 0 starts a new streak.
    flights = [flight(i, day) for i, day in enumerate((0, 2, 3, 3, 4))]
    result = career(flights, [], TODAY + timedelta(days=4 + late))
    assert (result["streak_days"], result["best_streak_days"]) == (streak, 3)


def test_achievements_carry_the_day_they_were_earned():
    flights = [flight(i, i) for i in range(12)]
    landings = [landing(i) for i in range(12)]
    # The order in which the database returns them does not matter.
    result = career(flights[::-1], landings[::-1], TODAY)
    days = earned(result)
    assert days == {
        "first": "2026-03-01", "flights_10": "2026-03-10", "steady": "2026-03-10",
        "stable": "2026-03-05", "week": "2026-03-07",
    }  # fmt: skip


def test_a_bad_landing_breaks_a_run_but_not_an_achievement():
    flights = [flight(i, i) for i in range(12)]
    scores = [90] * 5 + [40] + [90] * 6
    result = career(flights, [landing(i, s) for i, s in enumerate(scores)], TODAY)
    steady = next(a for a in result["achievements"] if a["id"] == "steady")
    assert (steady["value"], steady["earned_on"]) == (6, None)
    # Approaches that nobody recorded neither help nor harm.
    stable = [1000, 500, None, 1000, 1000, 500, 0]
    landings = [landing(i, stable=s) for i, s in enumerate(stable)]
    assert "stable" in earned(career(flights, landings, TODAY))


def test_every_achievement_can_be_earned():
    flights = [
        flight(i, i, 7, distance_nm=3_000.0, rostered=True, aircraft=f"Type {i % 5}",
               arrival=f"XX{i:02}") for i in range(50)
    ]  # fmt: skip
    landings = [landing(i, 96, crosswind_kt=-16.0) for i in range(50)]
    result = career(flights, landings, TODAY)
    assert len(earned(result)) == len(ACHIEVEMENTS)
    assert all(a["value"] == a["goal"] for a in result["achievements"])


def test_each_airline_has_its_own_career():
    indigo = {"operation": "IGO", "operation_name": "IndiGo Virtual"}
    flights = [flight(1, hours=4), flight(2, hours=6, **indigo)]
    everything, own, personal = careers(flights, [landing(1), landing(2)], TODAY)
    assert [c["name"] for c in (everything, own, personal)] == [
        "All flights", "IndiGo Virtual", "Personal",
    ]  # fmt: skip
    assert (everything["operation"], own["operation"], personal["operation"]) == (None, "IGO", "")
    assert [c["hours"] for c in (everything, own, personal)] == [10, 6, 4]
