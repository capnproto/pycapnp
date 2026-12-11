import warnings
from array import array
from contextlib import contextmanager

import gc
import pytest
import capnp
import os
import platform
import test_regression
import tempfile
import pickle
import mmap
import sys

this_dir = os.path.dirname(__file__)


@pytest.fixture
def all_types():
    return capnp.load(os.path.join(this_dir, "all_types.capnp"))


def test_roundtrip_file(all_types):
    f = tempfile.TemporaryFile()
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    msg.write(f)

    f.seek(0)
    msg = all_types.TestAllTypes.read(f)
    test_regression.check_all_types(msg)


def test_roundtrip_file_packed(all_types):
    f = tempfile.TemporaryFile()
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    msg.write_packed(f)

    f.seek(0)
    msg = all_types.TestAllTypes.read_packed(f)
    test_regression.check_all_types(msg)


def test_roundtrip_bytes(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    message_bytes = msg.to_bytes()

    with all_types.TestAllTypes.from_bytes(message_bytes) as msg:
        test_regression.check_all_types(msg)


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate why this works on CPython but fails on PyPy.",
)
def test_roundtrip_segments(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    segments = msg.to_segments()
    msg = all_types.TestAllTypes.from_segments(segments)
    test_regression.check_all_types(msg)


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate segmented serialization support on PyPy.",
)
def test_segment_views_are_read_only_buffers(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    segments = msg.to_segments()
    segment_views = msg.to_segment_views()

    assert len(segment_views) == len(segments)
    assert len(segment_views) >= 1

    for segment_view, segment_bytes in zip(segment_views, segments):
        assert not isinstance(segment_view, bytes)
        view = memoryview(segment_view)
        try:
            assert view.readonly is True
            assert view.tobytes() == segment_bytes
        finally:
            view.release()


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate segmented serialization support on PyPy.",
)
def test_roundtrip_segment_views(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    segment_views = msg.to_segment_views()
    msg = all_types.TestAllTypes.from_segments(segment_views)
    test_regression.check_all_types(msg)


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate segmented serialization support on PyPy.",
)
def test_segment_views_are_not_writable(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    segment_views = msg.to_segment_views()
    view = memoryview(segment_views[0])
    try:
        assert len(view) > 0
        with pytest.raises(TypeError):
            view[0] = 0
    finally:
        view.release()


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate segmented serialization support on PyPy.",
)
def test_segment_view_keeps_message_alive(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    segment_views = msg.to_segment_views()
    segment_view = segment_views[0]
    view = memoryview(segment_view)
    expected = view.tobytes()

    del msg
    del segment_views
    del segment_view
    gc.collect()

    try:
        assert view.tobytes() == expected
    finally:
        view.release()


def test_segment_views_require_root_struct(all_types):
    msg = all_types.TestAllTypes.new_message()
    nested = msg.init("structField")

    with pytest.raises(capnp.KjException):
        nested.to_segment_views()


@pytest.mark.skipif(
    sys.version_info[0] < 3,
    reason="mmap doesn't implement the buffer interface under python 2.",
)
def test_roundtrip_bytes_mmap(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    with tempfile.TemporaryFile() as f:
        msg.write(f)
        length = f.tell()

        f.seek(0)
        memory = mmap.mmap(f.fileno(), length)

        with all_types.TestAllTypes.from_bytes(memory) as msg:
            test_regression.check_all_types(msg)


def test_roundtrip_bytes_buffer(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    b = msg.to_bytes()
    v = memoryview(b)
    try:
        with all_types.TestAllTypes.from_bytes(v) as msg:
            test_regression.check_all_types(msg)
    finally:
        v.release()


def test_roundtrip_bytes_fail(all_types):
    with pytest.raises(TypeError):
        with all_types.TestAllTypes.from_bytes(42) as _:
            pass


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="This works in PyPy 4.0.1 but travisci's version of PyPy has some bug that fails this test.",
)
def test_roundtrip_bytes_packed(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    message_bytes = msg.to_bytes_packed()

    msg = all_types.TestAllTypes.from_bytes_packed(message_bytes)
    test_regression.check_all_types(msg)


@contextmanager
def _warnings(expected_count=2, expected_text="This message has already been written once."):
    with warnings.catch_warnings(record=True) as w:
        yield

        assert len(w) == expected_count
        assert all(issubclass(x.category, UserWarning) for x in w), w
        assert all(expected_text in str(x.message) for x in w), w


def test_roundtrip_file_multiple(all_types):
    f = tempfile.TemporaryFile()
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    msg.write(f)
    with _warnings(2):
        msg.write(f)
        msg.write(f)

    f.seek(0)
    i = 0
    for msg in all_types.TestAllTypes.read_multiple(f):
        test_regression.check_all_types(msg)
        i += 1
    assert i == 3


def test_roundtrip_bytes_multiple(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    msgs = msg.to_bytes()
    with _warnings(2):
        msgs += msg.to_bytes()
        msgs += msg.to_bytes()

    i = 0
    for msg in all_types.TestAllTypes.read_multiple_bytes(msgs):
        test_regression.check_all_types(msg)
        i += 1
    assert i == 3


def test_roundtrip_file_multiple_packed(all_types):
    f = tempfile.TemporaryFile()
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    msg.write_packed(f)
    with _warnings(2):
        msg.write_packed(f)
        msg.write_packed(f)

    f.seek(0)
    i = 0
    for msg in all_types.TestAllTypes.read_multiple_packed(f):
        test_regression.check_all_types(msg)
        i += 1
    assert i == 3


def test_roundtrip_bytes_multiple_packed(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)

    msgs = msg.to_bytes_packed()
    with _warnings(2):
        msgs += msg.to_bytes_packed()
        msgs += msg.to_bytes_packed()

    i = 0
    for msg in all_types.TestAllTypes.read_multiple_bytes_packed(msgs):
        test_regression.check_all_types(msg)
        i += 1
    assert i == 3


def test_file_and_bytes(all_types):
    f = tempfile.TemporaryFile()
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    msg.write(f)

    f.seek(0)

    with _warnings(1):
        assert f.read() == msg.to_bytes()


def test_file_and_bytes_packed(all_types):
    f = tempfile.TemporaryFile()
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    msg.write_packed(f)

    f.seek(0)

    with _warnings(1):
        assert f.read() == msg.to_bytes_packed()


def test_pickle(all_types):
    msg = all_types.TestAllTypes.new_message()
    test_regression.init_all_types(msg)
    data = pickle.dumps(msg)
    msg2 = pickle.loads(data)

    test_regression.check_all_types(msg2)


def test_from_bytes_traversal_limit(all_types):
    size = 1024
    bld = all_types.TestAllTypes.new_message()
    bld.init("structList", size)
    data = bld.to_bytes()

    with all_types.TestAllTypes.from_bytes(data) as msg:
        with pytest.raises(capnp.KjException):
            for i in range(0, size):
                msg.structList[i].uInt8Field == 0

    with all_types.TestAllTypes.from_bytes(data, traversal_limit_in_words=2**62) as msg:
        for i in range(0, size):
            assert msg.structList[i].uInt8Field == 0


def test_from_bytes_packed_traversal_limit(all_types):
    size = 1024
    bld = all_types.TestAllTypes.new_message()
    bld.init("structList", size)
    data = bld.to_bytes_packed()

    msg = all_types.TestAllTypes.from_bytes_packed(data)
    with pytest.raises(capnp.KjException):
        for i in range(0, size):
            msg.structList[i].uInt8Field == 0

    msg = all_types.TestAllTypes.from_bytes_packed(data, traversal_limit_in_words=2**62)
    for i in range(0, size):
        assert msg.structList[i].uInt8Field == 0


def test_malformed_text_field_reraise():
    SCHEMA = "@0xdbb9ad1f14bf0b36;\nstruct Person { name @0 :Text; age @1 :UInt32; }\n"
    with tempfile.NamedTemporaryFile(suffix=".capnp", mode="w", delete=False) as f:
        f.write(SCHEMA)

    Person = capnp.load(f.name).Person

    # Create valid payload and corrupt the NUL terminator
    buf = bytearray(Person.new_message(name="alice", age=30).to_bytes())
    buf[37] ^= 0xFF

    # The process should raise an exception, not SIGSEGV
    try:
        with Person.from_bytes(bytes(buf), traversal_limit_in_words=2**20) as r:
            _ = str(r.name)
    except Exception:
        # Success: We caught an exception cleanly
        pass


def test_unpacked_readers_use_buffer_byte_length(all_types):
    class BytesWithCustomLength(bytes):
        def __len__(self):
            raise AssertionError("The reader should use the buffer's byte length")

    schema = all_types.TestAllTypes
    data = schema.new_message(int32Field=7).to_bytes()
    words = array("Q")
    words.frombytes(data)
    exported = pickle.PickleBuffer(data)
    try:
        for buf in (words, exported, BytesWithCustomLength(data)):
            with schema.from_bytes(buf) as msg:
                assert msg.int32Field == 7
            assert [msg.int32Field for msg in schema.read_multiple_bytes(buf)] == [7]
    finally:
        exported.release()


@pytest.mark.skipif(
    sys.version_info < (3, 12) or platform.python_implementation() == "PyPy",
    reason="Requires Python buffer hooks and segmented serialization support.",
)
def test_from_segments_acquires_one_export_per_segment(all_types):
    class Segment:
        def __init__(self, data):
            backing = bytearray(b"\0" + data)
            self.buffer = memoryview(backing)[1:]
            self.acquisitions = 0
            self.releases = 0

        def __buffer__(self, flags):
            self.acquisitions += 1
            return self.buffer[:]

        def __release_buffer__(self, view):
            self.releases += 1

    schema = all_types.TestAllTypes
    (data,) = schema.new_message(int32Field=7).to_segments()
    segment = Segment(data)
    msg = schema.from_segments([segment])
    assert msg.int32Field == 7
    assert segment.acquisitions == 1
    del msg
    assert segment.releases == 1


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate segmented serialization support on PyPy.",
)
def test_from_segments_unaligned_wide_item_buffer(all_types):
    schema = all_types.TestAllTypes
    payload = b"A" * 800
    (seg,) = schema.new_message(int32Field=42, dataField=payload).to_segments()

    backing = bytearray(len(seg) + 1)
    backing[1:] = seg
    mv = memoryview(backing)[1:].cast("Q")
    reader = None
    try:
        reader = schema.from_segments([mv])
        assert reader.int32Field == 42
        assert reader.dataField == payload
    finally:
        reader = None
        mv.release()


@pytest.mark.skipif(
    platform.python_implementation() == "PyPy",
    reason="TODO: Investigate segmented serialization support on PyPy.",
)
def test_from_segments_invalid_segment_releases_acquired_buffers(all_types):
    schema = all_types.TestAllTypes
    (seg,) = schema.new_message(int32Field=7).to_segments()

    aligned = bytearray(seg)
    with pytest.raises(TypeError):
        schema.from_segments([aligned, "not a buffer"])
    # Verify the first segment's export was released cleanly.
    aligned.append(0)

    unaligned_backing = bytearray(b"\0" + seg)
    unaligned_view = memoryview(unaligned_backing)[1:]
    try:
        with pytest.raises(TypeError):
            schema.from_segments([unaligned_view, "not a buffer"])
    finally:
        unaligned_view.release()
