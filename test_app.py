import pytest
from app import create_app, db
from app.models import User, VisitorEntry
from datetime import datetime


@pytest.fixture
def app():
    app = create_app()
    app.config.update({
        "TESTING": True,
        "SQLALCHEMY_DATABASE_URI": "sqlite:///:memory:",
        "WTF_CSRF_ENABLED": False,
        "SECRET_KEY": "test_secret_key"
    })

    with app.app_context():
        db.create_all()
        admin = User(username="admin_test", role="admin")
        admin.set_password("password123")
        manager = User(username="manager_test", role="manager")
        manager.set_password("password123")

        entry = VisitorEntry(
            location="Shop A",
            camera_id="cam_01",
            zone="entrance",
            visitor_count=5,
            timestamp=datetime.utcnow()
        )

        db.session.add_all([admin, manager, entry])
        db.session.commit()

        yield app

        db.session.remove()
        db.drop_all()


@pytest.fixture
def client(app):
    return app.test_client()


# ТЕСТ 1: Перевірка захисту маршрутів (неавторизований користувач)
def test_unauthorized_access_redirects_to_login(client):
    response = client.get('/api/stats')
    assert response.status_code == 302
    assert b'/login' in response.data


# ТЕСТ 2: Перевірка авторизації та доступу до дашборду
def test_successful_login_and_dashboard_access(client):
    # Імітуємо POST запит з формою логіну
    login_response = client.post('/login', data={
        "username": "manager_test",
        "password": "password123"
    }, follow_redirects=True)

    assert login_response.status_code == 200
    assert 'Статистика'.encode('utf-8') in login_response.data


# ТЕСТ 3: Перевірка API та формату JSON відповіді
def test_api_stats_returns_correct_json(client):
    client.post('/login', data={"username": "manager_test", "password": "password123"})

    response = client.get('/api/stats?location=Shop A&timeframe=day')

    assert response.status_code == 200
    assert response.is_json

    data = response.get_json()
    assert "labels" in data
    assert "counts" in data
    assert 5 in data["counts"]


# ТЕСТ 4: Перевірка рольової моделі (RBAC) - доступ до панелі адміністратора
def test_manager_cannot_access_users_panel(client):
    client.post('/login', data={"username": "manager_test", "password": "password123"})

    response = client.get('/users')
    assert response.status_code == 403


# ТЕСТ 5: Перевірка рольової моделі (RBAC) - успішний доступ адміністратора
def test_admin_can_access_users_panel(client):
    client.post('/login', data={"username": "admin_test", "password": "password123"})

    response = client.get('/users')
    assert response.status_code == 200
    assert 'Управління користувачами'.encode('utf-8') in response.data