import html
from datetime import datetime

import streamlit as st

from utils import auth, messages, storage

user = auth.require_role()
me = user["user_id"]

st.title("Messages")
st.caption("Send a message to one person, several people, or everyone. They get a pop-up "
           "in the app and a text message on their registered phone saying who it is from.")

STATE = "msg_open"            # which conversation is open
COMPOSE = "msg_compose"


def _when(ts: str) -> str:
    try:
        dt = datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return str(ts)
    today = storage.now().date()
    if dt.date() == today:
        return dt.strftime("%I:%M %p").lstrip("0")
    if (today - dt.date()).days < 7:
        return dt.strftime("%a %I:%M %p").replace(" 0", " ")
    return dt.strftime("%d %b %Y")


def _initials(name: str) -> str:
    parts = [p for p in str(name).split() if p]
    return ("".join(p[0] for p in parts[:2]) or "?").upper()


users = storage.read_table("users")
people = users[(users["active"].str.lower() == "yes") & (users["user_id"] != me)].sort_values("full_name")
names = {u["user_id"]: u["full_name"] for u in people.to_dict("records")}
roles = {u["user_id"]: u["role"] for u in people.to_dict("records")}

convs = messages.conversations(me)
if STATE not in st.session_state:
    st.session_state[STATE] = convs[0]["key"] if convs else None
    st.session_state[COMPOSE] = not convs

left, right = st.columns([1, 2.2], gap="large")

# ---------------- conversation list ----------------
with left:
    with st.container(key="msg_list"):
        if st.button("New message", key="msg_new", type="primary", icon=":material/edit_square:",
                     width="stretch"):
            st.session_state[COMPOSE] = True
            st.rerun()
        if not convs:
            st.caption("No conversations yet.")
        for c in convs:
            label = c["name"] + (f"  ·  {c['unread']} new" if c["unread"] else "")
            active = c["key"] == st.session_state.get(STATE) and not st.session_state.get(COMPOSE)
            icon = ":material/campaign:" if c["key"] == messages.EVERYONE else ":material/person:"
            if st.button(label, key=f"msg_conv_{c['key']}", icon=icon, width="stretch",
                         type="primary" if active else "secondary",
                         help=f"{_when(c['last_at'])}: {c['last_body'][:80]}"):
                st.session_state[STATE] = c["key"]
                st.session_state[COMPOSE] = False
                st.rerun()

# ---------------- compose ----------------
with right:
    if st.session_state.get(COMPOSE):
        with st.container(border=True, key="msg_compose_box"):
            st.subheader("New message")
            options = [messages.EVERYONE, *names]

            def _send_new():
                to = st.session_state.get("msg_to", [])
                try:
                    n = messages.send(user, to, st.session_state.get("msg_body", ""))
                except (ValueError, storage.StorageError) as e:
                    st.session_state["msg_error"] = str(e)
                    return
                # Sent: empty the boxes straight away and open the conversation.
                st.session_state["msg_body"] = ""
                st.session_state["msg_to"] = []
                st.session_state[COMPOSE] = False
                st.session_state[STATE] = messages.EVERYONE if messages.EVERYONE in to else to[0]
                st.session_state["msg_sent"] = (
                    "Message sent to everyone, with a text to each phone." if messages.EVERYONE in to
                    else f"Message sent to {n} person{'s' if n != 1 else ''}, with a text to their phone."
                )

            with st.form("msg_compose_form"):
                st.multiselect(
                    "To", options, key="msg_to",
                    format_func=lambda u: "Everyone (all staff)" if u == messages.EVERYONE
                    else f"{names.get(u, u)} · {roles.get(u, '')}",
                    placeholder="Choose Everyone, or one or more people",
                )
                st.text_area("Message", height=140, max_chars=messages.MAX_LENGTH, key="msg_body",
                             placeholder="Write your message...")
                st.form_submit_button("Send message", type="primary", icon=":material/send:",
                                      on_click=_send_new)
            if st.session_state.get("msg_error"):
                st.error(st.session_state.pop("msg_error"))
    else:
        key = st.session_state.get(STATE)

        @st.fragment(run_every=8)
        def show_thread():
            if not key:
                st.info("Choose a conversation, or press New message.")
                return
            title = "Everyone" if key == messages.EVERYONE else names.get(key, "Former staff member")
            sub = ("Messages to all staff" if key == messages.EVERYONE else roles.get(key, ""))
            st.markdown(
                f"<div class='gt-thread-head'><span class='gt-avatar'>"
                f"{'ALL' if key == messages.EVERYONE else html.escape(_initials(title))}</span>"
                f"<div><div class='gt-thread-name'>{html.escape(title)}</div>"
                f"<div class='gt-thread-sub'>{html.escape(sub)}</div></div></div>",
                unsafe_allow_html=True,
            )
            th = messages.thread(me, key)
            with st.container(height=440, key="msg_thread", border=True):
                if th.empty:
                    st.caption("No messages yet. Say hello.")
                bubbles = []
                for m in th.to_dict("records"):
                    mine = m["sender_id"] == me
                    who = "" if mine or key != messages.EVERYONE else (
                        f"<div class='gt-bubble-who'>{html.escape(m['sender_name'])}</div>")
                    body = html.escape(m["body"]).replace("\n", "<br>")
                    bubbles.append(
                        f"<div class='gt-bubble-row {'mine' if mine else 'theirs'}'>"
                        f"<div class='gt-bubble'>{who}{body}"
                        f"<div class='gt-bubble-time'>{_when(m['sent_at'])}</div></div></div>"
                    )
                if bubbles:
                    st.markdown("".join(bubbles), unsafe_allow_html=True)
            unread_ids = th[(th["sender_id"] != me)]["msg_id"].tolist()
            try:
                messages.mark_read(me, unread_ids)
            except storage.StorageError:
                pass

        show_thread()

        if key and (key == messages.EVERYONE or key in names):
            def _send_reply():
                try:
                    messages.send(user, [key], st.session_state.get("msg_reply_text", ""))
                except (ValueError, storage.StorageError) as e:
                    st.session_state["msg_error"] = str(e)
                    return
                st.session_state["msg_reply_text"] = ""      # empty the box once it is sent

            with st.form("msg_reply_form", border=False):
                c1, c2 = st.columns([5, 1], vertical_alignment="bottom")
                c1.text_input("Reply", placeholder="Write a reply...", label_visibility="collapsed",
                              key="msg_reply_text", max_chars=messages.MAX_LENGTH)
                c2.form_submit_button("Send", type="primary", icon=":material/send:",
                                      width="stretch", on_click=_send_reply)
            if st.session_state.get("msg_error"):
                st.error(st.session_state.pop("msg_error"))

sent = st.session_state.pop("msg_sent", None)
if sent:
    st.toast(sent, icon=":material/send:")
