from app.config import RAW
from ingest.uploads import add_file

def seed():
    add_file(RAW / "module 4 theory topic.pdf", "Inventory management notes",
             department="CSE", semester=4, subject="Inventory Management", access="all")
    add_file(RAW / "sem5.pdf", title="CSE B.Tech syllabus",
             department="CSE", semester=5, subject="Syllabus", category="syllabus", access="all")
    for year, name in ((2025, "btech-cs-5-sem-operating-system-pc-cs502-2025.pdf"),
                       (2024, "btech-cse-5-sem-operating-systems-pcc-cs502-2024.pdf"),
                       (2023, "btech-pcc-cse-5-sem-operating-systems-pcc-cs502-2023.pdf")):
        add_file(RAW / name, title=f"Operating Systems question paper {year} (PCC-CS502)",
                 department="CSE", semester="all",              # visible to CSE students for revision, like the syllabus
                 subject="Operating Systems", category="paper", access="all")

if __name__ == "__main__":
    seed()