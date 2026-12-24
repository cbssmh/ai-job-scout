import os

# Most tests exercise the old collection/scoring API, which is off by default.
os.environ.setdefault("LEGACY_API_ENABLED", "true")
