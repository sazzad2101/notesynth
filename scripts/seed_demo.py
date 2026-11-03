"""
Demo data for trying NoteSynth by hand (and for UAT testers).

    python scripts/seed_demo.py           # only if the database is empty
    python scripts/seed_demo.py --reset   # wipe everything and start again

Creates: three universities; an approved lecturer; the Computer Networks class (4 weeks)
with the eight students of evaluation corpus v3 and their real corpus notes; one of them
(Jason Tan) from another university; a waiting request from Taylor's University;
the admin (admin@apu.edu.my); a lecturer waiting for approval (lim.wk@apu.edu.my); sample Ask questions.
The class notes are NOT pre-built - press "Update class notes" to build a week (~$0.01).

Every account's password: notesynth123
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "eval"))

from sqlalchemy import select  # noqa: E402

from notesynth import db as D  # noqa: E402
from notesynth.services import auth, classes as C, notes as N  # noqa: E402

PASSWORD = "notesynth123"
STUDENTS = {   # corpus v3 student -> demo person (s1 = Sazzad, the class rep)
    "s1": ("Sazzad", "sazzad@mail.apu.edu.my"),
    "s2": ("Daniel Wong", "daniel@mail.apu.edu.my"),
    "s3": ("Wei Jie Tan", "weijie@mail.apu.edu.my"),
    "s4": ("Arjun Nair", "arjun@mail.apu.edu.my"),
    "s5": ("Faiz Rahman", "faiz@mail.apu.edu.my"),
    "s6": ("Hafiz Ismail", "hafiz@mail.apu.edu.my"),
    "s7": ("Irfan Hakim", "irfan@mail.apu.edu.my"),
    "s8": ("Jason Tan", "jason.tan@siswa.um.edu.my"),     # from another university
}


SAMPLE_ASKS = [   # (student, days ago, question) - so the lecturer's topic briefing has something to show
    ("s2", 9, "how do i find the subnet mask from /26"), ("s4", 6, "what does /26 mean for the number of hosts?"),
    ("s5", 3, "Subnetting: how many usable hosts are in a /27 network"), ("s7", 1, "why do we subtract 2 when counting hosts in a subnet"),
    ("s3", 2, "when is UDP better than TCP?"), ("s6", 1, "Why would a video call use UDP and not TCP"),
    ("s8", 0, "udp vs tcp for online games which one"), ("s1", 4, "what is the difference between a hub and a switch"),
]


def seed_ask_questions(db, cls, users):
    """Sample questions to the Ask assistant (marked as samples; their 'answers' say so)."""
    import json
    from datetime import timedelta
    from notesynth.db import AskLog, now
    for sid, days, q in SAMPLE_ASKS:
        db.add(AskLog(class_id=cls.id, user_id=users[sid].id, question=q, covered=False,
                      answer=json.dumps({"covered": False, "answer": [], "weeks": [], "disagreements": [], "sample": True}),
                      created_at=now() - timedelta(days=days)))
    db.commit()


def main():
    D.init_engine()
    if "--reset" in sys.argv:
        D.reset_all()
    db = D.SessionLocal()
    if db.scalar(select(D.Institution)):
        print("Database already has data - nothing to do. (Use --reset to start again.)")
        return
    db.add_all([D.Institution(name="Asia Pacific University", email_domain="apu.edu.my"),
                D.Institution(name="Universiti Malaya", email_domain="um.edu.my"),
                D.Institution(name="Taylor's University", email_domain="taylors.edu.my")])
    db.commit()
    lec = auth.signup(db, "lecturer@apu.edu.my", "Dr. Maythem (demo)", PASSWORD, "lecturer")
    lec.lecturer_status = "approved"; db.commit()
    admin = auth.signup(db, "admin@apu.edu.my", "NoteSynth admin (demo)", PASSWORD)
    admin.role = "admin"; db.commit()
    auth.signup(db, "lim.wk@apu.edu.my", "Dr. Lim Wei Keat (demo)", PASSWORD, "lecturer")    # waits for approval

    from corpus_v3_data import WEEKS
    cls = C.create_class(db, lec, "CT043-3-2", "Computer Networks", "October 2026 - January 2027", 4,
                         allow_other_universities=True)
    for w in C.weeks_of(db, cls):
        w.title = WEEKS[w.n]["title"]
    db.commit()
    users = {}
    for sid, (name, email) in STUDENTS.items():
        u = auth.signup(db, email, name, PASSWORD)
        C.request_join(db, u, cls.join_code)
        C.decide(db, lec, cls, u.id, True)
        users[sid] = u
    C.set_rep(db, lec, cls, users["s1"].id)
    for w in C.weeks_of(db, cls):
        for sid, u in users.items():
            text = "\n".join(line[1] for line in WEEKS[w.n]["notes"][sid]).replace("ask Mei Ling", "ask Wei Jie")
            N.save_note(db, u, w.id, text)
    seed_ask_questions(db, cls, users)
    ravi = auth.signup(db, "ravi.k@student.taylors.edu.my", "Ravi Kumar", PASSWORD)
    C.request_join(db, ravi, cls.join_code)
    for u in db.scalars(select(D.User)):                 # demo accounts count as confirmed (no email to click)
        u.email_verified = True
    db.commit()
    print(f"Demo ready. Class 'Computer Networks', join code {cls.join_code}.")
    print(f"  Lecturer: lecturer@apu.edu.my   Students: sazzad@mail.apu.edu.my (class rep), jason.tan@siswa.um.edu.my, ...")
    print(f"  Admin: admin@apu.edu.my")
    print(f"  Password for every account: {PASSWORD}")


if __name__ == "__main__":
    main()
