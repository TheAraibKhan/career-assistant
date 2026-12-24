"""Pytest fixtures with isolated temporary SQLite database per test."""
import os
import tempfile
import pytest
from app import create_app


@pytest.fixture
def app():
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    os.environ['DATABASE_PATH'] = db_path
    os.environ['FLASK_ENV'] = 'development'
    os.environ['FLASK_DEBUG'] = '0'
    os.environ['SECRET_KEY'] = 'test-secret-key-for-pytest'
    os.environ['ADMIN_USERNAME'] = 'admin'
    os.environ['ADMIN_PASSWORD'] = 'TestAdminPass123!'

    flask_app = create_app()
    flask_app.config['TESTING'] = True

    yield flask_app

    try:
        os.remove(db_path)
        for ext in ('-wal', '-shm'):
            if os.path.exists(db_path + ext):
                os.remove(db_path + ext)
    except OSError:
        pass


@pytest.fixture
def client(app):
    return app.test_client()


def register_user(client, email='aarav@example.com', password='StrongPass123!', name='Aarav Kumar'):
    return client.post('/auth/register', data={
        'full_name': name,
        'email': email,
        'password': password,
        'confirm_password': password,
    }, follow_redirects=False)
