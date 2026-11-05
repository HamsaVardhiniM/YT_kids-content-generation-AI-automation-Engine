import sys
from pathlib import Path

# Ensure root & modules are in path
BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from modules.topic_pool_manager import (
    TopicPoolManager,
    topic_pool,
    CATEGORIES,
    INITIAL_TOPIC_POOL,
)

__all__ = [
    "TopicPoolManager",
    "topic_pool",
    "CATEGORIES",
    "INITIAL_TOPIC_POOL",
]

if __name__ == "__main__":
    stats = topic_pool.get_stats()
    print("=== The Little Why Topic Pool Statistics ===")
    print(f"Total Topics: {stats['total_topics']}")
    print(f"Unplayed: {stats['unplayed_count']}")
    print(f"Played: {stats['played_count']}")
    print("\nBreakdown by Category:")
    for c, cs in stats["by_category"].items():
        if cs["total"] > 0:
            print(f" - {c}: {cs['unplayed']} unplayed / {cs['total']} total")
