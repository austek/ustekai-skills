import sys

import pytest
from auditlib import proc
from auditlib.errors import ToolError, ToolTimeout


def test_missing_binary_is_a_tool_error():
    with pytest.raises(ToolError, match="not found"):
        proc.run(["audit-no-such-binary-xyz"])


def test_a_binary_that_cannot_start_is_a_tool_error(tmp_path):
    tool = tmp_path / "tool"
    tool.write_text("#!/bin/sh\n")
    tool.chmod(0o644)
    with pytest.raises(ToolError, match="cannot start"):
        proc.run([str(tool)])


def test_timeout_is_a_tool_timeout():
    with pytest.raises(ToolTimeout):
        proc.run([sys.executable, "-c", "import time; time.sleep(5)"], timeout=0.2)


def test_nonzero_exit_is_returned_not_raised():
    r = proc.run([sys.executable, "-c", "import sys; sys.stderr.write('bad'); sys.exit(3)"])
    assert (r.returncode, r.stderr) == (3, "bad")


def test_output_raises_with_the_tool_stderr():
    with pytest.raises(ToolError, match="bad"):
        proc.output([sys.executable, "-c", "import sys; sys.stderr.write('bad'); sys.exit(3)"])


def test_stdin_reaches_the_tool():
    assert proc.output([sys.executable, "-c", "import sys; print(sys.stdin.read().upper())"], stdin="hi") == "HI\n"
