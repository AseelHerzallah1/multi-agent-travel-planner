from trip_agents.catalog import destination_catalog, legal_transport
from trip_agents.costs import compute_costs
from trip_agents.fixtures import World, load_json, load_scenario
from trip_agents.config import INSTRUCTIONS_DIR

WORLD = World()


def test_example_cost_matches_published_total():
    scenario = load_json(INSTRUCTIONS_DIR / "output-format" / "example_scenario.json")
    plan = load_json(INSTRUCTIONS_DIR / "output-format" / "example_trip_plan.json")
    costs = compute_costs(WORLD, scenario, plan)
    assert round(costs["total"]) == 17475
    assert round(costs["by_category"]["lodging"]) == 8400


def test_s2_monday_return_excludes_nothing_needed_but_saturday_has_no_eilat_food():
    # Saturday is inside s2; vegetarian restaurant A-ETH-06 is closed that day.
    sat = "2027-03-13"
    from trip_agents.catalog import legal_activities
    scenario = load_scenario("s2")
    rows = legal_activities(WORLD, "ETH", sat, scenario["travelers"])
    ids = {r["id"] for r in rows}
    assert "A-ETH-06" not in ids
    assert "A-ETH-07" in ids


def test_athens_blocked_by_yael_passport_on_all_official_scenarios():
    for sid in ["s1", "s2", "s3", "s4"]:
        reports = destination_catalog(WORLD, load_scenario(sid))
        ath = next(r for r in reports if r["destination"] == "ATH")
        assert "passport" in ath["blockers"]
        assert any("yael" in issue for issue in ath["passport_issues"])


def test_london_requires_eta_document_fee_in_rules():
    assert WORLD.rules["documents"]["DOC-UK-ETA"]["fee_pp_ils"] == 75
    assert "DOC-UK-ETA" in WORLD.destination("LON")["documents"]


def test_s2_outbound_thursday_includes_evening_eilat_flight():
    rows = legal_transport(WORLD, "ETH", "outbound", "2027-03-11")
    ids = {r["id"] for r in rows}
    assert "T-ETH-F2" in ids
    monday_return = {r["id"] for r in legal_transport(WORLD, "ETH", "return", "2027-03-15")}
    assert "T-ETH-R2" in monday_return
