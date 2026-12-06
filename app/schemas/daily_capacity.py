from datetime import date
from pydantic import BaseModel, Field, model_validator

class DailyCapacityCreate(BaseModel):
    service_id: int = Field(gt=0)
    date: date
    capacity: int = Field(gt=0)

class DailyCapacityPatch(BaseModel):
    capacity: int = Field(gt=0)

class DailyCapacityBulk(BaseModel):
    service_id: int = Field(gt=0)
    date_from: date
    date_to: date
    capacity: int = Field(gt=0)
    days_of_week: list[int] | None = None

    @model_validator(mode="after")
    def validate_range_and_days(self):
        if self.date_from > self.date_to:
            raise ValueError("date_from must be <= date_to")
        if self.days_of_week is not None and (not self.days_of_week or any(x < 0 or x > 6 for x in self.days_of_week)):
            raise ValueError("days_of_week must contain values from 0 to 6")
        return self

class DailyCapacityOut(BaseModel):
    id: int
    service_id: int
    date: date
    capacity: int
    reserved_count: int

class DailyCapacityPage(BaseModel):
    items: list[DailyCapacityOut]
    total: int
    page: int
    limit: int

class DailyCapacityBulkOut(BaseModel):
    created: int
    updated: int
