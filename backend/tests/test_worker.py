import pytest

from app import worker


@pytest.fixture
def quiet(db, monkeypatch):
    """No source is due and the AI can be asked."""
    runs = []
    monkeypatch.setattr(worker, "ai_off_reason", lambda: None)
    monkeypatch.setattr(worker, "out_of_models", lambda: False)
    monkeypatch.setattr(worker, "_any_source_due", lambda: False)
    monkeypatch.setattr(worker, "run_cycle", lambda force: runs.append(force) or {})
    return runs


def test_work_left_by_a_restart_is_finished_at_once(quiet, add_item, stories, db, monkeypatch):
    worker.tick()
    assert quiet == []  # nothing to do
    add_item("Capital", "Bank profits climb")
    worker.tick()
    assert quiet == [False]  # a report without a story
    stories()
    worker.tick()
    assert quiet == [False, False]  # a story without a summary
    monkeypatch.setattr(worker, "out_of_models", lambda: True)
    worker.tick()
    assert len(quiet) == 2  # nobody to ask, so no empty rounds
    monkeypatch.setattr(worker, "out_of_models", lambda: False)
    with db() as conn:
        conn.execute("UPDATE stories SET summary_status='ok'")
    worker.tick()
    assert len(quiet) == 2
