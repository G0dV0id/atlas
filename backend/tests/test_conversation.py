"""
Unit tests for multi-turn conversation tracking.
"""

from app.conversation import add_message_to_conversation, get_or_create_conversation


def test_conversation_lifecycle(db_session, sample_repo):
    db_session.add(sample_repo)
    db_session.commit()

    # 1. Create new conversation
    conv = get_or_create_conversation(db_session, sample_repo.id, conversation_id=None)
    assert conv is not None
    assert conv.repo_id == sample_repo.id
    assert conv.history == []
    conv_id = conv.id

    # 2. Add user and assistant messages
    add_message_to_conversation(db_session, conv, "user", "How does login work?")
    add_message_to_conversation(db_session, conv, "assistant", "Login is handled in auth/login.py [1].")

    # 3. Retrieve existing conversation by ID
    existing = get_or_create_conversation(db_session, sample_repo.id, conversation_id=conv_id)
    assert existing.id == conv_id
    assert len(existing.history) == 2
    assert existing.history[0] == {"role": "user", "content": "How does login work?"}
    assert existing.history[1] == {"role": "assistant", "content": "Login is handled in auth/login.py [1]."}

    # 4. Request with nonexistent ID creates a new conversation
    different_conv = get_or_create_conversation(db_session, sample_repo.id, conversation_id="nonexistent-uuid")
    assert different_conv.id != conv_id
    assert different_conv.history == []
