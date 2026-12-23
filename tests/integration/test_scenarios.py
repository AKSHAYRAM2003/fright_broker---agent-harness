import pytest

from evals.run_scenarios import run_scenario
from evals.scenarios import SCENARIOS


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda s: s.name)
def test_scenario(scenario):
    checks, _ = run_scenario(scenario)
    assert all(checks.values()), checks
