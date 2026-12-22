"""Test processes install their own pipelines; never preload the real one at startup."""

import atexit
import os
import shutil
import tempfile

os.environ["ARSHA_PRELOAD_PIPELINE"] = "0"
_TEST_LOG_DIR = tempfile.mkdtemp(prefix="arsha-test-logs-")
os.environ["ARSHA_LOG_DIR"] = _TEST_LOG_DIR
atexit.register(shutil.rmtree, _TEST_LOG_DIR, ignore_errors=True)
