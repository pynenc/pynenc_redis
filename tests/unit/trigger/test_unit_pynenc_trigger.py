from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import pytest
from pynenc.identifiers.task_id import TaskId
from pynenc.models.trigger_definition_dto import TriggerDefinitionDTO
from pynenc.trigger.conditions import CompositeLogic
from pynenc.trigger.monitoring import EventRecord, TriggerRunRecord
from pynenc_tests.unit.trigger.all_tests import *
from pynenc_tests.unit.trigger.test_trigger_all_instances import add
from pynenc_tests.unit.trigger.test_trigger_backend_monitoring import (
    trigger_target_task,
)

if TYPE_CHECKING:
    from pynenc.app import Pynenc
    from pynenc.trigger import BaseTrigger

START = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


@pytest.fixture
def trigger(app_instance: "Pynenc") -> "BaseTrigger":
    """Bind shared module-level tasks to the plugin app under test."""
    add.app = app_instance
    trigger_target_task.app = app_instance
    return app_instance.trigger


def _definition(trigger_id: str, task_id: TaskId) -> TriggerDefinitionDTO:
    return TriggerDefinitionDTO(
        trigger_id=trigger_id,
        task_id=task_id,
        condition_ids=["shared-condition"],
        logic=CompositeLogic.AND,
        argument_provider_json=None,
    )


def _run(run_id: str, minute: int, **values: Any) -> TriggerRunRecord:
    return TriggerRunRecord(
        trigger_run_id=run_id,
        trigger_id="trigger-1",
        task_id_key=values.pop("task_id_key", "module.task"),
        logic_value="and",
        executed_at=START + timedelta(minutes=minute),
        **values,
    )


def test_cleaning_a_task_keeps_the_triggers_of_other_tasks(
    trigger: "BaseTrigger",
) -> None:
    cleaned, kept = add.task_id, trigger_target_task.task_id
    trigger.register_trigger(_definition("cleaned", cleaned))
    trigger.register_trigger(_definition("kept", kept))
    assert trigger.get_triggers_for_task(cleaned) == [_definition("cleaned", cleaned)]

    trigger.clean_task_trigger_definitions(cleaned)
    trigger.clean_task_trigger_definitions(cleaned)  # nothing left: no error

    assert trigger.get_triggers_for_task(cleaned) == []
    assert trigger.get_triggers_for_task(kept) == [_definition("kept", kept)]
    assert trigger.get_triggers_for_condition("shared-condition") == [
        _definition("kept", kept)
    ]


def test_only_one_worker_claims_a_trigger_execution(trigger: "BaseTrigger") -> None:
    assert trigger.claim_trigger_execution("trigger-1", "valid-1")
    assert not trigger.claim_trigger_execution("trigger-1", "valid-1")
    assert trigger.claim_trigger_execution("trigger-1", "valid-2")


def test_trigger_runs_are_found_by_valid_condition(trigger: "BaseTrigger") -> None:
    trigger.store_trigger_run(_run("run-1", 0, valid_condition_ids=["valid-1"]))
    trigger.store_trigger_run(_run("run-2", 1, valid_condition_ids=["valid-2"]))

    runs = trigger.get_trigger_runs_for_valid_condition("valid-1")

    assert [run.trigger_run_id for run in runs] == ["run-1"]


def test_trigger_runs_in_timerange_filters(trigger: "BaseTrigger") -> None:
    trigger.store_event(EventRecord("evt-1", "order.paid", timestamp=START))
    trigger.store_trigger_run(_run("run-1", 0, event_ids=["evt-1"]))
    trigger.store_trigger_run(_run("run-2", 1, task_id_key="module.other"))
    trigger.store_trigger_run(_run("run-3", 2))
    trigger.store_trigger_run(_run("too-late", 60))

    def found(**filters: Any) -> list[str]:
        runs = trigger.get_trigger_runs_in_timerange(
            START, START + timedelta(minutes=10), **filters
        )
        return [run.trigger_run_id for run in runs]

    assert found() == ["run-3", "run-2", "run-1"]
    assert found(limit=2) == ["run-3", "run-2"]
    assert found(task_id_key="module.other") == ["run-2"]
    assert found(event_code="order.paid") == ["run-1"]
    assert found(event_code="order.cancelled") == []
