import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate

db = SQLAlchemy()
migrate = Migrate()


def _load_config_env():
    """Load config.env from the project root or the PyInstaller bundle directory.
    This lets the app owner ship their API key so end users need not configure anything."""
    import sys
    # When frozen by PyInstaller, look next to the exe; otherwise use project root
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    config_path = os.path.join(base, 'config.env')
    if not os.path.exists(config_path):
        return

    with open(config_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            key, _, val = line.partition('=')
            key, val = key.strip(), val.strip()
            # Only set if not already set in the environment
            if key and val and val != 'your-key-here':
                os.environ.setdefault(key, val)


def create_app():
    _load_config_env()
    app = Flask(__name__, instance_relative_config=True)

    os.makedirs(app.instance_path, exist_ok=True)

    app.config['SECRET_KEY'] = 'mmm-bracket-scorer-2026'
    app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.join(app.instance_path, 'mmm.db')}"
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)
    migrate.init_app(app, db)

    from app.routes.main import main_bp
    from app.routes.admin import admin_bp
    from app.routes.brackets import brackets_bp
    from app.routes.api import api_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(brackets_bp, url_prefix='/brackets')
    app.register_blueprint(api_bp, url_prefix='/api')

    return app
