# Reproduction et retour arrière

## Préparation

Depuis la racine de l’installation Windows, partir d’un service Studio arrêté. Ouvrir un terminal utilisant les environnements déjà configurés et le bundle original. Le benchmark exige Node et le Chromium local. Le chemin du binaire utilisé lors de la qualification pointe vers Chromium 151.0.7922.34.

```powershell
$rapport = 'docs/qualification/AGR-STUDIO-UX-001-R1'
$qaR1 = '.cache/agr-ux-r1'
New-Item -ItemType Directory -Force "$qaR1/evidence" | Out-Null
$env:STUDIO_RESOURCES = (Resolve-Path 'data/AdaptiveGraphRAG_Studio_Resources.zip').Path
$env:PYTHONUTF8 = '1'
$env:TMP = (Resolve-Path $qaR1).Path
$env:TEMP = $env:TMP
$env:NODE_PATH = (Resolve-Path '.cache/studio-qa/node_modules').Path
$env:CHROMIUM_PATH = (Resolve-Path "$env:LOCALAPPDATA/ms-playwright/chromium-1234/chrome-win64/chrome.exe").Path
$env:STUDIO_QA_DIR = "$qaR1/evidence/browser"
```

Sur une autre installation, préparer une fois `npm.cmd ci --prefix tests/studio-ux-qa`, définir `NODE_PATH` sur `tests/studio-ux-qa/node_modules` et fournir un Chromium compatible. Le mode scientifique et les vérifications locales ne nécessitent pas d’accès externe après installation des outils. La lecture du PDF utilise `pypdf==5.9.0` dans un dossier QA isolé.

```powershell
.venv/Scripts/python.exe -m pip install --target "$qaR1/python-audit" pypdf==5.9.0
```

## Qualification R1

```powershell
.venv/Scripts/python.exe -m pytest -q -ra --basetemp "$qaR1/pytest-repro" -p no:cacheprovider --tb=short
.venv/Scripts/python.exe "$rapport/outils/integrity.py" after
.venv/Scripts/python.exe "$rapport/outils/science-api.py" after
.venv/Scripts/python.exe "$rapport/outils/profile.py"

foreach ($cycle in 1..3) {
    .venv/Scripts/python.exe tests/run_studio_ux_browser.py dashboard node "$rapport/outils/perf.cjs" after $cycle
}

.venv/Scripts/python.exe tests/run_studio_ux_browser.py dashboard node tests/studio_ux_browser.cjs after
.venv/Scripts/python.exe "$rapport/outils/pdf-check.py"
.venv/Scripts/python.exe tests/run_studio_ux_browser.py live node tests/studio_ux_browser.cjs live
.venv/Scripts/python.exe tests/run_studio_ux_browser.py live node "$rapport/outils/live-probe.cjs"
```

Les commandes sont séquentielles. Le lanceur prend son verrou entre les parcours et arrête son propre processus. Le dernier outil enregistre l’état des modèles et la mémoire physique disponible. Si les ressources conviennent, il utilise une question littéraire neuve sans score de référence. Les sorties de cette commande restent locales.

Pour retrouver la référence, utiliser un checkout distinct du commit `fbbff6568cd2ce0930431f139d0f5e8ddec32261`, avec les mêmes ressources locales et les mêmes environnements. Exécuter `integrity.py before`, `science-api.py before`, puis les trois cycles `perf.cjs before` dans cette copie. Le profil du calcul charge l’analyse historique depuis `.cache/agr-ux-r1/backup/dashboard_app/analytics.py`. Pour l’audit de confidentialité en lecture seule, exécuter `outils/ocr.ps1`, puis `outils/audit_history.py` et `outils/audit_ocr_corpus.py` sur les références publiées. Le résultat d’OCR reste hors Git.

## Retour arrière

1. Arrêter Studio. Conserver le diff R1 et sauvegarder les modifications intervenues depuis cette qualification.
2. Revenir dans une copie distincte du commit de référence, ou restaurer uniquement les fichiers **modifiés** listés dans [FICHIERS.md](FICHIERS.md) depuis `.cache/agr-ux-r1/backup/` après comparaison avec les fichiers actuels.
3. Archiver séparément les ajouts R1 si nécessaire. Conserver `data/`, les modèles, les ressources historiques et la copie de preuves. Vérifier le démarrage par le lanceur ainsi que les empreintes archivées.

Les preuves brutes, le diff et l’archive locale restent sous des chemins ignorés de Git. La liste des fichiers figure dans le dossier de qualification. La qualification ne change ni la visibilité du dépôt ni les références distantes. Le diff consolidé se trouve dans `qualification_local/AGR-STUDIO-UX-001-R1.diff`. Le manifeste auto-généré est livré à part dans le dossier R1 et dans le ZIP.

```powershell
Get-FileHash -Algorithm SHA256 qualification_local/AGR-STUDIO-UX-001-R1.zip
Get-Content qualification_local/AGR-STUDIO-UX-001-R1.zip.sha256
```
