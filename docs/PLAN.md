# Plan : le même programme que FreeHand

freebloodhand doit se comporter comme FreeHand, pas comme une version simplifiée. Ce fichier dit ce qui est déjà pareil, et ce qui doit encore l’être. Tu valides une étape à la fois.

La référence est FreeHand 0.1.3, le code de l’interface dans `src/freehand/ui.py`, `tui.py`, `brand.py`, `style.py` et `meter.py`.

## Étape 1 — L’écran du terminal

**Déjà fait dans cette étape.** Le logo, le titre, la zone de saisie, le pied de page, les couleurs et l’affichage des messages suivent FreeHand.

**Fichiers FreeHand.** `brand.py` (le f en braille), `style.py` (les couleurs), `tui.py` (les traits `─`, le signe `›`, le texte grisé, `? for shortcuts`), `ui.py` (le bandeau, ` › ` pour ta phrase, `├─` pour la réponse et les commandes).

**Vérifier.**
```sh
blood test
blood build
./freebloodhand
```
L’écran doit montrer le signe temporaire `freebloodhand`, le modèle, deux traits fins, `› Ask anything · / commands · @ files`, et `? for shortcuts`. Le logo et la phrase d’accueil se changent seulement dans `src/tui/brand.blood`. `blood test` vérifie ces textes.

## Étape 2 — Toutes les commandes `/`

**Pas encore pareil.** FreeHand a `/diff`, `/undo`, `/copy`, `/fork`, `/context`, `/thinking`, `/export`, `/new`, `/resume`, `/rename`, `/status`, `/quit`, `/model`, `/effort`, `/usage`, `/login`, `/logout`, `/mcp`, `/skills`, `/theme`, `/vim`, `/mouse`, `/help`. Voir `COMMAND_GROUPS` dans `ui.py`.

Aujourd’hui `/help`, `/status` et `/quit` répondent. Les autres commandes sont dans le menu, mais elles ne font pas encore le même travail.

**Vérifier.** Pour chaque commande, taper la même chose dans FreeHand et dans freebloodhand, et comparer le texte affiché.

## Étape 3 — Les touches

**Pas encore pareil.** FreeHand liste les touches dans `tui.SHORTCUTS` : `/`, `@`, `!`, Entrée, Alt-Entrée, historique, Ctrl-R, Ctrl-G, Alt-P, Échap, Ctrl-O, Ctrl-V, défilement, Ctrl-F, Ctrl-L, Ctrl-D. `?` ouvre cette liste quand la ligne est vide.

Aujourd’hui les flèches, Retour arrière, Début, Fin, l’historique et Ctrl-C marchent. Les autres touches de FreeHand ne sont pas encore les mêmes.

**Vérifier.** Ouvrir `?` dans les deux programmes et essayer chaque touche.

## Étape 4 — Le fil de la conversation

**Pas encore pareil.** FreeHand dessine ta phrase sur une bande, la réponse en Markdown après `├─`, et les commandes bash par un résumé (`Ran 1 shell command`, `Read 1 file`, …) dans `ui.py` (`user`, `reply`, `group_text`). Ctrl-O montre toute la sortie.

Aujourd’hui la réponse arrive en direct, et une commande bash laisse un résumé court. Le Markdown, la bande grisée et Ctrl-O ne sont pas encore identiques.

**Vérifier.** La même tâche, avec le même faux serveur, dans les deux programmes. Le fil doit avoir les mêmes signes et les mêmes retraits.

## Étape 5 — Sessions, reprise, export

**Pas encore pareil.** FreeHand : `session.py`, `export.py`, commandes `/resume`, `/rename`, `/export`, et `freehand sessions`.

**Vérifier.** Créer une session, quitter, la rouvrir, l’exporter. Les deux programmes doivent retrouver le même texte.

## Étape 6 — Fichiers, images, consignes du projet

**Pas encore pareil.** FreeHand : `snapshots.py` pour `/undo` et `/diff`, `attachments.py` pour les images, `inputs.py` pour `@`, et `AGENTS.md` plus les skills.

**Vérifier.** Une modification de fichier, puis `/undo`. Une image jointe. Un dossier avec `AGENTS.md`. Le modèle doit recevoir la même chose.

## Étape 7 — Connexion et autres services

**Pas encore pareil.** FreeHand : `runtime/auth.py`, `runtime/providers.py`, `freehand login openai`, Claude, les passerelles. freebloodhand ne sait encore se connecter qu’avec l’abonnement ChatGPT.

**Vérifier.** `status` dans les deux programmes, sans afficher de secret. Un faux serveur local suffit pour les tests.

## Étape 8 — MCP, éditeur, page web

**Pas encore pareil.** FreeHand : `mcp.py`, `acp.py`, `server.py` et `freehand web`.

**Vérifier.** Les mêmes commandes, contre un faux serveur local, doivent afficher les mêmes listes et les mêmes erreurs.

## Écarts dus à Blood

**TLS dans le programme.** FreeHand utilise le TLS de Python. Blood 0.0.22 fournit un TLS encore pré-alpha et non audité. freebloodhand appelle donc le `curl` du système. Le résultat pour toi est le même : la connexion est chiffrée. Le moyen n’est pas le même, parce que le TLS de Blood n’est pas utilisable en l’état.

**Bibliothèques de l’interface.** FreeHand dessine avec `prompt_toolkit` et `rich`. Ces bibliothèques Python n’existent pas en Blood 0.0.22. freebloodhand redessine le même écran avec les codes du terminal. Tant que Blood n’a pas d’équivalent, le dessin passe par ces codes, pas par ces bibliothèques.
