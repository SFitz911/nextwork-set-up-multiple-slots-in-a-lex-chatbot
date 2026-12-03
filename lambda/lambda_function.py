"""Lex V2 fulfillment code hook for BankerBot (Python 3.12). Deploy as the bot alias's Lambda."""
import random


def random_num():
    return round(random.uniform(13.00, 4000.00), 2)


def get_slot(intent_request, slot_name):
    slots = intent_request["sessionState"]["intent"]["slots"]
    if slots and slots.get(slot_name):
        return slots[slot_name]["value"]["interpretedValue"]
    return None


def close(intent_request, session_attributes, fulfillment_state, message, active_contexts=None):
    intent_request["sessionState"]["intent"]["state"] = fulfillment_state
    state = {"sessionAttributes": session_attributes, "dialogAction": {"type": "Close"}, "intent": intent_request["sessionState"]["intent"]}
    if active_contexts is not None:
        state["activeContexts"] = active_contexts
    return {"sessionState": state, "messages": [message], "sessionId": intent_request.get("sessionId"), "requestAttributes": None}


def check_balance(intent_request):
    session_attributes = intent_request["sessionState"].get("sessionAttributes", {}) or {}
    account = get_slot(intent_request, "accountType")
    dob = get_slot(intent_request, "dateOfBirth")
    text = f"Thank you. The balance on your {account} account is ${random_num():,.2f} dollars."
    # Context carryover: remember the verified date of birth for follow-up questions (Part 4)
    contexts = [{"name": "contextCheckBalance", "contextAttributes": {"dateOfBirth": dob}, "timeToLive": {"timeToLiveInSeconds": 300, "turnsToLive": 3}}]
    return close(intent_request, session_attributes, "Fulfilled", {"contentType": "PlainText", "content": text}, contexts)


def followup_check_balance(intent_request):
    session_attributes = intent_request["sessionState"].get("sessionAttributes", {}) or {}
    account = get_slot(intent_request, "accountType")
    text = f"Thank you. The balance on your {account} account is ${random_num():,.2f} dollars."
    return close(intent_request, session_attributes, "Fulfilled", {"contentType": "PlainText", "content": text})


def transfer_funds(intent_request):
    session_attributes = intent_request["sessionState"].get("sessionAttributes", {}) or {}
    amount = get_slot(intent_request, "transferAmount")
    src, dst = get_slot(intent_request, "sourceAccountType"), get_slot(intent_request, "targetAccountType")
    if src == dst:
        return close(intent_request, session_attributes, "Failed", {"contentType": "PlainText", "content": "The source and target accounts must be different."})
    text = f"The transfer of ${float(amount):,.2f} from your {src} account to your {dst} account is complete."
    return close(intent_request, session_attributes, "Fulfilled", {"contentType": "PlainText", "content": text})


HANDLERS = {"CheckBalance": check_balance, "FollowupCheckBalance": followup_check_balance, "TransferFunds": transfer_funds}


def dispatch(intent_request):
    name = intent_request["sessionState"]["intent"]["name"]
    if name in HANDLERS:
        return HANDLERS[name](intent_request)
    raise Exception("Intent with name " + name + " not supported")


def lambda_handler(event, context):
    return dispatch(event)
