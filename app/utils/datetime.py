from datetime import date, datetime, time, timedelta

def combine_slot(day: date, clock: time) -> datetime:
    return datetime.combine(day, clock)

def overlaps(start_a: datetime, end_a: datetime, start_b: datetime, end_b: datetime) -> bool:
    return start_a < end_b and end_a > start_b



def petino_weekday(day: date) -> int:
    """Map Python weekdays to PETINO's Saturday=0 through Friday=6 convention."""
    return (day.weekday() + 2) % 7
