#!/usr/bin/env python3
"""RAPCHAIN - prototype de collecte des feats via l'API publique Deezer (sans clé).

Scan profond des seeds (top 100 + albums, détail des titres feat), puis BFS léger
(top 100) sur les artistes découverts ayant >= --min-fans fans.
Sortie : graph.json {"artists": {id: [nom, fans]}, "edges": [[a, b, titre], ...]} + stats.json
"""
import argparse, hashlib, json, os, re, sys, threading, time, unicodedata
import urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor

API = "https://api.deezer.com"
FEAT_RE = re.compile(r"\b(feat|ft|featuring|avec)\b\.?|\s[&x×]\s", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "", s)


class Client:
    """Client HTTP avec limite de débit (Deezer : 50 req / 5 s) et cache disque."""

    def __init__(self, cache_dir, rate=8.0):
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)
        self.interval = 1.0 / rate
        self.lock = threading.Lock()
        self.next_t = 0.0
        self.requests = 0
        self.cache_hits = 0

    def _wait(self):
        with self.lock:
            now = time.monotonic()
            t = max(now, self.next_t)
            self.next_t = t + self.interval
        if t > now:
            time.sleep(t - now)

    def get(self, path):
        key = hashlib.sha1(path.encode()).hexdigest()
        fp = os.path.join(self.cache_dir, key + ".json")
        if os.path.exists(fp):
            self.cache_hits += 1
            with open(fp, encoding="utf-8") as f:
                return json.load(f)
        for attempt in range(6):
            self._wait()
            try:
                req = urllib.request.Request(API + path, headers={"User-Agent": "rapchain-prototype/0.1"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = json.loads(r.read().decode("utf-8"))
                self.requests += 1
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                time.sleep(2 * (attempt + 1))
                continue
            err = data.get("error") if isinstance(data, dict) else None
            if err:
                if err.get("code") == 4:  # quota dépassé
                    time.sleep(5)
                    continue
                return None
            with open(fp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            return data
        return None

    def paged(self, path, max_items=500):
        out, url = [], path + ("&" if "?" in path else "?") + "limit=100"
        while url and len(out) < max_items:
            d = self.get(url)
            if not d:
                break
            out.extend(d.get("data", []))
            nxt = d.get("next")
            url = nxt.replace(API, "") if nxt else None
        return out


class Graph:
    def __init__(self):
        self.artists = {}
        self.edges = {}
        self.lock = threading.Lock()

    def add_track(self, track):
        contribs = track.get("contributors") or []
        ids = []
        with self.lock:
            for c in contribs:
                if c.get("type", "artist") != "artist" or not c.get("id"):
                    continue
                cid = c["id"]
                if cid not in self.artists:
                    self.artists[cid] = [c.get("name", "?"), None]
                ids.append(cid)
            ids = sorted(set(ids))
            for i in range(len(ids)):
                for j in range(i + 1, len(ids)):
                    k = (ids[i], ids[j])
                    if k not in self.edges:
                        self.edges[k] = track.get("title", "")
        return ids


def resolve_seed(cl, name):
    d = cl.get("/search/artist?q=" + urllib.parse.quote(name) + "&limit=10")
    if not d or not d.get("data"):
        return None
    cands = d["data"]
    exact = [a for a in cands if norm(a["name"]) == norm(name)]
    return max(exact or cands[:1], key=lambda a: a.get("nb_fan", 0))


def scan_top(cl, g, aid):
    found = set()
    for t in cl.paged(f"/artist/{aid}/top", max_items=100):
        found.update(g.add_track(t))
    return found


def scan_deep(cl, g, aid):
    found = scan_top(cl, g, aid)
    albums = cl.paged(f"/artist/{aid}/albums", max_items=300)
    track_ids = []
    for al in albums:
        tr = cl.paged(f"/album/{al['id']}/tracks", max_items=100)
        for t in tr:
            if FEAT_RE.search(t.get("title", "")) or (t.get("artist", {}).get("id") not in (aid, None)):
                track_ids.append(t["id"])
    for tid in set(track_ids):
        t = cl.get(f"/track/{tid}")
        if t:
            found.update(g.add_track(t))
    return found


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="seeds.txt")
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--min-fans", type=int, default=5000)
    ap.add_argument("--max-artists", type=int, default=3000)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--rate", type=float, default=8.0)
    ap.add_argument("--out", default=".")
    a = ap.parse_args()

    t0 = time.time()
    cl = Client(os.path.join(a.out, "cache"), a.rate)
    g = Graph()

    names, seen_n = [], set()
    for line in open(a.seeds, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and norm(line) not in seen_n:
            seen_n.add(norm(line)); names.append(line)

    seeds, unresolved = {}, []
    with ThreadPoolExecutor(a.workers) as ex:
        for n, r in zip(names, ex.map(lambda n: resolve_seed(cl, n), names)):
            if r:
                seeds[r["id"]] = r
                g.artists[r["id"]] = [r["name"], r.get("nb_fan")]
            else:
                unresolved.append(n)
    print(f"[seeds] {len(seeds)} résolus, non trouvés : {unresolved}", flush=True)

    explored = set(seeds)
    with ThreadPoolExecutor(a.workers) as ex:
        found_lists = list(ex.map(lambda aid: scan_deep(cl, g, aid), list(seeds)))
    print(f"[deep] seeds scannés : {len(g.artists)} artistes, {len(g.edges)} feats ({time.time()-t0:.0f}s)", flush=True)

    frontier = set()
    for fl in found_lists:
        frontier |= fl
    for d in range(1, a.depth + 1):
        todo = [x for x in frontier if x not in explored][: max(0, a.max_artists - len(explored))]
        if not todo:
            break
        def light(aid):
            info = cl.get(f"/artist/{aid}")
            fans = (info or {}).get("nb_fan", 0)
            with g.lock:
                if aid in g.artists:
                    g.artists[aid][1] = fans
            if fans < a.min_fans:
                return set()
            return scan_top(cl, g, aid)
        nxt = set()
        with ThreadPoolExecutor(a.workers) as ex:
            for fl in ex.map(light, todo):
                nxt |= fl
        explored.update(todo)
        frontier = nxt
        print(f"[bfs d={d}] explorés {len(explored)}, artistes {len(g.artists)}, feats {len(g.edges)} ({time.time()-t0:.0f}s)", flush=True)

    os.makedirs(a.out, exist_ok=True)
    graph = {
        "source": "deezer",
        "artists": {str(k): v for k, v in g.artists.items()},
        "edges": [[k[0], k[1], t] for k, t in g.edges.items()],
    }
    gp = os.path.join(a.out, "graph.json")
    with open(gp, "w", encoding="utf-8") as f:
        json.dump(graph, f, ensure_ascii=False, separators=(",", ":"))
    stats = {
        "seconds": round(time.time() - t0, 1),
        "http_requests": cl.requests,
        "cache_hits": cl.cache_hits,
        "seeds_resolved": len(seeds),
        "seeds_unresolved": unresolved,
        "artists_explored": len(explored),
        "artists_total": len(g.artists),
        "edges": len(g.edges),
        "graph_bytes": os.path.getsize(gp),
        "params": vars(a),
    }
    with open(os.path.join(a.out, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
