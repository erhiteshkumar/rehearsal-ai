from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mood: Text
    message: Text
    hint: Text
    reply: Text | None


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Text
    title: Text
    language: Text
    turns: list[Turn] = Field(min_length=1)

    @model_validator(mode="after")
    def check_replies(self) -> Self:
        if self.turns[-1].reply is not None or any(t.reply is None for t in self.turns[:-1]):
            raise ValueError("Only the final turn must have a null reply.")
        return self
