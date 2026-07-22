def test_fixtures(db_session, mock_openai, mock_anthropic, sample_repo, sample_file, sample_symbol):
    assert sample_repo.id == 1
    assert sample_file.repo_id == 1
    assert sample_symbol.file_id == 1
    assert mock_openai is not None
    assert mock_anthropic is not None
