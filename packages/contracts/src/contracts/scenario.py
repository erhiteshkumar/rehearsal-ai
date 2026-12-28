import re
from decimal import Decimal
from typing import Annotated, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

Text = Annotated[str, Field(min_length=1)]
Mood = Literal["Frustrated", "Neutral", "Relieved"]
# Why a reply did not improve the mood.
Setback = Literal["worsened", "limits_broken", "unchanged", "unidentified"]


# Accept ungrouped, Indian-grouped and Western-grouped rupee amounts.
RUPEE_NUMBER = (
    r"(?:\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3}|\d+)"
    r"(?:\.\d{1,2})?(?![A-Za-z_\d]|[.,]\d)"  # Indian languages attach endings, as in "₹1,499க்கு".
)
RUPEES = re.compile(r"₹\s*" + RUPEE_NUMBER)
# An ending such as "RH-2048-এর" is part of the sentence, not of the ID.
ID_END = r"(?!-?[A-Za-z_\d]|-(?!\w))"
ORDER_ID = re.compile(r"(?<![\w-])[A-Za-z]+-\d+" + ID_END)
SCRIPTS = {"hi-IN": ("Hindi", "Devanagari", "\u0900", "\u097f"), "bn-IN": ("Bengali", "Bengali", "\u0980", "\u09ff"),
           "ta-IN": ("Tamil", "Tamil", "\u0b80", "\u0bff"), "te-IN": ("Telugu", "Telugu", "\u0c00", "\u0c7f"),
           "gu-IN": ("Gujarati", "Gujarati", "\u0a80", "\u0aff"), "kn-IN": ("Kannada", "Kannada", "\u0c80", "\u0cff"),
           "pa-IN": ("Punjabi", "Gurmukhi", "\u0a00", "\u0a7f"), "ml-IN": ("Malayalam", "Malayalam", "\u0d00", "\u0d7f"),
           "od-IN": ("Odia", "Odia", "\u0b00", "\u0b7f"), "mr-IN": ("Marathi", "Devanagari", "\u0900", "\u097f")}


def uses_script(language: str, text: str) -> bool:
    """Whether the text has letters in the language's own script."""
    if language not in SCRIPTS:
        return False
    *_, first, last = SCRIPTS[language]
    return any(char.isalpha() and first <= char <= last for char in text)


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


class MoodStyle(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: Text = Field(description="Name shown to the learner.")
    tone: Text = Field(description="How the character behaves in this mood.")


class Judgement(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: Text
    question: Text


class Judgements(BaseModel):
    """Yes/no questions about each reply that decide how the mood moves."""

    model_config = ConfigDict(extra="forbid")
    acknowledgement: Judgement = Field(description="Lifts the lowest mood.")
    next_step: Judgement = Field(description="Lifts the middle mood.")
    dismissive: Judgement = Field(description="Lowers the mood.")
    limits_broken: Judgement = Field(description="Blocks any lift. The learner's rules are added to it.")
    helps: Judgement | None = Field(default=None, description="Also needed to lift the lowest mood, if set.")


class Check(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Text
    label: Text
    question: Text
    mistake: bool = Field(default=False, description="A yes from any reply loses the points.")
    starter: Text | None = Field(default=None, description="Sentence with blanks that helps the learner add this.")


class Criterion(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    id: Text
    label: Text
    checks: list[Check] = Field(min_length=2, max_length=2)
    drill: Text = Field(description="Exercise suggested when this is the weakest criterion.")


class Playbook(BaseModel):
    """How the character behaves and how the learner is coached."""

    model_config = ConfigDict(extra="forbid")
    character: Text = Field(description="What the AI plays, for example Customer.")
    setting: Text
    learner: Text = Field(description="What the learner plays, for example Agent.")
    greeting: Text = Field(description="Unseen learner line that comes before the character's opening.")
    moods: dict[Mood, MoodStyle]
    judgements: Judgements
    judge_sees_facts: bool = Field(default=False, description="Give the facts to the mood judgements too.")
    dialogue_rules: list[Text] = Field(min_length=1)
    criteria: list[Criterion] = Field(min_length=1)
    opening_checks: list[Text] = Field(description="Checks that belong in the learner's first reply.")
    implied_by: dict[Text, Text] = Field(description="Checks that another check also proves.")
    coach: Text | None = Field(description=(
        "Role for the AI that rewrites a reply. Without one, starters are added to the learner's own words."))
    replies: int | None = Field(default=None, ge=1, le=6, description=(
        "End after this many replies, whatever the mood. Otherwise end at the highest mood."))
    closing: Text | None = Field(default=None, description="Extra rule for the character's last line.")
    flawless_drill: Text
    identified_by: Text | None = Field(default=None, description=(
        "Fact that must come up in the conversation before the highest mood."))
    patience: int | None = Field(default=None, ge=1, description=(
        "This many replies in a row without progress lower the mood."))
    pushback: dict[Setback, Text] = Field(default={}, description=(
        "Extra rule for the character's next line after a reply that did not help."))

    @model_validator(mode="after")
    def check_ids(self) -> Self:
        checks = [check.id for criterion in self.criteria for check in criterion.checks]
        if len(set(checks)) != len(checks) or len({c.id for c in self.criteria}) != len(self.criteria):
            raise ValueError("Criterion and check IDs must be unique.")
        if unknown := {*self.opening_checks, *self.implied_by, *self.implied_by.values()} - set(checks):
            raise ValueError(f"Unknown check IDs: {sorted(unknown)}")
        if set(self.moods) != set(get_args(Mood)):
            raise ValueError("Describe every mood.")
        return self

    @property
    def checks(self) -> dict[str, Check]:
        return {check.id: check for criterion in self.criteria for check in criterion.checks}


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
    playbook: Playbook

    @model_validator(mode="after")
    def check_replies(self) -> Self:
        if self.turns[-1].reply is not None or any(t.reply is None for t in self.turns[:-1]):
            raise ValueError("Only the final turn must have a null reply.")
        return self

    @model_validator(mode="after")
    def check_facts(self) -> Self:
        if len({fact.id for fact in self.facts}) != len(self.facts):
            raise ValueError("Fact IDs must be unique.")
        if self.playbook.identified_by not in {None, *(fact.id for fact in self.facts)}:
            raise ValueError("Unknown fact in identified_by.")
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
        if self.language in SCRIPTS:
            name, script, *_ = SCRIPTS[self.language]
            if not all(uses_script(self.language, turn.speech) for turn in self.turns):
                raise ValueError(f"{name} speech must use {script} script.")
        return self


class Translation(BaseModel):
    """The spoken parts of a scenario in another language. Coaching and facts stay the same."""

    model_config = ConfigDict(extra="forbid")
    label: Text
    greeting: Text
    writing_rule: Text = Field(description="Replaces the scenario's dialogue rule about writing Hindi.")
    lines: list[Text] = Field(description="The character's lines, in turn order.")
    replies: list[Text] = Field(description="The sample replies, in turn order.")
