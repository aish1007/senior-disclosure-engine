from app import create_app


def test_health():
    client = create_app().test_client()
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "ok"


def test_database_tables_can_be_read():
    client = create_app().test_client()
    res = client.get("/database/tables")
    assert res.status_code == 200
    assert isinstance(res.get_json()["tables"], list)


def test_sample_interview_loads():
    client = create_app().test_client()
    res = client.get("/sample-interview")
    assert res.status_code == 200
    assert "age" in res.get_data(as_text=True).lower()
