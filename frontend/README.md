# Campus Assistance (Streamlit frontend)

    pip install -r requirements.txt
    streamlit run app.py

Run it from inside this folder. The first run creates `data/store.json` with demo accounts (this file is git-ignored).

| Role | Email | Password |
|---|---|---|
| Student | arjun@college.edu | student123 |
| Teacher | roy@college.edu | teacher123 |
| Admin | admin@college.edu | admin123 |

New students and teachers use Register on their login screen first, then log in.

- Rename the app, college or departments in `config.py`. Set `SHOW_DEMO_HINTS = False` before a real launch.
- The UI talks ONLY to `services/mock_service.py`. `services/local_store.py` is a temporary JSON database; delete both when the FastAPI backend is connected.
- Authorisation (who may see which class, document or quiz) must be enforced by the backend.
