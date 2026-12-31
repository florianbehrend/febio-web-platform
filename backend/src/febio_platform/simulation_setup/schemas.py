"""Public schemas of the simulation_setup module (spec 003, contracts/openapi.yaml)."""

import json
from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationInfo,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from febio_platform.geometry import Axis, GeometryFormat
from febio_platform.groups import GroupRef
from febio_platform.materials.schemas import MaterialModel, MaterialParameters
from febio_platform.simulation_setup.internal.mesh_defaults import MIN_MESH_SIZE_MM
from febio_platform.simulation_setup.internal.naming import normalise_name


class SetupNameInput(BaseModel):
    """Name of a setup: 1 to 100 characters after trimming (REQ-SI-003)."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(examples=["O-ring seal, 4 mm mounting"])

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str) -> str:
        return normalise_name(value)


class SetupDuplicateInput(BaseModel):
    """Name of the copy; without one it is "<name> copy", made unique (REQ-SI-006)."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, examples=["O-ring seal, friction 0.01"])

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return None if value is None else normalise_name(value)


class PartUpdate(BaseModel):
    """Changes to a part: its name, its maximum mesh size, or both.

    REQ-SI-022, REQ-SI-023, REQ-SI-071, REQ-SI-072. The upper limit of the mesh size is the
    part's largest dimension, which the service checks.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, examples=["O-Ring"])
    # Strict: a text like "0.5" or a boolean is not a number here.
    max_mesh_size_mm: (
        Annotated[float, Field(ge=MIN_MESH_SIZE_MM, allow_inf_nan=False, strict=True)] | None
    ) = Field(default=None, description="Maximum mesh size in mm.", examples=[0.1])

    @field_validator("name")
    @classmethod
    def _check_name(cls, value: str | None) -> str | None:
        return None if value is None else normalise_name(value)

    @model_validator(mode="after")
    def _at_least_one_change(self) -> Self:
        if self.name is None and self.max_mesh_size_mm is None:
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


# Strict: a text like "4" or a boolean is not a number here (REQ-SI-053, REQ-SI-061).
_Number = Annotated[float, Field(allow_inf_nan=False, strict=True)]
_Direction = Annotated[bool, Field(strict=True)]
_Friction = Annotated[float, Field(ge=0, allow_inf_nan=False, strict=True)]


class Fixation(BaseModel):
    """Directions in which a part cannot move; at least one (REQ-SI-050)."""

    model_config = ConfigDict(extra="forbid")

    x: _Direction
    y: _Direction
    z: _Direction

    @model_validator(mode="after")
    def _at_least_one_direction(self) -> Self:
        if not (self.x or self.y or self.z):
            raise PydanticCustomError(
                "fixation_empty", "Fix the part in at least one direction, or remove the fixation."
            )
        return self


class Movement(BaseModel):
    """Translation of the whole part in mm; not all zero (REQ-SI-051, REQ-SI-053)."""

    model_config = ConfigDict(extra="forbid")

    dx_mm: _Number
    dy_mm: _Number
    dz_mm: _Number

    @model_validator(mode="after")
    def _not_zero(self) -> Self:
        if self.dx_mm == 0 and self.dy_mm == 0 and self.dz_mm == 0:
            raise PydanticCustomError(
                "movement_zero",
                "A movement of zero in every direction has no direction. Enter a distance.",
            )
        return self


class Force(BaseModel):
    """Force on the part in N; not all zero (REQ-SI-052, REQ-SI-053)."""

    model_config = ConfigDict(extra="forbid")

    fx_n: _Number
    fy_n: _Number
    fz_n: _Number

    @model_validator(mode="after")
    def _not_zero(self) -> Self:
        if self.fx_n == 0 and self.fy_n == 0 and self.fz_n == 0:
            raise PydanticCustomError(
                "force_zero", "A force of zero in every direction has no direction. Enter a size."
            )
        return self


class ContactInput(BaseModel):
    """A contact between two different parts of a setup (REQ-SI-060, REQ-SI-061)."""

    model_config = ConfigDict(extra="forbid")

    part_a_id: UUID
    part_b_id: UUID
    friction_coefficient: _Friction = Field(examples=[0.05])

    @field_validator("part_b_id")
    @classmethod
    def _two_different_parts(cls, value: UUID, info: ValidationInfo) -> UUID:
        if value == info.data.get("part_a_id"):
            raise PydanticCustomError("contact_same_part", "Choose two different parts.")
        return value


class ContactUpdate(BaseModel):
    """A new coefficient of friction for a contact (REQ-SI-063)."""

    model_config = ConfigDict(extra="forbid")

    friction_coefficient: _Friction = Field(examples=[0.01])


class ContactView(BaseModel):
    """One contact of a setup (REQ-SI-064)."""

    contact_id: UUID
    part_a_id: UUID
    part_b_id: UUID
    friction_coefficient: float = Field(ge=0)
    warnings: list[str] = Field(description='For example "unusually high" above 1 (REQ-SI-062).')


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
    fixation: Fixation | None = None
    movement: Movement | None = None
    force: Force | None = None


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
    GEOMETRY_PROCESSING = "geometry_processing"
    MATERIAL_MISSING = "material_missing"
    FIXATION_MISSING = "fixation_missing"
    DRIVE_MISSING = "drive_missing"
    NO_DEFORMABLE_PART = "no_deformable_part"
    CONTACTS_MISSING = "contacts_missing"
    PART_UNUSED = "part_unused"
    RUBBER_HELD_STIFF = "rubber_held_stiff"
    FRICTION_HIGH = "friction_high"
    MATERIAL_WARNING = "material_warning"
    PART_BELOW_MIN_MESH_SIZE = "part_below_min_mesh_size"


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
    part_id: UUID | None = Field(default=None, description="The part the finding is about.")
    contact_id: UUID | None = Field(
        default=None, description="The contact the finding is about (`friction_high`)."
    )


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
    version: int = Field(
        ge=1,
        description=(
            "Starts at 1 and grows by 1 with every change of an input, not with changes of the "
            "mesh. Changes name it in `If-Match` (REQ-GR-050, REQ-GR-052)."
        ),
    )
    last_changed_by: str | None = Field(
        description=(
            "Display name of the account that made the last change; null when it is not known "
            "(items last changed before spec 011). REQ-GR-061."
        ),
        examples=["Bert Schmidt"],
    )
    last_changed_at: datetime = Field(description="Time of the last change (REQ-GR-061).")
    owner_display_name: str | None = Field(
        description=(
            "Display name of the owner; null when the setup has no owner (setups from before "
            "spec 006 that were not transferred). REQ-OW-013."
        ),
        examples=["Anna Schmidt"],
    )
    owner_is_active: bool | None = Field(
        description=(
            "Whether the owner's account is active; null when the setup has no owner. REQ-AD-036."
        ),
    )
    owned_by_me: bool = Field(description="Whether the signed-in account owns the setup.")
    may_change: bool = Field(
        description=(
            "Whether the signed-in account may change the setup: its owner and the members of "
            "the groups it is shared with (REQ-GR-060). Always false for a setup without an "
            "owner."
        ),
    )
    may_delete: bool = Field(
        description="Whether the signed-in account may delete the setup: only its owner."
    )
    may_share: bool = Field(
        description=(
            "Whether the signed-in account may choose the groups the setup is shared with: only "
            "its owner."
        )
    )
    shared_with: list[GroupRef] = Field(
        description="The groups whose members may change the setup, by name (REQ-GR-060)."
    )


class GeometryAnalysis(BaseModel):
    """Stored revolution analysis state of the setup geometry (REQ-ME-016)."""

    state: Literal["pending", "ready", "failed"] = Field(examples=["pending", "ready", "failed"])
    failure_detail: str | None = None


class MeshPartStats(BaseModel):
    """Per-part mesh statistics (REQ-ME-030, REQ-ME-031)."""

    part_id: UUID
    part_name: str = ""
    max_mesh_size_mm: float
    element_count: int
    node_count: int
    element_types: dict[str, int]
    quality_min: float
    quality_mean: float
    quality_below_threshold: int


class MeshView(BaseModel):
    """Mesh state and statistics for a setup (spec 009 contracts/openapi.yaml)."""

    state: str = Field(examples=["ready", "generating", "out_of_date", "failed"])
    kind: str | None = Field(default=None, examples=["sector"])
    geometry_analysis: GeometryAnalysis | None = None
    sector_angle_deg: float | None = None
    generated_at: datetime | None = None
    duration_ms: int | None = None
    total_elements: int | None = None
    total_nodes: int | None = None
    preview_available: bool = False
    out_of_date_reason: str | None = None
    failure_detail: str | None = None
    started_at: datetime | None = None
    may_change: bool = False
    parts: list[MeshPartStats] = Field(default_factory=list)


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
    contacts: list[ContactView] = Field(default_factory=list)
    mesh: MeshView | None = Field(
        default=None,
        description="Current mesh state and statistics, if any (spec 009).",
    )
    geometry_analysis: GeometryAnalysis | None = Field(
        default=None,
        description="Revolution analysis state of the current geometry (REQ-ME-016).",
    )
    readiness: ReadinessReport
    created_at: datetime
    updated_at: datetime
    version: int = Field(
        ge=1,
        description=(
            "Starts at 1 and grows by 1 with every change of an input, not with changes of the "
            "mesh. Changes name it in `If-Match` (REQ-GR-050, REQ-GR-052)."
        ),
    )
    last_changed_by: str | None = Field(
        description=(
            "Display name of the account that made the last change; null when it is not known "
            "(items last changed before spec 011). REQ-GR-061."
        ),
        examples=["Bert Schmidt"],
    )
    last_changed_at: datetime = Field(description="Time of the last change (REQ-GR-061).")
    owner_display_name: str | None = Field(
        description=(
            "Display name of the owner; null when the setup has no owner (setups from before "
            "spec 006 that were not transferred). REQ-OW-013."
        ),
        examples=["Anna Schmidt"],
    )
    owner_is_active: bool | None = Field(
        description=(
            "Whether the owner's account is active; null when the setup has no owner. REQ-AD-036."
        ),
    )
    owned_by_me: bool = Field(description="Whether the signed-in account owns the setup.")
    may_change: bool = Field(
        description=(
            "Whether the signed-in account may change the setup: its owner and the members of "
            "the groups it is shared with (REQ-GR-060). Always false for a setup without an "
            "owner."
        ),
    )
    may_delete: bool = Field(
        description="Whether the signed-in account may delete the setup: only its owner."
    )
    may_share: bool = Field(
        description=(
            "Whether the signed-in account may choose the groups the setup is shared with: only "
            "its owner."
        )
    )
    shared_with: list[GroupRef] = Field(
        description="The groups whose members may change the setup, by name (REQ-GR-060)."
    )


# -- what a run copies at its start (spec 010, REQ-RN-030, research R6) --------------------


class MaterialValues(BaseModel):
    """A part's material as values, not as a reference to the library (REQ-RN-030)."""

    model_config = ConfigDict(frozen=True)

    name: str
    model: MaterialModel
    density_kg_m3: float
    #: The parameters of ``model`` in MPa (or ν), by name, for example ``c10_mpa``.
    parameters: dict[str, float]


class PartSnapshot(BaseModel):
    """One part as a run sees it."""

    model_config = ConfigDict(frozen=True)

    part_id: UUID
    body_id: UUID
    name: str
    max_mesh_size_mm: float
    #: A fixation or a movement makes a part "held stiff" (REQ-SI-057).
    held_stiff: bool
    material: MaterialValues | None
    fixation: Fixation | None
    movement: Movement | None
    force: Force | None


class ContactSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    contact_id: UUID
    part_a_id: UUID
    part_b_id: UUID
    friction_coefficient: float


class SetupSnapshot(BaseModel):
    """Every input of a setup a run uses, copied at the start (REQ-RN-030).

    Parts and contacts are sorted by id, so the same setup always gives the same canonical
    JSON, the input of the run fingerprint (research R6).
    """

    model_config = ConfigDict(frozen=True)

    setup_id: UUID
    geometry_id: UUID | None
    parts: tuple[PartSnapshot, ...]
    contacts: tuple[ContactSnapshot, ...]

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def part(self, part_id: UUID) -> PartSnapshot:
        for part in self.parts:
            if part.part_id == part_id:
                return part
        raise KeyError(str(part_id))


class MeshPartInfo(BaseModel):
    """One part of a copied mesh: its file next to the run and what it contains."""

    model_config = ConfigDict(frozen=True)

    part_id: UUID
    #: File name inside the folder the mesh was copied to.
    file: str
    element_types: dict[str, int]
    node_count: int
    element_count: int


class MeshInfo(BaseModel):
    """A run's copy of the setup's mesh (spec 009, REQ-RN-030).

    ``cut_plane_nodes`` lists, by part id, the 0-based node indices on the sector's two cut
    planes (``plane_0`` at angle 0, ``plane_1`` at the sector angle). ``fingerprint`` is a
    SHA-256 over the mesh files and the sector, so a copy of the same mesh has the same one.
    """

    model_config = ConfigDict(frozen=True)

    kind: Literal["sector", "full3d"]
    sector_angle_deg: float | None
    axis: Axis
    parts: tuple[MeshPartInfo, ...]
    cut_plane_nodes: dict[str, dict[str, tuple[int, ...]]]
    fingerprint: str

    def part(self, part_id: UUID) -> MeshPartInfo:
        for part in self.parts:
            if part.part_id == part_id:
                return part
        raise KeyError(str(part_id))


class MeshPart(BaseModel):
    """The nodes (mm, coordinates of the geometry) and elements (0-based) of one part."""

    model_config = ConfigDict(frozen=True)

    part_id: UUID
    nodes: tuple[tuple[float, float, float], ...]
    elements: dict[str, tuple[tuple[int, ...], ...]]
