from __future__ import annotations

import math
import re
from collections import Counter
from typing import List, Optional, Tuple

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.memory import MemoryEntry

STOP_WORDS = {
    "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "it", "this", "that", "as", "we", "you", "they", "our", "your", "their",
}


def _tokenize(text: str) -> List[str]:
    words = re.findall(r"[a-zA-Z0-9_]{2,}", text.lower())
    return [w for w in words if w not in STOP_WORDS]


def _cosine_similarity(counter_a: Counter[str], counter_b: Counter[str]) -> float:
    if not counter_a or not counter_b:
        return 0.0
    common = set(counter_a.keys()) & set(counter_b.keys())
    if not common:
        return 0.0
    dot = sum(counter_a[w] * counter_b[w] for w in common)
    norm_a = math.sqrt(sum(v * v for v in counter_a.values()))
    norm_b = math.sqrt(sum(v * v for v in counter_b.values()))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


async def retrieve_relevant_memories(
    db: AsyncSession,
    user_id: str,
    query: str,
    project_id: Optional[str] = None,
    agent_id: Optional[str] = None,
    task_id: Optional[str] = None,
    limit: int = 5,
) -> List[Tuple[MemoryEntry, float]]:
    """Retrieve scoped persistent memories ranked by token cosine similarity.

    Enforces strict user/project/agent isolation. Works locally on SQLite with zero external
    dependencies; swap similarity ranking for pgvector `<=>` operator when Postgres is active.
    """
    scope_filters = []
    if project_id:
        scope_filters.append((MemoryEntry.scope == "project") & (MemoryEntry.project_id == project_id))
    else:
        scope_filters.append(MemoryEntry.scope == "project")
    if agent_id:
        scope_filters.append((MemoryEntry.scope == "agent") & (MemoryEntry.agent_id == agent_id))
    if task_id:
        scope_filters.append((MemoryEntry.scope == "task") & (MemoryEntry.task_id == task_id))

    stmt = (
        select(MemoryEntry)
        .where(MemoryEntry.user_id == user_id, or_(*scope_filters))
        .order_by(MemoryEntry.updated_at.desc())
        .limit(120)
    )
    entries = list((await db.execute(stmt)).scalars().all())
    if not entries:
        return []

    q_vec = Counter(_tokenize(query))
    scored: List[Tuple[MemoryEntry, float]] = []
    for entry in entries:
        doc_text = f"{entry.title} {' '.join(entry.tags or [])} {entry.content}"
        sim = _cosine_similarity(q_vec, Counter(_tokenize(doc_text)))
        if sim > 0.05:
            scored.append((entry, round(sim, 4)))

    scored.sort(key=lambda pair: pair[1], reverse=True)
    top = scored[:limit]
    for entry, _ in top:
        entry.access_count += 1
    if top:
        await db.commit()
    return top


def format_memories_for_prompt(memories: List[Tuple[MemoryEntry, float]]) -> str:
    if not memories:
        return ""
    lines = ["Relevant persistent memories (verify against current task evidence):"]
    for entry, score in memories:
        lines.append(f"- [{entry.scope.upper()} | match {score:.2f}] **{entry.title}**: {entry.content[:500]}")
    return "\n".join(lines)
