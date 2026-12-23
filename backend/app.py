import os
import time
from collections import defaultdict, deque
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from ai_engine.chat_assistant import SkincareChatAssistant
from ai_engine.skin_scorer import SkinIntelligenceEngine, parse_bool_strict, parse_finite_float, parse_str_list
from backend.database import DailyCheckin, SkinAssessment, db

ROOT_DIR = Path(__file__).resolve().parent.parent
ARTIFACTS_DIR = ROOT_DIR / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

CHAT_RATE_LIMIT = 20          # max chat requests per IP per 60 seconds
CHAT_WINDOW_SEC = 60
_chat_hits: dict[str, deque[float]] = defaultdict(deque)

app = Flask(
    __name__,
    template_folder=str(ROOT_DIR / "frontend" / "templates"),
    static_folder=str(ROOT_DIR / "frontend" / "static"),
)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv(
    "DATABASE_URL", f"sqlite:///{(ARTIFACTS_DIR / 'skin_ai.db').as_posix()}"
)
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 1 * 1024 * 1024  # 1 MB JSON safety cap

db.init_app(app)
with app.app_context():
    db.create_all()

skin_engine = SkinIntelligenceEngine()
chat_assistant = SkincareChatAssistant()


@app.errorhandler(413)
def handle_too_large(_exc):
    return jsonify({"error": "Request payload exceeds 1 MB limit."}), 413


@app.after_request
def add_security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _check_chat_rate_limit(client_ip: str) -> bool:
    now = time.monotonic()
    bucket = _chat_hits[client_ip]
    while bucket and (now - bucket[0]) > CHAT_WINDOW_SEC:
        bucket.popleft()
    if len(bucket) >= CHAT_RATE_LIMIT:
        return False
    bucket.append(now)
    return True


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/health", methods=["GET"])
def api_health():
    return jsonify({
        "status": "ok",
        "assessments_count": SkinAssessment.query.count(),
        "checkins_count": DailyCheckin.query.count(),
        "ai": chat_assistant.get_status(),
    })


@app.route("/api/ai-config", methods=["GET", "POST"])
def api_ai_config():
    if request.method == "GET":
        return jsonify(chat_assistant.get_status())
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400
    status = chat_assistant.configure(
        api_key=payload.get("gemini_api_key"),
        model_name=payload.get("gemini_model"),
    )
    return jsonify(status)


@app.route("/api/assess", methods=["POST"])
def api_assess():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    try:
        result = skin_engine.assess_profile(payload)
    except (TypeError, ValueError) as exc:
        return jsonify({"error": f"Invalid profile input: {exc}"}), 400

    prof = result["profile_summary"]
    subs = result["sub_scores"]
    rec = SkinAssessment(
        skin_type=prof["skin_type"],
        concerns_csv=",".join(prof["concerns"]),
        allergies_csv=",".join(prof["allergies"]),
        budget_tier=prof["budget_tier"],
        overall_score=result["overall_score"],
        hydration_score=subs["hydration"],
        lifestyle_score=subs["lifestyle"],
        uv_score=subs["uv_defense"],
        barrier_score=subs["barrier"],
        estimated_kit_inr=result["routine"]["estimated_kit_inr"],
    )
    db.session.add(rec)
    db.session.commit()
    result["assessment_id"] = rec.id
    return jsonify(result)


@app.route("/api/ingredients/analyze", methods=["POST"])
def api_analyze_ingredients():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    raw_text = str(payload.get("ingredients", "")).strip()
    if len(raw_text) < 2:
        return jsonify({"error": "Please enter at least one skincare ingredient to analyze."}), 400
    if len(raw_text) > 4000:
        return jsonify({"error": "Ingredient label is too long (max 4,000 characters)."}), 400

    try:
        allergies = parse_str_list(payload.get("allergies"))
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    skin_type = str(payload.get("skin_type", "normal")).strip().lower()
    res = skin_engine.analyze_ingredients(raw_text, skin_type=skin_type, allergies=allergies)
    return jsonify(res)


@app.route("/api/chat", methods=["POST"])
def api_chat():
    client_ip = request.remote_addr or "local"
    if not _check_chat_rate_limit(client_ip):
        return jsonify({"error": "Rate limit reached (max 20 messages/minute). Please wait a moment."}), 429

    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    msg = str(payload.get("message", "")).strip()
    if len(msg) < 1:
        return jsonify({"error": "Please enter a skincare question."}), 400
    if len(msg) > 800:
        return jsonify({"error": "Question is too long (max 800 characters)."}), 400

    history = payload.get("history")
    safe_history = [m for m in history if isinstance(m, dict)][:6] if isinstance(history, list) else None

    latest = SkinAssessment.query.order_by(SkinAssessment.id.desc()).first()
    user_ctx = latest.to_dict() if latest else None
    ans = chat_assistant.reply(msg, user_context=user_ctx, history=safe_history)
    return jsonify(ans)


@app.route("/api/checkin", methods=["POST"])
def api_checkin():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body must be a JSON object."}), 400

    try:
        water = parse_finite_float(payload.get("water_liters"), "water_liters", 0.0, 10.0, 2.0)
        am_done = parse_bool_strict(payload.get("am_done"), False)
        pm_done = parse_bool_strict(payload.get("pm_done"), False)
        spf_applied = parse_bool_strict(payload.get("spf_applied"), False)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400

    feeling = str(payload.get("skin_feeling", "balanced")).strip().lower()
    if feeling not in {"balanced", "hydrated", "oily", "dry", "irritated"}:
        feeling = "balanced"

    row = DailyCheckin(
        am_done=am_done,
        pm_done=pm_done,
        spf_applied=spf_applied,
        water_liters=round(water, 1),
        skin_feeling=feeling,
        notes=str(payload.get("notes", "")).strip()[:255],
    )
    db.session.add(row)
    db.session.commit()
    return jsonify({"status": "logged", "checkin": row.to_dict()})


@app.route("/api/progress", methods=["GET"])
def api_progress():
    assessments = SkinAssessment.query.order_by(SkinAssessment.id.asc()).limit(25).all()
    all_checkins = DailyCheckin.query.order_by(DailyCheckin.id.desc()).all()

    latest = assessments[-1].to_dict() if assessments else None
    # Count UNIQUE calendar dates where AM or PM routine was logged (prevents fake multi-click streaks)
    unique_active_days = {
        c.created_at.date() for c in all_checkins if c.created_at and (c.am_done or c.pm_done)
    }

    return jsonify({
        "latest_assessment": latest,
        "assessments_count": SkinAssessment.query.count(),
        "checkins_count": len(all_checkins),
        "active_streak": len(unique_active_days),
        "score_history": [a.to_dict() for a in assessments],
        "recent_checkins": [c.to_dict() for c in all_checkins[:15]],
    })


@app.route("/api/progress/reset", methods=["POST"])
def api_progress_reset():
    DailyCheckin.query.delete()
    SkinAssessment.query.delete()
    db.session.commit()
    return jsonify({"status": "reset_complete"})


if __name__ == "__main__":
    print("Starting SkinIQ AI server at http://127.0.0.1:5000 ...")
    app.run(host="127.0.0.1", port=5000, debug=False, use_reloader=False)