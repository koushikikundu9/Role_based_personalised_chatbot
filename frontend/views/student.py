from datetime import date

import streamlit as st
from components import ui
from config import DEPARTMENTS, SECTIONS
from services import mock_service as api

ITEMS = [("Assistant", "💬"), ("Study Materials", "📖"), ("Quizzes", "🏆"), ("My History", "🕘"), ("Profile", "👤")]

def render():
    u = st.session_state["user"]
    page = ui.sidebar("student", "Student Portal", ITEMS)
    ui.topbar(u["name"], f"B.Tech {u['dept']} - Year {u['year']} - Sem {u['sem']} - Sec {u['section']}", u["initials"])
    ctx = {
        "department": u["dept"],
        "semester": u["sem"],
        "admission_year": date.today().year - u["year"] + 1,
    }
    {"Assistant": home, "Study Materials": materials, "Quizzes": quizzes,
     "My History": history, "Profile": profile}[page](u, ctx)

def home(u, ctx):
    subs = api.subjects_for(u["dept"], u["sem"])
    prog = api.quiz_progress(u)
    chat_col, side_col = st.columns([2.6, 1], gap="large")
    clicked = None
    with side_col:
        with st.container(border=True):
            st.markdown(f"**Semester {u['sem']} subjects**")
            for i, s in enumerate(subs):
                if st.button(s, key=f"opt_sub{i}"):
                    clicked = f"Explain the key topics of {s}."
        with st.container(border=True):
            st.markdown("**Quiz progress**")
            c1, c2 = st.columns(2)
            c1.metric("Taken", prog["taken"])
            c2.metric("Remaining", prog["remaining"])
            st.progress(prog["taken"] / prog["available"] if prog["available"] else 0.0)
            if prog["available"] == 0:
                st.caption("No quizzes published for your section yet.")
            elif prog["avg"] is not None:
                st.caption(f"Average score: {prog['avg']}%")
            if st.button("Open quizzes", key="goq"):
                ui.goto("student", "Quizzes")
    with chat_col:
        ui.chat_area("s_chat", "student", ctx, "Ask about your subjects, notes or study material...",
                     '<div class="empty"><b>Ask me anything about your studies</b>Pick a subject on the right or type your question below.</div>',
                     clicked, "Answers use only the materials you are authorised to access.")

def materials(u, ctx):
    ui.page_header("Study materials", f"Uploaded by your teachers for Semester {u['sem']}, Section {u['section']}.")
    docs = api.materials_for_student(u)
    if not docs:
        st.info("No materials have been uploaded for your section yet.")
        return
    subjects = ["All subjects"] + sorted({d["subject"] for d in docs})
    pick = st.selectbox("Subject", subjects)
    for d in docs:
        if pick in ("All subjects", d["subject"]):
            st.markdown(f'<div class="card"><div class="doc-row" style="border:0;padding:0"><div><div class="doc-name">📄 {d["name"]}</div>'
                        f'<div class="doc-meta">{d["subject"]} | {d["teacher_name"]} | {d["uploaded"]}</div></div>{ui.pill("Authorised")}</div></div>',
                        unsafe_allow_html=True)

def quizzes(u, ctx):
    ui.page_header("Quizzes", "Quizzes published by your teachers for your section.")
    res = st.session_state.pop("s_result", None)
    if res:
        st.success(f"You scored {res[1]}/{res[2]} on {res[0]}.")
    active = st.session_state.get("s_active_quiz")
    if active:
        take_quiz(u, active)
        return
    items = api.quizzes_for_student(u)
    if not items:
        st.info("No quizzes are available for your section yet.")
    for q in items:
        status = ui.pill(f"Score {q['score']}/{q['total']}") if q["score"] is not None else ui.pill("Not attempted", "warn")
        with st.container(border=True):
            a, b = st.columns([4, 1])
            a.markdown(f'**{q["title"]}**  \n<span class="muted">{q["subject"]} | {q["teacher_name"]} | {q["n"]} questions</span> &nbsp; {status}', unsafe_allow_html=True)
            if b.button("Retake" if q["score"] is not None else "Start", key=f"sq_{q['id']}", type="primary"):
                st.session_state["s_active_quiz"] = q["id"]
                st.rerun()

def take_quiz(u, qid):
    qz = api.get_quiz_for_student(u, qid)
    if not qz:
        st.session_state.pop("s_active_quiz", None)
        st.error("This quiz is not available.")
        return
    ver = st.session_state.setdefault("s_ver", 0)
    st.markdown(f"### {qz['title']}")
    with st.form(f"take_{qid}_{ver}"):
        answers = [st.radio(f"{i+1}. {q['q']}", q["opts"], index=None, key=f"ta{qid}{ver}{i}") for i, q in enumerate(qz["questions"])]
        submitted = st.form_submit_button("Submit answers", type="primary")
    if submitted:
        if None in answers:
            st.warning("Please answer every question.")
        else:
            idx = [q["opts"].index(a) for q, a in zip(qz["questions"], answers)]
            score, total = api.submit_attempt(u, qid, idx)
            st.session_state.update(s_result=(qz["title"], score, total), s_ver=ver + 1)
            st.session_state.pop("s_active_quiz", None)
            st.rerun()
    if st.button("Back to quizzes"):
        st.session_state.pop("s_active_quiz", None)
        st.rerun()

def history(u, ctx):
    ui.page_header("My history", "Your private chat history for this session.")
    asked = [m for m in st.session_state.get("s_chat", []) if m["role"] == "user"]
    if not asked:
        st.info("No history yet. Ask a question in the Assistant.")
    for m in asked:
        ui.card("You asked", m["content"])

def profile(u, ctx):
    ui.page_header("Profile", "Your account and academic details.")
    ui.flash()
    with st.container(border=True):
        for k, v in [("Name", u["name"]), ("Email", u["email"]), ("Programme", "B.Tech"), ("Department", u["dept"]),
                     ("Year", u["year"]), ("Semester", u["sem"]), ("Section", u["section"])]:
            st.markdown(f"**{k}:** {v}")
    st.markdown("#### Update semester")
    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        year = c1.selectbox("Year", [1, 2, 3, 4], index=u["year"] - 1, format_func=lambda y: f"Year {y}", key="pf_year")
        sems = [2 * year - 1, 2 * year]
        sem = c2.selectbox("Semester", sems, index=sems.index(u["sem"]) if u["sem"] in sems else 0, key=f"pf_sem_{year}")
        sec = c3.selectbox("Section", SECTIONS, index=SECTIONS.index(u["section"]), key="pf_sec")
        if st.button("Save academic details", type="primary"):
            ok, msg = api.update_student_academics(u["email"], year, sem, sec)
            if ok:
                st.session_state["user"] = api.get_user(u["email"])
                st.session_state["_flash"] = msg
                st.rerun()
            st.error(msg)
    st.markdown("#### Change password")
    ui.password_form(u["email"], "pw_student")
