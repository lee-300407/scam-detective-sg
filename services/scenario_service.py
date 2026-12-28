"""Load, validate, and prepare investigation scenarios from the local data file."""

import json
from pathlib import Path

SCENARIOS_PATH = Path(__file__).resolve().parent.parent / "data" / "scenarios.json"

DIFFICULTY_ORDER = {"beginner": 0, "intermediate": 1, "expert": 2}

CHANNEL_ICONS = {
    "SMS": "message-square",
    "Email": "mail",
    "Chat": "messages-square",
    "Website": "globe",
    "Phone": "phone",
}

REQUIRED_FIELDS = (
    "id",
    "title",
    "category",
    "channel",
    "difficulty",
    "estimated_minutes",
    "icon",
    "summary",
    "briefing",
    "focus",
)

GAMEPLAY_FIELDS = ("evidence", "verdict", "clues", "reasoning_keywords", "report")

BLOCK_TYPES = {
    "sms",
    "email-meta",
    "email-heading",
    "email-paragraph",
    "email-link",
    "email-signoff",
    "chat-divider",
    "chat",
    "website-urlbar",
    "website-nav",
    "website-hero",
    "website-subhead",
    "website-offer",
    "website-notice",
    "website-review",
    "website-footer",
}

BLOCK_OPTIONAL_FIELDS = ("label", "author", "side", "time", "avatar")

VALID_VERDICTS = ("scam", "legitimate")


class ScenarioDataError(ValueError):
    """Raised when the scenario file is missing or malformed."""


def _read_catalog(path: Path) -> list:
    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ScenarioDataError(f"Scenario file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ScenarioDataError(f"Scenario file is not valid JSON: {exc}") from exc

    scenarios = raw.get("scenarios") if isinstance(raw, dict) else None
    if not isinstance(scenarios, list) or not scenarios:
        raise ScenarioDataError("Scenario file must contain a non-empty 'scenarios' list.")
    return scenarios


def _non_empty_string(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _string_list(value) -> bool:
    return (
        isinstance(value, list)
        and bool(value)
        and all(_non_empty_string(item) for item in value)
    )


def _validate_evidence(scenario: dict) -> set[str]:
    scenario_id = scenario["id"]
    evidence = scenario.get("evidence")
    if not isinstance(evidence, dict):
        raise ScenarioDataError(f"Scenario '{scenario_id}' must include an evidence object.")

    for field in ("title", "subtitle"):
        if not _non_empty_string(evidence.get(field)):
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' evidence is missing '{field}'."
            )

    blocks = evidence.get("blocks")
    if not isinstance(blocks, list) or not blocks:
        raise ScenarioDataError(
            f"Scenario '{scenario_id}' evidence must include at least one block."
        )

    segment_ids = set()
    for index, block in enumerate(blocks, start=1):
        if not isinstance(block, dict):
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' evidence block #{index} must be an object."
            )
        if block.get("type") not in BLOCK_TYPES:
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' evidence block #{index} has unsupported type "
                f"'{block.get('type')}'."
            )
        if block["type"] == "chat":
            if block.get("side") not in ("in", "out"):
                raise ScenarioDataError(
                    f"Scenario '{scenario_id}' chat block #{index} must set side to 'in' or 'out'."
                )
            if not _non_empty_string(block.get("author")):
                raise ScenarioDataError(
                    f"Scenario '{scenario_id}' chat block #{index} must include an author."
                )

        segments = block.get("segments")
        if not isinstance(segments, list) or not segments:
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' evidence block #{index} must include segments."
            )
        for segment in segments:
            if not isinstance(segment, dict) or not _non_empty_string(segment.get("id")):
                raise ScenarioDataError(
                    f"Scenario '{scenario_id}' has a segment without a valid id."
                )
            if not _non_empty_string(segment.get("text")):
                raise ScenarioDataError(
                    f"Scenario '{scenario_id}' segment '{segment['id']}' has no text."
                )
            if segment["id"] in segment_ids:
                raise ScenarioDataError(
                    f"Scenario '{scenario_id}' has duplicate segment id '{segment['id']}'."
                )
            segment_ids.add(segment["id"])

    return segment_ids


def _validate_gameplay(scenario: dict) -> None:
    scenario_id = scenario["id"]
    missing = [field for field in GAMEPLAY_FIELDS if field not in scenario]
    if missing:
        raise ScenarioDataError(
            f"Scenario '{scenario_id}' is missing gameplay fields: {', '.join(missing)}."
        )

    segment_ids = _validate_evidence(scenario)

    verdict = scenario["verdict"]
    if verdict not in VALID_VERDICTS:
        raise ScenarioDataError(
            f"Scenario '{scenario_id}' has unsupported verdict '{verdict}'."
        )

    clues = scenario["clues"]
    if not isinstance(clues, list):
        raise ScenarioDataError(f"Scenario '{scenario_id}' clues must be a list.")
    if verdict == "scam" and not clues:
        raise ScenarioDataError(
            f"Scam scenario '{scenario_id}' must define at least one clue."
        )
    if verdict == "legitimate" and clues:
        raise ScenarioDataError(
            f"Legitimate scenario '{scenario_id}' must not define suspicious clues."
        )

    clue_ids = set()
    clue_segments = set()
    for clue in clues:
        if not isinstance(clue, dict):
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' has a clue that is not an object."
            )
        for field in ("id", "segment_id", "label", "category", "explanation"):
            if not _non_empty_string(clue.get(field)):
                raise ScenarioDataError(
                    f"Scenario '{scenario_id}' has a clue missing '{field}'."
                )
        if clue["id"] in clue_ids:
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' has duplicate clue id '{clue['id']}'."
            )
        if clue["segment_id"] not in segment_ids:
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' clue '{clue['id']}' references unknown segment "
                f"'{clue['segment_id']}'."
            )
        if clue["segment_id"] in clue_segments:
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' maps more than one clue to segment "
                f"'{clue['segment_id']}'."
            )
        clue_ids.add(clue["id"])
        clue_segments.add(clue["segment_id"])

    keyword_groups = scenario["reasoning_keywords"]
    if not isinstance(keyword_groups, list) or not keyword_groups:
        raise ScenarioDataError(
            f"Scenario '{scenario_id}' must include reasoning keyword groups."
        )
    for group in keyword_groups:
        if (
            not isinstance(group, dict)
            or not _non_empty_string(group.get("label"))
            or not _string_list(group.get("terms"))
        ):
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' has an invalid reasoning keyword group."
            )

    report = scenario["report"]
    if not isinstance(report, dict):
        raise ScenarioDataError(f"Scenario '{scenario_id}' report must be an object.")
    for field in ("summary", "lesson"):
        if not _non_empty_string(report.get(field)):
            raise ScenarioDataError(
                f"Scenario '{scenario_id}' report is missing '{field}'."
            )
    if not _string_list(report.get("next_steps")):
        raise ScenarioDataError(
            f"Scenario '{scenario_id}' report must include next_steps."
        )
    if verdict == "scam" and not _non_empty_string(report.get("danger")):
        raise ScenarioDataError(
            f"Scam scenario '{scenario_id}' report must explain the danger."
        )
    if verdict == "legitimate" and not _string_list(report.get("legit_signals")):
        raise ScenarioDataError(
            f"Legitimate scenario '{scenario_id}' report must list legit_signals."
        )


def _prepare(item: dict) -> dict:
    prepared = dict(item)
    prepared["difficulty_label"] = item["difficulty"].capitalize()
    prepared["channel_icon"] = CHANNEL_ICONS.get(item["channel"], "file-text")
    return prepared


def load_scenarios(path: Path = SCENARIOS_PATH) -> list[dict]:
    """Return prepared scenario summaries sorted by difficulty."""
    scenarios = _read_catalog(path)
    prepared = []
    seen_ids = set()

    for index, scenario in enumerate(scenarios, start=1):
        if not isinstance(scenario, dict):
            raise ScenarioDataError(f"Scenario #{index} must be an object.")

        missing = [field for field in REQUIRED_FIELDS if field not in scenario]
        if missing:
            raise ScenarioDataError(
                f"Scenario #{index} is missing required fields: {', '.join(missing)}."
            )

        if scenario["id"] in seen_ids:
            raise ScenarioDataError(f"Duplicate scenario id: {scenario['id']}.")
        seen_ids.add(scenario["id"])

        if scenario["difficulty"] not in DIFFICULTY_ORDER:
            raise ScenarioDataError(
                f"Scenario '{scenario['id']}' has unsupported difficulty '{scenario['difficulty']}'."
            )

        if not isinstance(scenario["focus"], list) or not scenario["focus"]:
            raise ScenarioDataError(
                f"Scenario '{scenario['id']}' must include at least one focus area."
            )

        prepared.append(_prepare(scenario))

    prepared.sort(key=lambda item: DIFFICULTY_ORDER[item["difficulty"]])
    return prepared


def get_scenario(scenario_id: str, path: Path = SCENARIOS_PATH) -> dict | None:
    """Return one validated, prepared scenario including clues and report."""
    for item in load_scenarios(path):
        if item["id"] == scenario_id:
            _validate_gameplay(item)
            return item
    return None


def get_next_scenario(scenario_id: str, path: Path = SCENARIOS_PATH) -> dict | None:
    """Return the next case in catalog order, wrapping around at the end."""
    scenarios = load_scenarios(path)
    for index, item in enumerate(scenarios):
        if item["id"] == scenario_id:
            following = scenarios[(index + 1) % len(scenarios)]
            return {"id": following["id"], "title": following["title"]}
    return None


def build_public_scenario(scenario: dict) -> dict:
    """Strip answers and clue mappings before sending a case to the browser."""
    evidence = scenario["evidence"]
    public_blocks = []
    for block in evidence["blocks"]:
        public_block = {"type": block["type"]}
        for field in BLOCK_OPTIONAL_FIELDS:
            if field in block:
                public_block[field] = block[field]
        public_block["segments"] = [
            {"id": segment["id"], "text": segment["text"]}
            for segment in block["segments"]
        ]
        public_blocks.append(public_block)

    return {
        "id": scenario["id"],
        "title": scenario["title"],
        "category": scenario["category"],
        "channel": scenario["channel"],
        "channel_icon": scenario["channel_icon"],
        "difficulty": scenario["difficulty"],
        "difficulty_label": scenario["difficulty_label"],
        "estimated_minutes": scenario["estimated_minutes"],
        "icon": scenario["icon"],
        "summary": scenario["summary"],
        "briefing": scenario["briefing"],
        "focus": list(scenario["focus"]),
        "evidence": {
            "title": evidence["title"],
            "subtitle": evidence["subtitle"],
            "blocks": public_blocks,
        },
    }
