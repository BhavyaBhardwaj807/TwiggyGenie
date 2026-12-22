from tests.test_agent import chat as chat
from tests.test_mcp import headers, token
from tests.test_mcp import url as url


def test_parallel_approval_and_history(chat, url):
    chat("Order six dosas", "review")
    chat("Yes", "first")
    duplicate = chat.h.post(
        chat.path + "/messages",
        json={"text": "Yes", "expected_turn": "review", "message_id": "other-tab"},
    )
    assert duplicate.status_code == 409 and "STALE_TURN" in duplicate.text
    assert chat.h.get("/api/orders").json() == []
    placed = chat("Confirm order", "second")["order_placed"]
    assert chat.h.get("/api/orders").json()[0]["id"] == placed["order_id"]
    assert chat.h.get("/api/orders", headers=headers(token(url))).json() == []
    assert chat.h.get("/api/chat/conversations").json()[0]["title"] == "Order six dosas"
    assert chat.state()["messages"][-1]["order_id"] == placed["order_id"]


def test_stale_card(chat):
    assert chat("Add D0001")["error"]["code"] == "STALE_TURN"
    assert not chat.state()["pending"]
