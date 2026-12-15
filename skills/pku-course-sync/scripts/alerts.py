"""Delivery-aware Bark alerts. Lecture descriptions and secrets stay local."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from state import State
from teaching import CachePolicy, Message, SyncError, query_messages, run_cli

WINDOWS = (1, 3, 24, 72)


def bark_key() -> str:
    """Return the local device key without writing it to a command line or log."""
    value = os.environ.get("BARK_DEVICE_KEY") or run_cli("config", "bark.token")
    key = value.strip()
    if not key or key == "<not set>":
        return ""
    if not re.fullmatch(r"[\w-]{5,128}", key, re.ASCII):
        raise SyncError("Bark 配置应为设备密钥，请在本机执行 pku3b bark init")
    return key


def send_bark(key: str, body: str) -> None:
    """Send one bounded notification over HTTPS, without redirecting secrets.

    Args:
        key: Bark device key in memory.
        body: Compact alert titles, optionally with deadlines.

    Returns:
        None. Raises SyncError unless Bark confirms acceptance.
    """
    payload = json.dumps({
        "device_key": key,
        "title": "北大教学网",
        "body": body,
        "group": "PKU",
    }, ensure_ascii=False).encode()
    connection = http.client.HTTPSConnection("api.day.app", timeout=20)
    try:
        connection.request(
            "POST",
            "/push",
            body=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
        )
        response = connection.getresponse()
        data = json.loads(response.read(65536))
        if response.status != 200 or not isinstance(data, dict) or data.get("code") != 200:
            raise SyncError("Bark 未确认接收，通知保留至下次检查")
    except (OSError, ValueError, http.client.HTTPException):
        raise SyncError("Bark 连接或响应异常，通知保留至下次检查") from None
    finally:
        connection.close()


@dataclass(frozen=True)
class Event:
    """One pending transition and the value to checkpoint on delivery."""

    key: str
    revision: str
    line: str


def revision(message: Message) -> str:
    """Return a compact revision independent of the changing countdown.

    Args:
        message: A notice or pending assignment.

    Returns:
        Fingerprint of the visible title and due time.
    """
    stamp = f"{message.label}|{message.due or message.status}"
    return hashlib.sha256(stamp.encode()).hexdigest()


def deadline_event(task: Message, now: datetime, sent: dict[str, str]) -> Event | None:
    """Select only the most urgent unreported window after sleep or downtime.

    Args:
        task: Pending assignment.
        now: Current time with timezone.
        sent: Last delivered revision per event.

    Returns:
        A reminder for the current window, or None.
    """
    if not task.due or task.due <= now:
        return None
    remaining = (task.due - now).total_seconds()
    window = next((hours for hours in WINDOWS if remaining <= hours * 3600), None)
    if window is None:
        return None
    key = f"deadline:{task.key}:{window}"
    stamp = task.due.isoformat()
    if sent.get(key) == stamp:
        return None
    return Event(key, stamp, f"即将截止 {task.due:%m-%d %H:%M} · {task.label[:120]}")


def pending_events(
    notices: list[Message],
    tasks: list[Message],
    state: State,
) -> list[Event]:
    """Compare the current snapshot with successful deliveries.

    Args:
        notices: Parsed notices from this term.
        tasks: Outstanding assignments.
        state: Private journal. First observation establishes a silent baseline.

    Returns:
        New or changed titles and actionable deadlines, without old notices.
    """
    first = "sent" not in state.data
    sent = state.data.setdefault("sent", {})
    events: list[Event] = []
    now = datetime.now(UTC)
    for kind, messages in (("公告", notices), ("作业", tasks)):
        for message in messages:
            key = f"{kind}:{message.key}"
            stamp = revision(message)
            deadline = deadline_event(message, now, sent) if kind == "作业" else None
            if first:
                sent[key] = stamp
            elif sent.get(key) != stamp:
                prefix = "更新" if key in sent else "新增"
                when = f" · 截止 {message.due:%m-%d %H:%M}" if message.due else ""
                if message.status == "due":
                    when = " · 已过期"
                elif message.status:
                    when = when or f" · {message.status[:40]}"
                events.append(Event(key, stamp, f"{prefix}{kind} · {message.label[:120]}{when}"))
                if deadline:
                    # A new assignment message already includes the imminent due time.
                    events.append(Event(deadline.key, deadline.revision, ""))
                continue
            if deadline:
                events.append(deadline)
    return events


def check_alerts(
    state: State,
    apply: bool,
    cache_policy: CachePolicy | None = None,
) -> dict[str, Any]:
    """Check announcements and deadlines, acknowledging only delivered events.

    Args:
        state: Locked alert journal, or in-memory preview.
        apply: Enable baseline storage and Bark delivery.
        cache_policy: Override the default refresh for previews or cache use for delivery.

    Returns:
        Counts and readiness. A preview also shows pending messages.
    """
    # Existing hourly jobs use "alerts --apply" without an explicit policy.
    if cache_policy is None:
        cache_policy = CachePolicy.PREFER_CACHE if apply else CachePolicy.REFRESH

    notices, tasks = query_messages(cache_policy)
    first = "sent" not in state.data
    events = pending_events(notices, tasks, state)
    lines = [event.line for event in events if event.line]
    key = bark_key()
    report: dict[str, Any] = {
        "cache_policy": cache_policy.value,
        "announcements": len(notices),
        "unfinished": len(tasks),
        "without_deadline": sum(task.status == "无截止时间" for task in tasks),
        "unparsed_deadlines": sum(
            task.due is None and task.status not in {"无截止时间", "due"} for task in tasks
        ),
        "baseline": first,
        "bark_configured": bool(key),
        "pending": len(lines),
        "sent": 0,
    }
    if not apply:
        report["preview"] = lines
        report["assignments"] = [
            {"title": task.label, "deadline": task.due.isoformat() if task.due else task.status}
            for task in tasks
        ]
        return report

    if first:
        state.save()
    if not key:
        report["action"] = "请在本机终端运行 pku3b bark init 配置 Bark 设备密钥"
        return report

    # Group closely related events in bounded batches, including zero-text acknowledgments.
    batch: list[Event] = []
    for event in events:
        if event.line and sum(bool(item.line) for item in batch) >= 5:
            report["sent"] += deliver(key, batch, state)
            batch = []
        batch.append(event)
    if batch:
        report["sent"] += deliver(key, batch, state)
    return report


def deliver(key: str, events: list[Event], state: State) -> int:
    """Send a batch, then checkpoint its revisions.

    Args:
        key: Bark device key.
        events: Pending events grouped into one request.
        state: Locked journal.

    Returns:
        Number of notification lines accepted by Bark.
    """
    lines = [event.line for event in events if event.line]
    send_bark(key, "\n".join(lines))
    state.data["sent"].update({event.key: event.revision for event in events})
    state.save()
    return len(lines)
