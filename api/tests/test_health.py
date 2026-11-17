from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_root() -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert response.json() == {"message": "Welcome to FastAPI!"}


def test_item() -> None:
    response = client.get("/items/42", params={"q": "vibe"})
    assert response.status_code == 200
    assert response.json() == {"item_id": 42, "q": "vibe"}
