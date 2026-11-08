"""
Adds a test class "Human Computer Interaction" (4 weeks) to the database, with content: week titles, a short
"what this week covers" note per week, tasks, QoL sub-topics, and notes from four simulated classmates (the same
made-up students as the ERP class; scripts/hci_classmates.py) with one planted wrong fact per week.
Safe to run again: it then only prints the join code (renewed if expired) and adds any missing classmates' notes.

    .venv/bin/python scripts/add_hci_class.py        (or double-click ADD-HCI-CLASS.command)
"""
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from sqlalchemy import select  # noqa: E402

from notesynth import db as D  # noqa: E402
from notesynth.services import auth, classes as C, notes as N, qol, tasks  # noqa: E402

CODE, NAME, TERM = "HCI-TEST", "Human Computer Interaction", "November 2026 (pilot test)"
LECTURER, REP = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my"

WEEKS = [
    ("Introduction to HCI and usability",
     "What HCI is and why design matters. Usability goals (effectiveness, efficiency, safety, utility, learnability, "
     "memorability), user experience goals, and Norman's design principles: visibility, feedback, constraints, "
     "mapping, consistency and affordance.",
     ["Usability goals vs UX goals", "Norman's design principles", "Affordances in everyday objects"]),
    ("Understanding users: cognition",
     "Attention, perception and memory (Miller's 7 plus or minus 2), recognition vs recall, mental models, the gulfs "
     "of execution and evaluation, Fitts' law and Hick's law.",
     ["Memory limits and recognition vs recall", "Mental models and the two gulfs", "Fitts' law and Hick's law"]),
    ("The interaction design process",
     "User-centred design and iteration, the Double Diamond, gathering requirements (interviews, questionnaires, "
     "observation), personas and scenarios, low- and high-fidelity prototypes.",
     ["Gathering requirements", "Personas and scenarios", "Low- vs high-fidelity prototypes"]),
    ("Evaluating designs",
     "Heuristic evaluation (Nielsen's 10 heuristics), usability testing and think-aloud, the System Usability Scale "
     "(SUS), cognitive walkthroughs, and accessibility (WCAG: perceivable, operable, understandable, robust).",
     ["Nielsen's heuristics", "Usability testing and think-aloud", "Accessibility and WCAG"]),
]

TASKS = [  # (week, kind, title, details, due in days or None)
    (1, "class_task", "Find a badly designed everyday object",
     "Take a photo of something that confuses people (a door, a lift panel, a remote). Which of Norman's principles "
     "does it break?", None),
    (3, "assignment", "Persona and scenario for a campus app",
     "Interview two classmates about how they find their timetable, then write one persona and one scenario from "
     "what they told you. About 600 words.", 14),
    (4, "question", "Heuristic evaluation of the APU website",
     "Check one page of the APU website against Nielsen's heuristics and bring the three worst problems to class.", None),
]


def main():
    D.init_engine()
    db = D.SessionLocal()
    lec = db.scalar(select(D.User).where(D.User.email == LECTURER))
    if not lec:
        sys.exit(f"The demo lecturer ({LECTURER}) isn't in this database. Run RESET-DEMO first, or start NoteSynth "
                 "once so the demo data is created.")
    cls = db.scalar(select(D.Class).where(D.Class.owner_id == lec.id, D.Class.code == CODE))
    if cls:
        if not cls.join_code_expires or cls.join_code_expires.replace(tzinfo=None) < D.now().replace(tzinfo=None):
            C.new_code(db, lec, cls, code_days=30)
        added = add_classmates(db, lec, cls)
        print(f"The HCI class is already there. Join code: {cls.join_code}" + (f"  (added {added} notes)" if added else ""))
        return
    cls = C.create_class(db, lec, CODE, NAME, TERM, len(WEEKS), allow_other_universities=True, code_days=30)
    weeks = C.weeks_of(db, cls)
    for w, (title, _, _) in zip(weeks, WEEKS):
        w.title = title
    db.commit()
    for w, (_, about, subtopics) in zip(weeks, WEEKS):
        tasks.set_instructions(db, lec, w.id, f"This week: {about}")
        for t in subtopics:
            qol.add_topic(db, lec, w.id, t)
    for n, kind, title, details, due in TASKS:
        tasks.post(db, lec, weeks[n - 1].id, kind, title, details, date.today() + timedelta(days=due) if due else None)
    for w in weeks[:2]:
        qol.open_now(db, lec, w.id, True)
    rep = db.scalar(select(D.User).where(D.User.email == REP))
    if rep:
        C.request_join(db, rep, cls.join_code)
        C.decide(db, lec, cls, rep.id, True)
        C.set_rep_status(db, lec, cls, rep.id, True)
    db.commit()
    added = add_classmates(db, lec, cls)
    print(f"Added '{NAME}' ({CODE}) with {len(WEEKS)} weeks and {added} classmates' notes.")
    print(f"  Join code: {cls.join_code}   (valid for 30 days; students from other universities can ask to join)")


def add_classmates(db, lec, cls) -> int:
    """The four simulated classmates join and write their notes (only where they haven't written yet)."""
    from erp_classmates import STUDENTS
    from hci_classmates import NOTES
    weeks = {w.n: w for w in C.weeks_of(db, cls)}
    added = 0
    for key, (name, email) in STUDENTS.items():
        u = db.scalar(select(D.User).where(D.User.email == email))
        if not u:
            u = auth.signup(db, email, name, "notesynth123")
            u.email_verified = True
            db.commit()
        m = db.scalar(select(D.Membership).where(D.Membership.class_id == cls.id, D.Membership.user_id == u.id))
        if not m:
            C.request_join(db, u, cls.join_code)
            m = db.scalar(select(D.Membership).where(D.Membership.class_id == cls.id, D.Membership.user_id == u.id))
        if m.status != "active":
            C.decide(db, lec, cls, u.id, True)
        for n, by in NOTES.items():
            w = weeks.get(n)
            if not w or key not in by:
                continue
            have = db.scalar(select(D.Note).where(D.Note.week_id == w.id, D.Note.author_id == u.id))
            if have and (have.raw_text or "").strip():
                continue
            N.save_note(db, u, w.id, by[key])
            added += 1
    return added


if __name__ == "__main__":
    main()
