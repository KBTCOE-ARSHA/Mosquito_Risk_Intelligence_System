"""Test processes install their own pipelines; never preload the real one at startup."""

import os

os.environ["ARSHA_PRELOAD_PIPELINE"] = "0"
