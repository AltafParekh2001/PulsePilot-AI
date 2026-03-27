import os
import json

from flask import Flask, Response, jsonify, render_template, request, send_from_directory, stream_with_context
try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv():
        return False

from automation import AUTOMATION_OUTPUT_DIR
from chatbot_logic import ChatbotService


load_dotenv()

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

chatbot = ChatbotService()


@app.get("/")
def index():
    return render_template(
        "index.html",
        model_name=chatbot.model_name,
        token_ready=chatbot.token_ready,
    )


@app.get("/health")
def health():
    return jsonify(
        {
            "ok": True,
            "model": chatbot.model_name,
            "token_ready": chatbot.token_ready,
        }
    )


@app.post("/api/chat")
def chat():
    payload = request.get_json(silent=True) or {}
    message = payload.get("message", "")
    history = payload.get("history", [])

    try:
        result = chatbot.get_response(message, history)
    except ValueError as exc:
        return jsonify({"ok": False, "error": str(exc)}), 400
    except RuntimeError as exc:
        error_message = str(exc)
        status_code = 403 if "Permission error" in error_message else 500
        return jsonify({"ok": False, "error": error_message}), status_code

    return jsonify({"ok": True, **result})


@app.post("/api/chat/stream")
def chat_stream():
    payload = request.get_json(silent=True) or {}
    message = payload.get("message", "")
    history = payload.get("history", [])

    def event_stream():
        try:
            for event in chatbot.stream_response(message, history):
                event_type = event.pop("type", "message")
                yield f"event: {event_type}\n"
                yield f"data: {json.dumps(event)}\n\n"
        except ValueError as exc:
            yield "event: error\n"
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"
        except RuntimeError as exc:
            yield "event: error\n"
            yield f"data: {json.dumps({'error': str(exc)})}\n\n"

    return Response(
        stream_with_context(event_stream()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/automation-files/<path:relative_path>")
def automation_files(relative_path):
    return send_from_directory(AUTOMATION_OUTPUT_DIR, relative_path, as_attachment=False)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
