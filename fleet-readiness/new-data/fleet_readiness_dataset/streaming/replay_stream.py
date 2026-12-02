#!/usr/bin/env python3
"""Replay stream_events.jsonl at N events/sec to stdout (pipe to Kafka console producer, nc, etc.)
   python replay_stream.py --rate 20 | kafka-console-producer ... """
import argparse, sys, time
ap = argparse.ArgumentParser(); ap.add_argument("--rate", type=float, default=10); a = ap.parse_args()
for line in open(__file__.replace("replay_stream.py", "stream_events.jsonl")):
    sys.stdout.write(line); sys.stdout.flush(); time.sleep(1 / a.rate)
