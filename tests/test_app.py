import re

import pytest

import app as app_module
from app import create_app
from config import Config
from services.ai_service import EXAMPLE_MESSAGES, AnalysisError
from services.scenario_service import (
    build_public_scenario,
    get_next_scenario,
    get_scenario,
    load_scenarios,
)

PERFECT_REASONING = (
    "The message asks me to pay a fee within 12 hours and sends me to a "
    "look-alike link instead of the official app, so I would verify the "
    "account independently before trusting the request or clicking anything."
)
LEGIT_REASONING = (
    "The message is legitimate because it asks for no payment, quotes an "
    "expected parcel reference number, and tells me to check the details "
    "in the official SwiftParcel app before collecting it."
)


@pytest.fixture()
def client(tmp_path):
    class TestConfig(Config):
        TESTING = True
        SECRET_KEY = "test-secret"
        DATABASE_PATH = str(tmp_path / "test_scam_detective.db")
        QWEN_API_KEY = ""

    app = create_app(TestConfig)
    return app.test_client()


@pytest.fixture()
def configured_client(tmp_path):
    class ConfiguredConfig(Config):
        TESTING = True
        SECRET_KEY = "test-secret"
        DATABASE_PATH = str(tmp_path / "configured_scam_detective.db")
        QWEN_API_KEY = "test-key-should-not-leak"
        QWEN_BASE_URL = "https://qwen.example/v1"
        QWEN_MODEL = "qwen-test"
        AI_REQUEST_TIMEOUT = 7

    app = create_app(ConfiguredConfig)
    return app.test_client()


def _analyze_button_tag(html):
    match = re.search(r"<button[^>]*data-analyze-button[^>]*>", html)
    assert match, "Analyze button not found"
    return match.group(0)


def test_landing_page_renders_all_sections(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Think Before" in response.data
    assert b"Start Investigation" in response.data
    assert b"Preview a case" in response.data
    assert b"Investigate" in response.data
    assert b"Detect" in response.data
    assert b"Learn" in response.data
    assert b"Case preview" in response.data
    assert b'href="/dashboard"' in response.data


def test_dashboard_renders_stats_and_mission_catalog(client):
    response = client.get("/dashboard")

    assert response.status_code == 200
    for label in (
        b"Player level",
        b"Total points",
        b"Cases completed",
        b"Accuracy",
        b"Current streak",
        b"Available investigations",
        b"Beginner",
        b"Intermediate",
        b"Expert",
    ):
        assert label in response.data

    assert b"The $2.99 Parcel" in response.data
    assert b"Guaranteed Returns" in response.data
    assert b"data-mission-card" in response.data
    assert b"data-filter=\"all\"" in response.data


def test_health_reports_database_and_ai_configuration(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {
        "status": "ok",
        "service": "scam-detective-sg",
        "database": "ready",
        "ai_configured": False,
    }


def test_unknown_route_renders_error_page(client):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert b"Page not found" in response.data
    assert b"Return to home" in response.data


def test_health_returns_503_when_database_is_missing(tmp_path):
    class BrokenConfig(Config):
        TESTING = True
        DATABASE_PATH = str(tmp_path / "database.db")
        QWEN_API_KEY = ""

    app = create_app(BrokenConfig)
    (tmp_path / "database.db").unlink()

    response = app.test_client().get("/health")

    assert response.status_code == 503
    assert response.get_json()["status"] == "degraded"
    assert response.get_json()["database"] == "unavailable"


def test_dashboard_links_each_mission_to_its_investigation(client):
    response = client.get("/dashboard")
    html = response.get_data(as_text=True)
    scenarios = load_scenarios()

    assert response.status_code == 200
    assert html.count("Start investigation") >= len(scenarios)
    for scenario in scenarios:
        assert f'href="/investigation/{scenario["id"]}"' in html


def test_every_investigation_page_renders_evidence_and_controls(client):
    for summary in load_scenarios():
        full = get_scenario(summary["id"])
        public = build_public_scenario(full)
        response = client.get(f"/investigation/{summary['id']}")
        html = response.get_data(as_text=True)

        assert response.status_code == 200, summary["id"]
        assert summary["title"] in html
        assert full["summary"] in html
        assert f'data-scenario-id="{summary["id"]}"' in html
        assert f'data-submit-url="/api/investigations/{summary["id"]}/submit"' in html

        segments = [
            segment
            for block in public["evidence"]["blocks"]
            for segment in block["segments"]
        ]
        assert html.count('class="evidence-segment"') == len(segments)
        for segment in segments:
            assert html.count(f'data-segment-id="{segment["id"]}"') == 1
            assert f'data-segment-id="{segment["id"]}" aria-pressed="false"' in html
        assert 'type="button" class="evidence-segment"' in html

        next_case = get_next_scenario(summary["id"])
        assert f'href="/investigation/{next_case["id"]}"' in html
        assert f"Next case: {next_case['title']}" in html

        for text in (
            "Examine the evidence",
            "Flag suspicious clues",
            "Make your call",
            "Explain your reasoning",
            "Submit investigation",
            "Investigation report",
            "Correct answer",
            "Cybersecurity lesson",
        ):
            assert text in html, (summary["id"], text)

        for value in ("scam", "legitimate", "unsure"):
            assert f'name="decision" value="{value}"' in html
        assert 'id="reasoning-input"' in html
        assert "data-submit-button disabled" in html
        assert "data-clear-selection disabled" in html
        assert "data-report" in html
        assert 'href="/dashboard#missions"' in html


def test_investigation_pages_do_not_leak_answers(client):
    for summary in load_scenarios():
        full = get_scenario(summary["id"])
        html = client.get(f"/investigation/{summary['id']}").get_data(as_text=True)
        report = full["report"]

        sensitive = [
            report["summary"],
            report["lesson"],
            *([report["danger"]] if report.get("danger") else []),
            *report.get("legit_signals", []),
            *report["next_steps"],
            *(clue["explanation"] for clue in full["clues"]),
        ]
        for value in sensitive:
            assert value not in html, (summary["id"], value)

        for marker in ("segment_id", "verdict", "clues", "reasoning_keywords"):
            assert f'"{marker}"' not in html, (summary["id"], marker)


def test_unknown_investigation_returns_404_page(client):
    response = client.get("/investigation/not-a-real-case")

    assert response.status_code == 404
    assert b"Page not found" in response.data
    assert b"Return to home" in response.data


def test_submit_perfect_scam_investigation(client):
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit",
        json={
            "decision": "scam",
            "selected_segments": ["s2", "s3", "s5"],
            "reasoning": PERFECT_REASONING,
        },
    )

    assert response.status_code == 200
    assert response.is_json
    data = response.get_json()
    assert data["score"] == 120
    assert data["max_score"] == 120
    assert data["rating"] == "Outstanding investigation"
    assert data["is_correct"] is True
    assert data["verdict"] == {
        "expected": "scam",
        "expected_label": "Scam",
        "player": "scam",
        "player_label": "Scam",
    }
    assert data["breakdown"]["decision"] == {
        "points": 50,
        "max": 50,
        "note": "Correct verdict",
    }
    assert data["breakdown"]["clues"]["points"] == 40
    assert data["breakdown"]["clues"]["max"] == 40
    assert data["breakdown"]["clues"]["found"] == 3
    assert data["breakdown"]["clues"]["total"] == 3
    assert data["breakdown"]["clues"]["false_flags"] == 0
    assert data["breakdown"]["reasoning"]["points"] == 30
    assert data["breakdown"]["reasoning"]["max"] == 30
    assert data["breakdown"]["reasoning"]["matched_labels"] == [
        "unexpected fee",
        "urgency",
        "look-alike link",
        "verify through the official app",
    ]
    assert data["false_flag_count"] == 0
    assert [clue["found"] for clue in data["clues"]] == [True, True, True]
    assert all(clue["excerpt"] for clue in data["clues"])
    assert data["report"]["summary"]
    assert data["report"]["danger"]
    assert data["report"]["legit_signals"] == []
    assert data["report"]["next_steps"]
    assert data["report"]["lesson"]


def test_submit_success_does_not_echo_raw_player_input(client):
    marker = "<script>alert('xss')</script>"
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit",
        json={
            "decision": "scam",
            "selected_segments": ["s2"],
            "reasoning": f"{marker} This message asks for a fee, which is suspicious.",
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert marker not in response.get_data(as_text=True)
    assert marker not in str(data)


def test_submit_partially_correct_unsure_investigation(client):
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit",
        json={
            "decision": "unsure",
            "selected_segments": ["s2", "s4", "s1"],
            "reasoning": "I am not sure about the fee, so I would check the official app first.",
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["is_correct"] is False
    assert data["verdict"]["expected"] == "scam"
    assert data["verdict"]["player"] == "unsure"
    assert data["verdict"]["player_label"] == "Unsure"
    assert data["breakdown"]["decision"]["points"] == 0
    assert "Unsure" in data["breakdown"]["decision"]["note"]
    # 1 hit with 3 total flags: round(40 * 2 / 6) = 13.
    assert data["breakdown"]["clues"]["points"] == 13
    assert data["breakdown"]["clues"]["found"] == 1
    assert data["breakdown"]["clues"]["false_flags"] == 2
    assert data["breakdown"]["reasoning"]["points"] == 20
    assert data["false_flag_count"] == 2
    assert data["score"] == 13 + 20
    assert data["rating"] == "Keep training"
    assert data["report"]["danger"]
    assert data["report"]["lesson"]


def test_submit_wrong_verdict_still_reveals_the_report(client):
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit",
        json={
            "decision": "legitimate",
            "selected_segments": [],
            "reasoning": "This looks like a normal delivery update to me.",
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["is_correct"] is False
    assert data["verdict"]["player"] == "legitimate"
    assert data["verdict"]["expected"] == "scam"
    assert data["verdict"]["expected_label"] == "Scam"
    assert data["breakdown"]["decision"]["points"] == 0
    assert data["breakdown"]["decision"]["note"] == "Incorrect verdict — you chose Legitimate"
    assert data["breakdown"]["clues"]["points"] == 0
    assert data["report"]["summary"]
    assert data["report"]["next_steps"]
    assert data["report"]["lesson"]
    assert data["score"] == sum(
        data["breakdown"][part]["points"] for part in ("decision", "clues", "reasoning")
    )


def test_submit_legitimate_case_rewards_flagging_nothing(client):
    response = client.post(
        "/api/investigations/parcel-collection-notice/submit",
        json={
            "decision": "legitimate",
            "selected_segments": [],
            "reasoning": LEGIT_REASONING,
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["score"] == 120
    assert data["rating"] == "Outstanding investigation"
    assert data["is_correct"] is True
    assert data["verdict"]["expected"] == "legitimate"
    assert data["breakdown"]["decision"]["points"] == 50
    assert data["breakdown"]["clues"]["points"] == 40
    assert data["breakdown"]["clues"]["found"] == 0
    assert data["breakdown"]["clues"]["total"] == 0
    assert data["breakdown"]["clues"]["false_flags"] == 0
    assert data["breakdown"]["reasoning"]["points"] == 30
    assert data["clues"] == []
    assert data["false_flag_count"] == 0
    assert data["report"]["danger"] is None
    assert data["report"]["legit_signals"]
    assert data["report"]["next_steps"]
    assert data["report"]["lesson"]


def test_submit_false_flags_on_legitimate_case_reduce_score(client):
    response = client.post(
        "/api/investigations/genuine-card-alert/submit",
        json={
            "decision": "legitimate",
            "selected_segments": ["s1", "s2"],
            "reasoning": LEGIT_REASONING,
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["is_correct"] is True
    assert data["breakdown"]["decision"]["points"] == 50
    assert data["breakdown"]["clues"]["points"] == 20
    assert data["breakdown"]["clues"]["false_flags"] == 2
    assert data["false_flag_count"] == 2
    assert "wrongly flagged" in data["breakdown"]["clues"]["note"]
    assert data["clues"] == []
    assert data["score"] == sum(
        data["breakdown"][part]["points"] for part in ("decision", "clues", "reasoning")
    )


def test_submit_ignores_unknown_segment_ids(client):
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit",
        json={
            "decision": "scam",
            "selected_segments": ["s2", "s3", "s5", "ghost", "s99"],
            "reasoning": PERFECT_REASONING,
        },
    )

    assert response.status_code == 200
    data = response.get_json()
    assert data["score"] == 120
    assert data["false_flag_count"] == 0
    assert data["breakdown"]["clues"]["points"] == 40


@pytest.mark.parametrize(
    ("payload", "expected_error"),
    [
        (
            {"selected_segments": [], "reasoning": PERFECT_REASONING},
            "Choose Scam, Legitimate, or Unsure",
        ),
        (
            {
                "decision": "maybe",
                "selected_segments": [],
                "reasoning": PERFECT_REASONING,
            },
            "Choose Scam, Legitimate, or Unsure",
        ),
        (
            {"decision": "scam", "selected_segments": [], "reasoning": "Too short"},
            "explain your reasoning",
        ),
        (
            {"decision": "scam", "selected_segments": [], "reasoning": None},
            "explain your reasoning",
        ),
        (
            {"decision": "scam", "selected_segments": [], "reasoning": "   "},
            "explain your reasoning",
        ),
        (
            {
                "decision": "scam",
                "selected_segments": "s2",
                "reasoning": PERFECT_REASONING,
            },
            "Clue selection is invalid",
        ),
        (
            {
                "decision": "scam",
                "selected_segments": [123],
                "reasoning": PERFECT_REASONING,
            },
            "Clue selection is invalid",
        ),
        (
            {
                "decision": "scam",
                "selected_segments": None,
                "reasoning": PERFECT_REASONING,
            },
            "Clue selection is invalid",
        ),
        (
            {
                "decision": "scam",
                "selected_segments": [f"s{i}" for i in range(201)],
                "reasoning": PERFECT_REASONING,
            },
            "Clue selection is invalid",
        ),
        (
            {
                "decision": "scam",
                "selected_segments": [],
                "reasoning": 12345,
            },
            "Reasoning must be text",
        ),
        (
            {
                "decision": "scam",
                "selected_segments": [],
                "reasoning": "x" * 801,
            },
            "800 characters or fewer",
        ),
    ],
)
def test_submit_rejects_invalid_payloads(client, payload, expected_error):
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit", json=payload
    )

    assert response.status_code == 400
    assert response.is_json
    assert expected_error in response.get_json()["error"]


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {},
        {"data": "{not valid json", "content_type": "application/json"},
        {"data": "[1, 2]", "content_type": "application/json"},
        {"json": ["s2"]},
        {"json": "just a string"},
    ],
)
def test_submit_requires_a_json_object(client, request_kwargs):
    response = client.post(
        "/api/investigations/parcel-redelivery-sms/submit", **request_kwargs
    )

    assert response.status_code == 400
    assert response.get_json()["error"] == "Send your investigation as a JSON object."


def test_submit_unknown_scenario_returns_json_404(client):
    response = client.post(
        "/api/investigations/not-a-real-case/submit",
        json={
            "decision": "scam",
            "selected_segments": [],
            "reasoning": PERFECT_REASONING,
        },
    )

    assert response.status_code == 404
    assert response.is_json
    assert response.get_json() == {
        "error": "Case file not found. It may have been removed."
    }


def test_submit_endpoint_rejects_get(client):
    response = client.get("/api/investigations/parcel-redelivery-sms/submit")

    assert response.status_code == 405


def test_landing_page_links_to_ai_analysis(client):
    html = client.get("/").get_data(as_text=True)

    assert 'href="/analysis"' in html
    assert "Check a message with AI" in html
    assert ">AI Analysis</a>" in html


def test_dashboard_links_to_ai_analysis(client):
    html = client.get("/dashboard").get_data(as_text=True)

    assert 'class="ai-callout"' in html
    assert "Got a suspicious message in real life?" in html
    assert "Try AI Scam Analysis" in html
    assert 'href="/analysis"' in html


def test_investigation_nav_links_to_ai_analysis(client):
    html = client.get("/investigation/parcel-redelivery-sms").get_data(as_text=True)

    assert 'href="/analysis"' in html


def test_analysis_page_renders_form_and_setup_notice_when_unconfigured(client):
    response = client.get("/analysis")
    html = response.get_data(as_text=True)
    button_tag = _analyze_button_tag(html)

    assert response.status_code == 200
    assert "AI Scam Analysis" in html
    assert "data-analysis" in html
    assert 'data-analyze-url="/api/analysis"' in html
    assert 'data-ai-configured="false"' in html
    assert 'data-min-length="10"' in html
    assert 'data-max-length="4000"' in html
    assert "AI analysis is not connected yet" in html
    assert "QWEN_API_KEY" in html
    assert "DASHSCOPE_API_KEY" in html
    assert "disabled" in button_tag
    assert 'aria-disabled="true"' in button_tag
    assert "AI analysis becomes available once QWEN_API_KEY is set on the server." in html
    assert html.count("data-example-fill") == 3
    assert html.count('class="guide-list__icon"') == 6
    for example in EXAMPLE_MESSAGES:
        assert example["label"] in html
    assert "AI analysis is not a guarantee" in html
    assert "it can miss real scam signs" in html
    assert 'id="message-input"' in html
    assert 'name="message"' in html
    assert 'maxlength="4000"' in html
    assert 'id="message-count"' in html
    assert 'src="/static/js/analysis.js"' in html
    assert (
        '<a class="site-nav__link is-active" href="/analysis" aria-current="page">AI Analysis</a>'
        in html
    )
    for text in ("Low / Medium / High risk", "What Qwen looks for"):
        assert text in html


def test_analysis_page_enables_analyze_button_when_configured(configured_client):
    response = configured_client.get("/analysis")
    html = response.get_data(as_text=True)
    button_tag = _analyze_button_tag(html)

    assert response.status_code == 200
    assert 'data-ai-configured="true"' in html
    assert "AI analysis is not connected yet" not in html
    assert "disabled" not in button_tag
    assert "Paste a message of at least 10 characters to analyze." in html
    assert "test-key-should-not-leak" not in html
    assert configured_client.get("/health").get_json()["ai_configured"] is True


@pytest.mark.parametrize(
    "request_kwargs",
    [
        {},
        {"data": "{not valid json", "content_type": "application/json"},
        {"data": "[1, 2]", "content_type": "application/json"},
        {"json": ["a message"]},
        {"json": "just a string"},
    ],
)
def test_analysis_api_requires_a_json_object(client, request_kwargs):
    response = client.post("/api/analysis", **request_kwargs)

    assert response.status_code == 400
    assert response.get_json() == {"error": "Send your message as a JSON object."}


@pytest.mark.parametrize(
    ("payload", "expected_error"),
    [
        ({}, "Message must be text."),
        ({"message": None}, "Message must be text."),
        ({"message": 12345}, "Message must be text."),
        ({"message": ["text"]}, "Message must be text."),
        ({"message": ""}, "at least 10 characters"),
        ({"message": "   "}, "at least 10 characters"),
        ({"message": "too short"}, "at least 10 characters"),
        ({"message": "x" * 4001}, "4,000 characters or fewer"),
    ],
)
def test_analysis_api_rejects_invalid_messages(client, payload, expected_error):
    response = client.post("/api/analysis", json=payload)
    data = response.get_json()

    assert response.status_code == 400
    assert response.is_json
    assert expected_error in data["error"]
    assert data["code"] == "invalid_message"


def test_analysis_api_reports_missing_configuration(client):
    response = client.post(
        "/api/analysis",
        json={"message": "Your parcel is waiting. Pay now at example.test today."},
    )
    data = response.get_json()

    assert response.status_code == 503
    assert data["code"] == "not_configured"
    assert "QWEN_API_KEY" in data["error"]


def test_analysis_api_returns_ai_analysis(configured_client, monkeypatch):
    captured = {}
    analysis = {
        "risk_level": "high",
        "risk_label": "High risk",
        "headline": "Strong scam signs. Do not act on this message.",
        "meaning": "Do not reply, tap links, send money, or share personal details.",
        "empty_clues": "No single phrase stood out, but the overall pattern looks dangerous.",
        "summary": "The message pressures you to pay a fee through a link.",
        "clues": [
            {
                "phrase": "Pay now",
                "category": "Urgency",
                "explanation": "It pushes you to act before checking.",
            }
        ],
        "reasoning": "Pressure plus a link is a common scam pattern.",
        "next_steps": ["Do not tap the link.", "Check the official app."],
        "disclaimer": "AI analysis is not a guarantee.",
    }

    def fake_analyze(message, **kwargs):
        captured["message"] = message
        captured.update(kwargs)
        return analysis

    monkeypatch.setattr(app_module, "analyze_message", fake_analyze)
    message = "  Account frozen: pay $50 now at example.test to unlock it.  "
    response = configured_client.post("/api/analysis", json={"message": message})

    assert response.status_code == 200
    assert response.is_json
    assert response.get_json() == analysis
    assert captured == {
        "message": message,
        "api_key": "test-key-should-not-leak",
        "base_url": "https://qwen.example/v1",
        "model": "qwen-test",
        "timeout": 7,
    }
    assert "test-key-should-not-leak" not in response.get_data(as_text=True)


def test_analysis_api_forwards_service_errors(configured_client, monkeypatch):
    def fake_analyze(message, **kwargs):
        raise AnalysisError(
            "The AI analysis timed out. Please try again in a moment.",
            504,
            "timeout",
        )

    monkeypatch.setattr(app_module, "analyze_message", fake_analyze)
    response = configured_client.post(
        "/api/analysis",
        json={"message": "Pay the fee within 12 hours at example.test."},
    )

    assert response.status_code == 504
    assert response.get_json() == {
        "error": "The AI analysis timed out. Please try again in a moment.",
        "code": "timeout",
    }


def test_analysis_api_rejects_get(client):
    response = client.get("/api/analysis")

    assert response.status_code == 405
