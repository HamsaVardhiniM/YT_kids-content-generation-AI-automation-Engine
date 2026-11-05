import sys
from pathlib import Path

# Ensure root & modules are in path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.analytics_engine import (
    AnalyticsEngine,
    analytics_engine,
    CATEGORIES,
    SEED_PERFORMANCE_DATA,
)

__all__ = [
    "AnalyticsEngine",
    "analytics_engine",
    "CATEGORIES",
    "SEED_PERFORMANCE_DATA",
]
