#!/usr/bin/env python3
"""Plus court chemin de feats entre deux artistes dans graph.json.
Usage : python3 path.py graph.json "Jeune Morty" "Bedry" [--via "Leto,Green Montana,Jolagreen23,La Fève"]
"""
import json, re, sys, unicodedata
from collections import deque, defaultdict


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def load(p):
    g = json.load(open(p, encoding="utf-8"))
    names = {int(k): v[0] for k, v in g["artists"].items()}
    fans = {int(k): (v[1] or 0) for k, v in g["artists"].items()}
    adj, title = defaultdict(set), {}
    for a, b, t in g["edges"]:
        adj[a].add(b); adj[b].add(a); title[(min(a, b), max(a, b))] = t
    return names, fans, adj, title


def find(names, fans, q):
    c = [i for i, n in names.items() if norm(n) == norm(q)]
    return max(c, key=lambda i: fans.get(i, 0)) if c else None


def bfs(adj, s, t):
    prev = {s: None}; dq = deque([s])
    while dq:
        u = dq.popleft()
        if u == t:
            path = []
            while u is not None:
                path.append(u); u = prev[u]
            return path[::-1]
        for v in adj[u]:
            if v not in prev:
                prev[v] = u; dq.append(v)
    return None


def main():
    args = sys.argv[1:]
    via = None
    if "--via" in args:
        i = args.index("--via"); via = args[i + 1].split(","); del args[i:i + 2]
    names, fans, adj, title = load(args[0])
    s, t = find(names, fans, args[1]), find(names, fans, args[2])
    print(f"{args[1]} -> {s}, {args[2]} -> {t}")
    if s and t:
        p = bfs(adj, s, t)
        if p:
            print(f"Plus court chemin ({len(p)-1} feats) :")
            for a, b in zip(p, p[1:]):
                print(f"  {names[a]} -> {names[b]}   [{title[(min(a,b),max(a,b))]}]")
        else:
            print("Aucun chemin.")
    if via:
        chain = [args[1]] + via + [args[2]]
        print("\nVérification de la chaîne donnée :")
        for x, y in zip(chain, chain[1:]):
            a, b = find(names, fans, x), find(names, fans, y)
            ok = a and b and b in adj[a]
            info = title[(min(a, b), max(a, b))] if ok else ("artiste absent" if not (a and b) else "feat absent")
            print(f"  {'OK ' if ok else 'MANQUE'} {x} -> {y}   [{info}]")


if __name__ == "__main__":
    main()
