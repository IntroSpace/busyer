from pydantic import BaseModel, ConfigDict, Field


class WorkNoteWrite(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    body: str = Field(default="", max_length=20000)
    next_step: str = Field(default="", max_length=2000)
    expected_version: int = Field(ge=0)
