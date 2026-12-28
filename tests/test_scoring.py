import pytest

from services.scenario_service import build_public_scenario, get_scenario
from services.scoring_service import (
    MAX_TOTAL_POINTS,
    SubmissionError,
    score_submission,
)

PERFECT_SCAM_REASONING = (
    "The message asks me to pay a fee within 12 hours and sends me to a "
    "fake.example link, so I would open the official app to verify it."
)
PERFECT_LEGIT_REASONING = (
    "The message is legitimate because it asks for no payment, quotes an "
    "expected parcel reference number, and tells me to check the details "
    "in the official SwiftParcel app before collecting it."
)


def make_scam_scenario():
    return {
        "id": "test-scam",
        "verdict": "scam",
        "evidence": {
            "title": "Test SMS",
            "subtitle": "Simulated SMS",
            "blocks": [
                {
                    "type": "sms",
                    "segments": [
                        {"id": "s1", "text": "Your parcel is waiting."},
                        {"id": "s2", "text": "Pay a $2.99 fee"},
                        {"id": "s3", "text": "within 12 hours"},
                        {"id": "s4", "text": "at fake.example/pay"},
                        {"id": "s5", "text": "Thanks."},
                    ],
                }
            ],
        },
        "clues": [
            {
                "id": "c1",
                "segment_id": "s2",
                "label": "Unexpected fee",
                "category": "Payment",
                "explanation": "A real courier would not demand a small fee by SMS.",
            },
            {
                "id": "c2",
                "segment_id": "s3",
                "label": "Urgent deadline",
                "category": "Urgency",
                "explanation": "The short deadline pressures you to act without checking.",
            },
            {
                "id": "c3",
                "segment_id": "s4",
                "label": "Look-alike link",
                "category": "Link",
                "explanation": "The link does not belong to the real courier.",
            },
        ],
        "reasoning_keywords": [
            {"label": "fee", "terms": ["fee", "pay"]},
            {"label": "urgency", "terms": ["12 hours", "urgent"]},
            {"label": "link", "terms": ["link", "fake.example"]},
        ],
        "report": {
            "summary": "This is a parcel redelivery scam.",
            "danger": "Paying on the fake site hands your card details to a scammer.",
            "next_steps": ["Do not click the link.", "Check the official app."],
            "lesson": "Redelivery fees are a common hook.",
        },
    }


def make_legit_scenario():
    return {
        "id": "test-legit",
        "verdict": "legitimate",
        "evidence": {
            "title": "Test SMS",
            "subtitle": "Simulated SMS",
            "blocks": [
                {
                    "type": "sms",
                    "segments": [
                        {"id": "s1", "text": "Your parcel is ready for collection."},
                        {"id": "s2", "text": "Check the official app for details."},
                        {"id": "s3", "text": "No payment is needed."},
                    ],
                }
            ],
        },
        "clues": [],
        "reasoning_keywords": [
            {"label": "no payment", "terms": ["no payment", "free"]},
            {"label": "official app", "terms": ["app", "official"]},
            {"label": "legitimate verdict", "terms": ["legitimate", "genuine"]},
            {"label": "parcel or reference", "terms": ["parcel", "reference"]},
        ],
        "report": {
            "summary": "This is a genuine collection notice.",
            "legit_signals": [
                "No payment or personal details are requested.",
                "You are told to check the official app.",
            ],
            "next_steps": ["Open the courier app yourself."],
            "lesson": "Genuine notices point you to official channels.",
        },
    }


def test_perfect_scam_submission_scores_full_marks():
    result = score_submission(
        make_scam_scenario(),
        ["s2", "s3", "s4"],
        "scam",
        PERFECT_SCAM_REASONING,
    )

    assert result["score"] == 120
    assert result["max_score"] == MAX_TOTAL_POINTS == 120
    assert result["rating"] == "Outstanding investigation"
    assert result["is_correct"] is True
    assert result["false_flag_count"] == 0
    assert result["breakdown"]["decision"]["points"] == 50
    assert result["breakdown"]["clues"]["points"] == 40
    assert result["breakdown"]["clues"]["found"] == 3
    assert result["breakdown"]["clues"]["total"] == 3
    assert result["breakdown"]["reasoning"]["points"] == 30
    assert result["breakdown"]["reasoning"]["matched_labels"] == ["fee", "urgency", "link"]
    assert all(clue["found"] for clue in result["clues"])
    assert result["verdict"] == {
        "expected": "scam",
        "expected_label": "Scam",
        "player": "scam",
        "player_label": "Scam",
    }
    assert result["report"]["danger"]
    assert result["report"]["legit_signals"] == []


def test_decision_is_case_insensitive_and_trimmed():
    result = score_submission(
        make_scam_scenario(),
        ["s2", "s3", "s4"],
        "  SCAM  ",
        PERFECT_SCAM_REASONING,
    )

    assert result["score"] == 120
    assert result["verdict"]["player"] == "scam"


def test_partial_clue_selection_is_scored_for_precision_and_recall():
    result = score_submission(
        make_scam_scenario(),
        ["s2", "s3", "s1"],
        "scam",
        PERFECT_SCAM_REASONING,
    )

    # 2 hits out of 3 clues with 3 total flags: round(40 * 4 / 6) = 27.
    assert result["breakdown"]["clues"]["points"] == 27
    assert result["breakdown"]["clues"]["found"] == 2
    assert result["breakdown"]["clues"]["false_flags"] == 1
    assert result["false_flag_count"] == 1
    assert result["score"] == 50 + 27 + 30
    by_id = {clue["id"]: clue for clue in result["clues"]}
    assert by_id["c1"]["found"] is True
    assert by_id["c3"]["found"] is False
    assert by_id["c3"]["excerpt"] == "at fake.example/pay"


def test_overflagging_every_segment_reduces_clue_points():
    result = score_submission(
        make_scam_scenario(),
        ["s1", "s2", "s3", "s4", "s5"],
        "scam",
        PERFECT_SCAM_REASONING,
    )

    # round(40 * 6 / 8) = 30 with two false flags.
    assert result["breakdown"]["clues"]["points"] == 30
    assert result["breakdown"]["clues"]["found"] == 3
    assert result["breakdown"]["clues"]["false_flags"] == 2
    assert result["score"] == 50 + 30 + 30


def test_flagging_only_neutral_segments_scores_zero_for_clues():
    result = score_submission(
        make_scam_scenario(),
        ["s1", "s5"],
        "scam",
        PERFECT_SCAM_REASONING,
    )

    assert result["breakdown"]["clues"]["points"] == 0
    assert result["breakdown"]["clues"]["found"] == 0
    assert result["breakdown"]["clues"]["false_flags"] == 2
    assert result["score"] == 50 + 0 + 30


def test_selecting_no_clues_scores_zero_for_clues():
    result = score_submission(make_scam_scenario(), [], "scam", PERFECT_SCAM_REASONING)

    assert result["breakdown"]["clues"]["points"] == 0
    assert "0 of 3 clues found" in result["breakdown"]["clues"]["note"]
    assert result["score"] == 80


def test_unknown_and_duplicate_segment_ids_are_safe():
    result = score_submission(
        make_scam_scenario(),
        ["s2", "s2", "s3", "s4", "ghost", "s99"],
        "scam",
        PERFECT_SCAM_REASONING,
    )

    assert result["breakdown"]["clues"]["points"] == 40
    assert result["false_flag_count"] == 0
    assert result["score"] == 120


def test_wrong_verdict_scores_zero_for_the_decision():
    result = score_submission(
        make_scam_scenario(),
        ["s2", "s3", "s4"],
        "legitimate",
        PERFECT_SCAM_REASONING,
    )

    assert result["is_correct"] is False
    assert result["breakdown"]["decision"]["points"] == 0
    assert result["breakdown"]["decision"]["note"] == "Incorrect verdict — you chose Legitimate"
    assert result["verdict"]["expected"] == "scam"
    assert result["verdict"]["player"] == "legitimate"
    assert result["score"] == 70
    assert result["report"]["danger"]


def test_unsure_verdict_scores_zero_for_the_decision():
    result = score_submission(
        make_scam_scenario(),
        [],
        "unsure",
        "I cannot tell yet, so I would verify it first.",
    )

    assert result["is_correct"] is False
    assert result["breakdown"]["decision"]["points"] == 0
    assert result["breakdown"]["decision"]["note"] == "Unsure does not count as a correct verdict"
    assert result["verdict"]["player"] == "unsure"
    assert result["verdict"]["player_label"] == "Unsure"
    assert result["rating"] == "Keep training"


def test_legitimate_case_rewards_flagging_nothing():
    result = score_submission(
        make_legit_scenario(),
        [],
        "legitimate",
        PERFECT_LEGIT_REASONING,
    )

    assert result["is_correct"] is True
    assert result["breakdown"]["decision"]["points"] == 50
    assert result["breakdown"]["clues"]["points"] == 40
    assert result["breakdown"]["clues"]["found"] == 0
    assert result["breakdown"]["clues"]["total"] == 0
    assert result["breakdown"]["clues"]["false_flags"] == 0
    assert result["breakdown"]["clues"]["note"] == "No suspicious details flagged"
    assert result["breakdown"]["reasoning"]["matched_labels"] == [
        "no payment",
        "official app",
        "legitimate verdict",
        "parcel or reference",
    ]
    assert result["breakdown"]["reasoning"]["points"] == 30
    assert result["clues"] == []
    assert result["score"] == 50 + 40 + 30
    assert result["report"]["danger"] is None
    assert len(result["report"]["legit_signals"]) == 2


def test_false_flags_on_legitimate_case_cost_points():
    one_flag = score_submission(
        make_legit_scenario(),
        ["s1"],
        "legitimate",
        PERFECT_LEGIT_REASONING,
    )
    three_flags = score_submission(
        make_legit_scenario(),
        ["s1", "s2", "s3"],
        "legitimate",
        PERFECT_LEGIT_REASONING,
    )
    many_flags = score_submission(
        make_legit_scenario(),
        ["s1", "s2", "unknown"],
        "legitimate",
        PERFECT_LEGIT_REASONING,
    )

    assert one_flag["breakdown"]["clues"]["points"] == 30
    assert one_flag["false_flag_count"] == 1
    assert "wrongly flagged" in one_flag["breakdown"]["clues"]["note"]
    assert three_flags["breakdown"]["clues"]["points"] == 10
    assert three_flags["false_flag_count"] == 3
    # Unknown IDs are ignored, so they never count as false flags.
    assert many_flags["false_flag_count"] == 2


def test_reasoning_length_ladder():
    scenario = make_scam_scenario()

    def reasoning_for(text):
        return score_submission(scenario, [], "scam", text)["breakdown"]["reasoning"]

    five_words = reasoning_for("pay fee link urgent one")
    six_words = reasoning_for("pay fee link urgent one two")
    eleven_words = reasoning_for(
        "pay fee link urgent one two three four five six seven"
    )
    twelve_words = reasoning_for(
        "pay fee link urgent one two three four five six seven eight"
    )
    twenty_words = reasoning_for(
        "pay fee link urgent one two three four five six seven eight nine ten "
        "eleven twelve thirteen fourteen fifteen sixteen"
    )

    assert five_words["word_count"] == 5
    assert five_words["points"] == 18
    assert five_words["note"] == "Good reasoning"

    assert six_words["word_count"] == 6
    assert six_words["points"] == 4 + 18 == 22

    assert eleven_words["word_count"] == 11
    assert eleven_words["points"] == 4 + 18 == 22

    assert twelve_words["word_count"] == 12
    assert twelve_words["points"] == 8 + 18 == 26
    assert twelve_words["note"] == "Strong reasoning"

    assert twenty_words["word_count"] == 20
    assert twenty_words["points"] == 30
    assert twenty_words["note"] == "Strong reasoning"

    # Same length, but only one keyword group matched.
    one_group = score_submission(
        scenario,
        [],
        "scam",
        "fee alpha beta gamma delta epsilon zeta eta theta iota kappa",
    )["breakdown"]["reasoning"]
    assert one_group["word_count"] == 11
    assert one_group["matched_labels"] == ["fee"]
    assert one_group["points"] == 4 + 6 == 10
    assert one_group["note"] == "Developing reasoning"


def test_reasoning_points_need_length_and_keyword_coverage():
    scenario = make_scam_scenario()

    strong = score_submission(scenario, [], "scam", PERFECT_SCAM_REASONING)["breakdown"][
        "reasoning"
    ]
    assert strong["word_count"] >= 20
    assert strong["points"] == 30
    assert strong["note"] == "Strong reasoning"

    good = score_submission(
        scenario,
        [],
        "scam",
        "The message asks me to pay a fee within 12 hours, which feels pushy and suspicious overall.",
    )["breakdown"]["reasoning"]
    assert good["matched_labels"] == ["fee", "urgency"]
    assert good["points"] == 8 + 12 == 20
    assert good["note"] == "Good reasoning"

    brief = score_submission(scenario, [], "scam", "A fee is here.")["breakdown"][
        "reasoning"
    ]
    assert brief["matched_labels"] == ["fee"]
    assert brief["points"] == 6
    assert brief["note"] == "Brief reasoning"

    no_keywords = score_submission(
        scenario,
        [],
        "scam",
        "Something about this message feels really off to me right now today.",
    )["breakdown"]["reasoning"]
    assert no_keywords["matched_labels"] == []
    assert no_keywords["points"] == 8
    assert no_keywords["note"] == "Brief reasoning"


def test_keyword_matching_respects_word_boundaries_and_plurals():
    scenario = {
        "id": "boundary-case",
        "verdict": "legitimate",
        "evidence": {
            "title": "Test",
            "subtitle": "Simulated",
            "blocks": [
                {
                    "type": "sms",
                    "segments": [{"id": "s1", "text": "Nothing unusual here."}],
                }
            ],
        },
        "clues": [],
        "reasoning_keywords": [
            {"label": "fee", "terms": ["fee"]},
            {"label": "pin", "terms": ["pin"]},
        ],
        "report": {
            "summary": "Summary",
            "legit_signals": ["Looks normal."],
            "next_steps": ["Nothing to do."],
            "lesson": "Lesson",
        },
    }

    embedded = score_submission(
        scenario,
        [],
        "legitimate",
        "My coffee order was shipped quickly and I need to spin a story about it today.",
    )["breakdown"]["reasoning"]
    assert embedded["matched_labels"] == []

    plurals = score_submission(
        scenario,
        [],
        "legitimate",
        "There were hidden fees listed and the app asked for my pins twice today.",
    )["breakdown"]["reasoning"]
    assert plurals["matched_labels"] == ["fee", "pin"]

    multiword = score_submission(
        make_scam_scenario(),
        [],
        "scam",
        "It warns that something happens in 12  hours, which is a 12-hour pressure tactic used by scammers often.",
    )["breakdown"]["reasoning"]
    assert multiword["matched_labels"] == ["urgency"]


def test_rating_thresholds():
    scenario = make_scam_scenario()
    perfect_reasoning = PERFECT_SCAM_REASONING

    outstanding = score_submission(
        scenario, ["s2", "s3", "s4"], "scam", perfect_reasoning
    )
    strong = score_submission(scenario, [], "scam", perfect_reasoning)
    developing = score_submission(
        scenario, [], "scam", "It looks like a fee thing."
    )
    keep_training = score_submission(scenario, [], "unsure", "Not sure about this at all.")

    assert outstanding["score"] == 120
    assert outstanding["rating"] == "Outstanding investigation"
    assert strong["score"] == 80
    assert strong["rating"] == "Strong investigation"
    assert developing["score"] == 60
    assert developing["rating"] == "Developing investigation"
    assert keep_training["score"] == 4
    assert keep_training["rating"] == "Keep training"


@pytest.mark.parametrize(
    ("decision", "reasoning", "selected", "message"),
    [
        (None, "A long enough explanation here.", [], "Choose Scam"),
        ("", "A long enough explanation here.", [], "Choose Scam"),
        ("maybe", "A long enough explanation here.", [], "Choose Scam"),
        ("scam", "", [], "explain your reasoning"),
        ("scam", None, [], "explain your reasoning"),
        ("scam", "   short   ", [], "explain your reasoning"),
        ("scam", 1234567890123, [], "Reasoning must be text"),
        ("scam", "x" * 801, [], "800 characters or fewer"),
        ("scam", "A long enough explanation here.", "s1", "Clue selection is invalid"),
        ("scam", "A long enough explanation here.", [1], "Clue selection is invalid"),
        ("scam", "A long enough explanation here.", [""], "Clue selection is invalid"),
        ("scam", "A long enough explanation here.", None, "Clue selection is invalid"),
        (
            "scam",
            "A long enough explanation here.",
            [f"s{i}" for i in range(201)],
            "Clue selection is invalid",
        ),
    ],
)
def test_invalid_submissions_raise_submission_error(decision, reasoning, selected, message):
    with pytest.raises(SubmissionError, match=message):
        score_submission(make_scam_scenario(), selected, decision, reasoning)


def test_reasoning_of_exactly_ten_and_eight_hundred_characters_is_accepted():
    scenario = make_scam_scenario()

    shortest = score_submission(scenario, [], "scam", "1234567890")
    longest = score_submission(scenario, [], "scam", "a" * 800)

    assert shortest["score"] == 50
    assert longest["score"] == 50


def test_real_catalog_case_scores_end_to_end():
    scenario = get_scenario("parcel-redelivery-sms")
    assert scenario is not None

    public = build_public_scenario(scenario)
    public_text = repr(public)
    assert "Unexpected payment request" not in public_text

    result = score_submission(
        scenario,
        [clue["segment_id"] for clue in scenario["clues"]],
        scenario["verdict"],
        PERFECT_SCAM_REASONING,
    )

    assert result["score"] == 120
    assert result["rating"] == "Outstanding investigation"
    assert len(result["clues"]) == 3
    assert all(clue["found"] for clue in result["clues"])
    assert result["report"]["next_steps"]
    assert result["report"]["lesson"] == scenario["report"]["lesson"]
    assert result["report"]["summary"] == scenario["report"]["summary"]
