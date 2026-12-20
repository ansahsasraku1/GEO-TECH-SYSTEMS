"""Staff messaging: send to one person, several people, or everyone.

A message to everyone is stored once with recipient_id "ALL"; a message to several
people is stored once per person, so each conversation stays private.
"""
from __future__ import annotations

import threading

import pandas as pd

import config
from utils import activity, storage

EVERYONE = "ALL"
MAX_LENGTH = 2000

# Every app message is also texted to the recipients' registered phones.
SMS_ALERTS = getattr(config, "STAFF_MESSAGE_SMS_ALERTS", True)
SMS_IN_BACKGROUND = True        # tests switch this off
SMS_MAX_CHARS = 306             # two SMS parts; longer messages are shortened


def sms_alert_text(sender_name: str, to_everyone: bool, body: str) -> str:
    """'GEO-TECH: Kofi Mensah (to all staff): Delivery at 10:00' — shortened to two parts."""
    who = f"{sender_name or 'A colleague'}{' (to all staff)' if to_everyone else ''}"
    head = f"GEO-TECH message from {who}: "
    text = " ".join(str(body).split())
    if len(head) + len(text) > SMS_MAX_CHARS:
        tail = "... Read the rest in the app."
        text = text[: max(SMS_MAX_CHARS - len(head) - len(tail), 20)].rstrip() + tail
    return head + text


def sms_recipients(sender: dict, recipient_ids: list) -> list:
    """[(phone, user_id)] of the people who should get a text: active accounts with a
    valid registered phone, never the sender."""
    from reminders import normalize_gh_phone

    users = storage.read_table("users")
    users = users[(users["active"].str.lower() == "yes") & (users["user_id"] != sender.get("user_id"))]
    if EVERYONE not in recipient_ids:
        users = users[users["user_id"].isin(recipient_ids)]
    out, seen = [], set()
    for u in users.to_dict("records"):
        phone = normalize_gh_phone(u.get("phone", ""))
        if phone and phone not in seen:
            seen.add(phone)
            out.append((phone, u["user_id"]))
    return out


def _deliver_sms(sender: dict, to_everyone: bool, body: str, targets: list) -> None:
    """Send the alerts and note the outcome in the activity log (never raises)."""
    try:
        from reminders import send_sms_many

        text = sms_alert_text(sender.get("full_name", ""), to_everyone, body)
        ok, info = send_sms_many([(phone, text) for phone, _ in targets])
        activity.record(
            "Staff messages", "Texted message alert" if ok else "Message alert failed",
            f"{len(targets)} phone(s){' (everyone)' if to_everyone else ''}: {info}",
            table="messages", actor=sender,
        )
    except Exception:
        pass


def alert_by_sms(sender: dict, recipient_ids: list, body: str) -> int:
    """Text the message to the recipients' phones. Returns how many phones will get it."""
    if not SMS_ALERTS:
        return 0
    try:
        targets = sms_recipients(sender, recipient_ids)
    except storage.StorageError:
        return 0
    if not targets:
        return 0
    args = (dict(sender), EVERYONE in recipient_ids, body, targets)
    if SMS_IN_BACKGROUND:
        threading.Thread(target=_deliver_sms, args=args, daemon=True).start()
    else:
        _deliver_sms(*args)
    return len(targets)


def _all() -> pd.DataFrame:
    return storage.read_table("messages")


def _read_ids(user_id: str) -> set:
    reads = storage.read_table("message_reads")
    return set(reads[reads["user_id"] == user_id]["msg_id"])


def send(sender: dict, recipient_ids: list, body: str, *, sms: bool = True) -> int:
    """Send ``body`` to each recipient (a user_id or EVERYONE). Returns messages created.
    Each recipient also gets an SMS alert on their registered phone (``sms=False`` to skip)."""
    body = (body or "").strip()
    if not body:
        raise ValueError("Type a message first.")
    if len(body) > MAX_LENGTH:
        raise ValueError(f"Messages can be at most {MAX_LENGTH} characters.")
    recipients = list(dict.fromkeys(recipient_ids or []))
    if not recipients:
        raise ValueError("Choose who the message is for.")
    users = storage.read_table("users")
    active = users[users["active"].str.lower() == "yes"].set_index("user_id")["full_name"].to_dict()
    if EVERYONE in recipients:
        recipients = [EVERYONE]
    for rid in recipients:
        if rid != EVERYONE and rid not in active:
            raise ValueError("One of the chosen people no longer has an active account.")
        if rid == sender.get("user_id"):
            raise ValueError("You cannot send a message to yourself.")
    now = storage.now_str()
    with activity.acting_as(sender):
        for rid in recipients:
            storage.append_row("messages", {
                "sent_at": now,
                "sender_id": sender.get("user_id", ""),
                "sender_name": sender.get("full_name", ""),
                "recipient_id": rid,
                "recipient_name": "Everyone" if rid == EVERYONE else active.get(rid, rid),
                "body": body,
            })
    if sms:
        alert_by_sms(sender, recipients, body)
    return len(recipients)


def visible_to(user_id: str, msgs: pd.DataFrame | None = None) -> pd.DataFrame:
    """Messages this person sent or received, oldest first."""
    msgs = _all() if msgs is None else msgs
    mine = msgs[(msgs["recipient_id"].isin([user_id, EVERYONE])) | (msgs["sender_id"] == user_id)]
    return mine.sort_values(["sent_at", "msg_id"])


def unread(user_id: str) -> pd.DataFrame:
    """Messages to this person (or to everyone) from someone else, not yet read."""
    msgs = _all()
    if msgs.empty:
        return msgs
    incoming = msgs[msgs["recipient_id"].isin([user_id, EVERYONE]) & (msgs["sender_id"] != user_id)]
    read = _read_ids(user_id)
    return incoming[~incoming["msg_id"].isin(read)].sort_values(["sent_at", "msg_id"])


def unread_count(user_id: str) -> int:
    try:
        return len(unread(user_id))
    except storage.StorageError:
        return 0


def mark_read(user_id: str, msg_ids) -> int:
    msg_ids = [m for m in dict.fromkeys(msg_ids) if m]
    if not msg_ids:
        return 0
    already = _read_ids(user_id)
    now = storage.now_str()
    n = 0
    for mid in msg_ids:
        if mid not in already:
            storage.append_row("message_reads", {"msg_id": mid, "user_id": user_id, "read_at": now})
            n += 1
    return n


def conversations(user_id: str) -> list:
    """[{key, name, last_at, last_body, unread}] newest first. key is EVERYONE or a user_id."""
    msgs = visible_to(user_id)
    read = _read_ids(user_id)
    users = storage.read_table("users").set_index("user_id")["full_name"].to_dict()
    convs = {}
    for m in msgs.to_dict("records"):
        if m["recipient_id"] == EVERYONE:
            key = EVERYONE
        elif m["sender_id"] == user_id:
            key = m["recipient_id"]
        else:
            key = m["sender_id"]
        c = convs.setdefault(key, {
            "key": key,
            "name": "Everyone" if key == EVERYONE else users.get(key, m.get("sender_name") or key),
            "last_at": "", "last_body": "", "unread": 0,
        })
        c["last_at"], c["last_body"] = m["sent_at"], m["body"]
        if m["sender_id"] != user_id and m["msg_id"] not in read:
            c["unread"] += 1
    return sorted(convs.values(), key=lambda c: c["last_at"], reverse=True)


def thread(user_id: str, key: str) -> pd.DataFrame:
    msgs = visible_to(user_id)
    if key == EVERYONE:
        return msgs[msgs["recipient_id"] == EVERYONE]
    return msgs[((msgs["sender_id"] == user_id) & (msgs["recipient_id"] == key))
                | ((msgs["sender_id"] == key) & (msgs["recipient_id"] == user_id))]
