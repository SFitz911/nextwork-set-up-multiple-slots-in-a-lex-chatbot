from conftest import new_bot

def test_transfer_multi_slot_with_confirmation():
    b = new_bot()
    assert "from" in b.send("I want to transfer funds")
    assert "to" in b.send("checking")
    assert "How much" in b.send("savings")
    c = b.send("250")
    assert "$250 from Checking to Savings" in c and "go ahead" in c
    assert "transfer of $250.00 from your Checking account to your Savings account is complete" in b.send("yes")

def test_transfer_all_slots_in_one_utterance_and_decline():
    b = new_bot()
    c = b.send("I'd like to transfer 40 from savings to credit card")
    assert "$40 from Savings to Credit" in c
    assert b.send("no") == "The transfer has been cancelled."

def test_same_account_rejected():
    b = new_bot()
    b.send("I'd like to transfer 10 from savings to savings"); r = b.send("yes")
    assert "must be different" in r
