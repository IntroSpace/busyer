"""Реестр моделей для Alembic. Модели живут в своих предметных модулях."""

from busyer.core.audit import AuditEvent
from busyer.modules.accounts.models import LoginSession, User
from busyer.modules.checklists.models import TaskChecklist
from busyer.modules.focus.models import FocusSession, WorkNote
from busyer.modules.library.models import ArchiveUndo, Item, ItemSource, Resource
from busyer.modules.planning.models import AvailabilityWindow, TimeBlock
from busyer.modules.preferences.models import UserPreferences, WorkspaceFeatures
from busyer.modules.projects.models import Project, ProjectEntry, ProjectProgress
from busyer.modules.revisits.models import ItemAttention

__all__ = [
    "AuditEvent",
    "User",
    "LoginSession",
    "Item",
    "TaskChecklist",
    "Resource",
    "ArchiveUndo",
    "ItemSource",
    "AvailabilityWindow",
    "TimeBlock",
    "Project",
    "ProjectEntry",
    "ProjectProgress",
    "ItemAttention",
    "WorkNote",
    "FocusSession",
    "UserPreferences",
    "WorkspaceFeatures",
]
