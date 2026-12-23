import json
from typing import TYPE_CHECKING
from unittest.mock import patch

import pytest
from pynenc.exceptions import InvocationStatusTransitionError
from pynenc.invocation.status import InvocationStatus, InvocationStatusRecord
from pynenc_tests.unit.orchestrator.all_tests import *

from pynenc_redis.orchestrator import redis_orchestrator

if TYPE_CHECKING:
    from pynenc import Pynenc


def test_redis_status_change_rejects_a_stale_read(app_instance: "Pynenc") -> None:
    """A task killed while its thread finishes must not become a success."""
    orchestrator = app_instance.orchestrator
    key = orchestrator.key.invocation_to_status("inv-1")
    orchestrator._set_status_record(
        "inv-1", InvocationStatusRecord(InvocationStatus.RUNNING, "runner-1")
    )
    validate = redis_orchestrator.status_record_transition
    killed = validate(
        orchestrator.get_invocation_status_record("inv-1"),
        InvocationStatus.KILLED,
        "runner-1",
    )

    def another_writer_wins_after_the_first_read(
        current: InvocationStatusRecord,
        status: InvocationStatus,
        runner_id: str | None,
    ) -> InvocationStatusRecord:
        if current.status == InvocationStatus.RUNNING:
            orchestrator.client.set(key, json.dumps(killed.to_json()))
        return validate(current, status, runner_id)

    with (
        patch.object(
            redis_orchestrator,
            "status_record_transition",
            another_writer_wins_after_the_first_read,
        ),
        pytest.raises(InvocationStatusTransitionError),
    ):
        orchestrator._atomic_status_transition(
            "inv-1", InvocationStatus.SUCCESS, "runner-1"
        )

    record = orchestrator.get_invocation_status_record("inv-1")
    assert record.status == InvocationStatus.KILLED
