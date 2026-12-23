"""One process-wide capacity pool shared by chat and optional report vision."""
from threading import BoundedSemaphore

from src.rate_limit import _positive_int_from_env


compatible_slots = BoundedSemaphore(_positive_int_from_env("LLM_MAX_CONCURRENT", 2))
slots = BoundedSemaphore(_positive_int_from_env("INFERENCE_MAX_CONCURRENT", 2))
