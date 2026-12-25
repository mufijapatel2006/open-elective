"""WSGI entrypoint for Gunicorn, Waitress, and PythonAnywhere."""

from app import app as application

if __name__ == "__main__":
    application.run()
