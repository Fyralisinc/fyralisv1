"""A retained predecessor raw delivery cannot strand the reviewed successor's raw stream."""

import pytest

from fyralis.app.raw_normalizer import RawNormalizerWorker
from fyralis.connectors.runtime import deserialize_raw_capture_message_v3
from tests.app import test_hr_environment_factories_postgres as native


@pytest.mark.postgres
@pytest.mark.parametrize("source", ["ashby", "hibob"])
def test_retained_hr_raw_head_quarantines_before_current_generation_progress(
    source, tmp_path, monkeypatch
):
    originals, checked = {}, set()

    class Retained:
        def __init__(self, old, current, delegate):
            self.frames, self.position, self.delegate = [old, current], 0, delegate

        def poll(self):
            return self.frames[self.position] if self.position < len(self.frames) else None

        def commit(self, receipt):
            frame = self.frames[self.position]
            assert receipt.raw_offset == frame.offset
            assert receipt.raw_stream_name == frame.stream_name
            if self.position == 1:
                self.delegate.commit(receipt)
            self.position += 1

    class WithRetainedHead:
        def __init__(self, *, consumer, objects, broker, registry):
            self.consumer, self.objects = consumer, objects
            self.broker, self.registry = broker, registry

        def process_one(self):
            frame = self.consumer.poll()
            assert frame is not None
            message = deserialize_raw_capture_message_v3(frame.message)
            source_key = message.stream_name.rsplit(".", 1)[-1]
            key = (source_key, message.resource_kind)
            if message.installation_generation == 1:
                originals.setdefault(key, frame)
            if (
                source_key == source
                and message.installation_generation == 2
                and source_key not in checked
                and (source != "hibob" or message.resource_kind == "hibob_people")
            ):
                original_message = deserialize_raw_capture_message_v3(originals[key].message)
                original_body = self.objects.read(original_message.object_key)
                queue = Retained(originals[key], frame, self.consumer)
                worker = RawNormalizerWorker(
                    consumer=queue, objects=self.objects, broker=self.broker, registry=self.registry
                )
                rejected = worker.process_one()
                assert rejected.outcome == "dlq" and queue.position == 1
                current = worker.process_one()
                assert current.outcome == "normalized" and queue.position == 2
                assert self.objects.read(original_message.object_key) == original_body
                checked.add(source_key)
                return current

            class One:
                def poll(inner):
                    return frame

                def commit(inner, receipt):
                    self.consumer.commit(receipt)

            return RawNormalizerWorker(
                consumer=One(), objects=self.objects, broker=self.broker, registry=self.registry
            ).process_one()

    monkeypatch.setattr(native, "RawNormalizerWorker", WithRetainedHead)
    native._exercise_hr_environment_factories(tmp_path, monkeypatch)
    assert checked == {source}
