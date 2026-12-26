from pathlib import Path

from contracts.scenario import Scenario, Translation


def load_scenario(path: Path) -> Scenario:
    scenario = Scenario.model_validate_json(path.read_bytes())
    if scenario.id != path.stem:
        raise ValueError("Scenario ID must match the file name.")
    return scenario


def translate(scenario: Scenario, language: str, translation: Translation) -> Scenario:
    data = scenario.model_dump()
    rules = data["playbook"]["dialogue_rules"]
    [writing] = [index for index, rule in enumerate(rules) if rule.startswith("Write Hindi words")]
    rules[writing] = translation.writing_rule
    data["playbook"]["greeting"] = translation.greeting
    data["language"] = language
    for turn, line, reply in zip(data["turns"], translation.lines, [*translation.replies, None], strict=True):
        turn |= {"message": line, "speech": line, "reply": reply}
    return Scenario.model_validate(data)
