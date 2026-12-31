from pydantic import BaseModel


class Progress(BaseModel):
    chapters_total: int
    chapters_approved: int
    chapters_in_review: int
    word_count: int
    milestones_total: int
    milestones_done: int
    milestones_overdue: int
