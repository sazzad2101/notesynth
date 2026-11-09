"""
Building and showing a week's class notes ("Synthesised" tab).

build() gathers the shared notes of the class's ACTIVE members for one week (removed
members' notes are left out - that is how removal takes their contributions away), turns
them into statements, runs the frozen pipeline (pipeline/synthesise.py) and stores
everything: the statements, every sentence with its check results, its citations,
and the disagreements. Builds are versioned - a rebuild adds version N+1, never overwrites.

What students see (week_view): the kept sentences, how many classmates back each one,
which ones are part of a disagreement, which ones only one student wrote. Never names.
9 Nov: drawn figures from students' photos and files, after the point each belongs to (services/figures.py).
Lecturers do not see class notes at all (spec amendment 15 Oct, section 3).
"""
import json
import threading
from datetime import timedelta

from sqlalchemy import func, select

from ..db import (Citation, Class, ClaimUnit, Disagreement, Membership, Note, SessionLocal, Synthesis,
                  SynthesisClaim, User, Week, now)
from ..pipeline.personal import clean_line
from . import NotAllowed, NotFound
from .notes import shared_text

ENGINES = None              # (llm, split, probs, sim); tests put stand-ins here
MAX_BUILDS_PER_HOUR = 10    # 5 Nov: per week - saving notes over and over can't keep the AI busy (and billing)
_engines_lock = threading.Lock()
_build_lock = threading.Lock()   # one build at a time: the local models are not thread-safe


def engines():
    global ENGINES
    with _engines_lock:
        if ENGINES is None:
            from ..adapters import get_llm
            from ..pipeline import nli
            from ..pipeline.embed import similarity_matrix
            from ..pipeline.segment import segment

            def split(t):
                return segment(t, min_words=3) or ([t.strip()] if len(t.split()) >= 2 else [])
            ENGINES = (get_llm(), split, nli.probs, similarity_matrix)
    return ENGINES


def _week(db, week_id):
    w = db.get(Week, week_id)
    if not w:
        raise NotFound("No such week.")
    return w, db.get(Class, w.class_id)


def can_request(db, user: User, week_id: int):
    w, cls = _week(db, week_id)
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can rebuild its notes.")
    return w


def queue(db, week_id: int, reason: str = "requested") -> Synthesis:
    """A new version for this week, unless one is already waiting or running."""
    open_ = db.scalar(select(Synthesis).where(Synthesis.week_id == week_id,
                                              Synthesis.status.in_(("queued", "running"))))
    if open_:
        return open_
    last = db.scalar(select(Synthesis).where(Synthesis.week_id == week_id).order_by(Synthesis.version.desc()))
    since = now() - timedelta(hours=1)
    recent = db.scalar(select(func.count()).select_from(Synthesis).where(Synthesis.week_id == week_id,
                                                                          Synthesis.created_at >= since))
    if last is not None and recent >= MAX_BUILDS_PER_HOUR:
        return last          # 5 Nov: enough rebuilds of this week for now - the next one happens on a later visit
    v = (db.scalar(select(func.max(Synthesis.version)).where(Synthesis.week_id == week_id)) or 0) + 1
    s = Synthesis(week_id=week_id, version=v, status="queued", reason=reason)
    db.add(s); db.commit()
    return s


def gather_units(db, week: Week, cls: Class, split) -> tuple[dict, dict]:
    """Statements from the active members' shared notes (formatting stripped) and the text of the photos
    they share. Returns (units, note_of_uid). Photo lines are numbered after the note's own lines."""
    from ..pipeline.normalise import plain
    from .uploads import shared_photo_text
    active = set(db.scalars(select(Membership.user_id).where(Membership.class_id == cls.id,
                                                             Membership.status == "active")))
    units, note_of, uid = {}, {}, 1
    for n in db.scalars(select(Note).where(Note.week_id == week.id).order_by(Note.author_id)):
        if n.author_id not in active:
            continue
        page = shared_text(n)
        src = []                                  # 9 Nov: which photo each line came from (figures are placed by it)
        if n.shared is not False:                 # 6 Nov: a photo in the page counts where it sits
            from .uploads import PHOTO_LINE, photo_texts
            texts = photo_texts(db, n)
            lines = []
            for line in page.split("\n"):
                m = PHOTO_LINE.fullmatch(line)
                if m:
                    got = texts.get(int(m.group(1)), "").split("\n")
                    lines += got
                    src += [int(m.group(1))] * len(got)
                else:
                    lines.append(line)
                    src.append(None)
            page = "\n".join(lines)
        page = plain(page)
        photos = plain(shared_photo_text(db, week.id, n.author_id)) if n.shared is not False else ""
        removed = set(json.loads(n.moderated or "[]"))      # statements the class rep removed after flags
        for line_no, raw in enumerate((page + ("\n" + photos if photos else "")).splitlines(), 1):
            kept, _ = clean_line(raw)
            if not kept or not kept.strip():
                continue
            for sent in split(kept):
                if sent in removed:
                    continue
                units[uid] = {"text": sent, "author": n.author_id, "line": line_no}
                if line_no <= len(src) and src[line_no - 1]:
                    units[uid]["photo"] = src[line_no - 1]
                note_of[uid] = n.id
                uid += 1
    return units, note_of


def build(synthesis_id: int) -> None:
    """Run one queued build to completion (status done or failed). Safe to call in a thread."""
    from ..pipeline.synthesise import run_week
    with _build_lock:
        db = SessionLocal()
        try:
            s = db.get(Synthesis, synthesis_id)
            if not s or s.status != "queued":
                return
            s.status = "running"; db.commit()
            w, cls = _week(db, s.week_id)
            llm, split, probs, sim = engines()
            try:                                              # 9 Nov: older photos are checked for figures
                from .figures import backfill
                backfill(db, w)
            except Exception:
                db.rollback()
            units, note_of = gather_units(db, w, cls, split)
            s.n_units = len(units)
            s.n_contributors = len({u["author"] for u in units.values()})
            s.model_name = getattr(llm, "model", "?")
            if not units:
                s.status, s.finished_at = "done", now(); db.commit()
                return
            log = getattr(llm, "usage_log", [])
            before = len(log)
            topic = f"{cls.name}, Week {w.n}" + (f": {w.title}" if w.title else "")
            res = run_week(topic, units, llm, probs, sim)
            used = log[before:]
            s.cost_usd = sum(u.get("prompt_tokens", 0) * 0.15e-6 + u.get("completion_tokens", 0) * 0.60e-6 for u in used)

            row_of = {}
            for uid, u in units.items():
                cu = ClaimUnit(synthesis_id=s.id, uid=uid, note_id=note_of[uid], author_id=u["author"],
                               line=u["line"], text=u["text"])
                db.add(cu); db.flush()
                row_of[uid] = cu.id
            for k, c in enumerate(res["claims"], 1):
                sc = SynthesisClaim(synthesis_id=s.id, seq=k, section=(c.get("section") or "")[:200], text=c["text"],
                                    kept=bool(c["kept"]), why=c["why"], nli=float(c["nli"]), check=c["check"],
                                    contributors=len(c["students"]), in_disagreement=bool(c["in_disagreement"]))
                db.add(sc); db.flush()
                for uid in sorted(set(c.get("cites", [])) | set(c.get("check_ids", []))):
                    if uid in row_of:
                        db.add(Citation(claim_id=sc.id, unit_id=row_of[uid]))
            for d in res["disagreements"]:
                db.add(Disagreement(synthesis_id=s.id, unit_a=row_of[d["a"]], unit_b=row_of[d["b"]], nli=d["nli"]))
            db.flush()
            _place_figures(db, s, units, sim)
            s.status, s.finished_at = "done", now()
            db.commit()
        except Exception as e:  # recorded, shown as "couldn't build", never crashes the server
            db.rollback()
            s = db.get(Synthesis, synthesis_id)
            if s:
                s.status, s.error, s.finished_at = "failed", f"{type(e).__name__}: {e}"[:2000], now()
                db.commit()
        finally:
            db.close()


def _place_figures(db, s, units, sim):
    """9 Nov: put the week's figures after the points they belong to (services/figures.py). A problem here never
    stops the class notes themselves."""
    from .figures import place
    try:
        with db.begin_nested():
            claims = list(db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == s.id,
                                                                  SynthesisClaim.kept.is_(True))
                                     .order_by(SynthesisClaim.seq)))
            uid_of = {cu.id: cu.uid for cu in db.scalars(select(ClaimUnit).where(ClaimUnit.synthesis_id == s.id))}
            photos = {}
            for cit in db.scalars(select(Citation).where(Citation.claim_id.in_([c.id for c in claims]))):
                p = units.get(uid_of.get(cit.unit_id), {}).get("photo")
                if p:
                    photos.setdefault(cit.claim_id, set()).add(p)
            place(db, s, claims, photos, sim)
    except Exception:
        pass


def build_in_background(synthesis_id: int) -> None:
    threading.Thread(target=build, args=(synthesis_id,), daemon=True).start()


def week_view(db, user: User, week_id: int) -> dict:
    w, cls = _week(db, week_id)
    m = db.scalar(select(Membership).where(Membership.class_id == cls.id, Membership.user_id == user.id))
    if user.id == cls.owner_id:
        raise NotAllowed("Lecturers see the class dashboard, not the students' notes.")
    if not (m and m.status == "active"):
        raise NotAllowed("Only students in this class can see its notes.")
    latest = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id).order_by(Synthesis.version.desc()))
    done = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                     .order_by(Synthesis.version.desc()))
    out = {"week_id": w.id, "week": w.n, "title": w.title, "building": bool(latest and latest.status in ("queued", "running")),
           "last_failed": bool(latest and latest.status == "failed"), "version": None, "updated_at": None,
           "contributors": 0, "sections": [], "other_figures": []}
    if not done:
        return out
    out.update({"version": done.version, "updated_at": done.finished_at.isoformat() if done.finished_at else None,
                "contributors": done.n_contributors})
    from .figures import view as figure_view
    figs, other_figs = figure_view(db, user, done)        # 9 Nov: drawings, after the point they belong to
    sections = []
    for c in db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == done.id, SynthesisClaim.kept.is_(True))
                        .order_by(SynthesisClaim.seq)):
        if not sections or sections[-1]["heading"] != c.section:
            sections.append({"heading": c.section, "points": []})
        sections[-1]["points"].append({"id": c.id, "text": c.text, "classmates": c.contributors,
                                       "disagreement": c.in_disagreement, "only_one": c.contributors == 1,
                                       "figures": figs.get(c.id, [])})
    out["sections"] = sections
    out["other_figures"] = other_figs
    return out


def disagreement_groups(db, synthesis_id: int, start=None) -> list[list[dict]]:
    """Disagreements in one build, as groups of versions [{"text", "students"}], most-written first.
    The detector stores PAIRS of conflicting statements; pairs are joined into groups and each group is split
    into its two sides (two-colouring), so 3 students against 1 reads "3 vs 1". No identities, only counts.
    start: only the groups touching these claim_unit ids (e.g. the statements one sentence cites)."""
    from collections import defaultdict, deque
    edges = defaultdict(set)
    for d in db.scalars(select(Disagreement).where(Disagreement.synthesis_id == synthesis_id)):
        edges[d.unit_a].add(d.unit_b); edges[d.unit_b].add(d.unit_a)
    seen, groups = set(), []
    for first in sorted(set(edges) if start is None else set(start) & set(edges)):
        if first in seen:
            continue
        side, q = {first: 0}, deque([first])
        while q:
            a = q.popleft()
            for b in edges[a]:
                if b not in side:
                    side[b] = 1 - side[a]; q.append(b)
        seen |= set(side)
        rows = {u.id: u for u in db.scalars(select(ClaimUnit).where(ClaimUnit.id.in_(side)))}
        vs = []
        for sd in (0, 1):
            ids = sorted(i for i, v in side.items() if v == sd and i in rows)
            if ids:
                vs.append({"text": rows[ids[0]].text, "students": len({rows[i].author_id for i in ids})})
        if len(vs) == 2:
            groups.append(sorted(vs, key=lambda v: -v["students"]))
    return groups


def build_record(db, synthesis_id: int) -> dict:
    """Full record of one build, for the evaluation and the report (not shown to students)."""
    s = db.get(Synthesis, synthesis_id)
    claims = list(db.scalars(select(SynthesisClaim).where(SynthesisClaim.synthesis_id == s.id).order_by(SynthesisClaim.seq)))
    return {"version": s.version, "status": s.status, "reason": s.reason, "error": s.error, "units": s.n_units,
            "contributors": s.n_contributors, "cost_usd": round(s.cost_usd, 5),
            "claims": [{"text": c.text, "kept": c.kept, "why": c.why, "nli": c.nli, "check": c.check,
                        "contributors": c.contributors, "in_disagreement": c.in_disagreement} for c in claims],
            "disagreements": db.query(Disagreement).filter(Disagreement.synthesis_id == s.id).count()}

# ------------------------------------------------------------------ automatic updates (18 Oct)
def is_stale(db, week_id: int) -> bool:
    """True when the class notes for this week are out of date: someone in the class has written or
    changed their notes since the last successful build (or there is no build yet). A build that
    FAILED after the last change is not retried automatically - the Update button retries it."""
    w = db.get(Week, week_id)
    if not w:
        return False
    active = select(Membership.user_id).where(Membership.class_id == w.class_id, Membership.status == "active")
    changed = db.scalar(select(func.max(Note.updated_at)).where(Note.week_id == w.id, Note.author_id.in_(active)))
    if changed is None:
        return False
    if db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status.in_(("queued", "running")))):
        return False
    last = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id).order_by(Synthesis.version.desc()))
    if last and last.status == "failed" and _naive(last.created_at) >= _naive(changed):
        return False
    done = db.scalar(select(Synthesis).where(Synthesis.week_id == w.id, Synthesis.status == "done")
                     .order_by(Synthesis.version.desc()))
    if done is None:                     # never built: build once anyone has written something, or shared a photo
        from ..db import Upload           # (22 Oct fix: a page with only a photo used to wait for the Update button)
        typed = db.scalar(select(func.count()).select_from(Note).where(
            Note.week_id == w.id, Note.author_id.in_(active), Note.raw_text != "")) > 0
        photos = db.scalar(select(func.count()).select_from(Upload).where(
            Upload.week_id == w.id, Upload.author_id.in_(active), Upload.kind == "image", Upload.shared.is_(True),
            Upload.status == "done", Upload.text != "")) > 0
        return typed or photos
    return _naive(changed) > _naive(done.created_at)


def _naive(dt):
    return dt.replace(tzinfo=None) if dt is not None and dt.tzinfo else dt


def auto_refresh(db, week_id: int, run) -> bool:
    """Queue and start a build if the week is out of date. Returns True if one was started."""
    if is_stale(db, week_id):
        s = queue(db, week_id, "automatic")
        if s.status == "queued":
            run(s.id)
            return True
    return False


def refresh_my_classes(db, user: User, run) -> int:
    """At sign-in: bring every out-of-date week in the student's active classes up to date
    (builds run one after another in the background). Returns how many were started."""
    n = 0
    for cid in db.scalars(select(Membership.class_id).where(Membership.user_id == user.id, Membership.status == "active")):
        cls = db.get(Class, cid)
        if cls.status != "active":
            continue
        for wid in db.scalars(select(Week.id).where(Week.class_id == cid).order_by(Week.n)):
            n += auto_refresh(db, wid, run)
    return n
