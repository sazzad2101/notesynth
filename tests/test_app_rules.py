"""The rules of the app (spec 15 Oct + class integrity 17 Oct), tested directly on the services."""
import pytest

from notesynth.db import Synthesis
from notesynth.services import Invalid, NotAllowed, NotFound, auth, classes as C, notes as N, synthesis as S


def make_class(db, w, allow=False):
    return C.create_class(db, w["lec"], "CT043-3-2", "Computer Networks", "Oct 2026", 4, allow)


def join(db, w, cls, *names):
    for n in names:
        C.request_join(db, w[n], cls.join_code)
        C.decide(db, w["lec"], cls, w[n].id, True)


# ---------------------------------------------------------------- accounts
def test_signup_needs_a_registered_university(db, world):
    with pytest.raises(NotAllowed):
        auth.signup(db, "someone@gmail.com", "X", "password123")
    assert auth.institution_for_email(db, "a@mail.apu.edu.my").name == "Asia Pacific University"


def test_new_lecturer_is_pending_and_cannot_create_classes(db, world):
    lec2 = auth.signup(db, "new@apu.edu.my", "New Lecturer", "password123", "lecturer")
    assert lec2.lecturer_status == "pending"
    with pytest.raises(NotAllowed):
        C.create_class(db, lec2, "X1", "X", n_weeks=2)
    auth.approve_lecturer(db, world["lec"], lec2.id)          # verified colleague, same university
    assert C.create_class(db, lec2, "X1", "X", n_weeks=2).id


def test_login_and_token(db, world):
    u = auth.login(db, "aisyah@mail.apu.edu.my", "password123")
    assert auth.user_from_token(db, auth.sign_in(db, u)).id == u.id
    with pytest.raises(NotAllowed):                       # 10 Nov: a token without a recorded session is refused
        auth.user_from_token(db, auth.make_token(u))
    with pytest.raises(NotAllowed):
        auth.login(db, "aisyah@mail.apu.edu.my", "wrong-password")


# ---------------------------------------------------------------- joining and integrity
def test_students_cannot_create_classes(db, world):
    with pytest.raises(NotAllowed):
        C.create_class(db, world["Aisyah"], "X", "X")


def test_class_has_weeks_and_a_join_code(db, world):
    cls = make_class(db, world)
    assert [w.n for w in C.weeks_of(db, cls)] == [1, 2, 3, 4]
    assert len(cls.join_code) == 7 and cls.allow_other_universities is False


def test_same_university_join_needs_approval(db, world):
    cls = make_class(db, world)
    m = C.request_join(db, world["Aisyah"], cls.join_code)
    assert m.status == "pending" and not m.outsider
    C.decide(db, world["lec"], cls, world["Aisyah"].id, True)
    assert C.is_active_member(db, world["Aisyah"], cls)


def test_outsider_refused_when_not_allowed(db, world):
    cls = make_class(db, world, allow=False)
    with pytest.raises(NotAllowed, match="only accepts students from Asia Pacific University"):
        C.request_join(db, world["out"], cls.join_code)


def test_outsider_flagged_when_allowed(db, world):
    cls = make_class(db, world, allow=True)
    m = C.request_join(db, world["out"], cls.join_code)
    assert m.status == "pending" and m.outsider
    view = C.members_view(db, world["lec"], cls)
    assert view["pending"][0]["outsider"] and view["pending"][0]["university"] == "Universiti Malaya"


def test_switching_off_declines_pending_outsiders_but_keeps_members(db, world):
    cls = make_class(db, world, allow=True)
    join(db, world, cls, "out")
    other = auth.signup(db, "lee@siswa.um.edu.my", "Lee", "password123")
    C.request_join(db, other, cls.join_code)
    assert C.set_allow_other_universities(db, world["lec"], cls, False) == 1
    assert C.is_active_member(db, world["out"], cls)               # already in: stays
    with pytest.raises(NotAllowed):
        C.request_join(db, auth.signup(db, "tan@siswa.um.edu.my", "Tan", "password123"), cls.join_code)


def test_members_view_counts(db, world):
    cls = make_class(db, world, allow=True)
    join(db, world, cls, "Aisyah", "Daniel", "out")
    v = C.members_view(db, world["lec"], cls)
    assert v["counts"] == {"home": 2, "other_universities": 1, "pending": 0}
    assert v["outsiders"][0]["name"] == "Jason" and v["outsiders"][0]["decided_by"] == "Dr. Maythem"


def test_class_rep_can_approve_but_not_remove(db, world):
    cls = make_class(db, world)
    join(db, world, cls, "Aisyah")
    C.set_rep(db, world["lec"], cls, world["Aisyah"].id)
    C.request_join(db, world["Daniel"], cls.join_code)
    C.decide(db, world["Aisyah"], cls, world["Daniel"].id, True)
    with pytest.raises(NotAllowed):
        C.remove_member(db, world["Aisyah"], cls, world["Daniel"].id)


def test_student_cannot_see_member_list(db, world):
    cls = make_class(db, world)
    join(db, world, cls, "Aisyah")
    with pytest.raises(NotAllowed):
        C.members_view(db, world["Aisyah"], cls)


# ---------------------------------------------------------------- notes
def test_only_the_author_reads_a_note(db, world):
    cls = make_class(db, world)
    join(db, world, cls, "Aisyah", "Daniel")
    wk = C.weeks_of(db, cls)[0]
    N.save_note(db, world["Aisyah"], wk.id, "A MAC address is 48 bits long.")
    assert N.get_note(db, world["Daniel"], wk.id)["text"] == ""          # his own (empty) page, not hers
    with pytest.raises(NotAllowed):
        N.get_note(db, world["lec"], wk.id)                               # lecturers never read notes


def test_dont_share_ranges_are_blanked(db, world):
    cls = make_class(db, world)
    join(db, world, cls, "Aisyah")
    wk = C.weeks_of(db, cls)[0]
    text = "Hubs repeat bits.\nmy crush sits near the door"
    N.save_note(db, world["Aisyah"], wk.id, text, [[18, len(text)]])
    from notesynth.db import Note
    note = db.query(Note).one()
    assert "crush" not in N.shared_text(note) and N.shared_text(note).count("\n") == 1
    with pytest.raises(Invalid):
        N.save_note(db, world["Aisyah"], wk.id, "short", [[0, 99]])


# ---------------------------------------------------------------- synthesis, removal
def write_week(db, w, wk):
    N.save_note(db, w["Aisyah"], wk.id, "A MAC address is 48 bits long.\nA hub repeats bits out of every port.")
    N.save_note(db, w["Daniel"], wk.id, "MAC addresses are 48 bits long.\nRouters forward packets using IP addresses.")
    N.save_note(db, w["out"], wk.id, "A MAC address is 32 bits long.\nSwitches forward frames using MAC addresses.")


def build_now(db, wk, reason="requested"):
    s = S.queue(db, wk.id, reason)
    S.build(s.id)
    db.expire_all()
    return db.get(Synthesis, s.id)


def test_build_shows_kept_points_with_counts_and_withholds_inventions(db, world):
    cls = make_class(db, world, allow=True)
    join(db, world, cls, "Aisyah", "Daniel", "out")
    wk = C.weeks_of(db, cls)[0]
    write_week(db, world, wk)
    s = build_now(db, wk)
    assert s.status == "done", s.error
    view = S.week_view(db, world["Aisyah"], wk.id)
    texts = [p["text"] for sec in view["sections"] for p in sec["points"]]
    assert "Quantum routers teleport packets instantly." not in texts       # withheld by the check
    assert any("32 bits" in t for t in texts) and any("48 bits" in t for t in texts)   # both versions kept
    assert any(p["disagreement"] for sec in view["sections"] for p in sec["points"])
    assert view["contributors"] == 3
    assert "Jason" not in str(view) and "Aisyah" not in str(view)          # never names


def test_lecturer_cannot_see_class_notes(db, world):
    cls = make_class(db, world)
    join(db, world, cls, "Aisyah")
    with pytest.raises(NotAllowed):
        S.week_view(db, world["lec"], C.weeks_of(db, cls)[0].id)


def test_removal_takes_contributions_out_and_keeps_personal_notes(db, world):
    cls = make_class(db, world, allow=True)
    join(db, world, cls, "Aisyah", "Daniel", "out")
    wk = C.weeks_of(db, cls)[0]
    write_week(db, world, wk)
    build_now(db, wk)
    rebuild = C.remove_member(db, world["lec"], cls, world["out"].id, block=True)
    assert rebuild == [wk.id]
    s2 = build_now(db, wk, "member removed")
    assert s2.version == 2 and s2.n_contributors == 2
    texts = [p["text"] for sec in S.week_view(db, world["Aisyah"], wk.id)["sections"] for p in sec["points"]]
    assert not any("32 bits" in t for t in texts)                          # his contribution is gone
    assert N.get_note(db, world["out"], wk.id)["text"].startswith("A MAC address is 32")   # his note stays his
    assert N.get_note(db, world["out"], wk.id)["can_edit"] is False
    with pytest.raises(NotAllowed):
        S.week_view(db, world["out"], wk.id)                               # no access to the class notes
    with pytest.raises(NotAllowed, match="can't join"):
        C.request_join(db, world["out"], cls.join_code)                    # blocked
    mine = C.my_classes(db, world["out"])
    assert mine[0]["your_role"] == "removed" and mine[0]["archived"]


def test_removed_without_block_can_ask_again(db, world):
    cls = make_class(db, world, allow=True)
    join(db, world, cls, "out")
    C.remove_member(db, world["lec"], cls, world["out"].id, block=False)
    assert C.request_join(db, world["out"], cls.join_code).status == "pending"


def test_queue_does_not_duplicate_open_builds(db, world):
    cls = make_class(db, world)
    wk = C.weeks_of(db, cls)[0]
    a, b = S.queue(db, wk.id), S.queue(db, wk.id)
    assert a.id == b.id


def test_failed_build_is_recorded_not_raised(db, world):
    cls = make_class(db, world)
    join(db, world, cls, "Aisyah")
    wk = C.weeks_of(db, cls)[0]
    N.save_note(db, world["Aisyah"], wk.id, "A hub repeats bits out of every port.")
    good = S.ENGINES
    S.ENGINES = (None, good[1], good[2], good[3])                          # broken LLM
    s = build_now(db, wk)
    S.ENGINES = good
    assert s.status == "failed" and s.error
    assert S.week_view(db, world["Aisyah"], wk.id)["last_failed"]
