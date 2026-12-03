/* RAPCHAIN — prototype. Données : window.RAPCHAIN_DATA (data.js, généré par build_data.py). */
(() => {
  "use strict";
  const D = window.RAPCHAIN_DATA;
  const $ = (s) => document.querySelector(s);

  // ---------- Graphe ----------
  const artists = new Map();            // id -> {id, name, fans, core, norm}
  const adj = new Map();                // id -> Map(neighborId -> [titres])
  const norm = (s) => s.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/\$/g, "s").replace(/&/g, "et").replace(/[^a-z0-9]/g, "");

  for (const [id, [name, fans, kind]] of Object.entries(D.artists)) {
    artists.set(id, { id, name, fans, core: kind === "core", norm: norm(name) });
    adj.set(id, new Map());
  }
  for (const [a, b, title] of D.edges) {
    const A = String(a), B = String(b);
    if (!adj.has(A) || !adj.has(B)) continue;
    if (!adj.get(A).has(B)) { adj.get(A).set(B, []); adj.get(B).set(A, []); }
    adj.get(A).get(B).push(title); adj.get(B).get(A).push(title);
  }
  const byNorm = new Map();
  for (const a of artists.values()) {
    if (!byNorm.has(a.norm)) byNorm.set(a.norm, []);
    byNorm.get(a.norm).push(a);
  }
  for (const list of byNorm.values()) list.sort((x, y) => y.fans - x.fans);
  const homonym = (a) => byNorm.get(a.norm).length > 1;
  const list = [...artists.values()].sort((x, y) => y.fans - x.fans);

  function bfs(src) {                   // distances + parents depuis src
    const dist = new Map([[src, 0]]), parent = new Map(), q = [src];
    for (let i = 0; i < q.length; i++) {
      const u = q[i];
      for (const v of adj.get(u).keys()) if (!dist.has(v)) { dist.set(v, dist.get(u) + 1); parent.set(v, u); q.push(v); }
    }
    return { dist, parent };
  }
  function pathTo(tree, dst) {          // chemin src..dst à partir d'un BFS lancé depuis src
    if (!tree.dist.has(dst)) return null;
    const p = [dst];
    while (tree.parent.has(p[p.length - 1])) p.push(tree.parent.get(p[p.length - 1]));
    return p.reverse();
  }

  // ---------- Choix des défis ----------
  const POOL_MAIN = list.filter((a) => a.core && a.fans >= 50000 && adj.get(a.id).size >= 2).map((a) => a.id);
  const POOL_WIDE = list.filter((a) => a.core && a.fans >= 20000 && adj.get(a.id).size >= 2).map((a) => a.id);
  const LEVELS = {
    facile:    { pool: POOL_MAIN, ok: (d) => d === 2, label: "Facile" },
    moyen:     { pool: POOL_MAIN, ok: (d) => d === 3, label: "Moyen" },
    difficile: { pool: POOL_WIDE, ok: (d) => d >= 4, label: "Difficile" },
  };
  function mulberry32(seed) {
    return () => { seed |= 0; seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  function pickPair(level, rand = Math.random) {
    const { pool, ok } = LEVELS[level];
    for (let tries = 0; tries < 200; tries++) {
      const s = pool[Math.floor(rand() * pool.length)];
      const { dist } = bfs(s);
      const targets = pool.filter((t) => t !== s && ok(dist.get(t)));
      if (targets.length) return [s, targets[Math.floor(rand() * targets.length)]];
    }
    return null;
  }
  const today = () => new Date().toISOString().slice(0, 10);

  // ---------- État ----------
  let mode = "moyen";
  let game = null;   // {start, target, chain:[ids], proofs:[titres], hinted:Set, hints, tree (BFS depuis target), optimal, over}

  function newGame(start, target) {
    const tree = bfs(target);
    game = { start, target, chain: [start], proofs: [null], hinted: new Set(), hints: 0, tree, optimal: tree.dist.get(start), over: false };
    $("#start-name").textContent = artists.get(start).name;
    $("#target-name").textContent = artists.get(target).name;
    $("#optimal-info").textContent = `Chemin le plus court : ${game.optimal} feat${game.optimal > 1 ? "s" : ""}`;
    $("#board").hidden = false; $("#challenge").hidden = false; $("#result").hidden = true;
    $("#guess").disabled = false; $("#play").hidden = false;
    setMsg("", "");
    render();
    $("#guess").value = ""; $("#guess").focus();
  }

  function startMode(m) {
    mode = m;
    document.querySelectorAll("#modes button").forEach((b) => b.classList.toggle("active", b.dataset.mode === m));
    $("#libre").hidden = m !== "libre";
    if (m === "libre") { $("#board").hidden = true; $("#challenge").hidden = true; $("#result").hidden = true; $("#libre-a").focus(); return; }
    let pair;
    if (m === "jour") {
      const d = today(); let seed = 0; for (const c of d) seed = (seed * 31 + c.charCodeAt(0)) | 0;
      pair = pickPair("moyen", mulberry32(seed));
    } else pair = pickPair(m);
    newGame(...pair);
  }

  // ---------- Rendu ----------
  const tip = () => game.chain[game.chain.length - 1];
  function proofText(titles) {
    const extra = titles.length > 1 ? ` <small>(+${titles.length - 1} autre${titles.length > 2 ? "s" : ""})</small>` : "";
    return `feat sur <b>« ${esc(titles[0])} »</b>${extra}`;
  }
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function render(animateLast = false) {
    const ol = $("#chain"); ol.innerHTML = "";
    game.chain.forEach((id, i) => {
      const li = document.createElement("li");
      if (id === game.target) li.classList.add("target");
      if (game.hinted.has(i)) li.classList.add("hinted");
      if (animateLast && i === game.chain.length - 1) li.classList.add("new");
      const titles = game.proofs[i];
      li.innerHTML = `<span class="name">${esc(artists.get(id).name)}</span>` + (titles ? `<span class="proof">${proofText(titles)}</span>` : "");
      li.title = titles ? titles.join(" · ") : "";
      ol.appendChild(li);
    });
    $("#guess").placeholder = `Un artiste qui a feat avec ${artists.get(tip()).name}…`;
    $("#undo").disabled = game.over || game.chain.length <= 1;
    $("#hint").disabled = $("#giveup").disabled = game.over;
  }
  function setMsg(text, cls, el = $("#msg")) { el.textContent = text; el.className = "msg " + cls; }
  function shake(input) { input.classList.remove("shake"); void input.offsetWidth; input.classList.add("shake"); }

  // ---------- Autocomplétion ----------
  function search(q, limit = 8) {
    const n = norm(q); if (!n) return [];
    const pre = [], inc = [];
    for (const a of list) {
      if (a.norm.startsWith(n)) pre.push(a);
      else if (n.length >= 3 && a.norm.includes(n)) inc.push(a);
      if (pre.length >= limit) break;
    }
    return pre.concat(inc).slice(0, limit);
  }
  function fmtFans(f) { return f >= 1e6 ? (f / 1e6).toFixed(1).replace(".0", "") + " M" : f >= 1e3 ? Math.round(f / 1e3) + " k" : String(f); }

  function attachAC(input, onPick) {
    const ul = input.parentElement.querySelector(".sugg");
    let items = [], sel = -1;
    input.dataset.id = "";
    const draw = () => {
      ul.innerHTML = items.map((a, i) =>
        `<li data-i="${i}" class="${i === sel ? "sel" : ""}"><span>${esc(a.name)}</span>${homonym(a) ? `<small>${fmtFans(a.fans)} fans</small>` : ""}</li>`).join("");
    };
    const close = () => { items = []; sel = -1; draw(); };
    const choose = (i) => { const a = items[i]; input.value = a.name; input.dataset.id = a.id; close(); onPick && onPick(a); };
    input.addEventListener("input", () => { input.dataset.id = ""; items = search(input.value); sel = items.length ? 0 : -1; draw(); });
    input.addEventListener("keydown", (e) => {
      if (!items.length) return;
      if (e.key === "ArrowDown") { sel = (sel + 1) % items.length; draw(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { sel = (sel - 1 + items.length) % items.length; draw(); e.preventDefault(); }
      else if (e.key === "Enter" && sel >= 0) { e.preventDefault(); choose(sel); }
      else if (e.key === "Escape") close();
    });
    ul.addEventListener("mousedown", (e) => { const li = e.target.closest("li"); if (li) { e.preventDefault(); choose(+li.dataset.i); } });
    input.addEventListener("blur", () => setTimeout(close, 100));
    return { close };
  }

  // Trouve l'artiste voulu : id choisi dans la liste, sinon nom exact (homonymes : on préfère un voisin du maillon).
  function resolve(input, preferNeighborOf) {
    if (input.dataset.id) return artists.get(input.dataset.id);
    const cands = byNorm.get(norm(input.value)) || [];
    if (!cands.length) { const s = search(input.value, 1); return s.length && norm(s[0].name) === norm(input.value) ? s[0] : null; }
    if (preferNeighborOf) { const nb = cands.find((a) => adj.get(preferNeighborOf).has(a.id)); if (nb) return nb; }
    return cands[0];
  }

  // ---------- Jeu ----------
  function submitGuess(fromPick) {
    if (!game || game.over) return;
    const input = $("#guess");
    if (!input.value.trim()) return;
    const a = resolve(input, tip());
    if (!a) { setMsg(`« ${input.value} » n'est pas dans la base.`, "err"); shake(input); return; }
    if (game.chain.includes(a.id)) { setMsg(`${a.name} est déjà dans ta chaîne.`, "err"); shake(input); return; }
    const titles = adj.get(tip()).get(a.id);
    if (!titles) { setMsg(`Aucun feat entre ${artists.get(tip()).name} et ${a.name} dans la base.`, "err"); shake(input); return; }
    addLink(a.id, titles, false);
    input.value = ""; input.dataset.id = "";
  }
  function addLink(id, titles, hinted) {
    game.chain.push(id); game.proofs.push(titles);
    if (hinted) game.hinted.add(game.chain.length - 1);
    const name = artists.get(id).name;
    if (id === game.target) { render(true); return win(); }
    setMsg(hinted ? `Indice : ${name}.` : `✔ ${name} validé.`, hinted ? "info" : "ok");
    render(true);
  }
  function undo() {
    if (game.over || game.chain.length <= 1) return;
    game.chain.pop(); game.proofs.pop(); game.hinted.delete(game.chain.length);
    setMsg("", ""); render(); $("#guess").focus();
  }
  function hint() {
    if (game.over) return;
    // Prochain maillon sur un plus court chemin depuis le bout actuel vers la cible (en évitant la chaîne).
    const used = new Set(game.chain);
    const t = tip(), d = game.tree.dist;
    let best = null;
    for (const v of adj.get(t).keys()) {
      if (used.has(v) && v !== game.target) continue;
      if (d.has(v) && (best === null || d.get(v) < d.get(best) || (d.get(v) === d.get(best) && artists.get(v).fans > artists.get(best).fans))) best = v;
    }
    if (best === null) { setMsg("Impasse : retire un maillon pour repartir.", "err"); return; }
    game.hints++;
    addLink(best, adj.get(t).get(best), true);
  }
  function optimalPathHTML() {
    const p = pathTo(game.tree, game.start).reverse(); // tree part de la cible -> on inverse
    return p.map((id, i) => {
      const n = `<b>${esc(artists.get(id).name)}</b>`;
      return i === 0 ? n : ` → <span title="${esc(adj.get(p[i - 1]).get(id).join(" · "))}">${n}</span>`;
    }).join("");
  }
  function finish(won) {
    game.over = true; $("#guess").disabled = true; $("#guess").classList.remove("shake"); $("#play").hidden = true; setMsg("", ""); render();
    const steps = game.chain.length - 1;
    $("#result").hidden = false;
    $("#result-title").textContent = won ? (steps === game.optimal && !game.hints ? "Parfait ! 🔥" : "Chaîne bouclée ✅") : "Abandon 🏳";
    $("#result-score").innerHTML = won
      ? `Trouvé en <b>${steps}</b>, optimal en <b>${game.optimal}</b>` + (game.hints ? ` · ${game.hints} indice${game.hints > 1 ? "s" : ""}` : "")
      : `Le plus court était en <b>${game.optimal}</b> feat${game.optimal > 1 ? "s" : ""}.`;
    $("#result-optimal").innerHTML = `Un chemin optimal : <span class="path">${optimalPathHTML()}</span>`;
    saveStats(won, steps);
    $("#result").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
  const win = () => finish(true);

  function shareText() {
    const s = artists.get(game.start).name, t = artists.get(game.target).name, steps = game.chain.length - 1;
    const label = mode === "jour" ? `Défi du jour ${today()}` : (LEVELS[mode] ? LEVELS[mode].label : "Libre");
    const won = game.chain[game.chain.length - 1] === game.target;
    const bar = game.chain.slice(1).map((_, i) => (game.hinted.has(i + 1) ? "🟨" : "🟩")).join("");
    return `RAPCHAIN · ${label}\n${s} → ${t}\n` + (won ? `${bar}\nTrouvé en ${steps}, optimal en ${game.optimal}` : `Abandon (optimal en ${game.optimal})`);
  }

  // ---------- Stats ----------
  function loadStats() { try { return JSON.parse(localStorage.getItem("rapchain-stats")) || {}; } catch { return {}; } }
  function saveStats(won, steps) {
    const s = loadStats(); s.played = (s.played || 0) + 1;
    if (won) { s.won = (s.won || 0) + 1; if (steps === game.optimal && !game.hints) s.perfect = (s.perfect || 0) + 1; }
    try { localStorage.setItem("rapchain-stats", JSON.stringify(s)); } catch {}
    showStats();
  }
  function showStats() {
    const s = loadStats();
    $("#stats").textContent = `${artists.size.toLocaleString("fr-FR")} artistes · ${D.edges.length.toLocaleString("fr-FR")} feats` +
      (s.played ? ` · ${s.played} partie${s.played > 1 ? "s" : ""}, ${s.won || 0} réussie${(s.won || 0) > 1 ? "s" : ""}, ${s.perfect || 0} parfaite${(s.perfect || 0) > 1 ? "s" : ""}` : "");
  }

  // ---------- Branchements ----------
  attachAC($("#guess"), () => submitGuess(true));
  $("#play").addEventListener("submit", (e) => { e.preventDefault(); submitGuess(false); });
  $("#undo").onclick = undo;
  $("#hint").onclick = hint;
  $("#giveup").onclick = () => !game.over && finish(false);
  $("#next").onclick = $("#again").onclick = () => startMode(mode === "libre" ? "libre" : mode);
  $("#share").onclick = () => {
    const txt = shareText();
    (navigator.clipboard ? navigator.clipboard.writeText(txt) : Promise.reject()).then(
      () => { $("#share").textContent = "✔ Copié"; setTimeout(() => ($("#share").textContent = "📋 Copier le résultat"), 1500); },
      () => prompt("Copie ce texte :", txt));
  };
  document.querySelectorAll("#modes button").forEach((b) => (b.onclick = () => startMode(b.dataset.mode)));

  attachAC($("#libre-a")); attachAC($("#libre-b"));
  $("#libre-go").onclick = () => {
    const a = resolve($("#libre-a")), b = resolve($("#libre-b")), m = $("#libre-msg");
    if (!a || !b) return setMsg("Choisis deux artistes de la liste.", "err", m);
    if (a.id === b.id) return setMsg("Choisis deux artistes différents.", "err", m);
    if (!bfs(b.id).dist.has(a.id)) return setMsg(`Aucun chemin entre ${a.name} et ${b.name} dans la base.`, "err", m);
    setMsg("", "", m);
    newGame(a.id, b.id);
  };
  document.addEventListener("keydown", (e) => {
    if (e.key === "z" && (e.ctrlKey || e.metaKey) && document.activeElement !== $("#guess") && game && !game.over) { e.preventDefault(); undo(); }
  });

  // Debug / tests : window.RAPCHAIN
  window.RAPCHAIN = { artists, adj, bfs, pathTo, pickPair, norm, byNorm, newGame, get game() { return game; } };

  showStats();
  startMode("moyen");
})();
