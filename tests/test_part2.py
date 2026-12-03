from conftest import new_bot

def test_slot_elicitation_order():
    b = new_bot()
    assert "date of birth" in b.send("Check my account balance")
    assert "account" in b.send("1990-04-21").lower()
    r = b.send("savings")
    assert r == "Intent CheckBalance fulfilled" or "Savings account" in r   # plain bot or Lambda-backed bot

def test_slot_in_utterance_and_synonym():
    b = new_bot()
    b.send("What's the balance in my visa account?")
    assert b.session["slots"]["accountType"] == "Credit"
    r = b.send("04/21/1990")
    assert r == "Intent CheckBalance fulfilled" or "Credit account" in r

def test_secret_mission_retry_and_failure():
    b = new_bot()
    b.send("I want to check the balance")
    assert "1990-04-21" in b.send("no idea")            # retry prompt
    b.send("still no"); r = b.send("nope")
    assert "couldn't verify" in r                         # failure response after max retries
    assert b.session["intent"] is None
