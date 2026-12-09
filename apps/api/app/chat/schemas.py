"""Request body of POST /api/chat."""

from pydantic import BaseModel, Field

MAX_QUESTION_CHARS = 4000


class ChatBody(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    # Continue this conversation; absent for a new one.
    conversation_id: str | None = None
