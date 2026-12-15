# AdaptiveGraphRAG Studio v0.7 — RAG local en direct (CPU)

Extension additive des phases 1 à 6. Le démonstrateur fonctionne séparément sur `127.0.0.1:8003`. Les services existants, les résultats figés et la base d'évaluation restent inchangés. Ne pas exposer ce service aux évaluateurs ou à Internet.

## Installation Windows

Arrêter avec Ctrl+C les serveurs 8000, 8001, 8002 et le llama-server de test (8080). Ne pas laisser tourner le serveur llama.cpp : le démonstrateur le démarre uniquement après la fin de la recherche pour ménager la RAM. Dans PowerShell, depuis la racine du projet existant :

```powershell
$zip = "$HOME\Downloads\AdaptiveGraphRAG_Studio_Phase7.zip"
Expand-Archive -LiteralPath $zip -DestinationPath $PWD.Path -Force
Test-Path .\run_live.py
Test-Path .\data\AdaptiveGraphRAG_Studio_Resources.zip
Test-Path .\models\qwen2.5-1.5b-instruct-q4_k_m.gguf
Get-ChildItem .\llama_cpp -Recurse -Filter llama-server.exe
```

Les trois Test-Path doivent afficher True, et un seul exécutable doit être trouvé. Le GGUF et llama.cpp déjà téléchargés ne sont pas à retélécharger. Prévoir plusieurs Gio de stockage libre (recommandation : au moins 6 Gio avant installation). Créer un environnement indépendant avec le Python de Studio (de préférence Python 3.11/3.12 64 bits) :

```powershell
.\.venv\Scripts\python.exe -m venv .venv_live
.\.venv_live\Scripts\python.exe -m pip install --no-cache-dir --upgrade pip
.\.venv_live\Scripts\python.exe -m pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
.\.venv_live\Scripts\python.exe -m pip install --no-cache-dir -r requirements-live.txt
.\.venv_live\Scripts\python.exe -m pip install --no-cache-dir https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl
.\.venv_live\Scripts\python.exe -m pip check
```

En cas d'erreur, ne pas poursuivre les commandes suivantes ; transmettre le message exact. Cette installation n'altère pas `.venv`. Vérifier ensuite que CUDA n'est pas utilisé :

```powershell
.\.venv_live\Scripts\python.exe -c "import torch, faiss, spacy, sklearn; print(torch.__version__, torch.cuda.is_available(), sklearn.__version__); print(spacy.load('en_core_web_sm').meta['version'])"
```

Télécharger uniquement les révisions gelées des deux modèles BGE (environ 1,6 Go de poids au total), leurs fichiers de configuration et le tokenizer original Qwen 7B (pas les poids 7B) :

```powershell
.\.venv_live\Scripts\python.exe -m live_app.prepare
```

Le manifeste local, avec SHA-256 par fichier, vérifie les ressources préparées lors des requêtes. Une connexion Internet est nécessaire pour l'installation, pas pour l'inférence. Le moteur de recherche vérifie les SHA-256 des archives originales avant toute désérialisation du classificateur joblib. N'utiliser que les archives de confiance originales.

## Lancement et premier essai

```powershell
.\.venv\Scripts\python.exe run_live.py
```

Ouvrir http://127.0.0.1:8003/. Choisir un domaine puis saisir une question en anglais. Commencer avec une limite de génération de 128 tokens. Le corpus, le classificateur et les modèles de recherche sont anglophones. Tester par exemple `What is basal cell carcinoma?` dans le domaine Medical (démonstration documentaire, pas un conseil médical). Le moteur utilise le domaine sélectionné, non un document oracle. Les réponses et les sources sont calculées pour la question saisie ; aucun rejeu des 480 réponses. Le serveur local affiche les étapes de traitement. Ne pas lancer plusieurs requêtes ou d'autres serveurs lourds en parallèle.

Le moteur charge BGE, réutilise le vecteur de requête, puis libère le modèle et n'utilise le reranker ou le graphe que si la politique l'exige. Le reranker travaille par lot de 1. Le graphe du domaine est reconstruit uniquement pour la route graph. La sortie du processus de recherche rend la mémoire à l'OS avant le lancement de llama-server (CPU 4 threads, contexte 4608, une seule séquence). Le serveur llama.cpp est arrêté après génération. Il faut donc prévoir des temps de chargement à chaque requête. Le port 8080 doit être libre. En cas d'erreur, consulter le terminal de Studio. Une question trop longue ou un prompt dépassant le budget après tokenisation GGUF est refusé sans troncature silencieuse.

L'interface présente catégorie et probabilités, risques initiaux/finals, décision D2, budgets, sources, réponse, citations présentes/invalides, temps et consommation de tokens, plus un export JSON de la trace réelle. Les métriques de similarité et de marge finales restent celles de la recherche vectorielle initiale, conformément à D2. Les citations sont contrôlées au niveau des identifiants, pas de l'entailment. Aucune preuve de qualité d'une réponse n'est inférée du simple fait qu'elle cite un passage. Les relations syntaxiques restent candidates. Les données de la trace ne doivent pas être partagées publiquement sans droit de redistribution.

## Distinction expérimentale

Les révisions BGE, le classificateur, les index FAISS, les données du graphe, les seuils et budgets D2 sont ceux des archives. L'implémentation de récupération réutilise les fonctions originales, y compris les règles de déduplication, de fusion et PPR. Le tokenizer original compte le budget de récupération ; le serveur llama.cpp tokenise réellement le prompt formaté, puis vérifie son nombre de tokens et le budget de génération. Il refuse une troncature ou une discordance sur le nombre de tokens du prompt. La génération locale utilise Qwen2.5-1.5B-Instruct GGUF Q4_K_M et non Qwen2.5-7B-Instruct NF4. La limite de sortie par défaut est de 256 tokens au lieu de 512, configurable à 128/256/512. Les bibliothèques CPU, le matériel, le lot de reranking et les conditions de chargement diffèrent. Le mode direct est un démonstrateur distinct, pas une reproduction de la campagne finale. Ni les scores scientifiques ni les latences historiques ne sont modifiés. Aucun score ROUGE-L ni score qualitatif n'est inventé pour une nouvelle question sans référence.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests/test_live.py
```

Neuf cas additionnels passent, dont les trois routes comparées à la politique gelée sur entrées synthétiques, les vérifications d'archives, le contrat simulé de génération et la validation HTTP. Suite cumulée : 59 tests passent. Test Chromium hors ligne : formulaire, rendu, citations et largeur mobile sur réponse synthétique ; pas de test navigateur réseau. Le vrai parcours BGE/FAISS/spaCy/Qwen et la mémoire Windows restent à vérifier sur le poste utilisateur. Pas de poids ni exécutable GGUF Windows dans ce ZIP. Les tests simulés ne constituent pas une validation de l'inférence réelle. En cas de mémoire insuffisante ou d'installation incompatible, arrêter et relever l'erreur ; ne pas changer les modèles ou la politique sans le signaler.
