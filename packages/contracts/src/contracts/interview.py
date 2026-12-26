"""What an interview is built from. It has no fields for a name, contact details, age, gender or photo."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Long = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
Stage = Literal["screening", "technical", "manager"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Work(Strict):
    title: Short
    organisation: Short | None = None
    period: Short | None = None
    details: Long | None = None


class Resume(Strict):
    summary: Long | None = None
    skills: list[Short] = Field(default=[], max_length=40)
    work: list[Work] = Field(default=[], max_length=12)
    projects: list[Work] = Field(default=[], max_length=12)
    education: list[Short] = Field(default=[], max_length=8)

    def lines(self) -> list[str]:
        """One line for each claim, so a result can quote the resume."""
        jobs = [": ".join(filter(None, (", ".join(filter(None, (job.title, job.organisation, job.period))), job.details)))
                for job in (*self.work, *self.projects)]
        return [*([self.summary] if self.summary else []), *(["Skills: " + ", ".join(self.skills)] if self.skills else []),
                *jobs, *self.education]


class Requirement(Strict):
    text: Short
    must_have: bool = True


class Job(Strict):
    title: Short
    requirements: list[Requirement] = Field(min_length=1, max_length=10)


class Evidence(Strict):
    requirement: Requirement
    result: Literal["shown", "partly", "missing"]
    quote: str | None = None


class Match(Strict):
    """A practice score, not a hiring decision."""

    score: int = Field(ge=0, le=100)
    evidence: list[Evidence]
