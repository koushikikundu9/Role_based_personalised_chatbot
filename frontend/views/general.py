import streamlit as st
from components import ui
from config import APP_NAME, COLLEGE_NAME

TOPICS = [("📘", "Courses Offered", "What courses are offered?"),
          ("🏢", "Departments", "Which departments does the college have?"),
          ("📝", "Admission Process", "What is the admission process?"),
          ("🏛️", "College Facilities", "What facilities does the college have?"),
          ("ℹ️", "About College", "Tell me about the college."),
          ("📞", "Contact Details", "How can I contact the college?")]

def render():
    with st.sidebar:
        ui.brand(COLLEGE_NAME)
    ui.page_header(f"Welcome to {APP_NAME}", "Ask anything about the college, its courses and admissions.")
    chat_col, side_col = st.columns([2.6, 1], gap="large")
    clicked = None
    with side_col:
        with st.container(border=True):
            st.markdown("**Explore**")
            for i, (icon, label, query) in enumerate(TOPICS):
                if st.button(f"{icon}  {label}", key=f"opt_{i}"):
                    clicked = query
        if st.session_state.get("g_chat") and st.button("Clear chat"):
            st.session_state["g_chat"] = []
            st.rerun()
    with chat_col:
        ui.chat_area("g_chat", "general", "", "Ask a question about the college...",
                     '<div class="empty"><b>How can I help you today?</b>Type a question below or pick a topic on the right.</div>',
                     clicked, "Demo mode: answers are placeholders until the backend is connected.")
