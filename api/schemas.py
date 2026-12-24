"""Typed request and response models (they also generate the OpenAPI schema)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ConeSearchRequest(BaseModel):
    """A bounded cone search.  Either ``target`` or both ``ra``/``dec`` are required."""

    model_config = ConfigDict(extra="forbid")

    target: str | None = Field(
        None, max_length=80, description="Object name to resolve (CDS Sesame), e.g. 'Pleiades'"
    )
    ra: float | None = Field(None, ge=0, lt=360, description="ICRS right ascension in degrees")
    dec: float | None = Field(None, ge=-90, le=90, description="ICRS declination in degrees")
    radius_arcmin: float = Field(6.0, gt=0, description="Cone radius in arcminutes")
    catalogue: str = Field("gaia_dr3", max_length=40, pattern=r"^[a-z0-9_]+$")
    limit: int = Field(2000, ge=1, description="Maximum number of rows")
    mag_limit: float | None = Field(None, ge=-5, le=30, description="Faint G-magnitude limit")
    mode: Literal["auto", "sync", "async"] = "auto"

    @model_validator(mode="after")
    def _target_or_coords(self) -> ConeSearchRequest:
        if (self.ra is None) != (self.dec is None):
            raise ValueError("'ra' and 'dec' must be given together.")
        if not self.target and self.ra is None:
            raise ValueError("Provide either 'target' or both 'ra' and 'dec'.")
        return self


class ColumnInfo(BaseModel):
    name: str
    unit: str | None
    ucd: str | None
    description: str | None
    datatype: str


class ConeSearchResponse(BaseModel):
    query_id: str
    target: dict[str, Any]
    catalogue: dict[str, Any]
    adql: str
    columns: list[ColumnInfo]
    rows: list[dict[str, Any]] = Field(
        description="Rows as objects. 'source_id' is a string to keep 64-bit precision in JavaScript."
    )
    validation: dict[str, Any]
    provenance: dict[str, Any]


class ErrorBody(BaseModel):
    type: str
    message: str
    transient: bool = False


class ErrorResponse(BaseModel):
    error: ErrorBody
    validation: dict[str, Any] | None = None


class ResolveResponse(BaseModel):
    name: str | None
    ra_deg: float
    dec_deg: float
    frame: str
    ra_hms: str
    dec_dms: str
    resolver: str
    resolved_at: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    version: str
    software: dict[str, str]
