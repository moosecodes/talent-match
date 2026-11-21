"""Recruiter access codes: the store, the admin API and usage logging."""

from __future__ import annotations

import re

import pytest

from talent_match.web.codes import VISIT_WINDOW, CodeError, CodeStore
from tests.test_web import CODE, data, make_client, upload_files, wait_done  # noqa: F401 (data is a fixture)


class Clock:
    def __init__(self):
        self.now = 1_000_000.0

    def __call__(self):
        return self.now


# ------------------------------------------------------------------ store
def test_create_codes():
    store = CodeStore()
    made = store.create("Jane Doe, Acme")
    assert re.fullmatch(r"[a-z]+-[a-z]+-\d{3}", made["code"])
    assert made["note"] == "Jane Doe, Acme" and made["active"] and made["uses"] == 0

    custom = store.create("Sam", "  Acme-Recruiter-01 ")
    assert custom["code"] == "acme-recruiter-01"
    assert store.find_active("ACME-recruiter-01") == custom["id"]  # case-insensitive

    for note, code, message in [
        ("", None, "Add a note"),
        ("x", "short", "6-64"),
        ("x", "has spaces in it", "6-64"),
        ("x", "acme-recruiter-01", "already in use"),
        ("x", "Let-Me-In", "already in use"),  # an admin code
    ]:
        with pytest.raises(CodeError, match=message):
            store.create(note, code, reserved=["let-me-in"])


def test_usage_log_counts_and_visit_window():
    clock = Clock()
    store = CodeStore(clock=clock)
    cid = store.create("Jane")["id"]

    assert store.record(cid, "visit", "1.2.3.4", "Firefox")
    clock.now += 60
    assert not store.record(cid, "visit", "1.2.3.4", "Firefox")  # refresh: same visit
    assert store.record(cid, "visit", "5.6.7.8", "Safari")  # another IP counts
    store.record(cid, "screening", "1.2.3.4", "Firefox")
    clock.now += VISIT_WINDOW + 1
    assert store.record(cid, "visit", "1.2.3.4", "Firefox")  # back later: new visit
    store.record(cid, "build", "1.2.3.4", "Firefox")

    code = store.get(cid)
    assert (code["visits"], code["screenings"], code["builds"], code["uses"]) == (3, 1, 1, 5)
    assert code["distinct_ips"] == 2 and code["last_ip"] == "1.2.3.4"
    assert {(i["ip"], i["uses"]) for i in code["ips"]} == {("1.2.3.4", 4), ("5.6.7.8", 1)}
    assert [e["event"] for e in code["events"]] == ["build", "visit", "screening", "visit", "visit"]
    assert store.list()[0]["uses"] == 5


def test_disable_delete_and_persistence(tmp_path):
    db = tmp_path / "data" / "talent-match.db"
    store = CodeStore(db)
    cid = store.create("Jane", "jane-acme-2026")["id"]
    store.record(cid, "visit", "1.2.3.4", None)
    store.update(cid, active=False)
    assert store.find_active("jane-acme-2026") is None

    reopened = CodeStore(db)  # e.g. after a restart or redeploy
    assert reopened.persistent and reopened.get(cid)["visits"] == 1
    reopened.update(cid, active=True, note="Jane Doe")
    assert reopened.find_active("jane-acme-2026") == cid
    assert reopened.delete(cid) and reopened.get(cid) is None
    assert reopened._query("SELECT COUNT(*) AS n FROM uses")[0]["n"] == 0  # log goes too


# -------------------------------------------------------------------- API
ADMIN = {"X-Access-Code": CODE}


def test_admin_creates_code_and_recruiter_use_is_logged(tmp_path, data):
    with make_client(tmp_path) as c:
        made = c.post("/api/admin/codes", json={"note": "Jane Doe, Acme"}, headers=ADMIN).json()
        rec = {"X-Access-Code": made["code"], "User-Agent": "RecruiterBrowser/1.0"}

        r = c.post("/api/access", json={"code": made["code"].upper()}, headers={"User-Agent": "RecruiterBrowser/1.0"})
        assert r.json() == {"ok": True, "admin": False}
        job_id = c.post("/api/screenings", files=upload_files(*data), headers=rec).json()["id"]
        assert wait_done(c, job_id)["status"] == "done"

        listed = c.get("/api/admin/codes", headers=ADMIN).json()
        assert listed["persistent"] is False
        row = listed["codes"][0]
        assert (row["note"], row["visits"], row["screenings"], row["last_ip"]) == ("Jane Doe, Acme", 1, 1, "testclient")

        detail = c.get(f"/api/admin/codes/{made['id']}", headers=ADMIN).json()
        assert detail["events"][0]["event"] == "screening"
        assert detail["events"][-1]["user_agent"] == "RecruiterBrowser/1.0"

        # The admin's own use isn't logged against anyone
        assert c.post("/api/access", json={"code": CODE}).json() == {"ok": True, "admin": True}
        assert c.get("/api/admin/codes", headers=ADMIN).json()["codes"][0]["uses"] == 2


def test_recruiter_codes_cannot_administer(tmp_path):
    with make_client(tmp_path, access_attempts_per_ip=2) as c:
        code = c.post("/api/admin/codes", json={"note": "Jane"}, headers=ADMIN).json()["code"]
        rec = {"X-Access-Code": code}
        for _ in range(3):  # refused, but not counted as wrong guesses
            assert c.post("/api/admin/check", headers=rec).status_code == 403
            assert c.get("/api/admin/codes", headers=rec).status_code == 403
        assert c.post("/api/admin/codes", json={"note": "x"}, headers=rec).status_code == 403
        assert c.post("/api/admin/check").status_code == 401
        assert c.post("/api/admin/check", headers=ADMIN).json()["ok"] is True


def test_admin_can_disable_rename_and_delete(tmp_path):
    with make_client(tmp_path) as c:
        made = c.post("/api/admin/codes", json={"note": "Jane", "code": "jane-acme-01"}, headers=ADMIN).json()
        assert c.post("/api/admin/codes", json={"note": "Dup", "code": "JANE-ACME-01"},
                      headers=ADMIN).status_code == 422
        assert c.post("/api/admin/codes", json={"note": " "}, headers=ADMIN).status_code == 422

        r = c.patch(f"/api/admin/codes/{made['id']}", json={"active": False, "note": "Jane Doe"}, headers=ADMIN)
        assert r.json()["active"] is False and r.json()["note"] == "Jane Doe"
        assert c.post("/api/access", json={"code": "jane-acme-01"}).status_code == 401

        c.patch(f"/api/admin/codes/{made['id']}", json={"active": True}, headers=ADMIN)
        assert c.post("/api/access", json={"code": "jane-acme-01"}).status_code == 200

        assert c.delete(f"/api/admin/codes/{made['id']}", headers=ADMIN).status_code == 204
        assert c.delete(f"/api/admin/codes/{made['id']}", headers=ADMIN).status_code == 404
        assert c.get(f"/api/admin/codes/{made['id']}", headers=ADMIN).status_code == 404
        assert c.post("/api/access", json={"code": "jane-acme-01"}).status_code == 401
