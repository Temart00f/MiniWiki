---
name: wiki-access
description: Проверяет разграничение прав и очистку Markdown после изменения ролей, сессий или вывода статей MiniWiki.
---
Сопоставь зависимости API с .agents/rules/security.md.
В корне выполни python .agents/skills/wiki-access/scripts/check.py.
Проверь, что reader не видит частные статьи также через дерево и поиск.
Если тест не прошёл, сначала зафиксируй причину в GOTCHAS.md, исправь и повтори.
