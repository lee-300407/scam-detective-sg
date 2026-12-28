import json

import pytest

from services.scenario_service import (
    ScenarioDataError,
    build_public_scenario,
    get_next_scenario,
    get_scenario,
    load_scenarios,
)


def test_catalog_has_balanced_difficulty_levels_and_unique_ids():
    scenarios = load_scenarios()

    assert len(scenarios) >= 6
    assert [item["difficulty"] for item in scenarios] == [
        "beginner",
        "beginner",
        "beginner",
        "intermediate",
        "intermediate",
        "intermediate",
        "expert",
        "expert",
        "expert",
    ]
    assert len({item["id"] for item in scenarios}) == len(scenarios)


def test_scenarios_are_prepared_with_display_metadata():
    scenarios = load_scenarios()

    for scenario in scenarios:
        assert scenario["difficulty_label"] == scenario["difficulty"].capitalize()
        assert scenario["channel_icon"]
        assert scenario["focus"]

    parcel_case = scenarios[0]
    assert parcel_case["title"] == "The $2.99 Parcel"
    assert parcel_case["channel_icon"] == "message-square"


def test_empty_catalog_is_rejected(tmp_path):
    path = tmp_path / "scenarios.json"
    path.write_text(json.dumps({"scenarios": []}), encoding="utf-8")

    with pytest.raises(ScenarioDataError, match="non-empty"):
        load_scenarios(path)


def test_duplicate_ids_are_rejected(tmp_path):
    scenario = {
        "id": "duplicate-case",
        "title": "Duplicate",
        "category": "Test",
        "channel": "SMS",
        "difficulty": "beginner",
        "estimated_minutes": 3,
        "icon": "package",
        "summary": "Summary",
        "briefing": "Briefing",
        "focus": ["Clue"],
    }
    path = tmp_path / "scenarios.json"
    path.write_text(json.dumps({"scenarios": [scenario, scenario]}), encoding="utf-8")

    with pytest.raises(ScenarioDataError, match="Duplicate scenario id"):
        load_scenarios(path)


def gameplay_scenario():
    return {
        "id": "temp-case",
        "title": "Temp Case",
        "category": "Test",
        "channel": "SMS",
        "difficulty": "beginner",
        "estimated_minutes": 2,
        "icon": "package",
        "summary": "Summary shown on the dashboard.",
        "briefing": "Briefing shown in the brief panel.",
        "focus": ["Clue"],
        "evidence": {
            "title": "Test SMS",
            "subtitle": "Simulated SMS · Today",
            "blocks": [
                {
                    "type": "sms",
                    "time": "10:42 AM",
                    "segments": [
                        {"id": "s1", "text": "Your parcel is waiting."},
                        {"id": "s2", "text": "Pay a $2.99 fee now."},
                    ],
                }
            ],
        },
        "verdict": "scam",
        "clues": [
            {
                "id": "c1",
                "segment_id": "s2",
                "label": "Unexpected fee",
                "category": "Payment",
                "explanation": "A real courier would not demand a fee by SMS.",
            }
        ],
        "reasoning_keywords": [
            {"label": "unexpected fee", "terms": ["fee", "pay"]},
            {"label": "verify", "terms": ["official app", "verify"]},
        ],
        "report": {
            "summary": "This is a parcel redelivery scam.",
            "danger": "Paying on the fake site hands your card details to a scammer.",
            "next_steps": ["Do not click the link.", "Check the official app."],
            "lesson": "Redelivery fees are a common hook.",
        },
    }


def test_every_scenario_has_valid_gameplay_data():
    verdicts = set()

    for summary in load_scenarios():
        full = get_scenario(summary["id"])
        assert full is not None, summary["id"]

        for field in ("evidence", "verdict", "clues", "reasoning_keywords", "report"):
            assert field in full, summary["id"]

        segment_ids = {
            segment["id"]
            for block in full["evidence"]["blocks"]
            for segment in block["segments"]
        }
        assert segment_ids, summary["id"]
        assert full["evidence"]["title"].strip()
        assert full["evidence"]["subtitle"].strip()

        assert full["verdict"] in ("scam", "legitimate")
        verdicts.add(full["verdict"])

        if full["verdict"] == "scam":
            assert full["clues"], summary["id"]
            assert full["report"]["danger"].strip()
        else:
            assert full["clues"] == [], summary["id"]
            assert full["report"]["legit_signals"], summary["id"]
            assert all(signal.strip() for signal in full["report"]["legit_signals"])

        clue_ids = set()
        clue_segments = set()
        for clue in full["clues"]:
            assert clue["segment_id"] in segment_ids, summary["id"]
            assert clue["id"] not in clue_ids, summary["id"]
            assert clue["segment_id"] not in clue_segments, summary["id"]
            for field in ("label", "category", "explanation"):
                assert clue[field].strip(), summary["id"]
            clue_ids.add(clue["id"])
            clue_segments.add(clue["segment_id"])

        assert full["reasoning_keywords"], summary["id"]
        for group in full["reasoning_keywords"]:
            assert group["label"].strip(), summary["id"]
            assert group["terms"], summary["id"]
            assert all(term.strip() for term in group["terms"]), summary["id"]

        report = full["report"]
        assert report["summary"].strip(), summary["id"]
        assert report["lesson"].strip(), summary["id"]
        assert report["next_steps"], summary["id"]
        assert all(step.strip() for step in report["next_steps"]), summary["id"]

    assert verdicts == {"scam", "legitimate"}


def test_public_scenario_excludes_all_answer_material():
    for summary in load_scenarios():
        full = get_scenario(summary["id"])
        public = build_public_scenario(full)
        serialized = json.dumps(public, ensure_ascii=False)

        assert set(public) == {
            "id",
            "title",
            "category",
            "channel",
            "channel_icon",
            "difficulty",
            "difficulty_label",
            "estimated_minutes",
            "icon",
            "summary",
            "briefing",
            "focus",
            "evidence",
        }
        assert set(public["evidence"]) == {"title", "subtitle", "blocks"}
        assert public["id"] == full["id"]
        assert public["evidence"]["title"] == full["evidence"]["title"]
        assert public["evidence"]["subtitle"] == full["evidence"]["subtitle"]

        allowed_block_keys = {"type", "label", "author", "side", "time", "avatar", "segments"}
        public_segments = []
        for block in public["evidence"]["blocks"]:
            assert set(block) <= allowed_block_keys
            for segment in block["segments"]:
                assert set(segment) == {"id", "text"}
                public_segments.append((segment["id"], segment["text"]))

        original_segments = [
            (segment["id"], segment["text"])
            for block in full["evidence"]["blocks"]
            for segment in block["segments"]
        ]
        assert public_segments == original_segments

        for clue in full["clues"]:
            assert clue["explanation"] not in serialized
        assert "segment_id" not in serialized
        for value in (
            full["report"]["summary"],
            full["report"].get("danger"),
            full["report"]["lesson"],
            *full["report"].get("legit_signals", []),
            *full["report"]["next_steps"],
        ):
            if value:
                assert value not in serialized
        for group in full["reasoning_keywords"]:
            assert group["label"] not in serialized


def test_unknown_scenario_returns_none():
    assert get_scenario("not-a-real-case") is None
    assert get_next_scenario("not-a-real-case") is None


def test_next_scenario_cycles_through_catalog():
    scenarios = load_scenarios()
    ids = [item["id"] for item in scenarios]
    titles = {item["id"]: item["title"] for item in scenarios}

    assert len(ids) >= 2
    for index, scenario_id in enumerate(ids):
        expected = ids[(index + 1) % len(ids)]
        next_case = get_next_scenario(scenario_id)
        assert next_case == {"id": expected, "title": titles[expected]}

    assert get_next_scenario(ids[-1])["id"] == ids[0]


def test_gameplay_loader_accepts_a_valid_scenario(tmp_path):
    path = tmp_path / "scenarios.json"
    path.write_text(json.dumps({"scenarios": [gameplay_scenario()]}), encoding="utf-8")

    full = get_scenario("temp-case", path)

    assert full is not None
    assert full["verdict"] == "scam"
    assert full["clues"][0]["segment_id"] == "s2"
    assert full["report"]["lesson"] == "Redelivery fees are a common hook."
    assert get_next_scenario("temp-case", path) == {
        "id": "temp-case",
        "title": "Temp Case",
    }


def _drop_report(scenario):
    del scenario["report"]


def _unknown_clue_segment(scenario):
    scenario["clues"][0]["segment_id"] = "missing"


def _duplicate_segment_id(scenario):
    scenario["evidence"]["blocks"][0]["segments"].append({"id": "s1", "text": "Again."})


def _legit_with_clue(scenario):
    scenario["verdict"] = "legitimate"


def _scam_without_clues(scenario):
    scenario["clues"] = []


def _chat_without_author(scenario):
    scenario["evidence"]["blocks"] = [
        {"type": "chat", "side": "in", "segments": [{"id": "s1", "text": "Hi"}]}
    ]


def _unsupported_block(scenario):
    scenario["evidence"]["blocks"][0]["type"] = "fax"


def _bad_verdict(scenario):
    scenario["verdict"] = "maybe"


def _missing_lesson(scenario):
    del scenario["report"]["lesson"]


def _duplicate_clue_id(scenario):
    scenario["clues"].append({**scenario["clues"][0], "segment_id": "s1"})


def _two_clues_same_segment(scenario):
    scenario["clues"].append({**scenario["clues"][0], "id": "c2"})


def _empty_evidence_blocks(scenario):
    scenario["evidence"]["blocks"] = []


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (_drop_report, "missing gameplay fields: report"),
        (_unknown_clue_segment, "unknown segment 'missing'"),
        (_duplicate_segment_id, "duplicate segment id 's1'"),
        (_legit_with_clue, "must not define suspicious clues"),
        (_scam_without_clues, "must define at least one clue"),
        (_chat_without_author, "must include an author"),
        (_unsupported_block, "unsupported type 'fax'"),
        (_bad_verdict, "unsupported verdict 'maybe'"),
        (_missing_lesson, "report is missing 'lesson'"),
        (_duplicate_clue_id, "duplicate clue id 'c1'"),
        (_two_clues_same_segment, "more than one clue to segment 's2'"),
        (_empty_evidence_blocks, "at least one block"),
    ],
)
def test_malformed_gameplay_is_rejected(tmp_path, mutate, message):
    scenario = gameplay_scenario()
    mutate(scenario)
    path = tmp_path / "scenarios.json"
    path.write_text(json.dumps({"scenarios": [scenario]}), encoding="utf-8")

    with pytest.raises(ScenarioDataError, match=message):
        get_scenario("temp-case", path)
