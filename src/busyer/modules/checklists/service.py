"""Короткий список шагов: изменения атомарны, устаревшие формы не перезаписывают список."""

from uuid import uuid4

from busyer.core.audit import record_event
from busyer.core.errors import DomainError
from busyer.modules.checklists.models import TaskChecklist
from busyer.modules.checklists.schemas import ChecklistChange
from busyer.modules.library.service import get_item
from busyer.modules.planning.service import lock_busyer


def get_checklist(session, item_id):
    return session.get(TaskChecklist, item_id)


def change_checklist(session, user, item_id, data: ChecklistChange, enterprise=False):
    lock_busyer(session, user)
    item = get_item(session, user, item_id, enterprise, edit=True, lock=True)
    if item.kind != "task":
        raise DomainError("Шаги доступны только у задач.")
    row = session.get(TaskChecklist, item_id, populate_existing=True)
    if data.expected_version != (row.version if row else 0):
        raise DomainError("Список изменился в другой вкладке. Обнови его перед изменением.", 409)
    entries = [dict(entry) for entry in row.entries] if row else []
    action = data.operation
    if action == "add":
        if len(entries) >= 50:
            raise DomainError("В одном чек-листе может быть до 50 шагов.")
        title = data.title
        entries.append({"id": str(uuid4()), "title": title, "done": False})
    elif action in {"toggle", "rename", "remove"}:
        entry_id = str(data.entry_id)
        entry = next((entry for entry in entries if entry["id"] == entry_id), None)
        if entry is None:
            raise DomainError("Шаг не найден.", 404)
        if action == "toggle":
            entry["done"] = data.done
        elif action == "rename":
            entry["title"] = data.title
        else:
            entries.remove(entry)
    else:
        raise DomainError("Неизвестное действие.", 422)
    if row is None:
        row = TaskChecklist(item_id=item_id, entries=entries, version=1)
        session.add(row)
    else:
        row.entries = entries
        row.version += 1
    record_event(session, user.id, "checklist.updated", item_id)
    session.flush()
    return row
