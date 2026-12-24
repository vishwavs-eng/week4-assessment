import pymupdf


def upload_policy(client):
    document = pymupdf.open()

    page = document.new_page()
    page.insert_textbox(
        pymupdf.Rect(72, 72, 520, 760),
        "Leave Policy. Employees receive 12 days of casual leave every year. "
        "Employees receive 10 days of sick leave every year. "
        "Unused sick leave does not carry forward to the next year.",
    )

    page = document.new_page()
    page.insert_textbox(
        pymupdf.Rect(72, 72, 520, 760),
        "Working Hours. Office working hours are 9 AM to 6 PM, Monday to Friday.",
    )

    response = client.post(
        "/documents",
        files={"file": ("policy.pdf", document.tobytes(), "application/pdf")},
    )
    document.close()
    assert response.status_code == 201


def ask(client, message, session_id="demo-1"):
    return client.post(
        "/chat",
        json={"message": message, "session_id": session_id},
    )


def test_chat_returns_answer_with_file_and_page_sources(client_and_store):
    client, _, _ = client_and_store
    upload_policy(client)

    response = ask(client, "How many casual leave days do employees receive?")

    assert response.status_code == 200
    body = response.json()
    assert "12 days" in body["answer"]
    assert body["sources"][0] == {"file": "policy.pdf", "page": 1}


def test_follow_up_uses_session_memory(client_and_store):
    client, _, conversations = client_and_store
    upload_policy(client)

    first = ask(client, "How many sick leave days do employees receive?")
    assert "10 days" in first.json()["answer"]

    follow_up = ask(client, "Do they carry forward to the next year?")
    assert follow_up.status_code == 200
    assert "does not carry forward" in follow_up.json()["answer"]
    assert len(conversations.get_history("demo-1")) == 4


def test_chat_returns_i_dont_know_when_nothing_relevant(client_and_store):
    client, _, _ = client_and_store
    upload_policy(client)

    response = ask(client, "What is the capital city of France?")

    assert response.json() == {
        "answer": "I don't know",
        "sources": [],
        "tool_calls": [],
    }


def test_chat_validates_request_with_pydantic(client_and_store):
    client, _, _ = client_and_store
    response = client.post(
        "/chat",
        json={"message": "", "session_id": "demo-1"},
    )
    assert response.status_code == 422


def test_chat_stream_uses_server_sent_events(client_and_store):
    client, _, _ = client_and_store
    upload_policy(client)

    response = client.post(
        "/chat/stream",
        json={
            "message": "What are the office working hours?",
            "session_id": "stream-1",
        },
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "event: token" in response.text
    assert "event: sources" in response.text
    assert '"page": 2' in response.text
    assert "event: done" in response.text
