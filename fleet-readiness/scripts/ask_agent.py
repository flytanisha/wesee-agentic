"""Ask an agent one question and print the answer.

Usage:  python scripts/ask_agent.py <agent_name> "<question>" [timeout_seconds]
"""
import sys

from chatlib import last_answer, run_chat

agent, question = sys.argv[1], sys.argv[2]
timeout = int(sys.argv[3]) if len(sys.argv) > 3 else 300
text, elapsed, finished = run_chat(agent, question, timeout)
print(last_answer(text))
print(f"ELAPSED: {elapsed:.0f}s{'' if finished else ' (NO COMPLETE ANSWER - timed out or error)'}")
