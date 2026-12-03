#!/usr/bin/env python3
"""RAPCHAIN - nettoyage du graphe de feats (graph.json -> graph_clean.json).

1. Liste noire : beatmakers, labels, médias (blacklist.txt + motifs évidents).
2. Noyau rap FR : on part des seeds, puis on ajoute en boucle tout artiste qui a
   au moins --min-core voisins dans le noyau ET dont au moins --min-ratio de ses
   voisins sont dans le noyau (évite d'aspirer reggaeton/Bollywood via 1-2 feats).
3. Périphérie : un artiste hors noyau est gardé s'il a au moins 1 feat avec le
   noyau (ex. Christine and the Queens via Hamza). On ne garde que ses liens
   vers le noyau : ses feats avec d'autres artistes hors noyau sont supprimés.
4. Homonymes : deux identifiants au même nom qui partagent un voisin sont fusionnés.

Usage : python3 clean.py out/graph.json seeds.txt blacklist.txt out/graph_clean.json
        [--min-core 2] [--min-ratio 0.3] [--check "Christine and the Queens,Linlin,Pitbull"]
"""
import json, re, sys, unicodedata
from collections import defaultdict

BAD_NAME = re.compile(r"\b(colors|booska|mixtape madness|records?|recordz|label|music|music group|radio|radio edit|"
                      r"session|sessions|beats?|beatz|on the beat|prod|producer|productions?|track|"
                      r"all ?stars|organis[eé]|capitale du rap|val de rap|team paiya|friends & family)\b", re.I)
ARTEFACT = re.compile(r"/|^[^(]*\)")  # morceaux de titres pris pour des noms d'artistes
NAME_OK = {"beatassailant"}  # vrais artistes que les motifs attraperaient à tort
DJ = re.compile(r"^\s*d\.?j\.?\b", re.I)
DJ_OK = {"cutkiller", "djmehdi", "djsnake"}  # DJ considérés comme de vrais artistes


def norm(s):
    s = re.sub(r"\s*\([^)]*\)\s*$", "", s)  # "Sako (Chiens de Paille)" -> "Sako"
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


def read_list(p):
    out = set()
    for line in open(p, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#"):
            out.add(norm(line))
    return out


def main():
    args = sys.argv[1:]
    opts = {"--min-core": "2", "--min-ratio": "0.3", "--check": "", "--djs": "drop", "--periph-min": "1"}
    for k in list(opts):
        if k in args:
            i = args.index(k); opts[k] = args[i + 1]; del args[i:i + 2]
    gpath, seeds_p, bl_p, out_p = args
    min_core, min_ratio = int(opts["--min-core"]), float(opts["--min-ratio"])

    g = json.load(open(gpath, encoding="utf-8"))
    names = {int(k): v[0] for k, v in g["artists"].items()}
    fans = {int(k): (v[1] or 0) for k, v in g["artists"].items()}
    adj, title = defaultdict(set), {}
    for a, b, t in g["edges"]:
        adj[a].add(b); adj[b].add(a); title[(min(a, b), max(a, b))] = t

    # 1. liste noire
    bl = read_list(bl_p)
    black = {i for i, n in names.items()
             if norm(n) not in NAME_OK and (norm(n) in bl or BAD_NAME.search(n) or ARTEFACT.search(n))}
    if opts["--djs"] == "drop":
        black |= {i for i, n in names.items() if DJ.search(n) and norm(n) not in DJ_OK}

    # 2. noyau
    seed_n = read_list(seeds_p)
    by_name = defaultdict(list)
    for i, n in names.items():
        by_name[norm(n)].append(i)
    core = set()
    for sn in seed_n:
        if by_name.get(sn):
            core.add(max(by_name[sn], key=lambda i: fans.get(i, 0)))
    core -= black
    changed = True
    while changed:
        changed = False
        for i in names:
            if i in core or i in black:
                continue
            nb = adj[i] - black
            c = len(nb & core)
            if nb and c >= min_core and c / len(nb) >= min_ratio:
                core.add(i); changed = True

    # 3. périphérie
    pmin = int(opts["--periph-min"])
    periph = {i for i in names if i not in core and i not in black and len(adj[i] & core) >= pmin}
    keep = core | periph
    edges = {}
    for (a, b), t in title.items():
        if a in keep and b in keep and (a in core or b in core):
            edges[(a, b)] = t

    # 4. homonymes : fusion si même nom + voisin commun
    kadj = defaultdict(set)
    for a, b in edges:
        kadj[a].add(b); kadj[b].add(a)
    alias = {}
    groups = defaultdict(list)
    for i in keep:
        groups[norm(names[i])].append(i)
    for ids in groups.values():
        if len(ids) < 2:
            continue
        ids.sort(key=lambda i: -fans.get(i, 0))
        main_id = ids[0]
        for o in ids[1:]:
            if kadj[o] & kadj[main_id]:
                alias[o] = main_id
    final = {}
    for (a, b), t in edges.items():
        a, b = alias.get(a, a), alias.get(b, b)
        if a != b:
            final.setdefault((min(a, b), max(a, b)), t)
    kept_ids = {x for e in final for x in e}

    out = {
        "source": "deezer-clean",
        "artists": {str(i): [names[i], fans.get(i), "core" if i in core else "periph"] for i in kept_ids},
        "edges": [[a, b, t] for (a, b), t in final.items()],
        "aliases": {str(k): v for k, v in alias.items()},
    }
    json.dump(out, open(out_p, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

    deg = defaultdict(int)
    for a, b in final:
        deg[a] += 1; deg[b] += 1
    removed = [i for i in names if i not in kept_ids and i not in alias]
    removed.sort(key=lambda i: -len(adj[i]))
    periph_top = sorted((i for i in kept_ids if i not in core), key=lambda i: -deg[i])
    print(f"Avant : {len(names)} artistes, {len(title)} feats")
    print(f"Après : {len(kept_ids)} artistes ({len(core & kept_ids)} noyau rap FR, "
          f"{len(kept_ids - core)} périphérie), {len(final)} feats")
    print(f"Liste noire : {len(black)} | homonymes fusionnés : {len(alias)}")
    print("Top 30 degré après nettoyage :",
          ", ".join(f"{names[i]} {deg[i]}" for i in sorted(kept_ids, key=lambda i: -deg[i])[:30]))
    print("Périphérie gardée (top 25) :", ", ".join(f"{names[i]} ({deg[i]})" for i in periph_top[:25]))
    print("Supprimés les plus connectés (top 25) :", ", ".join(f"{names[i]} ({len(adj[i])})" for i in removed[:25]))
    print("Liste noire appliquée (40 premiers) :", ", ".join(sorted(names[i] for i in black)[:40]))
    print("Homonymes fusionnés :", ", ".join(sorted({names[i] for i in alias})))
    for q in filter(None, opts["--check"].split(",")):
        ids = by_name.get(norm(q), [])
        st = []
        for i in ids:
            s = "noyau" if i in core else "périphérie" if i in kept_ids else "liste noire" if i in black else "fusionné" if i in alias else "supprimé"
            st.append(f"{s}, {len(adj[i])} feats avant / {deg.get(i, 0)} après")
        print(f"[check] {q} : {' | '.join(st) or 'absent du graphe'}")


if __name__ == "__main__":
    main()
