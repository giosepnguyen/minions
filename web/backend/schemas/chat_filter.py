from typing import List, Optional

from pydantic import BaseModel, Field


class ConversationMessage(BaseModel):
    """One message from the existing chat conversation."""

    role: str
    content: str


class ChatDiseaseFilterInput(BaseModel):
    """
    Request schema for POST /api/diseases-by-chat.

    Keeps the existing frontend contract:
    {
        "text": "...",
        "conversationHistory": [
            {"role": "user", "content": "..."}
        ]
    }
    """

    text: Optional[str] = None
    conversationHistory: List[ConversationMessage] = Field(
        default_factory=list
    )
