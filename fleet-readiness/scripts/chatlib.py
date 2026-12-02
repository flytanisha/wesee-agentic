"""Shared helper: run one `orchestrate chat ask` call and stop as soon as the answer is complete.

The CLI never exits after answering when stdin is not interactive (it loops on EOF), so waiting for
exit would measure the timeout, not the workflow. This reads the output as it streams and stops at
the first closed answer box from the agent, and returns the elapsed time up to that point.
"""
import os
import re
import subprocess
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run_chat(agent, message, timeout=600, reasoning=False):
    cmd = [str(ROOT / ".venv" / "bin" / "orchestrate"), "chat", "ask", "-n", agent]
    if reasoning:
        cmd.append("--include-reasoning")
    cmd.append(message)
    env = dict(os.environ, PYTHONUNBUFFERED="1")
    start = time.time()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env)
    chunks, state = [], {"in_answer": False, "done_at": None}

    def reader():
        for raw in iter(p.stdout.readline, b""):
            line = raw.decode("utf-8", "replace")
            chunks.append(line)
            if "🤖" in line and agent in line:
                state["in_answer"] = True
            elif state["in_answer"] and line.lstrip().startswith("╰"):
                state["done_at"] = time.time()
                return
            if "EOF when reading a line" in line:
                return

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    t.join(timeout)
    p.kill()
    finished = state["done_at"] is not None
    elapsed = (state["done_at"] or time.time()) - start
    return "".join(chunks), elapsed, finished


def last_answer(text):
    """Return only the final agent answer box content, whitespace-joined by line."""
    i = text.rfind("🤖")
    return text[i:] if i >= 0 else text


def flat(text):
    return re.sub(r"\s+", " ", re.sub(r"[│╭╰╮╯─]", " ", text)).strip()
