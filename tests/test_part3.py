from conftest import new_bot

def test_lambda_fulfils_with_balance():
    b = new_bot()
    b.send("Balance in checking"); r = b.send("1985-01-02")
    assert r.startswith("Thank you. The balance on your Checking account is $")

def test_lambda_event_shape_directly():
    from lambda_function import lambda_handler
    ev = {"sessionState": {"intent": {"name": "CheckBalance", "slots": {"accountType": {"value": {"interpretedValue": "Savings"}}, "dateOfBirth": {"value": {"interpretedValue": "1990-01-01"}}}}, "sessionAttributes": {}}}
    out = lambda_handler(ev, None)
    assert out["sessionState"]["dialogAction"]["type"] == "Close"
    assert out["sessionState"]["intent"]["state"] == "Fulfilled"
    assert "Savings" in out["messages"][0]["content"]
