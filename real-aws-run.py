#!/usr/bin/env python3
"""Deploy bot/bankerbot.json to REAL Amazon Lex V2 (+ the fulfillment Lambda if the project has one),
build it, hold a scripted conversation through the Lex runtime, then delete everything.
Usage: lex_real.py <project-dir> <conversation-file (one utterance per line, blank line = new session)>
Every resource is tagged Project=nextwork-<slug>. Teardown runs in `finally`, even on errors."""
import io, json, os, re, sys, time, uuid, zipfile, pathlib, datetime
import boto3

D = pathlib.Path(sys.argv[1]).resolve(); SLUG = D.name; TAG = f"nextwork-{SLUG}"
CONV = pathlib.Path(sys.argv[2]).read_text()
spec = json.loads((D / "bot/bankerbot.json").read_text())
REGION = "us-east-1"
s = boto3.Session(region_name=REGION)
lex, rt, iam, lam, logs, sts = (s.client(x) for x in ("lexv2-models", "lexv2-runtime", "iam", "lambda", "logs", "sts"))
ACCT = sts.get_caller_identity()["Account"]
SUF = uuid.uuid4().hex[:6]
created = {}
def log(*a): print(*a, flush=True)
def now(): return datetime.datetime.now().strftime("%H:%M:%S %Z").strip()

def mg(texts):
    texts = [texts] if isinstance(texts, str) else texts
    m = lambda t: {"plainTextMessage": {"value": t}}
    return [{"message": m(texts[0]), "variations": [m(t) for t in texts[1:]]}] if len(texts) > 1 else [{"message": m(texts[0])}]

def wait(fn, key, ok, bad=("Failed",), tries=120):
    for _ in range(tries):
        st = fn()[key]
        if st in ok: return st
        if st in bad: raise SystemExit(f"{key}={st}: {fn()}")
        time.sleep(3)
    raise SystemExit(f"timeout waiting for {key}")

def deploy():
    trust = lambda svc: json.dumps({"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Action": "sts:AssumeRole", "Principal": {"Service": svc}}]})
    tags = [{"Key": "Project", "Value": TAG}]
    r = iam.create_role(RoleName=f"NW-LexRole-{SUF}", AssumeRolePolicyDocument=trust("lexv2.amazonaws.com"), Tags=tags)
    created["lex_role"] = r["Role"]["RoleName"]; log(f"[{now()}] created IAM role {created['lex_role']} (Lex runtime role)")
    has_lambda = (D / "lambda/lambda_function.py").exists() and any(i.get("fulfillmentCodeHook") for i in spec["intents"].values())
    fn_arn = None
    if has_lambda:
        r = iam.create_role(RoleName=f"NW-LexFnRole-{SUF}", AssumeRolePolicyDocument=trust("lambda.amazonaws.com"), Tags=tags)
        created["fn_role"] = r["Role"]["RoleName"]
        iam.attach_role_policy(RoleName=created["fn_role"], PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
        time.sleep(12)  # IAM propagation
        buf = io.BytesIO(); zipfile.ZipFile(buf, "w").write(D / "lambda/lambda_function.py", "lambda_function.py")
        for _ in range(10):
            try:
                fn = lam.create_function(FunctionName=f"BankingBotEnglish-{SUF}", Runtime="python3.12", Role=r["Role"]["Arn"],
                                         Handler="lambda_function.lambda_handler", Code={"ZipFile": buf.getvalue()}, Timeout=10, Tags={"Project": TAG})
                break
            except lam.exceptions.InvalidParameterValueException:
                time.sleep(5)
        created["fn"] = fn["FunctionName"]; fn_arn = fn["FunctionArn"]
        lam.get_waiter("function_active_v2").wait(FunctionName=created["fn"])
        log(f"[{now()}] created Lambda {created['fn']} (python3.12) from lambda/lambda_function.py")
    time.sleep(8)
    b = lex.create_bot(botName=f"BankerBot-{SUF}", roleArn=f"arn:aws:iam::{ACCT}:role/{created['lex_role']}",
                       dataPrivacy={"childDirected": False}, idleSessionTTLInSeconds=spec["idleSessionTTLInSeconds"], botTags={"Project": TAG})
    bid = created["bot"] = b["botId"]
    wait(lambda: lex.describe_bot(botId=bid), "botStatus", ("Available",))
    log(f"[{now()}] created Lex V2 bot BankerBot-{SUF} ({bid})")
    loc = spec["locale"]
    lex.create_bot_locale(botId=bid, botVersion="DRAFT", localeId=loc, nluIntentConfidenceThreshold=spec["nluConfidenceThreshold"])
    wait(lambda: lex.describe_bot_locale(botId=bid, botVersion="DRAFT", localeId=loc), "botLocaleStatus", ("NotBuilt", "Built"))
    K = dict(botId=bid, botVersion="DRAFT", localeId=loc)
    st_ids = {}
    for name, st in (spec.get("slotTypes") or {}).items():
        r = lex.create_slot_type(**K, slotTypeName=name,
            slotTypeValues=[{"sampleValue": {"value": v["value"]}, "synonyms": [{"value": x} for x in v.get("synonyms", [])]} for v in st["values"]],
            valueSelectionSetting={"resolutionStrategy": "TopResolution" if st.get("resolution", "TopResolution") == "TopResolution" else "OriginalValue"})
        st_ids[name] = r["slotTypeId"]; log(f"  slot type {name}: {len(st['values'])} values")
    intents = {i["intentName"]: i["intentId"] for i in lex.list_intents(**K)["intentSummaries"]}
    for name, it in spec["intents"].items():
        if name == "FallbackIntent":
            fid = intents["FallbackIntent"]
            cur = lex.describe_intent(**K, intentId=fid)
            lex.update_intent(**K, intentId=fid, intentName="FallbackIntent", parentIntentSignature="AMAZON.FallbackIntent",
                              intentClosingSetting={"closingResponse": {"messageGroups": mg(it["closingResponse"])}, "active": True})
            log("  intent FallbackIntent: custom closing response"); continue
        utt = list(it.get("utterances", []))  # keep "{slot} ?" spacing: Lex needs whitespace after a slot name
        args = dict(K, intentName=name, sampleUtterances=[{"utterance": u} for u in utt])
        if it.get("closingResponse") and not it.get("fulfillmentCodeHook"):
            args["intentClosingSetting"] = {"closingResponse": {"messageGroups": mg(it["closingResponse"])}, "active": True}
        if it.get("fulfillmentCodeHook"):
            args["fulfillmentCodeHook"] = {"enabled": True}
        if it.get("outputContexts"):
            args["outputContexts"] = [{"name": n, "timeToLiveInSeconds": 300, "turnsToLive": t} for n, t in it["outputContexts"].items()]
        if it.get("inputContexts"):
            args["inputContexts"] = [{"name": n} for n in it["inputContexts"]]
        iid = lex.create_intent(**args)["intentId"]
        prio = []
        for i, (sn, sv) in enumerate((it.get("slots") or {}).items()):
            st_id = sv["type"] if sv["type"].startswith("AMAZON.") else st_ids[sv["type"]]
            ves = {"slotConstraint": "Required",
                   "promptSpecification": {"messageGroups": mg(sv["prompt"]), "maxRetries": sv.get("maxRetries", 2), "allowInterrupt": True}}
            ctx = (it.get("slotDefaultsFromContext") or {}).get(sn)
            if ctx:
                ves["defaultValueSpecification"] = {"defaultValueList": [{"defaultValue": f"#{ctx}.{sn}"}]}
            r = lex.create_slot(**K, intentId=iid, slotName=sn, slotTypeId=st_id, valueElicitationSetting=ves)
            prio.append({"priority": i + 1, "slotId": r["slotId"]})
        upd = dict(args, intentId=iid)
        if prio: upd["slotPriorities"] = prio
        if it.get("confirmationPrompt"):
            upd["intentConfirmationSetting"] = {"promptSpecification": {"messageGroups": mg(it["confirmationPrompt"].replace("${", "${").replace("{", "{")), "maxRetries": 2},
                                                "declinationResponse": {"messageGroups": mg(it.get("declinationResponse", "Cancelled."))}}
        if prio or it.get("confirmationPrompt"):
            lex.update_intent(**upd)
        log(f"  intent {name}: {len(utt)} utterances, slots={list((it.get('slots') or {}).keys())}"
            + (", Lambda fulfillment" if it.get("fulfillmentCodeHook") else "") + (", confirmation prompt" if it.get("confirmationPrompt") else "")
            + (f", contexts in={it.get('inputContexts')} out={list((it.get('outputContexts') or {}).keys())}" if it.get('inputContexts') or it.get('outputContexts') else ""))
    lex.build_bot_locale(**K)
    log(f"[{now()}] building locale {loc} ...")
    wait(lambda: lex.describe_bot_locale(**K), "botLocaleStatus", ("Built",), tries=200)
    log(f"[{now()}] locale built")
    if fn_arn:
        lam.add_permission(FunctionName=created["fn"], StatementId="AllowLexInvoke", Action="lambda:InvokeFunction",
                           Principal="lexv2.amazonaws.com", SourceArn=f"arn:aws:lex:{REGION}:{ACCT}:bot-alias/{bid}/TSTALIASID")
        lex.update_bot_alias(botId=bid, botAliasId="TSTALIASID", botAliasName="TestBotAlias", botVersion="DRAFT",
                             botAliasLocaleSettings={loc: {"enabled": True, "codeHookSpecification": {"lambdaCodeHook": {"lambdaARN": fn_arn, "codeHookInterfaceVersion": "1.0"}}}})
        wait(lambda: lex.describe_bot_alias(botId=bid, botAliasId="TSTALIASID"), "botAliasStatus", ("Available",))
        log(f"[{now()}] TestBotAlias now calls the Lambda for fulfillment")
        time.sleep(5)
    return bid, loc

def converse(bid, loc):
    log(f"\n=== Conversation with the REAL bot (lexv2-runtime recognize-text, TestBotAlias) ===")
    for block in CONV.strip().split("\n\n"):
        sid = uuid.uuid4().hex; log("--- new session")
        for line in [l.strip() for l in block.splitlines() if l.strip() and not l.startswith("#")]:
            r = rt.recognize_text(botId=bid, botAliasId="TSTALIASID", localeId=loc, sessionId=sid, text=line)
            msgs = " | ".join(m.get("content", "") for m in r.get("messages", []))
            it = r["sessionState"].get("intent", {})
            log(f"you> {line}\nbot> {msgs}   [intent={it.get('name')} state={it.get('state')}]")

def teardown():
    log(f"\n=== TEARDOWN {now()} ===")
    if "bot" in created:
        lex.delete_bot(botId=created["bot"], skipResourceInUseCheck=True)
        for _ in range(60):
            try: lex.describe_bot(botId=created["bot"]); time.sleep(3)
            except lex.exceptions.ResourceNotFoundException: break
        log(f"deleted Lex bot {created['bot']}")
    if "fn" in created:
        lam.delete_function(FunctionName=created["fn"]); log(f"deleted Lambda {created['fn']}")
        try: logs.delete_log_group(logGroupName=f"/aws/lambda/{created['fn']}"); log("deleted its CloudWatch log group")
        except logs.exceptions.ResourceNotFoundException: pass
    if "fn_role" in created:
        iam.detach_role_policy(RoleName=created["fn_role"], PolicyArn="arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole")
        iam.delete_role(RoleName=created["fn_role"]); log(f"deleted IAM role {created['fn_role']}")
    if "lex_role" in created:
        iam.delete_role(RoleName=created["lex_role"]); log(f"deleted IAM role {created['lex_role']}")
    left = [b["botName"] for b in lex.list_bots()["botSummaries"]]
    log(f"bots left in account: {left or 'none'}")
    log(f"lambdas left: {[f['FunctionName'] for f in lam.list_functions()['Functions']] or 'none'}")
    log(f"=== teardown verified {now()} ===")

log(f"=== REAL AWS RUN: {TAG}  {datetime.datetime.now():%Y-%m-%d %H:%M} CST  region {REGION} ===")
try:
    bid, loc = deploy()
    converse(bid, loc)
finally:
    teardown()
