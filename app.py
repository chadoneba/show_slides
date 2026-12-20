import json
import os
from flask import (Flask, render_template, request, redirect,
                   url_for, session, jsonify, abort, send_file)
import requests

app = Flask(__name__)
app.secret_key = "local-tool-secret-change-me"  # нужно для session


def load_config(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_config(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def _call(method, path, **kwargs):
    """Универсальный вызов внешнего API. Возвращает (json, None) или (None, error)."""
    run_service_url = "http://127.0.0.1:5000"
    url = f"{run_service_url}{path}"
    try:
        r = requests.request(method, url, timeout=15, **kwargs)
        r.raise_for_status()
        return r.json(), None
    except requests.exceptions.RequestException as e:
        return None, str(e)


@app.route("/")
def index():
    path = session.get("config_path")
    if not path:
        return render_template("setup.html")
    if not os.path.isfile(path):
        session.pop("config_path", None)
        return render_template("setup.html", error="Файл больше не существует: " + path)
    config = load_config(path)
    return render_template("index.html", config=config, config_path=path)

@app.route("/load/<int:session_id>")
def remote_load(session_id):

    (data, err) = _call("POST","/run/api/get_match/{}".format(session_id))
    if err or not data:
        return render_template("setup.html",data=err)

    path = data.get("path")

    if not path:
         return render_template("setup.html",data=data)
    if not os.path.isfile(path):
        session.pop("config_path", None)
        return render_template("setup.html", error="Файл больше не существует: " + path)
    session["config_path"] = path
    return redirect(url_for("index"))



@app.route("/set_path", methods=["POST"])
def set_path():
    path = request.form.get("path", "").strip()
    if not path:
        return render_template("setup.html", error="Укажите путь к config.json")
    if not os.path.isfile(path):
        return render_template("setup.html", error="Файл не найден: " + path)
    session["config_path"] = path
    return redirect(url_for("index"))


@app.route("/reset")
def reset():
    session.pop("config_path", None)
    return redirect(url_for("index"))


@app.route("/image")
def image():
    """Отдаёт локальный файл-картинку по абсолютному пути.
    Локальный инструмент — маршрут не проверяет права доступа."""
    path = request.args.get("path", "")
    if not path or not os.path.isfile(path):
        abort(404)
    return send_file(path)


@app.route("/save_fix", methods=["POST"])
def save_fix():
    path = session.get("config_path")
    if not path:
        return jsonify({"ok": False, "error": "config не задан"}), 400

    t = request.json.get("t")
    slide = request.json.get("slide")

    config = load_config(path)
    fix_result = config.get("fix_result", [])
    if not isinstance(fix_result, list):
        fix_result = []

    # дедупликация по t: один блок — одно исправление
    for item in fix_result:
        if item.get("t") == t:
            item["slide"] = slide
            break
    else:
        fix_result.append({"t": t, "slide": slide})

    config["fix_result"] = fix_result
    save_config(path, config)
    return jsonify({"ok": True, "fix_result": fix_result})

@app.route("/video")
def video():
    """Отдаёт локальный видеофайл целиком с поддержкой Range-запросов.
    Ограничение воспроизведения делается на фронте (clamp по start..start+duration),
    поэтому сервер отдаёт файл как есть — send_file сам обрабатывает Range."""
    path = request.args.get("path", "")
    if not path or not os.path.isfile(path):
        abort(404)
    return send_file(path)

@app.route("/save_frame", methods=["POST"])
def save_frame():
    path = session.get("config_path")
    if not path:
        return jsonify({"ok": False, "error": "config не задан {}".format(path)}), 400

    kind = request.json.get("kind")      # "slide" | "video_frame"
    rect = request.json.get("rect")      # {x, y, width, height} | null

    if kind not in ("slide", "video_frame"):
        return jsonify({"ok": False, "error": "неверный kind"}), 400

    key = "slide" if kind == "slide" else "video"

    bounds = None
    if rect is not None:
        bounds = {
            "x": rect.get("x"),
            "y": rect.get("y"),
            "w": rect.get("width"),
            "h": rect.get("height"),
        }

    config = load_config(path)
    user_frame = config.get("user_frame", {})
    if not isinstance(user_frame, dict):
        user_frame = {}
    user_frame[key] = {"bounds": bounds}
    config["user_frame"] = user_frame
    save_config(path, config)
    return jsonify({"ok": True, "user_frame": user_frame})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5010, debug=True)
