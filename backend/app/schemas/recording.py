from pydantic import BaseModel
from datetime import datetime
from typing import Optional

class RecordingBase(BaseModel):
    camera_id: int
    filename: str
    file_path: str
    file_size: Optional[int] = None
    duration: Optional[float] = None
    started_at: datetime
    ended_at: Optional[datetime] = None

class RecordingResponse(RecordingBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True

class RecordingListResponse(BaseModel):
    items: list[RecordingResponse]
    total: int
    page: int
    page_size: int