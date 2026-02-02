"""Job tracking models."""
from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class JobStatus(str, Enum):
    queued = "queued"
    running = "running"
    paused = "paused"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"
    stalled = "stalled"


class OperationStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    stalled = "stalled"


class CreateJobRequest(BaseModel):
    name: Optional[str] = None
    operations: list[str] = Field(..., min_length=1)
    config: dict = Field(default_factory=lambda: {"batch_size": 500, "sync_days": 7})


class OperationResponse(BaseModel):
    id: int
    job_id: str
    name: str
    status: str
    progress: int = 0
    total: int = 0
    processed: int = 0
    errors: int = 0
    error_message: Optional[str] = None
    throughput: Optional[float] = None
    eta_seconds: Optional[float] = None
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    last_progress_at: Optional[str] = None


class JobResponse(BaseModel):
    id: str
    name: str
    status: str
    operations: list[OperationResponse] = []
    created_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None
    error: Optional[str] = None
    queue_position: Optional[int] = None
    config: dict = {}


class JobListResponse(BaseModel):
    jobs: list[JobResponse]
    total: int


class ReorderRequest(BaseModel):
    job_ids: list[str]
