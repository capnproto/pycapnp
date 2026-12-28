import os
import subprocess
import sys

import pytest


@pytest.mark.skipif(os.name != "posix", reason="requires POSIX file permissions")
def test_unreadable_schema_raises_python_exception(tmp_path):
    bad = tmp_path / "unreadable.capnp"
    good = tmp_path / "valid.capnp"
    bad.write_text("@0xdeadbeefdeadbeef;\n")
    good.write_text("@0xdeadbeefdeadbeee;\n")
    bad.chmod(0o000)
    try:
        if os.access(bad, os.R_OK):
            pytest.skip("current user can read files with mode 000")
        # Make the upstream process abort an ordinary regression failure rather
        # than killing pytest, and avoid leaving a core file.
        code = """
import resource
import sys
import capnp
resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
parser = capnp.SchemaParser()
try:
    parser.load(sys.argv[1])
except capnp.KjException:
    pass
else:
    raise AssertionError("expected KjException")
parser.load(sys.argv[2])
"""
        result = subprocess.run(
            [sys.executable, "-c", code, str(bad), str(good)],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0, result.stderr
    finally:
        bad.chmod(0o600)
