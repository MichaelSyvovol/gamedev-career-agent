from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields


@dataclass
class Opportunity:
    id: str
    title: str
    company: str
    source_url: str
    employer_url: str | None = None
    published: str | None = None
    location_terms: str = ""
    work_mode: str = "unknown"  # remote|hybrid|onsite|unknown
    level: str | None = None
    salary_min: int | None = None
    salary_max: int | None = None
    salary_currency: str | None = None
    salary_period: str | None = None
    requirements: list[str] = field(default_factory=list)
    language: str = "en"
    text: str = ""
    sources: list[str] = field(default_factory=list)
    live: str = "live-unverified"  # live-unverified|live|closed
    applied: bool = False  # the source says the owner already applied
    star: bool = False  # from an owner watchlist company: ranks higher, never changes the score

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Opportunity":
        names = {f.name for f in fields(cls)}
        data = {k: v for k, v in d.items() if k in names}
        if isinstance(data.get("location_terms"), list):
            data["location_terms"] = "; ".join(str(t) for t in data["location_terms"] if str(t).strip())
        return cls(**data)


@dataclass
class Profile:
    country: str
    authorized_regions: list[str]
    relocation: bool
    min_salary_usd_month: int | None
    excluded_companies: list[str]
    critical_requirements: list[str]
    skills: list[str]
    target_roles: list[str]
    cv_path: str | None = None
    cv_template: dict | None = None  # {kind: gdoc, file_id} or {kind: docx, path}
    community_sources: dict = field(default_factory=dict)  # {telegram: [...], facebook: [...]}

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Profile":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


@dataclass
class Reason:
    rule: str
    quote: str
    profile_fact: str = ""
