import time
import pathlib
import streamlit as st
from services import mock_service as api
from config import APP_NAME

BASE = pathlib.Path(__file__).resolve().parent.parent
ACCENT = {"general": ("#3B82F6", "#60A5FA"), "student": ("#22C55E", "#16A34A"),
          "teacher": ("#8B5CF6", "#6366F1"), "admin": ("#F59E0B", "#D97706")}

def load_css(role):
    a1, a2 = ACCENT[role]   
    css = (BASE / "assets" / "styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>:root{{--accent:{a1};--accent2:{a2};}}\n{css}</style>", unsafe_allow_html=True)

def brand(subtitle):
    st.markdown(f'<div class="brand"><div class="logo">🎓</div><div class="name">{APP_NAME}</div>'
                f'<div class="sub">{subtitle}</div></div>', unsafe_allow_html=True)

def sidebar(role, subtitle, items):
    """items = [(label, emoji)]. Returns the active page label."""
    key = f"{role}_page"
    st.session_state.setdefault(key, items[0][0])
    with st.sidebar:
        brand(subtitle)
        for label, icon in items:
            active = st.session_state[key] == label
            if st.button(f"{icon}  {label}", key=f"nav_{role}_{label}", type="primary" if active else "secondary"):
                st.session_state[key] = label
                st.rerun()
    return st.session_state[key]

def goto(role, label):
    st.session_state[f"{role}_page"] = label
    st.rerun()

def flash():
    msg = st.session_state.pop("_flash", None)
    if msg:
        st.success(msg)

def stat(icon, label, value, tone="p"):
    return (f'<div class="stat"><div class="stat-ico {tone}">{icon}</div>'
            f'<div><div class="stat-l">{label}</div><div class="stat-v">{value}</div></div></div>')

def stats_row(items):
    for col, it in zip(st.columns(len(items)), items):
        col.markdown(stat(*it), unsafe_allow_html=True)

def card(title, body):
    st.markdown(f'<div class="card"><h4>{title}</h4><p>{body}</p></div>', unsafe_allow_html=True)

def pill(text, kind="ok"):
    return f'<span class="pill {kind}">{text}</span>'

def page_header(title, sub=""):
    st.markdown(f'<div class="page-title">{title}</div><div class="page-sub">{sub}</div>', unsafe_allow_html=True)

def topbar(name, line, initials):
    st.markdown(f'<div class="topbar"><div class="who" style="text-align:right"><b>Hi, {name}!</b><div>{line}</div></div>'
                f'<div class="avatar">{initials}</div></div>', unsafe_allow_html=True)

def _stream(text):
    for w in text.split(" "):
        yield w + " "
        time.sleep(0.015)

def render_history(msgs):
    for m in msgs:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])

def ask(msgs, question, role, ctx=""):
    msgs.append({"role": "user", "content": question})
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.spinner("Typing..."):
            ans = api.general_answer(question) if role == "general" else api.role_answer(role, question, ctx)
        st.write_stream(_stream(ans))
    msgs.append({"role": "assistant", "content": ans})

def chat_area(key, role, ctx, placeholder, empty_html, clicked=None, caption=None, height=540):
    """Big chat box used by every interface. `clicked` is a question chosen from the side panel."""
    msgs = st.session_state.setdefault(key, [])
    box = st.container(height=height, border=True)
    typed = st.chat_input(placeholder)
    if caption:
        st.caption(caption)
    question = typed or clicked
    with box:
        if not msgs and not question:
            st.markdown(empty_html, unsafe_allow_html=True)
        render_history(msgs)
        if question:
            ask(msgs, question, role, ctx)

def password_form(email, key="pw"):
    with st.form(key, clear_on_submit=True):
        cur = st.text_input("Current password", type="password")
        new = st.text_input("New password", type="password")
        conf = st.text_input("Confirm new password", type="password")
        if st.form_submit_button("Change password", type="primary"):
            if not (cur and new and conf):
                st.warning("Fill in all three fields.")
            elif new != conf:
                st.error("The new passwords do not match.")
            else:
                ok, msg = api.change_password(email, cur, new)
                (st.success if ok else st.error)(msg)
