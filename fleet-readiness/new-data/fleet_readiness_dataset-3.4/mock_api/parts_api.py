#!/usr/bin/env python3
"""Mock spare-parts API for the logistics agent.  python parts_api.py  ->  http://localhost:8080
GET /parts/<part_id>            stock across all warehouses
GET /parts/<part_id>?site=Eastfield
"""
import csv, json, os
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse, parse_qs
ROWS = list(csv.DictReader(open(os.path.join(os.path.dirname(__file__), "..", "structured", "spare_parts_inventory.csv"))))
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path); parts = u.path.strip("/").split("/")
        if len(parts) == 2 and parts[0] == "parts":
            site = parse_qs(u.query).get("site", [None])[0]
            r = [x for x in ROWS if x["part_id"] == parts[1] and (not site or x["warehouse"] == site)]
            self.send_response(200 if r else 404); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(json.dumps(r or {"error": "not found"}).encode())
        else:
            self.send_response(404); self.end_headers()
HTTPServer(("0.0.0.0", 8080), H).serve_forever()
