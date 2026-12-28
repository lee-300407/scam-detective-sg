"""Tests for the progress and achievements pages (Phase 5)."""

import json
import re

import pytest

from app import create_app
from config import Config
from services.scenario_service import load_scenarios


@pytest.fixture()
def client(tmp_path):
    class TestConfig(Config):
        TESTING = True
        SECRET_KEY = "test-secret"
        DATABASE_PATH = str(tmp_path / "progress_test.db")
        QWEN_API_KEY = ""

    app = create_app(TestConfig)
    return app.test_client()


def _extract_catalog(html):
    match = re.search(
        r'<script type="application/json" id="progress-catalog">(.*?)</script>',
        html,
        re.DOTALL,
    )
    assert match, "progress catalog JSON script is missing"
    return json.loads(match.group(1))


def test_progress_page_renders_record_sections(client):
    response = client.get("/progress")
    html = response.get_data(as_text=True)

    assert response.status_code == 200
    assert "Progress &amp; Achievements · Scam Detective SG" in html
    assert (
        '<a class="site-nav__link is-active" href="/progress" aria-current="page">Progress</a>'
        in html
    )
    assert 'class="progress-page"' in html
    assert "data-progress-page" in html
    assert "Saved in this browser" in html

    for label in (
        "Current level",
        "Total points",
        "Cases completed",
        "Correct answers",
        "Accuracy",
        "Badges",
        "Recent investigations",
    ):
        assert label in html

    for hook in (
        "data-progress-level",
        "data-progress-rank",
        "data-progress-level-bar",
        "data-progress-level-fill",
        "data-progress-level-hint",
        "data-progress-points",
        "data-progress-cases",
        "data-progress-correct",
        "data-progress-accuracy",
        "data-badge-count",
        "data-badge-grid",
        "data-history-list",
        "data-history-empty",
        "data-reset-progress",
        "data-reset-confirm",
        "data-reset-confirm-yes",
        "data-reset-confirm-no",
        "data-reset-status",
    ):
        assert hook in html, hook

    assert html.count('/ 9</span>') == 2
    assert "No cases closed yet" in html
    assert "Reset local progress" in html
    assert 'data-investigation-url="/investigation/__SCENARIO__"' in html

    progress_js = html.index('src="/static/js/progress.js"')
    page_js = html.index('src="/static/js/progress-page.js"')
    assert progress_js < page_js


def test_progress_catalog_json_matches_scenarios(client):
    html = client.get("/progress").get_data(as_text=True)
    catalog = _extract_catalog(html)
    scenarios = load_scenarios()

    assert [item["id"] for item in catalog] == [item["id"] for item in scenarios]
    for item, scenario in zip(catalog, scenarios):
        assert set(item.keys()) == {
            "id",
            "title",
            "difficulty",
            "category",
            "channel",
        }
        assert item == {
            "id": scenario["id"],
            "title": scenario["title"],
            "difficulty": scenario["difficulty"],
            "category": scenario["category"],
            "channel": scenario["channel"],
        }


def test_nav_links_to_progress_on_every_page(client):
    pages = (
        "/",
        "/dashboard",
        "/progress",
        "/analysis",
        "/investigation/parcel-redelivery-sms",
    )

    for path in pages:
        html = client.get(path).get_data(as_text=True)
        assert 'href="/progress"' in html, path
        assert ">Progress</a>" in html, path


def test_dashboard_includes_progress_hooks_and_catalog(client):
    html = client.get("/dashboard").get_data(as_text=True)
    scenarios = load_scenarios()

    assert '<script type="application/json" id="progress-catalog">' in html
    assert html.index('src="/static/js/progress.js"') < html.index(
        'src="/static/js/dashboard.js"'
    )

    for hook in (
        "data-header-rank",
        "data-player-level",
        "data-player-rank",
        "data-level-progress",
        "data-level-fill",
        "data-level-hint",
        "data-player-points",
        "data-cases-completed",
        "data-player-accuracy",
        "data-player-streak",
        "data-streak-unit",
    ):
        assert hook in html, hook

    assert 'href="/progress"' in html
    assert "View progress" in html

    for scenario in scenarios:
        assert f'data-scenario-id="{scenario["id"]}"' in html
        assert f'data-mission-status="{scenario["id"]}"' in html

    catalog = _extract_catalog(html)
    assert len(catalog) == len(scenarios)


def test_investigation_page_includes_progress_hooks_without_catalog_answers(client):
    html = client.get("/investigation/parcel-redelivery-sms").get_data(as_text=True)

    for hook in (
        'data-scenario-title="',
        'data-scenario-difficulty="beginner"',
        'data-scenario-category="Parcel delivery"',
        'data-scenario-channel="SMS"',
        "data-progress-update",
        "data-progress-update-title",
        "data-progress-update-copy",
        "data-new-badges",
    ):
        assert hook in html, hook

    assert "View progress &amp; badges" in html
    assert html.index('src="/static/js/progress.js"') < html.index(
        'src="/static/js/investigation.js"'
    )

    catalog = _extract_catalog(html)
    assert len(catalog) == len(load_scenarios())
    for raw in catalog:
        assert "verdict" not in raw
        assert "clues" not in raw
        assert "report" not in raw
