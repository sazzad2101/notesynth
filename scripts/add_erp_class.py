"""
Adds a test class "Enterprise Resource Planning" (10 weeks) to the database, like the Computer Networks demo class,
so a friend can join it and upload her own class notes. Safe to run again: it then only prints the join code
(a fresh one if the old one expired).

    .venv/bin/python scripts/add_erp_class.py        (or double-click ADD-ERP-CLASS.command)

What it creates (owned by the demo lecturer, lecturer@apu.edu.my):
  - the class, organised by weeks, open to students from other universities (your friend can join);
  - a title and a short "what this week covers" note for each week (the Tasks tab shows the note);
  - a few tasks, and QoL sub-topics for every week (weeks 1-3 open now);
  - sazzad@mail.apu.edu.my as class rep, so you can approve your friend yourself.
No student notes are added - the class notes come from what your friend (and anyone else) writes.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from notesynth import db as D  # noqa: E402
from notesynth.services import classes as C, qol, tasks  # noqa: E402

CODE, NAME, TERM = "ERP-TEST", "Enterprise Resource Planning", "November 2026 (pilot test)"
LECTURER, REP = "lecturer@apu.edu.my", "sazzad@mail.apu.edu.my"

WEEKS = [
    ("Introduction to ERP",
     "What an ERP system is: one integrated system and one central database shared by all departments. How ERP grew "
     "from MRP (material requirements planning) and MRP II. Benefits (integration, real-time data, standard processes) "
     "and costs.",
     ["What makes a system an ERP", "MRP -> MRP II -> ERP", "Benefits and costs of ERP"]),
    ("ERP architecture and components",
     "The parts of an ERP system: modules, the central database, the application and presentation layers. "
     "Two-tier and three-tier client-server, and on-premise vs cloud deployment.",
     ["Central database and modules", "Three-tier architecture", "On-premise vs cloud"]),
    ("Business processes and BPR",
     "Business processes and how ERP supports them (order-to-cash, procure-to-pay). Business process reengineering "
     "(BPR): changing the process to fit the system vs customising the system.",
     ["Order-to-cash and procure-to-pay", "What BPR is", "Customise vs change the process"]),
    ("ERP modules: Finance and HR",
     "Finance and accounting (general ledger, accounts payable/receivable) and human resources (payroll, recruitment, "
     "time management) modules, and how they share data with the rest of the system.",
     ["General ledger, AP and AR", "HR and payroll", "How modules share data"]),
    ("ERP modules: SCM, manufacturing, sales and CRM",
     "Supply chain management, production planning and manufacturing, sales and distribution, and customer "
     "relationship management (CRM) - and the flow of one order through all of them.",
     ["Supply chain management", "Production planning", "Sales, distribution and CRM"]),
    ("Choosing an ERP system and vendor",
     "Selecting a system: requirements, vendors (SAP, Oracle, Microsoft Dynamics, Odoo), total cost of ownership (TCO), "
     "build vs buy, and the request for proposal (RFP).",
     ["ERP vendors", "Total cost of ownership", "Selection criteria and RFP"]),
    ("ERP implementation",
     "The implementation life cycle and strategies: big bang, phased and parallel roll-out. Methodologies such as SAP "
     "Activate / ASAP. Data migration, testing and go-live.",
     ["Implementation life cycle", "Big bang vs phased vs parallel", "Data migration and go-live"]),
    ("Change management and critical success factors",
     "People and organisation: top-management support, training, user resistance and change management. Critical "
     "success factors and well-known ERP failures (e.g. Hershey, Nike).",
     ["Change management and training", "Critical success factors", "Why ERP projects fail"]),
    ("Cloud ERP and extended ERP",
     "Cloud / SaaS ERP, ERP II and extended ERP (linking suppliers and customers), integration with e-business and "
     "mobile.",
     ["Cloud / SaaS ERP", "ERP II and extended ERP", "Integration with partners"]),
    ("Post-implementation and future trends",
     "Maintenance, upgrades and measuring the benefits after go-live. Trends: analytics and business intelligence, AI "
     "and automation in ERP, ERP for small and medium businesses.",
     ["Maintenance and upgrades", "Measuring the benefits", "Analytics, AI and SME ERP"]),
]

TASKS = [  # (week, kind, title, details, due in days or None)
    (2, "class_task", "Draw the three-tier architecture",
     "Sketch the presentation, application and database layers of an ERP system and label what each one does.", None),
    (4, "assignment", "Case study: one order through the modules",
     "Pick a company you know. Follow one customer order from sales to finance and describe what each module records. "
     "About 800 words.", 21),
    (7, "question", "Big bang or phased?",
     "Which implementation strategy would you choose for a 200-person manufacturer, and why? Be ready to discuss.", None),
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
        print(f"The ERP class is already there. Join code: {cls.join_code}")
        return
    cls = C.create_class(db, lec, CODE, NAME, TERM, len(WEEKS), allow_other_universities=True, code_days=30)
    weeks = C.weeks_of(db, cls)
    for w, (title, about, _) in zip(weeks, WEEKS):
        w.title = title
    db.commit()
    for w, (title, about, subtopics) in zip(weeks, WEEKS):
        tasks.set_instructions(db, lec, w.id, f"This week: {about}")
        for t in subtopics:
            qol.add_topic(db, lec, w.id, t)
    for n, kind, title, details, due in TASKS:
        tasks.post(db, lec, weeks[n - 1].id, kind, title, details, date.today() + timedelta(days=due) if due else None)
    for w in weeks[:3]:
        qol.open_now(db, lec, w.id, True)
    rep = db.scalar(select(D.User).where(D.User.email == REP))
    if rep:
        C.request_join(db, rep, cls.join_code)
        C.decide(db, lec, cls, rep.id, True)
        C.set_rep_status(db, lec, cls, rep.id, True)
    db.commit()
    print(f"Added '{NAME}' ({CODE}) with {len(WEEKS)} weeks.")
    print(f"  Join code: {cls.join_code}   (valid for 30 days; students from other universities can ask to join)")
    print(f"  Lecturer: {LECTURER}" + (f"   Class rep: {REP}" if rep else "") + "   (password: notesynth123)")
    print("  Your friend: create an account with her university email, then My classes -> Join a class -> the code.")
    print("  Then approve her: Manage classes -> Waiting to join (as the class rep or the lecturer).")


if __name__ == "__main__":
    main()
