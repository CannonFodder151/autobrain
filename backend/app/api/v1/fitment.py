"""Fitment lookup routes (AUT-2047)."""

from fastapi import APIRouter, Depends, Query

from app.models.user import User
from app.schemas.fitment import FitmentRequest, FitmentResponse
from app.api.deps import get_current_user
from app.services import fitment as fitment_service

router = APIRouter(prefix="/fitment", tags=["fitment"])


@router.post("/lookup", response_model=FitmentResponse)
async def lookup_fitment(payload: FitmentRequest,
                          user: User = Depends(get_current_user)) -> FitmentResponse:
    """Resolve fitment from VIN, license plate, and/or OBD2-derived VIN.

    Pass any combination; each supplied source runs independently and the
    response reports consistency across them.
    """
    data = await fitment_service.resolve_fitment(
        vin=payload.vin,
        plate=payload.plate,
        state=payload.state,
        obd2_vin=payload.obd2_vin,
    )
    return FitmentResponse(
        results=data["results"],
        primary=data["primary"],
        consistent=data["consistent"],
        metadata={"count": data["count"]},
    )


@router.get("/vin")
async def lookup_vin_endpoint(vin: str = Query(..., min_length=5, max_length=17)):
    return await fitment_service.lookup_vin(vin)


@router.get("/plate")
async def lookup_plate_endpoint(plate: str = Query(..., min_length=1, max_length=16),
                               state: str = Query("NSW")):
    return await fitment_service.resolve_plate_fitment(plate, state=state)


@router.get("/obd2")
async def lookup_obd2_endpoint(vin: str = Query(..., min_length=5, max_length=17)):
    return await fitment_service.resolve_obd2_fitment(obd2_vin=vin)
