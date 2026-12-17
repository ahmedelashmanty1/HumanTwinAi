"""Medications (UC09, UC10, FR13): name -> KG drug, exact product from the KG's openFDA labels.

KG rules applied here:
- R6: a generic name is not enough; until the exact product is chosen the medicine stays unresolved for checks.
- R7: label timing text is shown as the source wrote it, with its DailyMed link. No schedule is generated.
- R8: an unknown or ambiguous name is kept as entered and stays unresolved.
- R11: a product that belongs to another medicine is refused.
- R12: a non-oral route is out of scope for dietary checks.
The entered schedule is stored exactly as given; the system never changes a dose (NFR04).
"""

import asyncio
import uuid
from datetime import UTC, date, datetime
from typing import Any, Literal, Self

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.deps import DB, Me
from app.common.errors import ApiError, ErrorBody
from app.common.idempotency import require_idempotency_key, run_once
from app.db.models import Drug, Medication
from app.kg.bridge import get_kg, get_products
from app.twin.service import Source, record_change

router = APIRouter(prefix="/api/v1/medications", tags=["medications"])
ERRORS: dict[int | str, dict[str, Any]] = {
    400: {"model": ErrorBody},
    401: {"model": ErrorBody},
    404: {"model": ErrorBody},
    409: {"model": ErrorBody},
    422: {"model": ErrorBody},
    503: {"model": ErrorBody},
}

Route = Literal["oral", "unknown", "ophthalmic", "otic", "topical", "injection"]
MatchStatus = Literal[
    "CONFIRMED", "NEEDS_PRODUCT", "UNRESOLVED", "WRONG_PRODUCT", "NO_LABEL_COVERAGE", "ROUTE_OUT_OF_SCOPE"
]
CheckReadiness = Literal["READY", "UNRESOLVED", "NOT_APPLICABLE"]

KG_TO_STATUS: dict[str, MatchStatus] = {
    "UNKNOWN_MEDICATION": "UNRESOLVED",
    "ROUTE_NOT_SUPPORTED_FOR_MEAL_TIMING": "ROUTE_OUT_OF_SCOPE",
    "NO_PRODUCT_LABEL_COVERAGE": "NO_LABEL_COVERAGE",
    "PRODUCT_CONFIRMATION_REQUIRED": "NEEDS_PRODUCT",
    "PRODUCT_ID_NOT_MAPPED_TO_THIS_MEDICATION": "WRONG_PRODUCT",
    "LABEL_EVIDENCE_REQUIRES_CLINICAL_REVIEW": "CONFIRMED",
    "NO_NORMALIZED_TIMING_RULE_FOUND": "CONFIRMED",
}

MESSAGES: dict[str, str] = {
    "CONFIRMED": "Exact product confirmed. Label text is shown as written in its source; it is not a schedule.",
    "NEEDS_PRODUCT": "Choose the exact product from the list. Until then, checks for this medicine stay "
    "unresolved (rule R6).",
    "UNRESOLVED": "This name was not recognised, so it is kept as you entered it. Checks that need it stay "
    "unresolved (rule R8).",
    "WRONG_PRODUCT": "That product belongs to another medicine. Choose one from this medicine's list (rule R11).",
    "NO_LABEL_COVERAGE": "Recognised, but the knowledge graph has no product labels for it yet. Food-timing checks "
    "for it stay unresolved.",
    "ROUTE_OUT_OF_SCOPE": "Not taken by mouth, so food checks do not apply to it (rule R12).",
    "KG_DOWN": "The medicine database is not reachable right now. The medicine is saved as you entered it and "
    "stays unresolved until it is checked again.",
}


def readiness(status: str) -> CheckReadiness:
    if status == "CONFIRMED":
        return "READY"
    return "NOT_APPLICABLE" if status == "ROUTE_OUT_OF_SCOPE" else "UNRESOLVED"


class DrugRef(BaseModel):
    drug_id: str
    name: str


class ProductOption(BaseModel):
    set_id: str
    title: str
    formulation: str | None
    manufacturer: list[str]
    label_date: date | None
    source_url: str | None


class LookupOut(BaseModel):
    name: str
    route: Route
    matching_status: MatchStatus
    interaction_check: CheckReadiness
    drug: DrugRef | None
    candidates: list[DrugRef] = Field(description="Several medicines matched this name; type a more exact name")
    products: list[ProductOption]
    message: str


class LabelStatement(BaseModel):
    kind: str = Field(description="KG timing-rule category for this statement (not reviewed by a clinician)")
    section: str
    text: str = Field(description="Label text exactly as in the source")
    source_url: str
    label_date: date | None


class LabelOut(BaseModel):
    statements: list[LabelStatement]
    note: str = (
        "Text from this product's label, as the source wrote it. It is not a schedule or advice and has not been "
        "reviewed by a clinician. Keep taking your medicine as prescribed."
    )


class MedicationIn(BaseModel):
    name: str = Field(min_length=1, max_length=200, examples=["metformin"])
    route: Route = "oral"
    product_set_id: str | None = Field(default=None, max_length=100, description="Exact product (from lookup)")
    formulation: str | None = Field(default=None, max_length=200)
    strength: str | None = Field(default=None, max_length=100, examples=["500 mg"])
    schedule: str | None = Field(default=None, max_length=500, description="Stored exactly as entered")
    food_instructions: str | None = Field(default=None, max_length=500, examples=["take with food"])
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def _dates(self) -> Self:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("The end date must be after the start date.")
        self.name = " ".join(self.name.split())
        if not self.name:
            raise ValueError("Enter the medicine name.")
        return self


class MedicationOut(BaseModel):
    medication_id: uuid.UUID
    name: str
    route: Route
    drug: DrugRef | None
    matching_status: MatchStatus
    interaction_check: CheckReadiness
    message: str
    product: ProductOption | None
    formulation: str | None
    strength: str | None
    schedule: str | None
    food_instructions: str | None
    start_date: date | None
    end_date: date | None
    active: bool
    entered_at: datetime
    label: LabelOut | None = None


class MedicationSavedOut(BaseModel):
    twin_version: int | None
    medication: MedicationOut


def _yyyymmdd(value: Any) -> date | None:
    try:
        return datetime.strptime(str(value), "%Y%m%d").replace(tzinfo=UTC).date()
    except (TypeError, ValueError):
        return None


def _product(set_id: str | None, title: str | None = None, formulation: str | None = None) -> ProductOption | None:
    if not set_id:
        return None
    rec = get_products().get(set_id, {})
    return ProductOption(
        set_id=set_id,
        title=rec.get("title") or title or set_id,
        formulation=rec.get("formulation") or formulation,
        manufacturer=list(rec.get("manufacturer") or []),
        label_date=_yyyymmdd(rec.get("effective_time")),
        source_url=rec.get("source_url"),
    )


async def _kg_timing(name: str, route: str, set_id: str | None) -> dict[str, Any] | None:
    kg = get_kg()
    if not kg.ok:
        return None
    med: dict[str, Any] = {"name": name, "route": route}
    if set_id:
        med["set_id"] = set_id
    try:
        return await asyncio.to_thread(kg.timing, med)
    except ValueError as exc:
        raise ApiError(422, "validation_error", str(exc)) from None


def _drug(result: dict[str, Any]) -> DrugRef | None:
    d = result.get("drug", {})
    if d.get("status") == "RESOLVED":
        return DrugRef(drug_id=d["entity"]["id"], name=d["entity"]["name"])
    return None


def _label(result: dict[str, Any]) -> LabelOut:
    return LabelOut(
        statements=[
            LabelStatement(
                kind=r["kind"],
                section=r["section"],
                text=r["evidence_text"],
                source_url=r["source_url"],
                label_date=_yyyymmdd(r.get("source_effective_time")),
            )
            for r in result.get("rules", [])
        ]
    )


@router.get("/lookup", response_model=LookupOut, responses=ERRORS)
async def lookup(
    me: Me,
    name: str = Query(min_length=1, max_length=200),
    route: Route = "oral",
) -> LookupOut:
    """Find a medicine in the knowledge graph and list its exact products to choose from (R6)."""
    result = await _kg_timing(name, route, None)
    if result is None:
        raise ApiError(503, "kg_unavailable", MESSAGES["KG_DOWN"])
    status = KG_TO_STATUS[result["status"]]
    d = result.get("drug", {})
    return LookupOut(
        name=name,
        route=route,
        matching_status=status,
        interaction_check=readiness(status),
        drug=_drug(result),
        candidates=[DrugRef(drug_id=c["id"], name=c["name"]) for c in d.get("candidates", [])],
        products=[
            p
            for p in (_product(x["set_id"], x["title"], x["formulation"]) for x in result.get("product_options", []))
            if p is not None
        ],
        message=MESSAGES[status],
    )


async def _resolve_into(db: AsyncSession, med: Medication) -> dict[str, Any] | None:
    """Resolve a medication row against the KG and set its status, drug and product fields."""
    result = await _kg_timing(med.drug_name, med.route, med.product_set_id)
    if result is None:
        med.matching_status, med.drug_id = "UNRESOLVED", None
        return None
    status = KG_TO_STATUS[result["status"]]
    if status == "WRONG_PRODUCT":
        raise ApiError(422, "product_not_for_medicine", MESSAGES["WRONG_PRODUCT"], "product_set_id")
    drug = _drug(result)
    if drug is not None:
        await db.execute(insert(Drug).values(drug_id=drug.drug_id, standard_name=drug.name).on_conflict_do_nothing())
    med.drug_id = drug.drug_id if drug else None
    med.matching_status = status
    if status == "CONFIRMED":
        product = result.get("selected_product", {})
        med.product_title = product.get("title")
        med.formulation = med.formulation or product.get("formulation")
    elif status != "NEEDS_PRODUCT":
        med.product_set_id, med.product_title = None, None
    return result


def _out(med: Medication, result: dict[str, Any] | None, *, with_label: bool, kg_down: bool = False) -> MedicationOut:
    """`result` is the KG answer for this record when one was fetched; `kg_down` marks a save without the KG."""
    status = med.matching_status
    today = date.today()
    return MedicationOut(
        medication_id=med.medication_id,
        name=med.drug_name,
        route=med.route,
        drug=DrugRef(drug_id=med.drug_id, name=_drug_name(med, result)) if med.drug_id else None,
        matching_status=status,
        interaction_check=readiness(status),
        message=MESSAGES["KG_DOWN"] if kg_down else MESSAGES[status],
        product=_product(med.product_set_id, med.product_title, med.formulation) if status == "CONFIRMED" else None,
        formulation=med.formulation,
        strength=med.strength,
        schedule=med.schedule,
        food_instructions=med.food_instructions,
        start_date=med.start_date,
        end_date=med.end_date,
        active=med.end_date is None or med.end_date >= today,
        entered_at=med.entry_time,
        label=_label(result) if (with_label and result is not None and status == "CONFIRMED") else None,
    )


def _drug_name(med: Medication, result: dict[str, Any] | None) -> str:
    drug = _drug(result) if result else None
    return drug.name if drug else med.drug_name


def _row(user_id: uuid.UUID, body: MedicationIn) -> Medication:
    return Medication(
        medication_id=uuid.uuid4(),
        user_id=user_id,
        drug_name=body.name,
        route=body.route,
        product_set_id=body.product_set_id,
        formulation=body.formulation,
        strength=body.strength,
        schedule=body.schedule,
        food_instructions=body.food_instructions,
        start_date=body.start_date,
        end_date=body.end_date,
        source="manual",
        entry_time=datetime.now(UTC),
    )


@router.post("", status_code=201, response_model=MedicationSavedOut, responses=ERRORS)
async def add_medication(
    body: MedicationIn, me: Me, db: DB, key: str = Depends(require_idempotency_key)
) -> MedicationSavedOut:
    """Record a medicine. Without `product_set_id` a known medicine stays NEEDS_PRODUCT (unresolved for checks)."""

    async def work() -> MedicationSavedOut:
        med = _row(me.user_id, body)
        result = await _resolve_into(db, med)
        db.add(med)
        state = await record_change(db, me.user_id, "Medication added", [Source("medication", med.medication_id)])
        return MedicationSavedOut(
            twin_version=state.version if state else None,
            medication=_out(med, result, with_label=True, kg_down=result is None),
        )

    return await run_once(
        db, user_id=me.user_id, endpoint="POST /medications", key=key,
        payload=body.model_dump(mode="json"), model=MedicationSavedOut, work=work,
    )  # fmt: skip


@router.get("", response_model=list[MedicationOut], responses=ERRORS)
async def list_medications(me: Me, db: DB) -> list[MedicationOut]:
    """Current medication records (corrected ones are kept in history but not listed)."""
    rows = (
        await db.scalars(
            select(Medication)
            .where(Medication.user_id == me.user_id, Medication.replaced_by.is_(None))
            .order_by(Medication.entry_time)
        )
    ).all()
    return [_out(m, None, with_label=False) for m in rows]


async def _mine(db: AsyncSession, user_id: uuid.UUID, medication_id: uuid.UUID) -> Medication:
    med = await db.scalar(
        select(Medication).where(Medication.medication_id == medication_id, Medication.user_id == user_id)
    )
    if med is None:
        raise ApiError(404, "not_found", "No medication with this ID.")
    return med


@router.get("/{medication_id}", response_model=MedicationOut, responses=ERRORS)
async def get_medication(medication_id: uuid.UUID, me: Me, db: DB) -> MedicationOut:
    """One medication with its label text (R7) when the exact product is confirmed."""
    med = await _mine(db, me.user_id, medication_id)
    result = None
    if med.matching_status == "CONFIRMED":
        result = await _kg_timing(med.drug_name, med.route, med.product_set_id)
    return _out(med, result, with_label=True)


@router.put("/{medication_id}", response_model=MedicationSavedOut, responses=ERRORS)
async def correct_medication(medication_id: uuid.UUID, body: MedicationIn, me: Me, db: DB) -> MedicationSavedOut:
    """Correct a medication (for example choose the exact product, or add an end date). The old record is kept
    and points to the new one; the twin gets a new version."""
    old = await _mine(db, me.user_id, medication_id)
    if old.replaced_by is not None:
        raise ApiError(409, "already_replaced", "This record was already corrected. Edit the newest one.")
    new = _row(me.user_id, body)
    result = await _resolve_into(db, new)
    fields = ("drug_name", "route", "product_set_id", "formulation", "strength", "schedule", "food_instructions",
              "start_date", "end_date")  # fmt: skip
    if all(getattr(old, f) == getattr(new, f) for f in fields):
        return MedicationSavedOut(
            twin_version=None, medication=_out(old, result, with_label=True, kg_down=result is None)
        )
    db.add(new)
    await db.flush()
    old.replaced_by = new.medication_id
    state = await record_change(
        db,
        me.user_id,
        "Medication corrected",
        [Source("medication", old.medication_id), Source("medication", new.medication_id)],
    )
    await db.commit()
    return MedicationSavedOut(
        twin_version=state.version if state else None,
        medication=_out(new, result, with_label=True, kg_down=result is None),
    )
