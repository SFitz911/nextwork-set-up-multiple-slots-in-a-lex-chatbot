#!/usr/bin/env python3
"""Talk to BankerBot in your terminal (local Lex simulator)."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "tests"))
from conftest import new_bot
b = new_bot()
print("BankerBot (type 'quit' to exit)")
for line in sys.stdin if not sys.stdin.isatty() else iter(lambda: input("you> "), "quit"):
    line = line.strip()
    if line:
        print("you>", line) if not sys.stdin.isatty() else None
        print("bot>", b.send(line))
