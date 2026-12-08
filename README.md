# RAM Cleaner

Nettoyeur de RAM pour Windows avec interface graphique. Il **termine les tâches d'arrière-plan inutiles** (bloatwares) et **libère la mémoire** sans tuer de processus, avec une liste de sécurité qui empêche toute bêtise.

![Aperçu](screenshot.png)

## Démarrage

Double-clique **`RAM Cleaner.exe`** (ou `Lancer.bat`). Aucune installation, aucun Python requis pour l'exe.

| Bouton | Effet |
|---|---|
| **Analyser** (`F5`) | Rescanne tous les processus |
| **Libérer la mémoire** (`Ctrl+L`) | Vide les working sets — ne tue **rien** |
| **Nettoyage complet** (`Ctrl+Entrée`) | Termine les bloatwares puis optimise la mémoire |
| **Nettoyer la sélection** | Termine uniquement les tâches cochées |

L'icône reste dans la zone de notification : clic droit → afficher, optimiser, quitter.

## L'interface

- **Jauge animée** de la mémoire avec historique en direct (mise à jour toutes les 1,5 s).
- **4 cartes** : tâches inutiles, RAM récupérable, RAM optimisable, nombre de processus.
- **Onglet Nettoyage** : liste des bloatwares avec cases à cocher (tout est coché par défaut).
- **Onglet Processus** : tous les processus, triables par colonne, recherche instantanée, filtre par statut, clic droit (détails, copier le chemin/PID, ouvrir le dossier, terminer).
- **Onglet Journal** : historique persistant des actions (`ram_cleaner.log`).
- **Mode expert** : débloque la terminaison des processus *inconnus* (jamais des protégés).
- **Curseur de seuil** : ignore les processus sous X Mo lors de l'optimisation.
- Seuil, mode expert et taille de fenêtre sont mémorisés.

## Comment il décide

Il ne regarde que les processus **sans fenêtre visible**, puis les classe :

| Statut | Signification | Action |
|---|---|---|
| `Protégé` | Système, service, appli installée, autre compte, fenêtre ouverte | **jamais touché** |
| `Inutile` | Bloatware connu (updater, télémétrie, widgets…) | proposé au nettoyage |
| `Inconnu` | Arrière-plan non reconnu (tes applis en général) | ignoré, sauf mode expert |

Ordre des protections (le premier qui matche gagne) :

1. Nom critique codé en dur (`lsass`, `svchost`, `explorer`, `dwm`, Defender, terminaux, python/node…).
2. Processus marqué critique par Windows (`IsProcessCritical`).
3. Session 0 → service.
4. Autre utilisateur / autre jeton.
5. Fenêtre visible.
6. Motifs protégés : antivirus, pilotes audio/GPU, navigateurs, jeux, applis en tray.
7. Bloatware connu → `Inutile`.
8. Exe dans `C:\Windows\` → composant Windows.
9. Exe dans Program Files / WindowsApps / `%LOCALAPPDATA%\Programs` → application installée.

Avant chaque terminaison, le nom du processus est **revérifié** (anti-réutilisation de PID), et le PID courant / parent est toujours exclu.

## Personnaliser — `ram_rules.json`

Créé au premier lancement, à côté de l'exe :

```json
{
  "protected_patterns": [],
  "bloat_patterns": []
}
```

- `protected_patterns` : **s'ajoute** à la liste de sécurité (regex, insensible à la casse).
- `bloat_patterns` : dès qu'elle n'est pas vide, **remplace** la liste des bloatwares du programme.

Exemple :

```json
{ "bloat_patterns": [ "^asusupdate.*\\.exe$", "^armoury.*update.*\\.exe$", "^totally useless\\.exe$" ] }
```

Les noms critiques du noyau restent protégés quoi qu'il arrive.

## Version console

Pour scripter ou se passer de l'interface (`Console.bat`, ou `python ram_cleaner.py`) :

```bat
python ram_cleaner.py              :: menu interactif
python ram_cleaner.py scan --top 40
python ram_cleaner.py clean --dry-run
python ram_cleaner.py clean
python ram_cleaner.py trim
python ram_cleaner.py auto --yes
python ram_cleaner.py watch --interval 600 --kill
python ram_cleaner.py gui          :: ouvre l'interface
```

## Fichiers

```
ram-cleaner/
├─ RAM Cleaner.exe     application autonome (48 Mo, PySide6 inclus)
├─ Lancer.bat          raccourci double-clic
├─ Console.bat         version ligne de commande
├─ ram_cleaner_gui.py  interface PySide6
├─ ram_core.py         noyau : scan, classification, trim, kill
├─ ram_cleaner.py      CLI
├─ ram_rules.json      tes listes (protégés / bloatwares)
├─ ram_cleaner.log     journal
├─ app.ico / screenshot.png
└─ build/              icône + métadonnées + spec PyInstaller
```

## Reconstruire l'exe

```bat
python build\make_icon.py
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "RAM Cleaner" --icon app.ico --version-file build\version_info.txt ^
  --distpath dist --workpath build\work --specpath build ^
  --exclude-module tkinter --exclude-module PySide6.QtQml ^
  --exclude-module PySide6.QtQuick --exclude-module PySide6.QtWebEngineCore ^
  --exclude-module PySide6.QtCharts --exclude-module PySide6.QtMultimedia ^
  --exclude-module PySide6.QtPdf --exclude-module PySide6.QtSql ^
  ram_cleaner_gui.py
```

Dépendances : `pip install PySide6 pyinstaller`.

## Bon à savoir

- L'exe n'est **pas signé** : Windows SmartScreen peut afficher un avertissement au premier lancement (« Informations complémentaires » → « Exécuter quand même »). Certains antivirus n'aiment pas les programmes qui terminent des processus — c'est le principe même de l'outil.
- Sans élévation (badge **Mode standard**), les processus d'autres comptes et certains services sont ignorés. Clique sur le badge pour relancer en administrateur.
- Le **trim** gonfle immédiatement la RAM « libre », mais Windows gère déjà bien son cache : c'est surtout utile quand la mémoire est réellement saturée. Les pages vidées se rechargent à la demande, d'où un très léger ralentissement possible juste après sur un gros processus actif.
