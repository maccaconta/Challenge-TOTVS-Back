from flask import Flask
from flask_cors import CORS
from .config import settings


def create_app() -> Flask:
    app = Flask(__name__)
    CORS(app, resources={r"/api/*": {"origins": settings.CORS_ORIGINS}})

    from .api.dashboard import bp as dashboard_bp
    from .api.feeds import bp as feeds_bp
    from .api.ops import bp as ops_bp
    from .api.dbtools import bp as dbtools_bp

    app.register_blueprint(dashboard_bp, url_prefix="/api")
    app.register_blueprint(feeds_bp,     url_prefix="/api")
    app.register_blueprint(ops_bp,       url_prefix="/api")
    app.register_blueprint(dbtools_bp, url_prefix="/api")


    return app
