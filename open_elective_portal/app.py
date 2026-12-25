import sqlite3
import mysql.connector
from flask import Flask, g, render_template
from flask_wtf.csrf import CSRFProtect
from werkzeug.middleware.proxy_fix import ProxyFix

from config import get_config
from db import close_db_connection, get_db_engine
from routes.admin import admin_bp
from routes.auth import auth_bp
from routes.faculty import faculty_bp
from routes.student import student_bp
from utils.decorators import load_logged_in_user

csrf = CSRFProtect()


def create_app(config_object=None):
    app = Flask(__name__)
    app.config.from_object(config_object or get_config())

    if app.config.get("TRUST_PROXY"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

    csrf.init_app(app)
    app.teardown_appcontext(close_db_connection)

    @app.before_request
    def bind_user_to_request():
        load_logged_in_user()

    @app.context_processor
    def inject_global_context():
        return {"current_user": getattr(g, "current_user", None)}

    app.register_blueprint(auth_bp)
    app.register_blueprint(student_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(faculty_bp)

    @app.errorhandler(sqlite3.Error)
    @app.errorhandler(mysql.connector.Error)
    def database_error(err):
        err_msg = str(err)
        if get_db_engine(app) == "sqlite":
            if "no such table" in err_msg.lower():
                hint = (
                    "SQLite database tables have not been created yet. "
                    "Run 'python seed.py' inside open_elective_portal to initialize the database."
                )
            else:
                hint = "Check SQLITE_PATH in .env and ensure the application has write permission."
        elif getattr(err, "errno", None) == 2003:
            hint = (
                "MySQL is not running or not reachable on "
                f"{app.config['MYSQL_HOST']}:{app.config['MYSQL_PORT']}. "
                "Open XAMPP Control Panel and click 'Start' on MySQL, then refresh."
            )
        elif getattr(err, "errno", None) == 1049:
            hint = (
                f"Database '{app.config['MYSQL_DATABASE']}' does not exist yet. "
                "Run 'python seed.py' in open_elective_portal to create the schema and seed data."
            )
        else:
            hint = "Verify database credentials in .env and ensure seed.py has been executed."
        return (
            render_template(
                "error.html",
                code=503,
                title="Database Connection Unavailable",
                message=hint,
                details=err_msg,
            ),
            503,
        )

    @app.errorhandler(403)
    def forbidden(_err):
        return render_template("error.html", code=403, title="Access Denied", message="You do not have permission to view this page."), 403

    @app.errorhandler(404)
    def not_found(_err):
        return render_template("error.html", code=404, title="Page Not Found", message="The requested page could not be found."), 404

    @app.errorhandler(500)
    def server_error(_err):
        return render_template("error.html", code=500, title="Server Error", message="An unexpected error occurred. Please try again."), 500

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config.get("DEBUG", True))
