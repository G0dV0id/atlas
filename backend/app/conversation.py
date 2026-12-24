import uuid

from sqlalchemy.orm import Session

from app.models import Conversation


def get_or_create_conversation(db: Session, repo_id: int, conversation_id: str | None) -> Conversation:
    """
    Retrieves an existing conversation or creates a new one if conversation_id is None.
    """
    if conversation_id:
        conv = db.get(Conversation, conversation_id)
        if conv and conv.repo_id == repo_id:
            return conv

    # Create new
    new_id = str(uuid.uuid4())
    conv = Conversation(id=new_id, repo_id=repo_id, history=[])
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def add_message_to_conversation(db: Session, conversation: Conversation, role: str, content: str):
    """
    Appends a message to the conversation history.
    """
    history = list(conversation.history)
    history.append({"role": role, "content": content})
    conversation.history = history  # type: ignore[assignment]
    db.commit()
