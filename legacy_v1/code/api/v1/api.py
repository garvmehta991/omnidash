"""
OmniDash Consolidated API Blueprint.
Aggregates modular domain blueprints from api.v1.routes.
"""

from flask import Blueprint
from .routes import ALL_BLUEPRINTS

api_bp = Blueprint("api", __name__, url_prefix="/api")

for bp in ALL_BLUEPRINTS:
    api_bp.register_blueprint(bp)
