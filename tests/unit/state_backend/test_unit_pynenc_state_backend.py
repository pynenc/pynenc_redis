from typing import TYPE_CHECKING

from pynenc.app import AppInfo
from pynenc.call import Call
from pynenc.identifiers.invocation_id import InvocationId
from pynenc.invocation import DistributedInvocation
from pynenc.runner.runner_context import RunnerContext
from pynenc_tests.unit.state_backend.all_tests import *
from pynenc_tests.unit.state_backend.test_state_backend_all_instances import dummy_task

if TYPE_CHECKING:
    from pynenc.app import Pynenc


def test_set_and_get_result(app_instance: "Pynenc") -> None:
    """Replaces pynenc 0.4.0's shared test, which stores plain text instead of JSON."""
    backend = app_instance.state_backend
    invocation_id = InvocationId("inv-abc")
    backend._set_result(
        invocation_id, app_instance.client_data_store.serialize("some result")
    )
    assert backend.get_result(invocation_id) == "some result"


def test_store_invocation_with_parent_event_round_trips_and_indexes(
    app_instance: "Pynenc",
) -> None:
    dummy_task.app = app_instance

    invocation = DistributedInvocation.from_parent(
        Call(dummy_task),
        parent_event_id="evt-redis-1",
    )

    stored = app_instance.state_backend.get_invocation(invocation.invocation_id)

    assert stored.workflow is None
    assert stored.parent_event_id == "evt-redis-1"
    assert list(
        app_instance.state_backend.get_invocations_by_parent_event("evt-redis-1")
    ) == [invocation.invocation_id]


def test_discovers_every_registered_app(app_instance: "Pynenc") -> None:
    backend = app_instance.state_backend
    infos = {name: AppInfo(app_id=name, module="shop.tasks") for name in ("a", "b")}
    for info in infos.values():
        backend.store_app_info(info)

    discovered = type(backend).discover_app_infos()

    assert {name: discovered[name] for name in infos} == infos


def test_runner_context_round_trips(app_instance: "Pynenc") -> None:
    backend = app_instance.state_backend
    context = RunnerContext(runner_cls="ThreadRunner", runner_id="runner-1")
    backend._store_runner_context(context)

    stored = backend._get_runner_context("runner-1")

    assert stored is not None
    assert stored.to_json() == context.to_json()
    assert backend._get_runner_context("unknown") is None


def test_child_invocations_are_found_by_parent(app_instance: "Pynenc") -> None:
    dummy_task.app = app_instance
    parent = DistributedInvocation.from_parent(Call(dummy_task))
    child = DistributedInvocation.from_parent(Call(dummy_task), parent)
    backend = app_instance.state_backend

    assert list(backend.get_child_invocations(parent.invocation_id)) == [
        child.invocation_id
    ]
    assert list(backend.get_child_invocations(child.invocation_id)) == []
