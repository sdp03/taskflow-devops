def create(client, title="Learn Docker"):
    return client.post("/api/tasks", json={"title": title})


def test_list_starts_empty(client):
    assert client.get("/api/tasks").get_json() == []


def test_create_task(client):
    res = create(client)
    assert res.status_code == 201
    body = res.get_json()
    assert body["title"] == "Learn Docker"
    assert body["done"] is False
    assert body["id"] == 1


def test_create_requires_title(client):
    assert client.post("/api/tasks", json={}).status_code == 400
    assert client.post("/api/tasks", json={"title": "   "}).status_code == 400


def test_create_rejects_long_title(client):
    assert client.post("/api/tasks", json={"title": "x" * 201}).status_code == 400


def test_get_task(client):
    create(client)
    assert client.get("/api/tasks/1").get_json()["title"] == "Learn Docker"


def test_get_missing_task(client):
    assert client.get("/api/tasks/999").status_code == 404


def test_mark_done(client):
    create(client)
    res = client.patch("/api/tasks/1", json={"done": True})
    assert res.status_code == 200
    assert res.get_json()["done"] is True


def test_rename_task(client):
    create(client)
    res = client.patch("/api/tasks/1", json={"title": "Learn Kubernetes"})
    assert res.get_json()["title"] == "Learn Kubernetes"


def test_rename_rejects_empty(client):
    create(client)
    assert client.patch("/api/tasks/1", json={"title": ""}).status_code == 400


def test_update_missing_task(client):
    assert client.patch("/api/tasks/42", json={"done": True}).status_code == 404


def test_delete_task(client):
    create(client)
    assert client.delete("/api/tasks/1").status_code == 204
    assert client.get("/api/tasks").get_json() == []


def test_delete_missing_task(client):
    assert client.delete("/api/tasks/1").status_code == 404


def test_tasks_are_listed_in_order(client):
    for title in ["one", "two", "three"]:
        create(client, title)
    titles = [t["title"] for t in client.get("/api/tasks").get_json()]
    assert titles == ["one", "two", "three"]
