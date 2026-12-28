"""Scam Detective SG Flask application."""

from flask import Flask, abort, jsonify, render_template, request

from config import Config
from models import database_is_ready, init_db
from services.ai_service import (
    AI_DISCLAIMER,
    EXAMPLE_MESSAGES,
    MAX_MESSAGE_LENGTH,
    MIN_MESSAGE_LENGTH,
    AnalysisError,
    analyze_message,
)
from services.scenario_service import (
    build_public_scenario,
    get_next_scenario,
    get_scenario,
    load_scenarios,
)
from services.scoring_service import SubmissionError, score_submission

DIFFICULTY_LEVELS = ("beginner", "intermediate", "expert")

INITIAL_PLAYER = {
    "level": 1,
    "rank": "Rookie Investigator",
    "points": 0,
    "cases_completed": 0,
    "accuracy": 0,
    "streak": 0,
    "level_progress": 0,
}


def build_progress_catalog(scenarios):
    """Return the scenario metadata the browser needs to track progress."""
    return [
        {
            "id": scenario["id"],
            "title": scenario["title"],
            "difficulty": scenario["difficulty"],
            "category": scenario["category"],
            "channel": scenario["channel"],
        }
        for scenario in scenarios
    ]


def create_app(config_object: type = Config) -> Flask:
    """Build the Flask application using the supplied config class."""
    app = Flask(__name__)
    app.config.from_object(config_object)
    app.json.ensure_ascii = False

    init_db(app.config["DATABASE_PATH"])

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/dashboard")
    def dashboard():
        scenarios = load_scenarios()
        difficulty_counts = {
            level: sum(1 for item in scenarios if item["difficulty"] == level)
            for level in DIFFICULTY_LEVELS
        }
        return render_template(
            "dashboard.html",
            player=dict(INITIAL_PLAYER),
            scenarios=scenarios,
            difficulty_levels=DIFFICULTY_LEVELS,
            difficulty_counts=difficulty_counts,
            progress_catalog=build_progress_catalog(scenarios),
        )

    @app.get("/progress")
    def progress():
        scenarios = load_scenarios()
        return render_template(
            "progress.html",
            scenario_count=len(scenarios),
            progress_catalog=build_progress_catalog(scenarios),
        )

    @app.get("/investigation/<scenario_id>")
    def investigation(scenario_id):
        scenario = get_scenario(scenario_id)
        if scenario is None:
            abort(404)
        return render_template(
            "investigation.html",
            scenario=build_public_scenario(scenario),
            next_case=get_next_scenario(scenario_id),
            progress_catalog=build_progress_catalog(load_scenarios()),
        )

    @app.post("/api/investigations/<scenario_id>/submit")
    def api_submit_investigation(scenario_id):
        scenario = get_scenario(scenario_id)
        if scenario is None:
            return jsonify({"error": "Case file not found. It may have been removed."}), 404

        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Send your investigation as a JSON object."}), 400

        try:
            result = score_submission(
                scenario=scenario,
                selected_segments=payload.get("selected_segments", []),
                decision=payload.get("decision"),
                reasoning=payload.get("reasoning", ""),
            )
        except SubmissionError as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify(result)

    @app.get("/analysis")
    def analysis():
        return render_template(
            "analysis.html",
            ai_configured=bool(app.config["QWEN_API_KEY"]),
            min_length=MIN_MESSAGE_LENGTH,
            max_length=MAX_MESSAGE_LENGTH,
            examples=EXAMPLE_MESSAGES,
            disclaimer=AI_DISCLAIMER,
        )

    @app.post("/api/analysis")
    def api_analysis():
        payload = request.get_json(silent=True)
        if not isinstance(payload, dict):
            return jsonify({"error": "Send your message as a JSON object."}), 400

        try:
            result = analyze_message(
                payload.get("message"),
                api_key=app.config["QWEN_API_KEY"],
                base_url=app.config["QWEN_BASE_URL"],
                model=app.config["QWEN_MODEL"],
                timeout=app.config["AI_REQUEST_TIMEOUT"],
            )
        except AnalysisError as exc:
            return jsonify({"error": str(exc), "code": exc.code}), exc.status_code

        return jsonify(result)

    @app.get("/health")
    def health():
        db_ready = database_is_ready(app.config["DATABASE_PATH"])
        payload = {
            "status": "ok" if db_ready else "degraded",
            "service": "scam-detective-sg",
            "database": "ready" if db_ready else "unavailable",
            "ai_configured": bool(app.config["QWEN_API_KEY"]),
        }
        return jsonify(payload), 200 if db_ready else 503

    @app.errorhandler(404)
    def not_found(_error):
        return (
            render_template(
                "error.html",
                code=404,
                title="Page not found",
                message="The page you are looking for does not exist or has moved.",
            ),
            404,
        )

    @app.errorhandler(500)
    def server_error(_error):
        return (
            render_template(
                "error.html",
                code=500,
                title="Something went wrong",
                message="The investigation platform hit an unexpected error. Please try again.",
            ),
            500,
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(
        host=app.config["HOST"],
        port=app.config["PORT"],
        debug=app.config["DEBUG"],
    )
