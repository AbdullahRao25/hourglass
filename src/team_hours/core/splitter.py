"""Splitting messages into one block of fields per submission.

A new block starts at each Name field, when a field repeats, or when a
different person's chat message starts. A Name that comes after other
fields of the same submission (no blank line between) joins that block.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Mapping

from .chat import Message
from .fields import FieldHit, LineParse, parse_line
from .models import Field

FIGURE_FIELDS = (Field.WORKING_DAYS, Field.PAID_LEAVE, Field.OVERTIME, Field.TOTAL)


@dataclass
class Block:
    position: int
    sender: str | None
    timestamp: datetime | None
    message_index: int
    hits: dict[Field, FieldHit] = field(default_factory=dict)
    unknown: list[tuple[str, str]] = field(default_factory=list)
    comments: list[str] = field(default_factory=list)
    lines: list[str] = field(default_factory=list)

    @property
    def has_figures(self) -> bool:
        return any(f in self.hits for f in FIGURE_FIELDS)


def _continue_values(lines: list[str], parsed: list[LineParse]) -> set[int]:
    """'Name:' on one line and 'Salman' on the next: join them."""
    consumed: set[int] = set()
    for i, lp in enumerate(parsed):
        if i in consumed or not lp.hits or lp.hits[-1].value:
            continue
        j = i + 1
        if j < len(lines) and lines[j].strip():
            nxt = parsed[j]
            if not nxt.hits and not nxt.unknown and nxt.comment is None:
                lp.hits[-1].value = lines[j].strip()
                consumed.add(j)
    return consumed


def _new_block_needed(cur: Block | None, hit: FieldHit, msg: Message, gap: bool) -> bool:
    if cur is None:
        return True
    same_message = cur.message_index == msg.index
    if hit.field is Field.NAME:
        return not (Field.NAME not in cur.hits and same_message and not gap)
    if hit.field in cur.hits:
        return True
    if not same_message and msg.sender != cur.sender:
        return True
    return False


def split_blocks(
    messages: list[Message], learned: Mapping[str, Field] | None = None
) -> tuple[list[Block], list[str]]:
    """Return (blocks with figures, text of blocks that had none)."""
    blocks: list[Block] = []
    cur: Block | None = None
    for msg in messages:
        parsed = [parse_line(line, learned) for line in msg.lines]
        consumed = _continue_values(msg.lines, parsed)
        gap = True
        for i, (line, lp) in enumerate(zip(msg.lines, parsed)):
            if not line.strip():
                gap = True
                continue
            if i in consumed:
                if cur is not None:
                    cur.lines.append(line)
                continue
            for hit in lp.hits:
                if _new_block_needed(cur, hit, msg, gap):
                    cur = Block(len(blocks), msg.sender, msg.timestamp, msg.index)
                    blocks.append(cur)
                cur.hits[hit.field] = hit
                gap = False
            belongs = cur is not None and (
                cur.message_index == msg.index or (msg.sender is not None and cur.sender == msg.sender)
            )
            if belongs:
                cur.lines.append(line)
                cur.unknown.extend(lp.unknown)
                if lp.comment:
                    cur.comments.append(lp.comment)
            gap = False

    kept = [b for b in blocks if b.has_figures]
    ignored = ["\n".join(b.lines) for b in blocks if not b.has_figures]
    for i, b in enumerate(kept):
        b.position = i
    return kept, ignored
