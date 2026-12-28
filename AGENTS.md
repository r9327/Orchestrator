# AGENTS.md: контекст для `agent-orchestrator`

Мост подключается к выбранной ведущей программе через MCP и передаёт ограниченные задачи другим локальным кодовым агентам.

## Запуск / сборка / проверки

```bash
python3 -m unittest discover -s tests -v
python3 -m compileall -q src
```

Для локальной проверки протокола запусти `python3 src/agent_orchestrator.py`; сервер читает по одному сообщению JSON-RPC в строке из стандартного ввода.

## Структура

| Путь | Содержимое |
| --- | --- |
| `src/agent_orchestrator.py` | MCP-сервер. |
| `src/engine.py` | Запуск дочерних CLI и реализация в рабочей копии. Остальные модули: `docs/architecture.md`. |
| `tests/` | Проверки протокола, сборки команд и валидации. |
| `docs/` | Начни с `docs/README.md`: состояние, решения, команды. `docs/archive/` — история, открывай только для проверки факта. |
| `.github/workflows/` | Проверки проекта и контроль house-style. |

## Подводные камни

- `agy --print` принимает задачу как значение флага; передавай её как `--print=<текст>` после режима.
- Рабочая копия Git отделяет обычные изменения, но не является системной песочницей. При реализации OpenCode запускается с `--auto`.
- Рабочая копия создаётся от текущего `HEAD`; незакоммиченные изменения исходного проекта туда не копируются.
- Каталог агентов и профили моделей загружаются из `~/.config/agent-orchestrator/config.json` при запуске MCP-сервера.
- Не публикуй настройки программ, ключи, журналы, токены и личные данные.

## Стиль и ограничения безопасности

- Комментарии объясняют причину решения, а не пересказывают код.
- Эмодзи запрещены во всех файлах.
- Не добавляй зависимости без объяснения причины.
- Не меняй права доступа и не объединяй ветки автоматически.
- Сохраняй исходную ветку пользователя: реализация всегда идёт в отдельной ветке.

## ECC

- В src/ecc только автономные списки проверок. При изменении проверь источник, лицензию MIT и SHA-256 в capabilities.py. Не устанавливай плагины и не запускай хуки ECC.
- Запускай тесты на временных репозиториях. Node нужен только для тестового проекта JavaScript. Не объявляй нативную сертификацию по результатам имитации.

## Contrat actif de développement

- Lire intégralement `docs/README.md` et le cahier actif auquel il renvoie avant de modifier le code. Le cahier fixe le périmètre, l'ordre, les preuves et les états de livraison ; le README est le point d'entrée, pas un substitut au contrat.
- Pour l'audit global #17, inventorier tous les fichiers suivis et effectuer une première analyse exhaustive avant les corrections. Puis travailler par lots cohérents dans l'ordre des dépendances ; revenir seulement sur les fichiers et preuves invalidés. `CLAUDE.md` importe ce fichier : ne pas dupliquer ces règles.
- Claude développe ; Codex effectue l'audit indépendant en lecture seule du candidat exact et un contre-audit ciblé si nécessaire, sans passer par le runtime Orchestrator ni installer de plugin, skill ou MCP. La revue externe de code est distincte de la campagne native de certification, qui exige une autorisation explicite. Aucun statut DONE sans preuve, aucune fusion automatique.

## Graphify - développement de ce dépôt uniquement

- Lire les règles et le contrat actif, puis utiliser le graphe pour cibler les fichiers lors d'un travail transversal : architecture, dépendances, refactorisation, audit ou recherche de régression. Pour une modification triviale et localisée, ne pas reconstruire le graphe inutilement.
- Depuis la racine du worktree, `graphify extract . --code-only --max-workers 4` construit ou actualise le graphe local sans modèle. Relancer uniquement si les sources ont changé depuis le graphe ou si le graphe manque. Ne pas utiliser d'extraction sémantique, de backend IA, de mode cloud, de skill, de MCP, de hook ou de watcher Graphify.
- Interroger au besoin `graphify query "nom_du_symbole" --budget 800`, `graphify affected "nom_du_symbole()" --depth 2` ou `graphify god-nodes --top 15`. Lire les sources et tests concernés par chaque analyse, sans omettre un fichier de l'inventaire dans un audit global ; vérifier les relations dans le code. Un graphe statique ne prouve ni le code mort, ni les doublons, ni l'absence de régression ; les tests et la revue restent obligatoires.
- Le graphe est un cache local par worktree, jamais commité ni transmis intégralement à un agent. Si Graphify est absent, continuer avec Git et les recherches ciblées ; ne pas déclencher d'installation automatique ni bloquer la livraison. Installation manuelle et commandes dans `docs/README.md`.
