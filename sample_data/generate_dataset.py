"""Reproducible sample-dataset generator.

Run with ``python sample_data/generate_dataset.py`` from the project root. It is
the single source of truth for the sample data and is fully deterministic, so the
dataset can be regenerated or tweaked without hand-editing binary PDFs.

It produces:

* ``sample_data/csv/recruiter_candidates.csv`` — one recruiter row per candidate
  (plus one intentional duplicate row to exercise duplicate-candidate handling).
* ``sample_data/resume/text/<slug>.txt`` — human-readable resume source text.
* ``sample_data/resume/<slug>.pdf`` — the text rendered to a simple PDF.

The 10 candidates carry deliberate, documented inconsistencies between their CSV
and resume so the pipeline's normalization, entity-resolution, merge, confidence,
and provenance rules are all exercised. See ``INCONSISTENCY_NOTES`` below.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path

import fitz  # PyMuPDF

ROOT = Path(__file__).resolve().parent
CSV_DIR = ROOT / "csv"
RESUME_DIR = ROOT / "resume"
RESUME_TXT_DIR = RESUME_DIR / "text"

# Recruiter CSV column order. Includes two email and two phone columns (multiple
# contacts), an unknown column ("notes") the mapper must ignore, and free-text
# country/skills the normalizers must clean.
CSV_COLUMNS = [
    "full_name", "email", "email_alt", "phone", "mobile", "location", "country",
    "current_title", "company", "skills", "years_experience", "linkedin", "notes",
]

# Each candidate: the recruiter CSV view and the resume view, with intentional
# divergences. Fields left as "" model missing values.
CANDIDATES: list[dict] = [
    {
        "slug": "ada_lovelace",
        "csv": {
            "full_name": "Ada Lovelace", "email": "Ada.Lovelace@Example.com",
            "email_alt": "", "phone": "(415) 555-0101", "mobile": "",
            "location": "San Francisco, CA", "country": "USA",
            "current_title": "Senior Software Engineer", "company": "Analytical Engines Inc",
            "skills": "JS, ReactJS, Node, Python, Python", "years_experience": "8",
            "linkedin": "linkedin.com/in/adalovelace", "notes": "strong referral",
        },
        "resume": {
            "name": "Ada Lovelace", "headline": "Software Engineer",
            "emails": ["ada.lovelace@example.com"], "phones": ["+1 415-555-0101"],
            "location": "San Francisco",
            "skills": ["JavaScript", "React", "Node.js", "Python"],
            "summary": "Software engineer focused on analytical computing.",
            "experience": [("Software Engineer", "Analytical Engines Inc", "Jan 2019", "Present")],
            "education": [("BSc Mathematics", "University of London", "2012")],
            "links": ["github.com/adalovelace"],
        },
    },
    {
        "slug": "grace_hopper",
        "csv": {
            "full_name": "Grace Hopper", "email": "grace@navy.mil", "email_alt": "",
            "phone": "415.555.0102", "mobile": "", "location": "Arlington, VA",
            "country": "United States", "current_title": "Principal Engineer",
            "company": "Naval Systems", "skills": "COBOL, C++, Cpp", "years_experience": "30",
            "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Grace Hopper", "headline": "Distinguished Engineer",
            "emails": [], "phones": ["+1 415-555-0102"], "location": "Arlington",
            "skills": ["COBOL", "C++", "Assembly"],
            "summary": "Pioneer of machine-independent programming languages.",
            "experience": [("Distinguished Engineer", "Naval Systems", "1985", "Present")],
            "education": [("PhD Mathematics", "Yale University", "1934")],
            "links": [],
        },
    },
    {
        "slug": "alan_turing",
        "csv": {
            "full_name": "Alan Turing", "email": "alan.turing@bletchley.uk", "email_alt": "",
            "phone": "", "mobile": "", "location": "Bletchley", "country": "United Kingdom",
            "current_title": "Cryptanalyst", "company": "GC&CS",
            "skills": "Logic, Cryptography, Mathematics", "years_experience": "15",
            "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Alan Turing", "headline": "Cryptanalyst",
            "emails": ["Alan.Turing@Bletchley.UK"], "phones": ["+44 20 7946 0103"],
            "location": "Bletchley Park",
            "skills": ["Cryptography", "Computability", "Logic"],
            "summary": "Mathematician and founder of theoretical computer science.",
            "experience": [("Cryptanalyst", "GC&CS", "1938", "1945")],
            "education": [("Mathematics", "King's College, Cambridge", "1934")],
            "links": [],
        },
    },
    {
        "slug": "katherine_johnson",
        "csv": {
            "full_name": "Katherine Johnson", "email": "kjohnson@nasa.gov",
            "email_alt": "katherine.j@gmail.com", "phone": "(757) 555-0104",
            "mobile": "757-555-9999", "location": "Hampton, VA", "country": "USA",
            "current_title": "Research Mathematician", "company": "NASA",
            "skills": "Orbital Mechanics, FORTRAN, Math", "years_experience": "33",
            "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Katherine Johnson", "headline": "Aerospace Technologist",
            "emails": ["kjohnson@nasa.gov"], "phones": ["+1 757 555 0104"],
            "location": "Hampton",
            "skills": ["FORTRAN", "Analytic Geometry", "Mathematics"],
            "summary": "Computed trajectories for crewed spaceflight.",
            "experience": [("Aerospace Technologist", "NASA", "1953", "1986")],
            "education": [("Mathematics", "West Virginia University", "1937")],
            "links": [],
        },
    },
    {
        "slug": "tim_berners_lee",
        "csv": {
            "full_name": "Tim Berners-Lee", "email": "tim@w3.org", "email_alt": "",
            "phone": "N/A", "mobile": "", "location": "London", "country": "United Kingdom",
            "current_title": "Director", "company": "W3C",
            "skills": "HTTP, HTML, Web", "years_experience": "35", "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Tim Berners-Lee", "headline": "Director",
            "emails": ["tim@w3.org"], "phones": ["+44 20 7946 0105"], "location": "London",
            "skills": ["HTML", "HTTP", "URI", "Web"],
            "summary": "Invented the World Wide Web.",
            "experience": [("Fellow", "CERN", "1989", "1994"),
                           ("Director", "W3C", "1994", "Present")],
            "education": [("Physics", "University of Oxford", "1973")],
            "links": ["w3.org/People/Berners-Lee"],
        },
    },
    {
        "slug": "margaret_hamilton",
        "csv": {
            "full_name": "Margaret Hamilton", "email": "margaret.hamilton@mit.edu",
            "email_alt": "", "phone": "+1 (617) 555-0106", "mobile": "",
            "location": "Cambridge, MA", "country": "USA",
            "current_title": "Director of Software Engineering", "company": "MIT",
            "skills": "Software Engineering, Fault Tolerance, Assembly",
            "years_experience": "20", "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Margaret Hamilton", "headline": "Lead Software Engineer",
            "emails": [], "phones": ["617-555-0106"], "location": "Cambridge",
            "skills": ["Software Engineering", "Real-Time Systems"],
            "summary": "Led on-board flight software for the Apollo program.",
            "experience": [("Lead Software Engineer", "MIT", "1961", "Present")],
            "education": [("Mathematics", "Earlham College", "1958")],
            "links": [],
        },
    },
    {
        "slug": "donald_knuth",
        "csv": {
            "full_name": "Donald Knuth", "email": "knuth@stanford.edu", "email_alt": "",
            "phone": "650-555-0107", "mobile": "", "location": "Stanford, CA", "country": "USA",
            "current_title": "Professor Emeritus", "company": "Stanford University",
            "skills": "TeX, Algorithms, Analysis of Algorithms", "years_experience": "50",
            "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Donald Knuth", "headline": "Professor",
            "emails": ["Knuth@Stanford.EDU"], "phones": ["+1.650.555.0107"],
            "location": "Stanford",
            "skills": ["Algorithms", "TeX", "Literate Programming"],
            "summary": "Author of The Art of Computer Programming.",
            "experience": [("Professor", "Stanford University", "1968", "Present")],
            "education": [("PhD Mathematics", "Caltech", "1963")],
            "links": [],
        },
    },
    {
        "slug": "barbara_liskov",
        "csv": {
            "full_name": "Barbara Liskov", "email": "liskov@csail.mit.edu", "email_alt": "",
            "phone": "(617) 555-0108", "mobile": "", "location": "Cambridge, MA",
            "country": "USA", "current_title": "Institute Professor", "company": "MIT CSAIL",
            "skills": "OOP, Distributed Systems, CLU", "years_experience": "40",
            "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Barbara Liskov", "headline": "Institute Professor",
            "emails": ["liskov@csail.mit.edu"], "phones": ["+1 617 555 0108"],
            "location": "Cambridge",
            "skills": ["Distributed Systems", "Programming Languages", "OOP"],
            "summary": "Pioneer of data abstraction and the Liskov Substitution Principle.",
            "experience": [("Institute Professor", "MIT CSAIL", "1972", "Present")],
            "education": [("PhD Computer Science", "Stanford University", "1968")],
            "links": [],
        },
    },
    {
        "slug": "edsger_dijkstra",
        "csv": {
            "full_name": "Edsger Dijkstra", "email": "dijkstra@utexas.edu", "email_alt": "",
            "phone": "+31 20 555 0109", "mobile": "", "location": "Austin, TX",
            "country": "Netherlands", "current_title": "Professor",
            "company": "UT Austin", "skills": "Algorithms, Concurrency, Go To Considered Harmful",
            "years_experience": "45", "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Edsger Dijkstra", "headline": "Professor",
            "emails": ["e.dijkstra@utexas.edu"], "phones": ["+31 20 555 0109"],
            "location": "Austin",
            "skills": ["Algorithms", "Formal Verification", "Concurrency"],
            "summary": "Contributions to algorithms and structured programming.",
            "experience": [("Research Fellow", "Eindhoven", "1962", "1984"),
                           ("Professor", "UT Austin", "1984", "2002")],
            "education": [("PhD", "University of Amsterdam", "1956")],
            "links": [],
        },
    },
    {
        "slug": "radia_perlman",
        "csv": {
            "full_name": "Radia Perlman", "email": "radia@sun.com", "email_alt": "",
            "phone": "garbage##", "mobile": "", "location": "Boston, MA", "country": "Atlantis",
            "current_title": "Network Engineer", "company": "Sun Microsystems",
            "skills": "STP, Networking, TRILL", "years_experience": "38", "linkedin": "", "notes": "",
        },
        "resume": {
            "name": "Radia Perlman", "headline": "Distinguished Engineer",
            "emails": ["radia.perlman@sun.com"], "phones": ["+1 781 555 0110"],
            "location": "Boston",
            "skills": ["Networking", "Spanning Tree Protocol", "Security"],
            "summary": "Designed the Spanning Tree Protocol; 'mother of the internet'.",
            "experience": [("Distinguished Engineer", "Sun Microsystems", "1980", "Present")],
            "education": [("PhD Computer Science", "MIT", "1988")],
            "links": [],
        },
    },
]

# Human-readable map of which rule each candidate exercises (kept beside the data
# so the dataset's purpose is self-documenting).
INCONSISTENCY_NOTES = {
    "ada_lovelace": "email casing agreement; phone format agreement; skill alias+dup; title conflict; year-only + month-year dates",
    "grace_hopper": "missing resume email -> link via phone; Cpp alias; title conflict; year-only dates",
    "alan_turing": "missing CSV phone -> link via email; UK->GB; title agreement; email casing",
    "katherine_johnson": "multiple emails & phones; title conflict",
    "tim_berners_lee": "malformed CSV phone 'N/A' -> null; multiple experiences; title agreement",
    "margaret_hamilton": "no shared email -> link via phone + name/company; title conflict",
    "donald_knuth": "email casing; alt phone format; mild title difference",
    "barbara_liskov": "full agreement on contact + title -> high confidence",
    "edsger_dijkstra": "distinct emails -> union of two; link via phone; multiple experiences",
    "radia_perlman": "malformed phone + unknown country 'Atlantis' -> null; distinct emails & phones -> link via name+company fallback only",
}


def _slug_to_name(slug: str) -> str:
    return slug.replace("_", " ").title()


def write_csv(path: Path) -> None:
    """Write all candidates (plus one duplicate row) to a recruiter CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [c["csv"] for c in CANDIDATES]
    # Intentional duplicate candidate: a second recruiter row for Ada with a
    # slightly different phone format, to exercise duplicate-record resolution.
    dup = dict(CANDIDATES[0]["csv"])
    dup["phone"] = "415-555-0101"
    dup["notes"] = "duplicate entry from second recruiter"
    rows.append(dup)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def render_resume_text(resume: dict) -> str:
    """Render a resume dict into clean, section-structured plain text."""
    lines: list[str] = [resume["name"], resume["headline"]]
    contact = " | ".join(
        resume.get("emails", [])[:1]
        + resume.get("phones", [])[:1]
        + ([resume["location"]] if resume.get("location") else [])
    )
    if contact:
        lines.append(contact)
    if resume.get("links"):
        lines.append(" | ".join(resume["links"]))
    lines.append("")
    if resume.get("summary"):
        lines += ["SUMMARY", resume["summary"], ""]
    if resume.get("skills"):
        lines += ["SKILLS", ", ".join(resume["skills"]), ""]
    if resume.get("experience"):
        lines.append("EXPERIENCE")
        for title, company, start, end in resume["experience"]:
            lines.append(f"{title} — {company}")
            lines.append(f"{start} - {end}")
            lines.append("")
    if resume.get("education"):
        lines.append("EDUCATION")
        for degree, institution, year in resume["education"]:
            lines.append(f"{degree} — {institution}")
            lines.append(year)
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_pdf(text: str, path: Path) -> None:
    """Render plain text to a simple single-column PDF with selectable text."""
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    page = doc.new_page(width=595, height=842)  # A4
    x, y, leading = 60, 70, 16
    for line in text.splitlines():
        # Headers slightly larger; everything stays plain extractable text.
        size = 13 if re.fullmatch(r"[A-Z ]{3,}", line.strip()) else 11
        page.insert_text((x, y), line, fontsize=size, fontname="helv")
        y += leading
        if y > 800:  # naive page break; sample resumes are short
            page = doc.new_page(width=595, height=842)
            y = 70
    doc.save(str(path))
    doc.close()


def main() -> None:
    write_csv(CSV_DIR / "recruiter_candidates.csv")
    for cand in CANDIDATES:
        text = render_resume_text(cand["resume"])
        (RESUME_TXT_DIR / f"{cand['slug']}.txt").parent.mkdir(parents=True, exist_ok=True)
        (RESUME_TXT_DIR / f"{cand['slug']}.txt").write_text(text, encoding="utf-8")
        render_pdf(text, RESUME_DIR / f"{cand['slug']}.pdf")
    print(f"Wrote CSV with {len(CANDIDATES) + 1} rows (incl. 1 duplicate).")
    print(f"Wrote {len(CANDIDATES)} resume text files and {len(CANDIDATES)} PDFs.")


if __name__ == "__main__":
    main()
