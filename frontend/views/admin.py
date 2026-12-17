import streamlit as st
from components import ui
from services import mock_service as api

ITEMS = [("Overview", "▦"), ("Students", "🎓"), ("Teachers", "👩‍🏫"), ("Content", "🗂️"), ("Profile", "👤")]

def render():
    u = st.session_state["user"]
    page = ui.sidebar("admin", "Admin Console", ITEMS)
    ui.topbar(u["name"], "Administrator", u["initials"])
    {"Overview": overview, "Students": lambda u: users_page("student"), "Teachers": lambda u: users_page("teacher"),
     "Content": content, "Profile": profile}[page](u)

def overview(u):
    ui.page_header("Overview", "Everything happening in Campus Assistance.")
    o = api.admin_overview()
    ui.stats_row([("🎓", "Students", o["students"], "g"), ("👩‍🏫", "Teachers", o["teachers"], "p"), ("🏫", "Classes", o["classes"], "b")])
    st.write("")
    ui.stats_row([("📄", "Documents", o["documents"], "b"), ("📝", "Quizzes", o["quizzes"], "o"), ("✅", "Quiz attempts", o["attempts"], "g")])
    st.write("")
    ui.card("Helping users who are locked out",
            "Passwords are stored securely and cannot be viewed. If someone forgets their password, open Students or Teachers, "
            "find the account and set a temporary password. They can change it after logging in. If someone forgets which email they used, search by name.")

def users_page(role):
    ui.page_header(f"{role.title()}s", "Search accounts and help users who need support.")
    ui.flash()
    users = api.list_users(role)
    q = st.text_input("Search by name or email", key=f"srch_{role}")
    rows = [u for u in users if q.lower() in (u["name"] + u["email"]).lower()]
    if role == "student":
        table = [{"Name": u["name"], "Email": u["email"], "Department": u["dept"], "Year": u["year"],
                  "Semester": u["sem"], "Section": u["section"], "Registered": u["created"]} for u in rows]
    else:
        table = [{"Name": u["name"], "Email": u["email"], "Classes": u["classes"], "Registered": u["created"]} for u in rows]
    if not table:
        st.info("No accounts found.")
        return
    st.dataframe(table, hide_index=True)
    email = st.selectbox("Select an account", [r["email"] for r in rows], key=f"sel_{role}")
    with st.container(border=True):
        st.markdown(f"**Account actions: {email}**")
        if role == "teacher":
            for c in api.list_classes(email):
                st.caption(f"{c['subject']} | {c['dept']} Sem {c['sem']} Sec {c['section']}")
        tmp = st.text_input("Temporary password", key=f"tmp_{role}", help="Share it with the user securely. They can change it after logging in.")
        if st.button("Reset password", key=f"rst_{role}", type="primary"):
            ok, msg = api.reset_password(email, tmp)
            (st.success if ok else st.error)(msg)
        st.divider()
        sure = st.checkbox("I understand this permanently deletes the account and its data", key=f"sure_{role}")
        if st.button("Delete account", key=f"dlt_{role}"):
            if not sure:
                st.warning("Tick the confirmation box first.")
            else:
                ok, msg = api.delete_user(email)
                st.session_state["_flash"] = msg
                st.rerun()

def content(u):
    ui.page_header("Content", "All classes, documents, quizzes and quiz attempts.")
    t = api.admin_tables()
    tabs = st.tabs(["Classes", "Documents", "Quizzes", "Quiz attempts"])
    for tab, key in zip(tabs, ["classes", "documents", "quizzes", "attempts"]):
        with tab:
            if t[key]:
                st.dataframe(t[key], hide_index=True)
            else:
                st.info("Nothing here yet.")

def profile(u):
    ui.page_header("Profile", "Administrator account.")
    with st.container(border=True):
        st.markdown(f"**Name:** {u['name']}")
        st.markdown(f"**Email:** {u['email']}")
    st.markdown("#### Change password")
    ui.password_form(u["email"], "pw_admin")
