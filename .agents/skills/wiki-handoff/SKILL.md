---
name: wiki-handoff
description: Передаёт состояние MiniWiki между чатами Codex. Используй в конце спринта или при возобновлении задачи в новом чате.
---
В начале прочитай PROJECT.md и PROGRESS.md из docs/ai и назови открытые проверки.
В конце обнови эти файлы, DECISIONS.md и GOTCHAS.md по факту.
Запусти python .agents/skills/wiki-handoff/scripts/check.py из корня.
Если проверка не нашла следующего шага, добавь конкретное действие и команду.
