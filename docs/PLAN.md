# Plan pour se rapprocher de FreeHand

Ce fichier dit ce qui manque encore par rapport à FreeHand Python (ton fork). Tu peux valider une étape à la fois. L’étape 1 est le travail de cette pull request.

Pour chaque étape : ce que ça t’apporte, la taille, ce dont ça dépend, et comment vérifier.

## Étape 1 — Réponse en direct et zone de saisie en bas

**Pour toi.** Tu vois la réponse s’écrire au fur et à mesure. Les commandes bash s’affichent pendant le travail. En bas de l’écran, une case reste en place pour taper. Tu peux corriger la ligne, reprendre une ligne précédente, et quitter avec Ctrl-C.

**Taille.** Moyenne.

**Dépend de.** Rien de plus. C’est cette étape.

**Vérifier.**
```sh
blood test
blood build
./freebloodhand
```
Tu dois voir la ligne d’état, la case du bas, et la réponse arriver petit à petit. `blood test` doit passer, y compris le test qui vérifie que le premier morceau s’affiche avant la fin du faux flux.

Si tu lances la commande dans un tuyau, par exemple `printf '/quit\n' | ./freebloodhand`, tu dois revoir l’ancien signe `>`.

## Étape 2 — Quelques commandes dans la session

**Pour toi.** Tu tapes `/help`, `/status` ou `/new` sans quitter. `/help` liste les commandes. `/status` redit le modèle et si tu es connecté. `/new` commence une conversation vide.

**Taille.** Petite.

**Dépend de.** L’étape 1.

**Vérifier.** Lance `./freebloodhand`, tape `/help`, puis `/quit`. Un test automatique doit aussi envoyer `/help` et vérifier le texte.

## Étape 3 — Reprendre une conversation

**Pour toi.** Tu retrouves une session d’hier, tu la continues, tu lui donnes un nom, tu l’exportes. Aujourd’hui le fichier de conversation est écrit, mais aucune commande ne le rouvre.

**Taille.** Moyenne.

**Dépend de.** L’étape 2, pour ranger ces actions derrière des commandes.

**Vérifier.** Une première tâche, quitter, puis une commande du genre `./freebloodhand sessions` et une reprise. Les tests créent une fausse session et vérifient qu’elle se recharge.

## Étape 4 — Clé API OpenAI, en plus de l’abonnement ChatGPT

**Pour toi.** Tu peux aussi coller une clé OpenAI, comme FreeHand le fait avec `freehand login openai`. Utile si tu ne veux pas passer par l’abonnement.

**Taille.** Petite à moyenne.

**Dépend de.** La connexion ChatGPT déjà en place. La clé doit rester dans un fichier privé, jamais affichée.

**Vérifier.** `./freebloodhand status` montre qu’une clé est enregistrée, sans l’écrire. Un test enregistre une fausse clé et vérifie les droits 0600.

## Étape 5 — Réponses plus lisibles

**Pour toi.** Les titres, les listes et les blocs de code de la réponse sont mis en forme, au lieu d’arriver en texte brut.

**Taille.** Moyenne.

**Dépend de.** L’étape 1, parce que l’affichage en direct doit rester lisible pendant la mise en forme.

**Vérifier.** Une tâche dont la réponse contient un bloc de code. Un test donne un petit texte Markdown et vérifie le rendu.

## Étape 6 — Changer de modèle et d’effort

**Pour toi.** Tu changes de modèle, ou tu demandes plus ou moins de réflexion, sans relancer le programme. FreeHand le fait avec `/model` et `/effort`.

**Taille.** Moyenne.

**Dépend de.** L’étape 2.

**Vérifier.** `/model` affiche le modèle actuel, tu en choisis un autre, la ligne d’état change. Un test vérifie que le prochain appel envoie le nouveau nom.

## Étape 7 — Consignes du projet et skills

**Pour toi.** Si le dossier contient un `AGENTS.md` ou des skills, le modèle les reçoit, comme dans FreeHand.

**Taille.** Moyenne.

**Dépend de.** Rien de bloquant. Plus utile après l’étape 3, pour que chaque session du dossier les voie.

**Vérifier.** Place un petit `AGENTS.md`, lance une tâche, et regarde le fichier de conversation. Un test vérifie que le texte du projet est bien ajouté.

## Étape 8 — Compteur de contexte

**Pour toi.** Tu vois combien la conversation est longue, et un avertissement avant qu’elle devienne trop grosse. FreeHand a aussi un résumé automatique quand le contexte déborde. Ce résumé peut venir juste après le compteur.

**Taille.** Moyenne. Le résumé automatique est une étape à part, plutôt grande.

**Dépend de.** Les appels au modèle, déjà en place. Le résumé dépend du compteur.

**Vérifier.** Après une tâche, `/status` montre une estimation. Un test calcule cette estimation sur une fausse conversation.

## Étape 9 — Annuler les changements de fichiers

**Pour toi.** Après une réponse, tu peux remettre les fichiers comme avant, avec quelque chose comme `/undo`. FreeHand s’appuie sur Git pour ça.

**Taille.** Grande.

**Dépend de.** Git installé, et l’étape 2 pour la commande. Sans Git, cette étape ne peut pas marcher comme dans FreeHand.

**Vérifier.** Une tâche modifie un fichier, `/undo` le remet, `git status` ou un `diff` le montre. Les tests font la même chose dans un dossier temporaire.

## Étape 10 — Images

**Pour toi.** Tu joins une image, ou tu colles une capture, et le modèle la voit.

**Taille.** Moyenne à grande.

**Dépend de.** Le client du modèle, pour envoyer l’image dans la requête.

**Vérifier.** Une tâche avec une petite image de test. Un test vérifie que la requête contient bien l’image, sans appeler le vrai service.

## Étape 11 — MCP

**Pour toi.** Tu branches des outils externes, comme FreeHand avec `freehand mcp`. Le modèle peut alors s’en servir, en plus de bash.

**Taille.** Grande.

**Dépend de.** L’étape 2 pour les commandes, et un moyen sûr de lancer ces outils.

**Vérifier.** Un faux serveur MCP local, puis `./freebloodhand mcp`. Les tests parlent à ce faux serveur, pas à Internet.

## Étape 12 — Interface web

**Pour toi.** Tu ouvres la même conversation dans le navigateur, comme `freehand web`.

**Taille.** Grande.

**Dépend de.** Les sessions de l’étape 3. Le serveur doit rester sur ta machine.

**Vérifier.** `./freebloodhand web`, puis la page s’ouvre en local. Un test démarre le serveur et lit la page.

## Étape 13 — Autres fournisseurs

**Pour toi.** Claude, les passerelles compatibles OpenAI, et plus tard Copilot, Bedrock, Azure ou Vertex. Aujourd’hui seul l’abonnement ChatGPT est branché.

**Taille.** Grande, et à découper : d’abord Claude, ensuite les autres.

**Dépend de.** L’étape 4 pour le rangement des clés. Chaque fournisseur a son propre format de requête.

**Vérifier.** Pour chaque fournisseur, un faux serveur local et un test de la requête. Pas besoin d’un vrai compte pour ces tests.

## Ce qui dépend de Blood, ou qui ne vaut probablement pas le portage

**TLS intégré dans Blood.** Aujourd’hui le programme appelle le `curl` du système, parce que le TLS de Blood 0.0.22 est encore pré-alpha et non audité. On pourra l’enlever seulement quand Blood fournira un TLS audité. Ce n’est pas une étape à faire maintenant. Vérification plus tard : les mêmes tests de connexion, sans `curl`.

**Application de bureau Electron.** FreeHand l’a, mais c’est une fenêtre autour de l’interface web. La porter voudrait dire maintenir une deuxième application, sans rien changer au travail du modèle. Mieux vaut d’abord l’étape 12, puis ouvrir cette page dans le navigateur. Pas besoin de commande tant que ce n’est pas décidé.

**Windows.** FreeHand a un aperçu Windows. Ce prototype vise le Mac Apple Silicon et Linux. Windows demanderait un autre terminal, un autre bash, et des tests que ce dépôt n’a pas. À laisser de côté tant que le Mac n’est pas confortable.

**Mise à jour automatique.** FreeHand sait se mettre à jour. Ici, `git pull` et `blood build` suffisent. Petit, mais peu utile tant que le programme change souvent.

**ACP pour les éditeurs.** FreeHand peut servir d’agent dans un éditeur. Utile plus tard, après les sessions et le MCP. Taille grande. Pas prioritaire pour essayer le programme dans le terminal.
