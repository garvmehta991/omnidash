"""
Courses API Endpoints.
"""

from flask import Blueprint, jsonify, request
from backend.services import load_courses, save_courses, delete_course
from api.v1.schemas import require_json_dict

courses_bp = Blueprint("courses", __name__)


@courses_bp.route("/courses", methods=["GET", "POST"])
def api_courses():
    if request.method == "POST":
        data, err = require_json_dict()
        if err:
            return err
        courses = load_courses()
        if "code" in data and "url" in data:
            c_code = data["code"]
            if c_code in courses:
                courses[c_code]["url"] = data["url"]
        elif "courses" in data and isinstance(data["courses"], dict):
            for c_id, val in data["courses"].items():
                if c_id in courses:
                    if isinstance(val, str):
                        courses[c_id]["url"] = val
                    elif isinstance(val, dict):
                        courses[c_id].update(val)
        else:
            for c_id, val in data.items():
                if c_id in courses:
                    if isinstance(val, str):
                        courses[c_id]["url"] = val
                    elif isinstance(val, dict):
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
