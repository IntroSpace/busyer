"""Данные личной рабочей области для страницы занятия и панели записи."""

from busyer.core.time import as_utc, utc_now
from busyer.modules.checklists.service import get_checklist
from busyer.modules.focus import service
from busyer.modules.library.relations import related_items
from busyer.modules.library.service import can_edit
from busyer.modules.planning.models import TimeBlock


def focus_context(session, user, item, enterprise):
    note = service.work_note(session, user, item.id)
    active = service.current_session(session, user)
    source, _ = related_items(session, user, item, enterprise)
    block = session.get(TimeBlock, active.booking_id) if active and active.booking_id else None
    return {
        "item": item,
        "checklist": get_checklist(session, item.id) if item.kind == "task" else None,
        "editable": can_edit(user, item, enterprise),
        "work_note": note,
        "source_item": source,
        "work_history": service.history(session, user, item.id),
        "focus_session": active if active and active.item_id == item.id else None,
        "other_session": active if active and active.item_id != item.id else None,
        "linked_booking": block if block and block.state == "planned" else None,
        "can_complete_booking": bool(
            block and block.state == "planned" and as_utc(block.starts_at) <= utc_now()
        ),
        "work_form": {
            "body": note.body if note else "",
            "next_step": note.next_step if note else "",
            "position": note.position if note else "",
            "next_step_minutes": note.next_step_minutes if note else None,
            "expected_version": note.version if note else 0,
        },
    }
