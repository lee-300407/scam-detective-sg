"""Score investigation submissions on verdict, clue detection, and reasoning."""

import re

VALID_DECISIONS = ("scam", "legitimate", "unsure")
DECISION_LABELS = {"scam": "Scam", "legitimate": "Legitimate", "unsure": "Unsure"}

MAX_DECISION_POINTS = 50
MAX_CLUE_POINTS = 40
MAX_REASONING_POINTS = 30
MAX_TOTAL_POINTS = MAX_DECISION_POINTS + MAX_CLUE_POINTS + MAX_REASONING_POINTS

MIN_REASONING_LENGTH = 10
MAX_REASONING_LENGTH = 800
FALSE_FLAG_PENALTY = 10
MAX_SELECTED_SEGMENTS = 200

_WORD_PATTERN = re.compile(r"[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*")


class SubmissionError(ValueError):
    """Raised when a submission is incomplete or malformed."""


def _pluralize(count: int, singular: str, plural: str | None = None) -> str:
    return singular if count == 1 else (plural or f"{singular}s")


def _contains_term(text: str, term: str) -> bool:
    normalized = re.sub(r"\s+", " ", term.strip().lower())
    if not normalized:
        return False
    suffix = r"(?:s|es)?" if normalized[-1].isalpha() else ""
    pattern = rf"(?<![a-z0-9]){re.escape(normalized)}{suffix}(?![a-z0-9])"
    return re.search(pattern, text) is not None


def _score_reasoning(reasoning: str, keyword_groups: list[dict]) -> dict:
    word_count = len(_WORD_PATTERN.findall(reasoning))
    if word_count >= 20:
        length_points = 12
    elif word_count >= 12:
        length_points = 8
    elif word_count >= 6:
        length_points = 4
    else:
        length_points = 0

    normalized_text = re.sub(r"\s+", " ", reasoning.lower())
    matched_labels = [
        group["label"]
        for group in keyword_groups
        if any(_contains_term(normalized_text, term) for term in group["terms"])
    ]
    keyword_points = min(18, 6 * len(matched_labels))
    points = min(MAX_REASONING_POINTS, length_points + keyword_points)

    if points >= 26:
        note = "Strong reasoning"
        feedback = (
            "Strong reasoning. You backed up your call with specific details from the message."
        )
    elif points >= 18:
        note = "Good reasoning"
        feedback = (
            "Good reasoning. Add one more specific detail or explain how the clues connect "
            "to your verdict."
        )
    elif points >= 10:
        note = "Developing reasoning"
        feedback = (
            "Developing reasoning. Mention specific details from the message and why they "
            "shaped your call."
        )
    else:
        note = "Brief reasoning"
        feedback = (
            "Brief reasoning. Explain which details looked suspicious or trustworthy, and why."
        )

    return {
        "points": points,
        "max": MAX_REASONING_POINTS,
        "note": note,
        "feedback": feedback,
        "matched_labels": matched_labels,
        "word_count": word_count,
    }


def score_submission(
    scenario: dict,
    selected_segments: list,
    decision,
    reasoning,
) -> dict:
    """Return a complete score breakdown and debrief for one case submission."""
    if not isinstance(decision, str) or decision.strip().lower() not in VALID_DECISIONS:
        raise SubmissionError("Choose Scam, Legitimate, or Unsure before submitting.")
    decision = decision.strip().lower()

    if reasoning is None:
        reasoning = ""
    if not isinstance(reasoning, str):
        raise SubmissionError("Reasoning must be text.")
    reasoning = reasoning.strip()
    if len(reasoning) < MIN_REASONING_LENGTH:
        raise SubmissionError(
            "Please explain your reasoning in at least a short sentence."
        )
    if len(reasoning) > MAX_REASONING_LENGTH:
        raise SubmissionError(
            f"Keep your reasoning to {MAX_REASONING_LENGTH} characters or fewer."
        )

    if not isinstance(selected_segments, list) or len(selected_segments) > MAX_SELECTED_SEGMENTS:
        raise SubmissionError("Clue selection is invalid.")
    if any(not isinstance(item, str) or not item for item in selected_segments):
        raise SubmissionError("Clue selection is invalid.")

    segment_lookup = {}
    for block in scenario["evidence"]["blocks"]:
        for segment in block["segments"]:
            segment_lookup[segment["id"]] = segment["text"]

    selected = {item for item in selected_segments if item in segment_lookup}

    expected = scenario["verdict"]
    expected_label = DECISION_LABELS[expected]
    player_label = DECISION_LABELS[decision]
    is_correct = decision == expected
    decision_points = MAX_DECISION_POINTS if is_correct else 0

    if is_correct:
        decision_note = "Correct verdict"
    elif decision == "unsure":
        decision_note = "Unsure does not count as a correct verdict"
    else:
        decision_note = f"Incorrect verdict — you chose {player_label}"

    clues = scenario["clues"]
    clue_segments = {clue["segment_id"] for clue in clues}
    hit_segments = selected & clue_segments
    false_flag_count = len(selected - clue_segments)

    if clues:
        hit_count = len(hit_segments)
        clue_points = (
            round(MAX_CLUE_POINTS * (2 * hit_count) / (len(clues) + len(selected)))
            if selected
            else 0
        )
        clue_note = f"{hit_count} of {len(clues)} {_pluralize(len(clues), 'clue')} found"
        if false_flag_count:
            clue_note += f" · {false_flag_count} false {_pluralize(false_flag_count, 'flag')}"
        clue_total = len(clues)
        clue_found = hit_count
    else:
        clue_points = max(0, MAX_CLUE_POINTS - FALSE_FLAG_PENALTY * false_flag_count)
        if false_flag_count:
            clue_note = (
                f"{false_flag_count} {_pluralize(false_flag_count, 'detail')} wrongly flagged"
            )
        else:
            clue_note = "No suspicious details flagged"
        clue_total = 0
        clue_found = 0

    clue_results = [
        {
            "id": clue["id"],
            "label": clue["label"],
            "category": clue["category"],
            "explanation": clue["explanation"],
            "found": clue["segment_id"] in selected,
            "excerpt": segment_lookup.get(clue["segment_id"], ""),
        }
        for clue in clues
    ]

    reasoning_breakdown = _score_reasoning(reasoning, scenario["reasoning_keywords"])

    total = decision_points + clue_points + reasoning_breakdown["points"]
    if total >= 100:
        rating = "Outstanding investigation"
    elif total >= 80:
        rating = "Strong investigation"
    elif total >= 55:
        rating = "Developing investigation"
    else:
        rating = "Keep training"

    raw_report = scenario["report"]
    report = {
        "summary": raw_report["summary"],
        "danger": raw_report.get("danger"),
        "legit_signals": list(raw_report.get("legit_signals", [])),
        "next_steps": list(raw_report["next_steps"]),
        "lesson": raw_report["lesson"],
    }

    return {
        "score": total,
        "max_score": MAX_TOTAL_POINTS,
        "rating": rating,
        "is_correct": is_correct,
        "verdict": {
            "expected": expected,
            "expected_label": expected_label,
            "player": decision,
            "player_label": player_label,
        },
        "breakdown": {
            "decision": {
                "points": decision_points,
                "max": MAX_DECISION_POINTS,
                "note": decision_note,
            },
            "clues": {
                "points": clue_points,
                "max": MAX_CLUE_POINTS,
                "found": clue_found,
                "total": clue_total,
                "false_flags": false_flag_count,
                "note": clue_note,
            },
            "reasoning": reasoning_breakdown,
        },
        "clues": clue_results,
        "false_flag_count": false_flag_count,
        "report": report,
    }
