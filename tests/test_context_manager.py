from context_manager import ContextManager


def test_context_is_isolated_and_reset() -> None:
    contexts = ContextManager(max_history_messages=2)
    contexts.start_unit(10, 1)
    contexts.start_unit(20, 2)
    contexts.add_history(10, "user", "first")
    contexts.add_history(10, "assistant", "second")
    contexts.add_history(10, "user", "third")

    assert contexts.get(10).unit_id == 1
    assert contexts.get(20).unit_id == 2
    assert [item["content"] for item in contexts.get(10).history] == ["second", "third"]
    assert contexts.reset(10) is True
    assert contexts.get(10).unit_id is None
    assert contexts.get(20).unit_id == 2


def test_progress_counters() -> None:
    contexts = ContextManager()
    contexts.start_unit(1, 3)
    contexts.mark_incorrect(1)
    assert contexts.get(1).attempts_current == 1
    contexts.mark_correct(1)
    session = contexts.get(1)
    assert session.exercise_index == 1
    assert session.correct_exercises == 1
    assert session.completed_exercises == 1
    assert session.attempts_current == 0

