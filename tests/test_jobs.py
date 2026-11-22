
def test_create_job(client):
    response = client.post(
        "/jobs/create",
        json={
            "input_data": {
                "text": "Extract a person's name",
                "age": 25
            }
        }
    )

    assert response.status_code == 201

    data = response.json()

    assert data["status"] == "PENDING"
    assert "id" in data
    assert "created_at" in data


def test_get_job(client):
    create_response = client.post(
        "/jobs/create",
        json={
            "input_data": {
                "text": "Extract a person's name"
            }
        }
    )

    job_id = create_response.json()["id"]

    response = client.get(
        f"/jobs/get?job_id={job_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == job_id
    assert response.json()["status"] == "PENDING"


def test_get_nonexistent_job(client):
    import uuid

    fake_job_id = uuid.uuid4()

    response = client.get(
        f"/jobs/get?job_id={fake_job_id}"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Job not found"