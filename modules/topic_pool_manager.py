"""
Topic Pool Manager for Kids Content Automation (The Little Why).
Manages a persistent, dynamically-replenishing tight pool of 10 high-curiosity everyday mysteries.

Rules:
  1. High Quality Over Quantity: Maintains a tight, elite pool of 10 top-tier children's questions.
  2. Once a topic is used for generation, it is marked as used and NEVER repeated (zero duplicates).
  3. Dynamic replenishment is 100% audience-performance driven via the Analytics Engine.
  4. Keeps active unplayed topics permanently at 10.
"""

from __future__ import annotations
import os
import re
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Any, Set

from config import TOPIC_POOL_PATH, STORAGE_DIR, DB_PATH

logger = logging.getLogger("topic_pool_manager")

CATEGORIES = [
    "Animals & Creatures",
    "Weather & Sky",
    "Human Body",
    "Nature & Earth",
    "Everyday Science",
]

# Master Seed: 10 Elite, High-Curiosity Kids Mysteries (Tighter Pool)
INITIAL_TOPIC_POOL: List[Dict[str, Any]] = [
    {
        "category": "Animals & Creatures",
        "topic": "Why do fireflies glow in the dark?",
        "clickability_score": 9.9,
        "curiosity_hook": "How tiny bugs turn on glowing night lanterns without getting hot!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Weather & Sky",
        "topic": "Why does lightning flash before thunder booms?",
        "clickability_score": 9.9,
        "curiosity_hook": "Why light races through the sky faster than sound can run!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Human Body",
        "topic": "Why do we get hiccups and how do they stop?",
        "clickability_score": 9.8,
        "curiosity_hook": "The funny bouncing diaphragm muscle inside our tummy that goes hic!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Nature & Earth",
        "topic": "Why do leaves change color in autumn?",
        "clickability_score": 9.8,
        "curiosity_hook": "Where trees hide their green paint and reveal hidden gold and red!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Everyday Science",
        "topic": "Why does ice float on top of water?",
        "clickability_score": 9.7,
        "curiosity_hook": "Why heavy frozen water expands and floats like a boat!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Animals & Creatures",
        "topic": "Why do cats purr like tiny engines?",
        "clickability_score": 9.8,
        "curiosity_hook": "The special throat vibration cats use when happy or healing!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Weather & Sky",
        "topic": "Why does a rainbow have seven beautiful colors?",
        "clickability_score": 9.9,
        "curiosity_hook": "How raindrops act like tiny glass prisms bending sunlight into colors!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Human Body",
        "topic": "Why do our fingers get wrinkly in the bath?",
        "clickability_score": 9.7,
        "curiosity_hook": "The body's natural tire-tread grip adaptation for holding wet toys!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Nature & Earth",
        "topic": "Why is ocean water salty but rain water fresh?",
        "clickability_score": 9.8,
        "curiosity_hook": "How rainwater evaporates into clouds leaving ocean minerals behind!",
        "used": False,
        "date_used": None,
    },
    {
        "category": "Everyday Science",
        "topic": "Why do soap bubbles always form round spheres?",
        "clickability_score": 9.8,
        "curiosity_hook": "Surface tension pulling soapy water into the smallest possible shape!",
        "used": False,
        "date_used": None,
    },
]


def _normalize(text: str) -> str:
    """Normalizes string for robust deduplication."""
    return re.sub(r"[^a-z0-9 ]", "", text.lower()).strip()


class TopicPoolManager:
    """
    Manages persistent topic storage, selection without repeats, and auto-replenishment.
    Keeps a tight, elite pool of 10 active viral children's mysteries.
    """

    def __init__(self, pool_file: str | Path = TOPIC_POOL_PATH):
        self.pool_file = Path(pool_file)
        self.pool_file.parent.mkdir(parents=True, exist_ok=True)
        self.pool: List[Dict[str, Any]] = self._load_or_initialize()

    def _load_or_initialize(self) -> List[Dict[str, Any]]:
        """Loads existing topic pool or initializes with the tight 10-topic master seed."""
        if self.pool_file.exists():
            try:
                with open(self.pool_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list) and len(data) >= 5:
                        return data
            except Exception as e:
                logger.warning(f"Error loading topic pool ({e}); reinitializing with seed.")

        # Save initial tight pool
        self._save(INITIAL_TOPIC_POOL)
        return [dict(t) for t in INITIAL_TOPIC_POOL]

    def reset_to_tight_pool(self):
        """Forces replacement of current pool with the 10 elite seed topics."""
        self.pool = [dict(t) for t in INITIAL_TOPIC_POOL]
        self._save(self.pool)
        logger.info("[TopicPool] Successfully replaced topic pool with tight 10-topic seed.")

    def _save(self, pool_data: List[Dict[str, Any]]):
        """Persists pool data to disk."""
        with open(self.pool_file, "w", encoding="utf-8") as f:
            json.dump(pool_data, f, indent=2)

    def get_existing_normalized_topics(self) -> Set[str]:
        """Collects all known past topics from pool and database to guarantee zero duplicates."""
        existing = set()
        for item in self.pool:
            t = item.get("topic", "")
            if t:
                existing.add(_normalize(t))

        # Check queue.db past jobs
        try:
            from modules import queue_db
            jobs = queue_db.list_jobs()
            for j in jobs:
                t = j.get("topic", "")
                if t:
                    existing.add(_normalize(t))
        except Exception as e:
            logger.debug(f"Queue check notice: {e}")

        return existing

    def get_stats(self) -> Dict[str, Any]:
        """Returns statistics on active vs used topics."""
        stats = {
            "total_topics": len(self.pool),
            "unplayed_count": 0,
            "played_count": 0,
            "by_category": {},
        }
        for cat in CATEGORIES:
            stats["by_category"][cat] = {"unplayed": 0, "played": 0, "total": 0}

        for item in self.pool:
            cat = item.get("category", "Everyday Science")
            if cat not in stats["by_category"]:
                stats["by_category"][cat] = {"unplayed": 0, "played": 0, "total": 0}
            is_used = item.get("used", False)
            if is_used:
                stats["played_count"] += 1
                stats["by_category"][cat]["played"] += 1
            else:
                stats["unplayed_count"] += 1
                stats["by_category"][cat]["unplayed"] += 1
            stats["by_category"][cat]["total"] += 1

        return stats

    def select_and_consume_topic(self) -> str:
        """
        Picks the highest clickability unplayed topic, marks it as used (so it NEVER repeats),
        and immediately auto-replenishes 1 brand-new topic driven by channel analytics.
        Returns the chosen question string.
        """
        unplayed = [c for c in self.pool if not c.get("used", False)]
        if not unplayed:
            logger.warning("[TopicPool] All pool topics consumed! Replenishing from backup bank...")
            self.replenish_pool()
            unplayed = [c for c in self.pool if not c.get("used", False)]

        # Sort unplayed candidates by clickability score descending
        unplayed.sort(key=lambda c: c.get("clickability_score", 9.0), reverse=True)
        chosen = unplayed[0]

        # Mark as used in pool
        for item in self.pool:
            if item.get("topic") == chosen.get("topic"):
                item["used"] = True
                item["date_used"] = datetime.now(timezone.utc).isoformat()
                break

        # Auto-replenish 1 brand-new topic driven by channel analytics & audience performance
        self.replenish_pool(consumed_topic=chosen)

        # Save to disk
        self._save(self.pool)
        logger.info(f"[TopicPool] Selected & consumed topic: '{chosen['topic']}' ({chosen.get('category', 'Science')})")
        return chosen["topic"]

    def replenish_pool(self, consumed_topic: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
        """
        Replenishes the topic pool with a brand-new high-performing topic based on
        channel audience analytics. Ensures the active pool stays at 10.
        """
        existing_topics = self.get_existing_normalized_topics()

        # 1. Analytics-driven replenishment
        try:
            from modules.analytics_engine import analytics_engine
            new_candidate = analytics_engine.generate_similar_candidate(
                category=None,
                existing_topics=existing_topics,
                consumed_topic=consumed_topic,
            )
            if new_candidate:
                self.pool.append(new_candidate)
                self._save(self.pool)
                logger.info(f"[TopicPool] Analytics-replenished topic: '{new_candidate['topic']}' ({new_candidate.get('category')})")
                return new_candidate
        except Exception as e:
            logger.warning(f"[TopicPool] Analytics replenishment skipped ({e}); using backup bank.")

        # 2. Curated backup bank fallback
        return self._replenish_from_backup_bank(existing_topics)

    def _replenish_from_backup_bank(self, existing_topics: Set[str]) -> Optional[Dict[str, Any]]:
        """Backup bank ensuring 100% deduplication and instant fallback."""
        ELITE_BACKUPS = [
            ("Why do popcorn kernels go POP?", "Everyday Science", 9.8, "Trapped steam inside the hard corn shell bursting open into fluffy white clouds"),
            ("Why can birds sleep on tree branches without falling?", "Animals & Creatures", 9.7, "Special tendons in bird feet that automatically lock tight when their knees bend"),
            ("Why does our voice sound funny when we hear a recording?", "Human Body", 9.6, "Hearing ourselves through vibrating jaw bones versus through air in our ears"),
            ("Why do stars twinkle at night but planets shine steady?", "Weather & Sky", 9.8, "Starlight dancing through moving layers of Earth's atmosphere"),
            ("Why do onions make us cry when we chop them?", "Everyday Science", 9.7, "A tiny harmless sulfur mist that tickles our eyes and makes tear drops"),
            ("Why does a compass needle always point North?", "Nature & Earth", 9.7, "Earth's giant invisible magnetic core pulling the tiny magnetized needle"),
            ("Why do chameleons change their skin colors?", "Animals & Creatures", 9.8, "Microscopic light-reflecting crystals shifting with their mood and temperature"),
            ("Why do we sneeze when stepping into bright sunshine?", "Human Body", 9.6, "The optic nerve crossing wires with the sneeze nerve in our brain"),
            ("Why does the moon appear to follow our car?", "Weather & Sky", 9.8, "The moon is so far away that our driving angle barely changes"),
            ("Why do cuts form a crusty scab to heal?", "Human Body", 9.7, "Tiny blood platelets weaving a protective bandage while skin heals underneath"),
            ("Why do honeybees do a waggle dance?", "Animals & Creatures", 9.7, "A dancing map showing sisters the exact angle and distance to sweet flower nectar"),
            ("Why do shadows get super long right before sunset?", "Weather & Sky", 9.6, "Low sunlight hitting objects at an angle stretching silhouettes across the ground"),
            ("Why does bread get hard when stale but cookies get soft?", "Everyday Science", 9.5, "Bread loses moisture to the dry air while cookie sugar pulls moisture in"),
            ("Why do woodpeckers not get headaches when pecking trees?", "Animals & Creatures", 9.7, "A sponge-like skull bone and long tongue wrapped around the brain cushion the shocks"),
            ("Why does wool keep us warm even when it gets wet?", "Everyday Science", 9.6, "Crimped wool fibers trapping millions of tiny pockets of warm air"),
        ]

        for topic, cat, score, hook in ELITE_BACKUPS:
            norm = _normalize(topic)
            if norm not in existing_topics:
                new_topic = {
                    "category": cat,
                    "topic": topic,
                    "clickability_score": score,
                    "curiosity_hook": hook,
                    "used": False,
                    "date_used": None,
                    "auto_replenished": True,
                    "source": "backup_bank",
                    "added_at": datetime.now(timezone.utc).isoformat(),
                }
                self.pool.append(new_topic)
                self._save(self.pool)
                logger.info(f"[TopicPool] Backup-replenished topic: '{topic}' ({cat})")
                return new_topic

        return None


# Global Topic Pool instance
topic_pool = TopicPoolManager()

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
