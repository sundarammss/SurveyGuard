"""Validated, column-oriented configuration for privacy processing."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Interval(PolicyModel):
    method: Literal["bucket", "age", "duration"]
    interval: int = Field(gt=0, le=10**9)


class Prefix(PolicyModel):
    method: Literal["prefix"]
    length: int = Field(ge=0, le=254)


class DateLevel(PolicyModel):
    method: Literal["date"]
    unit: Literal["day", "month", "year"]


class Geographic(PolicyModel):
    method: Literal["geographic"]
    precision: int = Field(ge=0, le=6)


class Hierarchy(PolicyModel):
    method: Literal["hierarchy"]
    mapping: dict[str, str] = Field(min_length=1, max_length=10000)


Transformation = Annotated[
    Interval | Prefix | DateLevel | Geographic | Hierarchy, Field(discriminator="method")
]


class Suppression(PolicyModel):
    enabled: bool = False
    max_suppression_ratio: float = Field(default=0, ge=0, lt=1)


class PrivacyPolicy(PolicyModel):
    identifiers: list[str] = Field(default_factory=list)
    quasi_identifiers: list[str] = Field(min_length=1)
    sensitive_attributes: list[str] = Field(default_factory=list)
    non_sensitive_attributes: list[str] = Field(default_factory=list)
    redact_text: list[str] = Field(default_factory=list)
    k: int = Field(ge=2, le=10000)
    l: int | None = Field(default=None, ge=2, le=10000)
    generalization: dict[str, Transformation] = Field(default_factory=dict)
    coarser_generalization: dict[str, list[Transformation]] = Field(default_factory=dict)
    identifier_actions: dict[str, Literal["remove", "mask"]] = Field(default_factory=dict)
    suppression: Suppression = Field(default_factory=Suppression)

    @model_validator(mode="after")
    def validate_roles(self):
        roles = self.identifiers + self.quasi_identifiers + self.sensitive_attributes + self.non_sensitive_attributes
        if len(set(roles)) != len(roles):
            raise ValueError("Assign each column at most one attribute classification")
        if self.l is not None and not self.sensitive_attributes:
            raise ValueError("Choose at least one sensitive attribute to enable l-diversity")
        if not self.identifier_actions.keys() <= set(self.identifiers):
            raise ValueError("Identifier actions require a direct identifier column")
        if not self.generalization.keys() <= set(self.quasi_identifiers):
            raise ValueError("Generalization requires a quasi-identifier column")
        if not self.coarser_generalization.keys() <= self.generalization.keys():
            raise ValueError("Coarser levels require an initial generalization")
        if any(not 1 <= len(levels) <= 5 for levels in self.coarser_generalization.values()):
            raise ValueError("Configure one to five additional levels per column")
        if len(set(self.redact_text)) != len(self.redact_text) or set(self.redact_text) & (
            set(self.identifiers) | set(self.quasi_identifiers)
        ):
            raise ValueError("Choose distinct free-text columns without identifier actions or grouping roles")
        if not self.suppression.enabled and self.suppression.max_suppression_ratio:
            raise ValueError("Enable suppression to set a positive suppression budget")
        return self

    def validate_columns(self, columns: list[str], row_count: int) -> None:
        classified = self.identifiers + self.quasi_identifiers + self.sensitive_attributes + self.non_sensitive_attributes
        if not set(classified + self.redact_text) <= set(columns):
            raise ValueError("The policy references columns that do not exist in this dataset")
        if not set(columns) <= set(classified + self.redact_text):
            raise ValueError("Review and classify every uploaded column or select it for free-text redaction")
        reserved = {"dataset_row_id", "row_index", "any_redaction_failed", "suppressed", "coarsening_pass"}
        if self.output_columns() & reserved:
            raise ValueError("An output column conflicts with internal run metadata. Rename or remove it.")
        if row_count < max(self.k, self.l or 0):
            raise ValueError("k or l exceeds the available record count")

    def removed_identifier_columns(self) -> set[str]:
        return {name for name in self.identifiers if self.identifier_actions.get(name, "remove") == "remove"}

    def output_columns(self) -> set[str]:
        all_columns = (
            self.identifiers + self.quasi_identifiers + self.sensitive_attributes
            + self.non_sensitive_attributes + self.redact_text
        )
        return set(all_columns) - self.removed_identifier_columns()

    def review_roles(self) -> dict[str, str]:
        return {
            **dict.fromkeys(self.non_sensitive_attributes, "ignore"),
            **dict.fromkeys(self.sensitive_attributes, "sensitive"),
            **dict.fromkeys(self.redact_text, "free_text"),
        }
