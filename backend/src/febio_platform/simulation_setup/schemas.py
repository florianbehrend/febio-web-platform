"""Public schemas of the simulation_setup module (spec 003, contracts/openapi.yaml)."""

from datetime import datetime
from enum import StrEnum
from typing import Any, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from febio_platform.geometry import GeometryFormat
from febio_platform.materials.schemas import MaterialModel, MaterialParameters
from febio_platform.simulation_setup.internal.naming import normalise_name


class SetupNameInput(BaseModel):
    """Name of a setup: 1 to 100 characters after trimming (REQ-SI-003)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(examples=["O-ring seal, 4 mm mounting"])

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return normalise_name(value)


class PartUpdate(BaseModel):
    """Changes to a part. For now only the name (REQ-SI-022, REQ-SI-023)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, examples=["O-Ring"])

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return None if value is None else normalise_name(value)

    @model_validator(mode="after")
    def _at_least_one_change(self) -> Self:
        if self.name is None:
            raise ValueError("Give at least one value to change.")
        return self


class MaterialAssignmentInput(BaseModel):
    """The library material to copy into a part (REQ-SI-045)."""

    model_config = ConfigDict(extra="forbid")

    material_id: UUID


class LibraryState(StrEnum):
    """How a part's copy of a material relates to the library today (REQ-SI-039)."""

    CURRENT = "current"
    CHANGED = "changed"
    DELETED = "deleted"


class MaterialAssignment(BaseModel):
    """The setup's own copy of a material (REQ-SI-048)."""

    name: str
    model: MaterialModel
    density_kg_m3: float
    parameters: MaterialParameters
    estimated_from_shore_a: float | None = None
    source_material_id: UUID | None = Field(
        default=None, description="The library material the values were copied from."
    )
    library_state: LibraryState = Field(
        description="Whether the library material was edited or deleted since (REQ-SI-039)."
    )


class Dimensions(BaseModel):
    """Bounding-box size of a part in mm (REQ-SI-020)."""

    x: float
    y: float
    z: float


class PartView(BaseModel):
    """One part of a setup with everything entered for it."""

    part_id: UUID
    body_id: UUID = Field(description="Node name of this part in the preview file.")
    name: str
    source_name: str | None = None
    dimensions_mm: Dimensions
    volume_mm3: float
    max_mesh_size_mm: float
    held_stiff: bool = Field(
        default=False,
        description="True while the part has a fixation or a movement (REQ-SI-057).",
    )
    material: MaterialAssignment | None = Field(
        default=None, description="The assigned material, or null (REQ-SI-047)."
    )
    # Filled by user story 3 of spec 003 (loads); always null until then.
    fixation: dict[str, Any] | None = None
    movement: dict[str, Any] | None = None
    force: dict[str, Any] | None = None


class GeometryInfo(BaseModel):
    """The geometry the parts of a setup belong to (REQ-SI-019)."""

    geometry_id: UUID
    original_filename: str
    format: GeometryFormat
    size_bytes: int
    uploaded_at: datetime
    preview_url: str = Field(examples=["/api/v1/geometries/…/preview"])


class ImportStatus(StrEnum):
    """What the user sees of an upload that has not been taken over."""

    PROCESSING = "processing"
    FAILED = "failed"


class GeometryImport(BaseModel):
    """The latest upload that has not been taken over (REQ-SI-014, REQ-SI-016, REQ-SI-029)."""

    geometry_id: UUID
    original_filename: str
    format: GeometryFormat
    status: ImportStatus
    error_message: str | None = Field(default=None, description="Readable reason when failed.")
    job_id: UUID | None = None
    uploaded_at: datetime


class FindingCode(StrEnum):
    """Stable codes of readiness findings (data-model.md, "Readiness report")."""

    GEOMETRY_MISSING = "geometry_missing"
    MATERIAL_MISSING = "material_missing"
    FIXATION_MISSING = "fixation_missing"
    DRIVE_MISSING = "drive_missing"
    NO_DEFORMABLE_PART = "no_deformable_part"
    CONTACTS_MISSING = "contacts_missing"
    PART_UNUSED = "part_unused"
    RUBBER_HELD_STIFF = "rubber_held_stiff"
    FRICTION_HIGH = "friction_high"


class Severity(StrEnum):
    BLOCKING = "blocking"
    WARNING = "warning"


class Step(StrEnum):
    """Input screen where a finding is fixed (REQ-SI-087)."""

    GEOMETRY = "geometry"
    MATERIALS = "materials"
    LOADS = "loads"
    INTERACTIONS = "interactions"
    MESH = "mesh"


class Finding(BaseModel):
    """One thing that is missing or worth a second look."""

    code: FindingCode
    severity: Severity
    message: str
    step: Step
    part_id: UUID | None = None


class ReadinessReport(BaseModel):
    """Whether the setup is ready for simulation, and if not, why (REQ-SI-080)."""

    ready: bool
    findings: list[Finding]


class SetupSummary(BaseModel):
    """One row of the setup list (REQ-SI-002)."""

    setup_id: UUID
    name: str
    ready: bool
    part_count: int
    geometry_filename: str | None = None
    created_at: datetime
    updated_at: datetime


class SetupDetail(BaseModel):
    """Everything about one setup; the single read the input screens use."""

    setup_id: UUID
    name: str
    geometry: GeometryInfo | None = Field(
        description="The geometry the parts belong to; null until a first import succeeds."
    )
    geometry_import: GeometryImport | None = Field(
        description=(
            "The latest upload that has not been taken over (processing or failed); null "
            "otherwise. Inputs that refer to parts are offered only while `geometry` is not "
            "null (REQ-SI-027)."
        )
    )
    parts: list[PartView]
    # Filled by user story 4 of spec 003; always empty until then.
    contacts: list[dict[str, Any]] = Field(default_factory=list)
    readiness: ReadinessReport
    created_at: datetime
    updated_at: datetime
