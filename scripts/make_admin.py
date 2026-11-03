"""
Create the administrator account (or make an existing account the administrator).

    python scripts/make_admin.py EMAIL "Your Name" PASSWORD ["University name"]

The email's domain must belong to a registered university. If it doesn't, give the university's name as the
fourth argument and it is added (domain = the part after @, e.g. apu.edu.my). Used once per deployment.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402

from notesynth import db as D  # noqa: E402
from notesynth.services import auth  # noqa: E402


def main(argv):
    if len(argv) < 4:
        print(__doc__); return 1
    email, name, password = argv[1].strip().lower(), argv[2], argv[3]
    D.init_engine()
    db = D.SessionLocal()
    u = db.scalar(select(D.User).where(D.User.email == email))
    if u is None:
        if auth.institution_for_email(db, email) is None:
            if len(argv) < 5:
                print("That email's university isn't registered. Add its name as the fourth argument."); return 1
            domain = email.rsplit("@", 1)[1]
            db.add(D.Institution(name=argv[4], email_domain=domain)); db.commit()
        u = auth.signup(db, email, name, password)
    u.role, u.lecturer_status, u.email_verified = "admin", "none", True
    db.commit()
    print(f"{email} is now the administrator.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
