"""Проверенные значения настроек; имена полей совпадают с HTML-формой."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Section = Literal["library", "plan", "available", "capture", "revisit", "projects"]
NAVIGATION = {
    "library": ("Моя библиотека", "/library", "inbox"),
    "plan": ("План дня", "/plan", "calendar"),
    "available": ("Есть время", "/available", "sun"),
    "capture": ("Из браузера", "/capture/setup", "link"),
    "revisit": ("Находки", "/revisit", "spark"),
    "projects": ("Проекты", "/projects", "layers"),
}
GROUPS = {
    "appearance": "Внешний вид",
    "navigation": "Навигация",
    "defaults": "Новые записи",
    "revisits": "Находки",
    "focus": "Режим занятия",
    "shortcuts": "Клавиши",
    "features": "Функции",
}


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nav_order: list[Section] = Field(default_factory=lambda: list(NAVIGATION))
    hidden_sections: list[Section] = Field(default_factory=list)
    start_page: Literal["library", "plan", "available"] = "library"
    density: Literal["compact", "comfortable"] = "compact"
    row_preview: bool = True
    row_duration: bool = True
    row_priority: bool = True
    row_due: bool = True
    new_kind: Literal["resource", "note", "idea", "task"] = "task"
    new_minutes: int = Field(default=25, ge=5, le=480)
    new_priority: int = Field(default=1, ge=0, le=2)
    new_activity: Literal["auto", "read", "build", "organize"] = "auto"
    review_days: int = Field(default=14, ge=1, le=180)
    review_count: int = Field(default=3, ge=1, le=10)
    focus_timer: bool = False
    focus_context: bool = False
    focus_shade: Literal["none", "soft", "deeper"] = "soft"
    shortcut_create: Literal["n", "a", "b", "off"] = "n"
    shortcut_navigation: Literal["vertical", "horizontal", "vim", "off"] = "vertical"
    shortcut_save: bool = True

    @model_validator(mode="after")
    def validate_navigation(self):
        if len(self.nav_order) != len(NAVIGATION) or set(self.nav_order) != set(NAVIGATION):
            raise ValueError("Каждый раздел меню должен встречаться ровно один раз.")
        if "library" in self.hidden_sections:
            raise ValueError("Библиотека остаётся доступной в меню.")
        if len(self.hidden_sections) != len(set(self.hidden_sections)):
            raise ValueError("Скрытые разделы не должны повторяться.")
        if self.start_page in self.hidden_sections:
            raise ValueError("Стартовая страница должна быть видна в меню.")
        return self

    @property
    def create_label(self) -> str:
        return {"n": "N / Т", "a": "A / Ф", "b": "B / И", "off": ""}[self.shortcut_create]

    @property
    def navigation_label(self) -> str:
        return {"vertical": "↑ / ↓", "horizontal": "← / →", "vim": "K / Л · J / О", "off": ""}[
            self.shortcut_navigation
        ]

    @property
    def previous_label(self) -> str:
        return {"vertical": "↑", "horizontal": "←", "vim": "K / Л", "off": ""}[
            self.shortcut_navigation
        ]

    @property
    def next_label(self) -> str:
        return {"vertical": "↓", "horizontal": "→", "vim": "J / О", "off": ""}[
            self.shortcut_navigation
        ]


class Features(BaseModel):
    model_config = ConfigDict(extra="forbid")
    previews: bool = True
    revisits: bool = True
