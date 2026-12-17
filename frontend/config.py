import os

# Edit these values to rename the app, college or departments everywhere.
APP_NAME = "Campus Assistance"
COLLEGE_NAME = "St. Thomas' College<br>of Engineering and Technology"
COLLEGE_FULL_NAME = "St. Thomas' College of Engineering and Technology"

COLLEGE_INFO = {
    "address": "4, Diamond Harbour Rd, Alipore Body Guard Lines, Kidderpore, Kolkata, West Bengal 700023",
    "phone": "033 2448 1081",
    "website": "https://stcet.ac.in/",
    "founded": 2000,
    "enrollment": "1,142 (2026)",
    "rating": "4.2 on Google (546 reviews)",
    "closes": "7 PM",
}

# B.Tech only
DEPARTMENTS = ["CSE", "ECE", "EE", "AIML", "IT"]
DEPARTMENT_NAMES = {
    "CSE": "Computer Science & Engineering",
    "ECE": "Electronics & Communication Engineering",
    "EE": "Electrical Engineering",
    "AIML": "Artificial Intelligence & Machine Learning",
    "IT": "Information Technology",
}
SECTIONS = ["A", "B", "C", "D"]

# Shows the demo accounts on the login screens. Set to False before a real launch.
SHOW_DEMO_HINTS = True

# The frontend connects to the FastAPI backend server-side. Set these in the
# environment before starting Streamlit; never expose BACKEND_KEY in browser code.
BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")
BACKEND_KEY = os.getenv("BACKEND_KEY")
