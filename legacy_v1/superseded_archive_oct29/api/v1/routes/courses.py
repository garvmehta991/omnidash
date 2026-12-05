"""
Courses API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import load_courses, save_courses, delete_course
from api.v1.schemas import require_json_dict

courses_bp = Blueprint("courses", __name__)


def _is_safe_course_url(url: str) -> bool:
    if not url or not isinstance(url, str):
        return True
    u = url.strip().lower()
    return u.startswith("http://") or u.startswith("https://")


@courses_bp.route("/courses", methods=["GET", "POST"])
def api_courses():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        courses = load_courses()

        # Validate URLs upfront
        if "url" in data and not _is_safe_course_url(data["url"]):
            return jsonify({"status": "error", "message": "Invalid course URL protocol. Only http:// and https:// are permitted."}), 400

        if "courses" in data and isinstance(data["courses"], dict):
            for val in data["courses"].values():
                test_url = val if isinstance(val, str) else (val.get("url") if isinstance(val, dict) else None)
                if test_url and not _is_safe_course_url(test_url):
                    return jsonify({"status": "error", "message": "Invalid course URL protocol. Only http:// and https:// are permitted."}), 400

        if "code" in data and "url" in data:
            c_code = data["code"]
            if c_code in courses:
                courses[c_code]["url"] = data["url"].strip()
        elif "courses" in data and isinstance(data["courses"], dict):
            for c_id, val in data["courses"].items():
                if c_id in courses:
                    if isinstance(val, str):
                        courses[c_id]["url"] = val.strip()
                    elif isinstance(val, dict):
                        courses[c_id].update(val)
        else:
            for c_id, val in data.items():
                if c_id in courses:
                    if isinstance(val, str):
                        if not _is_safe_course_url(val):
                            return jsonify({"status": "error", "message": "Invalid course URL protocol. Only http:// and https:// are permitted."}), 400
                        courses[c_id]["url"] = val.strip()
                    elif isinstance(val, dict):
                        if "url" in val and not _is_safe_course_url(val["url"]):
                            return jsonify({"status": "error", "message": "Invalid course URL protocol. Only http:// and https:// are permitted."}), 400
                        courses[c_id].update(val)
        save_courses(courses)
        return jsonify({"status": "success", "courses": courses})
    return jsonify(load_courses())


@courses_bp.route("/courses/<course_code>", methods=["DELETE"])
def api_delete_course(course_code):
    ok = delete_course(course_code)
    if not ok:
        return jsonify({"status": "error", "message": f"Course '{course_code}' not found"}), 404
    return jsonify({"status": "success", "message": f"Course '{course_code}' removed", "courses": load_courses()})
