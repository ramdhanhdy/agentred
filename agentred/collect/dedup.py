"""Merge listings of the same job.

Job boards often list one job once per country. Each listing has its own
address, so each gets its own job ID, and one opening would count several times.
"""

from __future__ import annotations

import re

from agentred.schemas import JobPost

MIN_TEXT = 200  # shorter descriptions are too generic to identify a job
MIN_TITLE_OVERLAP = 0.5


def _normalize(text: str) -> str:
    return " ".join(text.lower().split())


def _similar_titles(a: str, b: str) -> bool:
    """Share at least half of the shorter title's words.

    Copies often differ by country or punctuation. Different jobs at one company
    can open with the same company introduction, so matching text is not enough.
    """
    words_a, words_b = (set(re.findall(r"\w+", t.lower())) for t in (a, b))
    if not words_a or not words_b:
        return False
    return len(words_a & words_b) / min(len(words_a), len(words_b)) >= MIN_TITLE_OVERLAP


def merge_copies(posts: list[JobPost]) -> list[JobPost]:
    """Keep one post per job: same company, same saved text, similar title.

    The first listing is kept. It records the IDs of its copies and every
    location they were open to. The input posts are not changed.
    """
    kept: list[JobPost] = []
    by_text: dict[tuple[str, str], list[JobPost]] = {}

    for post in posts:
        company, text = _normalize(post.company), _normalize(post.description)
        if not company or len(text) < MIN_TEXT:
            kept.append(post)
            continue

        group = by_text.setdefault((company, text), [])
        original = next((p for p in group if _similar_titles(p.title, post.title)), None)
        if original is None:
            original = post.model_copy(deep=True)
            group.append(original)
            kept.append(original)
        else:
            original.copy_ids.append(post.job_id)
            original.locations.extend(
                place for place in post.locations if place not in original.locations
            )

    return kept
