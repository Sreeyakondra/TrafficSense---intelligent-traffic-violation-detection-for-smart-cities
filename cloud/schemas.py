from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime

class ViolationResponse(BaseModel):
    id: int
    edge_id: Optional[int] = None
    timestamp: datetime
    violation_type: str
    vehicle_type: Optional[str] = None
    rider_helmet: Optional[int] = None
    pillion_helmet: Optional[int] = None
    snapshot_path: Optional[str] = None
    evidence_id: Optional[str] = None
    evidence_hash: Optional[str] = None
    camera_id: Optional[str] = None
    track_id: Optional[int] = None
    received_at: datetime

    class Config:
        from_attributes = True

class StatsSummary(BaseModel):
    total_violations: int
    helmet_violations: int
    violations_today: int
    violations_by_vehicle_type: dict[str, int]
