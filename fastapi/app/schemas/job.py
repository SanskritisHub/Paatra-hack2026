from pydantic import BaseModel, Field, field_validator


class PitchRequest(BaseModel):
    idea: str = Field(min_length=1, max_length=300)

    @field_validator("idea")
    @classmethod
    def non_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Enter an idea")
        return value.strip()


class PitchResponse(BaseModel):
    pitch: str


class JobResponse(BaseModel):
    id: str
    status: str
    result: str | None
