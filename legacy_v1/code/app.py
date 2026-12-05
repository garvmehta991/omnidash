"""
OmniDash Development Runner & WSGI re-export.
"""

from wsgi import app

if __name__ == "__main__":
    from backend.services.watchers import start_watchers
    start_watchers()
    app.run(host="127.0.0.1", port=5000, debug=True)

