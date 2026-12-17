import streamlit as st
from components import ui
from config import DEPARTMENTS, SECTIONS
from services import mock_service as api

ITEMS = [("Assistant", "💬"), ("My Classes", "🏫"), ("Documents", "📑"), ("Quiz Builder", "📝"), ("Profile", "👤")]
ALLOWED = ["pdf", "docx"]
MAX_MB = 20
OTHER = "Other (type your own)"

def label(c):
    return f"{c['subject']} | {c['dept']} Sem {c['sem']} Sec {c['section']}"

def render():
    u = st.session_state["user"]
    page = ui.sidebar("teacher", "Faculty Portal", ITEMS)
    ui.topbar(u["name"], "Faculty", u["initials"])
    {"Assistant": home, "My Classes": classes, "Documents": documents,
     "Quiz Builder": quiz_builder, "Profile": profile}[page](u)

def home(u):
    cls = api.list_classes(u["email"])
    n_docs, n_quiz = len(api.list_documents(u["email"])), len(api.list_quizzes(u["email"]))
    ctx = "; ".join(label(c) for c in cls) or "no classes added yet"
    chat_col, side_col = st.columns([2.6, 1], gap="large")
    clicked = None
    with side_col:
        with st.container(border=True):
            st.markdown("**My classes**")
            if not cls:
                st.caption("Add the sections and subjects you teach.")
            for i, c in enumerate(cls[:6]):
                if st.button(f"{c['subject']} ({c['dept']} {c['sem']}{c['section']})", key=f"opt_cls{i}"):
                    clicked = f"Summarise the uploaded material for {c['subject']}, {c['dept']} semester {c['sem']} section {c['section']}."
            if st.button("Manage classes", key="mc"):
                ui.goto("teacher", "My Classes")
        c1, c2 = st.columns(2)
        c1.metric("Documents", n_docs)
        c2.metric("Quizzes", n_quiz)
    with chat_col:
        ui.chat_area("t_chat", "teacher", ctx, "Ask a question or test how the assistant answers from your documents...",
                     '<div class="empty"><b>How can I help you today?</b>Ask anything, or test answers from the documents you uploaded.</div>',
                     clicked, "Answers use only documents for classes you teach.")

def class_fields(prefix, d=None):
    c1, c2, c3 = st.columns(3)
    dept = c1.selectbox("Department", DEPARTMENTS, index=DEPARTMENTS.index(d["dept"]) if d else 0, key=f"{prefix}_dept")
    sem = c2.selectbox("Semester", list(range(1, 9)), index=(d["sem"] - 1) if d else 4, key=f"{prefix}_sem")
    sec = c3.selectbox("Section", SECTIONS, index=SECTIONS.index(d["section"]) if d else 0, key=f"{prefix}_sec")
    opts = api.subjects_for(dept, sem) + [OTHER]
    idx = opts.index(d["subject"]) if d and d["subject"] in opts else (len(opts) - 1 if d else 0)
    choice = st.selectbox("Subject", opts, index=idx, key=f"{prefix}_subj_{dept}_{sem}")
    subject = choice
    if choice == OTHER:
        default = d["subject"] if d and d["subject"] not in opts else ""
        subject = st.text_input("Subject name", value=default, key=f"{prefix}_other_{dept}_{sem}")
    return dept, sem, sec, subject

def classes(u):
    ui.page_header("My classes", "Choose the sections and subjects you teach. Documents and quizzes are linked to these classes.")
    ui.flash()
    with st.container(border=True):
        st.markdown("**Add a class**")
        dept, sem, sec, subj = class_fields("add")
        if st.button("Add class", type="primary"):
            ok, msg = api.add_class(u["email"], dept, sem, sec, subj)
            if ok:
                st.session_state["_flash"] = msg
                st.rerun()
            st.error(msg)
    st.markdown("#### Your classes")
    cls = api.list_classes(u["email"])
    if not cls:
        st.info("You have not added any classes yet.")
    for c in cls:
        with st.container(border=True):
            a, b, d = st.columns([5, 1, 1])
            a.markdown(f"**{c['subject']}**  \n<span class='muted'>{c['dept']} | Semester {c['sem']} | Section {c['section']}</span>", unsafe_allow_html=True)
            if b.button("Edit", key=f"ed_{c['id']}"):
                st.session_state["t_edit"] = c["id"]; st.session_state.pop("t_del", None); st.rerun()
            if d.button("Delete", key=f"del_{c['id']}"):
                st.session_state["t_del"] = c["id"]; st.session_state.pop("t_edit", None); st.rerun()
            if st.session_state.get("t_edit") == c["id"]:
                dept, sem, sec, subj = class_fields(f"e{c['id']}", c)
                s1, s2 = st.columns(2)
                if s1.button("Save changes", key=f"sv_{c['id']}", type="primary"):
                    ok, msg = api.update_class(c["id"], u["email"], dept, sem, sec, subj)
                    if ok:
                        st.session_state.pop("t_edit", None); st.session_state["_flash"] = msg; st.rerun()
                    st.error(msg)
                if s2.button("Cancel", key=f"cn_{c['id']}"):
                    st.session_state.pop("t_edit", None); st.rerun()
            if st.session_state.get("t_del") == c["id"]:
                st.warning("Delete this class? Its documents and quizzes will also be deleted.")
                y, n = st.columns(2)
                if y.button("Yes, delete", key=f"dy_{c['id']}", type="primary"):
                    ok, msg = api.delete_class(c["id"], u["email"])
                    st.session_state.pop("t_del", None); st.session_state["_flash"] = msg; st.rerun()
                if n.button("Cancel", key=f"dn_{c['id']}"):
                    st.session_state.pop("t_del", None); st.rerun()

def need_classes(u):
    cls = api.list_classes(u["email"])
    if not cls:
        st.info("Add at least one class first. Documents and quizzes are linked to your classes.")
        if st.button("Go to My Classes", key="need_cls"):
            ui.goto("teacher", "My Classes")
    return cls

def documents(u):
    ui.page_header("Documents", "Upload study material for the classes you teach.")
    cls = need_classes(u)
    if not cls:
        return
    by_label = {label(c): c for c in cls}
    t1, t2 = st.tabs(["Upload", "Library"])
    with t1:
        choice = st.selectbox("Class", list(by_label))
        f = st.file_uploader("Drag and drop a file here", type=ALLOWED, help="Supported: PDF and DOCX")
        if st.button("Upload document", type="primary"):
            if not f:
                st.error("Select a file first.")
            elif f.size > MAX_MB * 1024 * 1024:
                st.error(f"File is larger than {MAX_MB} MB.")
            else:
                with st.status("Uploading and processing document...", expanded=True) as s:
                    ok, message = api.add_document(
                        u["email"], by_label[choice]["id"], f.name,
                        round(f.size / 1024), f.getvalue(),
                    )
                    if ok:
                        s.update(label="Document ready", state="complete")
                        st.success(message)
                    else:
                        s.update(label="Upload failed", state="error")
                        st.error(message)
        st.caption("The backend extracts text and adds the document to the chatbot's vector database.")
    with t2:
        docs = api.list_documents(u["email"])
        if not docs:
            st.info("No documents uploaded yet.")
        for d in docs:
            with st.container(border=True):
                a, b = st.columns([5, 1])
                a.markdown(f"**{d['name']}**  \n<span class='muted'>{d['subject']} | {d['dept']} Sem {d['sem']} Sec {d['section']} | {d['uploaded']}</span> &nbsp; {ui.pill(d['status'])}", unsafe_allow_html=True)
                if b.button("Delete", key=f"dd_{d['id']}"):
                    api.delete_document(d["id"], u["email"]); st.rerun()

def quiz_builder(u):
    ui.page_header("Quiz builder", "Create quizzes for a class. Only students of that department, semester and section can see them.")
    cls = need_classes(u)
    if not cls:
        return
    by_label = {label(c): c for c in cls}
    t1, t2 = st.tabs(["Create quiz", "My quizzes"])
    with t1:
        ui.flash()
        choice = st.selectbox("Class", list(by_label))
        ver = st.session_state.setdefault("qb_ver", 0)
        title = st.text_input("Quiz title", key=f"qt{ver}")
        n = st.number_input("Number of questions", 1, 10, 3, key=f"qn{ver}")
        with st.form(f"qb{ver}"):
            qs = []
            for i in range(int(n)):
                st.markdown(f"**Question {i+1}**")
                q = st.text_input("Question", key=f"bq{ver}{i}")
                opts = [st.text_input(f"Option {chr(65+j)}", key=f"bo{ver}{i}{j}") for j in range(4)]
                ans = st.radio("Correct answer", ["A", "B", "C", "D"], horizontal=True, key=f"ba{ver}{i}")
                qs.append({"q": q.strip(), "opts": [o.strip() for o in opts], "ans": "ABCD".index(ans)})
            go = st.form_submit_button("Publish quiz", type="primary")
        if go:
            if not title.strip() or any(not x["q"] or not all(x["opts"]) for x in qs):
                st.error("Enter a title and fill in every question and option.")
            else:
                ok, msg = api.create_quiz(u["email"], by_label[choice]["id"], title, qs)
                if ok:
                    st.session_state["_flash"] = msg
                    st.session_state["qb_ver"] = ver + 1
                    st.rerun()
                st.error(msg)
        st.caption("Automatic question generation from your documents will be available once the RAG backend is connected.")
    with t2:
        items = api.list_quizzes(u["email"])
        if not items:
            st.info("You have not created any quizzes yet.")
        for q in items:
            with st.container(border=True):
                a, b = st.columns([5, 1])
                a.markdown(f"**{q['title']}**  \n<span class='muted'>{q['subject']} | {q['dept']} Sem {q['sem']} Sec {q['section']} | {len(q['questions'])} questions | {q['attempts']} attempts</span>", unsafe_allow_html=True)
                if b.button("Delete", key=f"dq_{q['id']}"):
                    api.delete_quiz(q["id"], u["email"]); st.rerun()

def profile(u):
    ui.page_header("Profile", "Your account details.")
    with st.container(border=True):
        st.markdown(f"**Name:** {u['name']}")
        st.markdown(f"**Email:** {u['email']}")
        st.markdown(f"**Classes:** {len(api.list_classes(u['email']))}")
    st.markdown("#### Change password")
    ui.password_form(u["email"], "pw_teacher")
