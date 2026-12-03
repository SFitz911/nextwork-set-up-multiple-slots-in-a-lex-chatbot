from conftest import new_bot

def test_context_carryover_skips_dob():
    b = new_bot()
    b.send("Check my account balance"); b.send("1990-04-21"); first = b.send("checking")
    assert "Checking account" in first
    r = b.send("How about my savings account?")   # FollowupCheckBalance, DOB taken from contextCheckBalance
    assert "Savings account" in r and "date of birth" not in r

def test_followup_requires_context():
    b = new_bot()
    r = b.send("What about savings ?")
    # No active context, so FollowupCheckBalance can't match. The bot must not reveal a balance:
    # it either starts a fresh CheckBalance (asks for the date of birth) or falls back.
    assert b.session["intent"] != "FollowupCheckBalance"
    assert "date of birth" in r or "didn't follow" in r or "didn't catch" in r
    assert "account is $" not in r
