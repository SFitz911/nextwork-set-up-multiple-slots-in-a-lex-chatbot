import json, os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(ROOT, "simulator"), os.path.join(ROOT, "lambda")]
from lexsim import Bot

def new_bot(seed=None):
    hook = None
    if os.path.exists(os.path.join(ROOT, "lambda", "lambda_function.py")):
        from lambda_function import lambda_handler as hook
    import random
    return Bot(json.load(open(os.path.join(ROOT, "bot", "bankerbot.json"))), hook, seed=random.randint(0, 10**6) if seed is None else seed)
