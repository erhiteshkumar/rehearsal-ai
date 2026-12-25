import re
from decimal import Decimal
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]
Mood = Literal["Frustrated", "Neutral", "Relieved"]


# Accept ungrouped, Indian-grouped and Western-grouped rupee amounts.
RUPEE_NUMBER = (
    r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)"
    r"(?:\.\d{1,2})?(?!\w|[.,]\d)"
)
RUPEES = re.compile(r"₹\s*" + RUPEE_NUMBER)
ORDER_ID = re.compile(r"(?<![\w-])[A-Za-z]+-\d+(?![\w-])")


def fact_tokens(fact_id: str, text: str) -> set[str | Decimal]:
    if fact_id == "order_value":
        return {Decimal(token[1:].replace(",", "").strip()) for token in RUPEES.findall(text)}
    return set(ORDER_ID.findall(text))


class Persona(BaseModel):
    """The character the learner talks to."""

    model_config = ConfigDict(extra="forbid")
    name: Text
    role: Text
    background: Text


class Fact(BaseModel):
    """A detail that dialogue, speech and coaching must all preserve."""

    model_config = ConfigDict(extra="forbid")
    id: Text
    label: Text
    value: Text
    agent_only: bool = Field(
        description="Shown to the learner, but unknown to the customer until the agent says it."
    )


class Turn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mood: Mood
    fact_ids: list[Text] = Field(description="Facts required verbatim or as equivalent amounts in both customer lines.")
    message: Text = Field(description="Customer line as displayed.")
    speech: Text = Field(description="The same line for synthesis, each language in its own script.")
    hint: Text
    reply: Text | None


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Text
    title: Text
    language: Text
    persona: Persona
    facts: list[Fact] = Field(min_length=1)
    agent_limits: list[Text] = Field(
        min_length=1, description="What the learner, as the agent, may and may not offer."
    )
    turns: list[Turn] = Field(min_length=1)

    @model_validator(mode="after")
    def check_replies(self) -> Self:
        if self.turns[-1].reply is not None or any(t.reply is None for t in self.turns[:-1]):
            raise ValueError("Only the final turn must have a null reply.")
        return self

    @model_validator(mode="after")
    def check_facts(self) -> Self:
        if len({fact.id for fact in self.facts}) != len(self.facts):
            raise ValueError("Fact IDs must be unique.")
        facts = {fact.id: fact.value for fact in self.facts}
        agent_only = {fact.id for fact in self.facts if fact.agent_only}
        for turn in self.turns:
            required = set(turn.fact_ids)
            if hidden := required & agent_only:
                raise ValueError(f"Customer lines cannot require agent-only facts: {sorted(hidden)}")
            if unknown := required - facts.keys():
                raise ValueError(f"Unknown fact IDs: {sorted(unknown)}")
            for fact_id, value in facts.items():
                if fact_id in agent_only and any(
                    value.casefold() in line.casefold() for line in (turn.message, turn.speech)
                ):
                    raise ValueError(f"Customer lines cannot disclose agent-only fact '{fact_id}'.")
                if fact_id in {"order_value", "order_id"}:
                    pattern = RUPEES if fact_id == "order_value" else ORDER_ID
                    if not pattern.fullmatch(value):
                        raise ValueError(f"Invalid format for fact '{fact_id}'.")
                    expected = fact_tokens(fact_id, value) if fact_id in required else set()
                    for line in (turn.message, turn.speech):
                        if fact_tokens(fact_id, line) != expected:
                            raise ValueError(f"Customer line does not match fact '{fact_id}'.")
                else:
                    present = (value in turn.message, value in turn.speech)
                    if present[0] != present[1] or (fact_id in required and not all(present)):
                        raise ValueError(f"Message and speech must both include fact '{fact_id}'.")
        return self

    @model_validator(mode="after")
    def check_speech_script(self) -> Self:
        if self.language == "hi-IN":
            for turn in self.turns:
                if not any(char.isalpha() and "\u0900" <= char <= "\u097f" for char in turn.speech):
                    raise ValueError("Hindi speech must use Devanagari script.")
        return self
