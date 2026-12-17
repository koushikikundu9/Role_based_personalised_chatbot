import streamlit as st
from components import ui
from config import APP_NAME, DEPARTMENTS, SECTIONS, SHOW_DEMO_HINTS
from services import mock_service as api
from views import admin, general, student, teacher

st.set_page_config(page_title=APP_NAME, page_icon="🎓", layout="wide", initial_sidebar_state="expanded")

for k, v in (("role", "general"), ("user", None), ("login_target", None)):
    st.session_state.setdefault(k, v)
role = st.session_state["role"] if st.session_state["user"] else "general"
ui.load_css(role)

DEMO = {"student": "arjun@college.edu / student123", "teacher": "roy@college.edu / teacher123", "admin": "admin@college.edu / admin123"}

def go_auth(target):
    st.session_state["login_target"] = target
    st.session_state["auth_mode_pending"] = "Login"
    st.rerun()

def login_form(target):
    with st.form("login_form"):
        email = st.text_input("College email")
        pw = st.text_input("Password", type="password")
        if st.form_submit_button("Log in", type="primary"):
            res = api.login(target, email, pw)
            if res:
                st.session_state.update(user=res, role=target, login_target=None)
                st.rerun()
            st.error("Incorrect email or password.")
    st.caption("Forgot your email or password? Please contact the college admin.")

def finish_register(ok, msg):
    if ok:
        st.session_state["_flash"] = msg
        st.session_state["auth_mode_pending"] = "Login"
        st.rerun()
    st.error(msg)

def student_register():
    with st.container(border=True):
        name = st.text_input("Full name", key="rs_name")
        email = st.text_input("College email", key="rs_email")
        c1, c2 = st.columns(2)
        dept = c1.selectbox("Department", DEPARTMENTS, index=None, placeholder="Select department", key="rs_dept")
        section = c2.selectbox("Section", SECTIONS, index=None, placeholder="Select section", key="rs_sec")
        c3, c4 = st.columns(2)
        year = c3.selectbox("Year", [1, 2, 3, 4], index=None, placeholder="Select year", format_func=lambda y: f"Year {y}", key="rs_year")
        sems = [2 * year - 1, 2 * year] if year else []
        sem = c4.selectbox("Semester", sems, index=None, placeholder="Select semester", disabled=not year,
                           format_func=lambda s: f"Semester {s}", key=f"rs_sem_{year}")
        pw = st.text_input("Password", type="password", key="rs_pw")
        pw2 = st.text_input("Confirm password", type="password", key="rs_pw2")
        if st.button("Create account", type="primary"):
            if not all([name, email, dept, section, year, sem, pw]):
                st.warning("Fill in every field.")
            elif pw != pw2:
                st.error("The passwords do not match.")
            else:
                finish_register(*api.register_student(name, email, pw, dept, year, sem, section))

def teacher_register():
    with st.container(border=True):
        name = st.text_input("Full name", key="rt_name")
        email = st.text_input("College email", key="rt_email")
        pw = st.text_input("Password", type="password", key="rt_pw")
        pw2 = st.text_input("Confirm password", type="password", key="rt_pw2")
        if st.button("Create account", type="primary"):
            if not all([name, email, pw]):
                st.warning("Fill in every field.")
            elif pw != pw2:
                st.error("The passwords do not match.")
            else:
                finish_register(*api.register_teacher(name, email, pw))
    st.caption("You will choose your classes and subjects after logging in.")

def auth_screen(target):
    ui.load_css(target)
    with st.sidebar:
        ui.brand("Sign in")
        if st.button("← Back to public site"):
            st.session_state["login_target"] = None
            st.rerun()
    if "auth_mode_pending" in st.session_state:
        st.session_state["auth_mode"] = st.session_state.pop("auth_mode_pending")
    _, mid, _ = st.columns([1, 1.6, 1])
    with mid:
        ui.page_header(f"{target.title()} portal", "Log in, or register if this is your first time." if target != "admin" else "Administrator login.")
        ui.flash()
        mode = "Login"
        if target != "admin":
            mode = st.radio("Mode", ["Login", "Register"], horizontal=True, key="auth_mode", label_visibility="collapsed")
        if mode == "Login":
            if SHOW_DEMO_HINTS:
                st.caption(f"Demo account: {DEMO[target]}")
            login_form(target)
        elif target == "student":
            student_register()
        else:
            teacher_register()

target = st.session_state["login_target"]
if target and not st.session_state["user"]:
    auth_screen(target)
    st.stop()

{"general": general, "student": student, "teacher": teacher, "admin": admin}[role].render()

with st.sidebar:
    st.divider()
    if role == "general":
        st.caption("Sign in to your portal")
        c1, c2 = st.columns(2)
        if c1.button("Student", key="go_s"):
            go_auth("student")
        if c2.button("Teacher", key="go_t"):
            go_auth("teacher")
        if st.button("Admin", key="go_a"):
            go_auth("admin")
    elif st.button("⎋  Logout"):
        for k in list(st.session_state.keys()):
            del st.session_state[k]
        st.rerun()
