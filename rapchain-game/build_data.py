#!/usr/bin/env python3
"""Génère data.js à partir de graph_clean.json (pour ouvrir index.html sans serveur).

Usage : python3 build_data.py [chemin/vers/graph_clean.json]
"""
import json, sys, os

here = os.path.dirname(os.path.abspath(__file__))
src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "..", "rapchain-collector", "out", "graph_clean.json")
with open(src, encoding="utf-8") as f:
    g = json.load(f)
out = os.path.join(here, "data.js")
with open(out, "w", encoding="utf-8") as f:
    f.write("window.RAPCHAIN_DATA=")
    json.dump(g, f, ensure_ascii=False, separators=(",", ":"))
    f.write(";\n")
print(f"{out} : {len(g['artists'])} artistes, {len(g['edges'])} feats")
