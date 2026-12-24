from pathlib import Path

from contracts.scenario import Scenario


def load_scenario(path: Path) -> Scenario:
    scenario = Scenario.model_validate_json(path.read_bytes())
    if scenario.id != path.stem:
        raise ValueError("Scenario ID must match the file name.")
    return scenario
