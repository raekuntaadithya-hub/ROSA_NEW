"""
Cartilage Analytics & Wear Assessment API Endpoints
"""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from backend.app.core.database import get_db
from backend.app.models.patient import Patient
from backend.app.services.cartilage_engine import CartilageAnalyticsService

router = APIRouter()

@router.get("/{patient_id}")
def get_patient_cartilage_analytics(
    patient_id: str,
    femur_wear: Optional[float] = Query(None, description="Optional override for medial femur wear in mm"),
    tibia_wear: Optional[float] = Query(None, description="Optional override for medial tibia wear in mm"),
    db: Session = Depends(get_db)
):
    """
    Tier 2 Soft-Tissue Analysis:
    Returns compartment-specific cartilage thickness (mm), wear depth,
    UKA vs TKA surgical triage, and robotic iKA cut wear compensation metrics.
    """
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    if not patient:
        # Check if fallback demonstration patient
        if not patient_id.startswith("PT-"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Patient with ID '{patient_id}' not found."
            )

    return CartilageAnalyticsService.evaluate_cartilage_wear(
        patient_id=patient_id,
        femur_wear_mm=femur_wear,
        tibia_wear_mm=tibia_wear
    )
