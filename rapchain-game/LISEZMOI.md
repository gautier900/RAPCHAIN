# RAPCHAIN – prototype

Ouvre `index.html` dans ton navigateur (double-clic), aucun serveur ni installation.

- **Facile / Moyen / Difficile** : paire tirée au hasard parmi les artistes connus, chemin le plus court de 2, 3 ou 4+ feats.
- **Défi du jour** : même paire pour tout le monde le même jour.
- **Libre** : tu choisis le départ et l'arrivée.

Tape un artiste qui a fait un feat avec le dernier maillon (accents et majuscules ignorés, ↑/↓ + Entrée dans la liste).
Chaque maillon est validé avec le titre du morceau. Tous les chemins valides sont acceptés ; le score compare au plus court.

Mettre à jour les données après un nouveau crawl :

    python3 build_data.py ../rapchain-collector/out/graph_clean.json
