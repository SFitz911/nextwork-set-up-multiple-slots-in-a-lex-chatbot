from conftest import new_bot

def test_welcome_variations():
    b = new_bot()
    replies = {b.send("Hello") for _ in range(10)}
    assert all("BankerBot" in r or "BB" in r for r in replies)
    assert len(replies) > 1, "message group should return variations"

def test_welcome_fuzzy():
    assert "Bot" in new_bot().send("hi there, can you help me")

def test_fallback():
    r = new_bot().send("what's the weather on Mars")
    assert "didn't follow" in r or "didn't catch" in r
