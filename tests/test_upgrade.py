import ast
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pokeprice import maintenance, upgrade

ROOT = Path(__file__).resolve().parents[1]
# 02:35 UTC is 03:35 in Paris in winter: the first night pass.
NIGHT = datetime(2026, 12, 13, 2, 35, tzinfo=timezone.utc)
DAY = datetime(2026, 12, 13, 13, 40, tzinfo=timezone.utc)
FRESH = {"local": {"verified_at": (NIGHT - timedelta(hours=1)).isoformat()}}


class Rebooted(BaseException):
    """systemd stops the pass as the server goes down."""


class FakeSystem(upgrade.System):
    """The server as a pass sees it; records every action taken."""

    def __init__(self, now=NIGHT, pending=("openssl.aarch64",), reboot_reason=None, calm=True,
                 backup=None, busy=(), upgrade_ok=True, disk_full=False,
                 duration=timedelta(minutes=2)):
        super().__init__(clock=lambda: self.now, sleep=self.advance)
        self.now = now
        self._pending, self._reason, self._calm = list(pending), reboot_reason, calm
        self._backup, self._busy, self._ok = backup, list(busy), upgrade_ok
        self._disk_full, self._duration = disk_full, duration
        self.actions = []
        self.healthy = True
        self.boot = "boot-1"
        self.explode = None
        self.reboot_answer = "down"  # "down", "ignored" (accepted, no effect) or "refused".

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)

    def pending(self):
        return self._pending

    def upgrade(self):
        self.actions.append("upgrade")
        self.now += self._duration
        if self._ok:
            self._pending = []
        return self._ok

    def reboot_reason(self):
        if self.explode:
            raise self.explode
        return self._reason

    def busy_units(self):
        return self._busy

    def calm(self):
        return self._calm

    def backup(self, status_path=None):
        return self._backup() if callable(self._backup) else self._backup

    def disk_full(self, path="/"):
        return self._disk_full

    def boot_id(self):
        return self.boot

    def site_ok(self):
        return self.healthy

    def reboot(self):
        self.actions.append("reboot")
        if self.reboot_answer == "down":
            raise Rebooted
        return self.reboot_answer == "ignored"

    def clear_failed_passes(self):
        self.actions.append("reset-failed")


def run_main(tmp_path, mode, system, state=None):
    path = tmp_path / "upgrade.json"
    if state is not None:
        path.write_text(state if isinstance(state, str) else json.dumps(state))
    try:
        code = upgrade.main([mode, "--state", str(path), "--lock", str(tmp_path / "lock")], system)
    except Rebooted:
        code = "redémarré"
    return code, json.loads(path.read_text()) if path.exists() else None


def asked_reboot(**changes):
    state = {"format": 1, "outcome": "redemarrage", "transaction": None, "failure": None,
             "last_reboot": None, "last_upgrade": None,
             "reboot": {"requested_at": NIGHT.isoformat(), "boot_id": "boot-1", "reason": "noyau",
                        "mode": "planifie"}}
    state.update(changes)
    return state


# --- Reading the system -----------------------------------------------------


def test_the_night_window_is_paris_time_whatever_the_season():
    assert upgrade.in_window(datetime(2026, 12, 13, 2, 30, tzinfo=timezone.utc))
    assert not upgrade.in_window(datetime(2026, 12, 13, 3, 20, tzinfo=timezone.utc))
    assert upgrade.in_window(datetime(2026, 7, 13, 1, 30, tzinfo=timezone.utc))  # summer, UTC+2
    assert not upgrade.in_window(DAY)


def test_command_outputs_are_read_into_names():
    assert upgrade.package_names("openssl.aarch64\n\nopenssl.aarch64\nperf.aarch64\n") == [
        "openssl.aarch64", "perf.aarch64"]
    assert upgrade.unit_names("dbus-broker.service\nsshd.service\n") == [
        "dbus-broker.service", "sshd.service"]
    assert upgrade.unit_names("● pokeprice-prices.service loaded failed failed X\n") == [
        "pokeprice-prices.service"]
    journal = ('INFO: 1.2.3.4:0 - "GET /carte/x HTTP/1.1" 200 OK\n'
               'INFO: 1.2.3.4:0 - "POST /api/login HTTP/1.1" 200 OK\n')
    assert upgrade.post_count(journal) == 1


@pytest.mark.parametrize("result, status, expected", [
    ("success", FRESH, None),
    ("success", {"local": {"verified_at": (NIGHT - timedelta(hours=26)).isoformat()}},
     "sauvegarde de 26 h ou plus"),
    ("success", {"local": {"verified_at": (NIGHT + timedelta(hours=1)).isoformat()}},
     "date de sauvegarde dans le futur"),
    ("success", {"local": {"verified_at": "pas une date"}}, "date de sauvegarde illisible"),
    ("success", {"local": {}}, "sauvegarde introuvable"),
    ("success", {**FRESH, "last_error": "rsync"}, "dernière sauvegarde en échec"),
    ("success", None, "état de sauvegarde illisible"),
    ("exit-code", FRESH, "dernière sauvegarde en échec"),
    ("", FRESH, "état de la sauvegarde inconnu"),
])
def test_only_a_fresh_successful_backup_allows_an_update(result, status, expected):
    assert upgrade.backup_problem(result, status, NIGHT) == expected


def test_any_service_on_an_old_file_asks_for_the_reboot():
    def runner(outputs):
        def run(command, timeout=None):
            code, out = outputs[command[1]]
            return subprocess.CompletedProcess(command, code, out, "")
        return run

    system = upgrade.System(runner=runner({"-r": (0, ""), "-s": (0, "pokeprice.service\n")}))
    assert system.reboot_reason() == "services à redémarrer : pokeprice.service"
    system = upgrade.System(runner=runner({"-r": (1, ""), "-s": (0, "")}))
    assert system.reboot_reason() == "noyau ou bibliothèque du système"
    system = upgrade.System(runner=runner({"-r": (0, ""), "-s": (0, "")}))
    assert system.reboot_reason() is None


# --- The night pass ---------------------------------------------------------


def test_outside_the_window_the_timer_does_nothing(tmp_path):
    system = FakeSystem(now=DAY)
    code, state = run_main(tmp_path, "planifie", system)
    assert code == 0 and state["outcome"] == "hors_fenetre" and system.actions == []


def test_at_night_updates_and_writes_before_the_transaction(tmp_path):
    seen = []
    system = FakeSystem()
    original = system.upgrade

    def upgrade_and_look():
        seen.append(json.loads((tmp_path / "upgrade.json").read_text())["transaction"])
        return original()

    system.upgrade = upgrade_and_look
    code, state = run_main(tmp_path, "planifie", system)
    assert seen == ["en_cours"]
    assert code == 0 and state["outcome"] == "a_jour" and state["transaction"] == "success"
    assert state["last_upgrade"]["candidates"] == ["openssl.aarch64"]
    assert system.actions == ["upgrade"]


def test_a_due_reboot_happens_once_the_state_is_written(tmp_path):
    system = FakeSystem(reboot_reason="noyau ou bibliothèque du système")
    code, state = run_main(tmp_path, "planifie", system)
    assert code == "redémarré" and state["outcome"] == "redemarrage"
    assert state["reboot"]["boot_id"] == "boot-1"
    assert system.actions == ["upgrade", "reboot"]


@pytest.mark.parametrize("answer, reason", [
    ("ignored", "redémarrage demandé sans effet"),
    ("refused", "commande de redémarrage refusée"),
])
def test_a_reboot_that_does_not_happen_fails_the_pass_and_is_closed(tmp_path, answer, reason):
    system = FakeSystem(reboot_reason="noyau")
    system.reboot_answer = answer
    code, state = run_main(tmp_path, "planifie", system)
    assert code == 1 and state["failure"]["reason"] == reason and state["reboot"] is None
    # A reboot by the console afterwards is not taken for ours, nor settles the failure.
    later = FakeSystem(now=NIGHT + timedelta(hours=2))
    later.boot = "boot-2"
    code, after = run_main(tmp_path, "demarrage", later)
    assert code == 1 and after["failure"]["reason"] == reason


@pytest.mark.parametrize("change, reason", [
    ({"busy": ["pokeprice-backup.service"]}, "tâche en cours : pokeprice-backup.service"),
    ({"calm": False}, "site occupé"),
    ({"duration": timedelta(minutes=50)}, "fenêtre de nuit passée"),
])
def test_a_reboot_waits_for_a_quiet_server_inside_the_window(tmp_path, change, reason):
    system = FakeSystem(reboot_reason="noyau", **change)
    code, state = run_main(tmp_path, "planifie", system)
    assert state["outcome"] == "reporte" and state["reason"] == "redémarrage reporté : " + reason
    assert "reboot" not in system.actions and code == 0


def test_the_backup_is_read_again_just_before_the_reboot(tmp_path):
    answers = iter([None, None, "sauvegarde de 26 h ou plus"])
    system = FakeSystem(reboot_reason="noyau", backup=lambda: next(answers))
    _, state = run_main(tmp_path, "planifie", system)
    assert state["reason"] == "redémarrage reporté : sauvegarde de 26 h ou plus"
    assert system.actions == ["upgrade"]


def test_the_backup_is_read_again_after_the_package_query(tmp_path):
    answers = iter([None, "sauvegarde de 26 h ou plus"])
    system = FakeSystem(backup=lambda: next(answers))
    _, state = run_main(tmp_path, "planifie", system)
    assert state["outcome"] == "bloque" and system.actions == []


def test_nothing_moves_without_a_recent_backup_or_room_on_disk(tmp_path):
    system = FakeSystem(backup="sauvegarde introuvable", reboot_reason="noyau")
    _, state = run_main(tmp_path, "planifie", system)
    assert system.actions == [] and state["outcome"] == "bloque"
    system = FakeSystem(disk_full=True)
    _, state = run_main(tmp_path, "planifie", system)
    assert system.actions == [] and "disque" in state["reason"]


def test_one_automatic_reboot_a_night_at_most(tmp_path):
    previous = {"format": 1, "last_reboot": {"at": NIGHT.isoformat(), "ok": True}}
    system = FakeSystem(now=NIGHT + timedelta(minutes=20), pending=(), reboot_reason="noyau")
    code, state = run_main(tmp_path, "planifie", system, previous)
    assert code == 1 and state["failure"]["reason"].startswith("redémarrage encore demandé")
    assert "reboot" not in system.actions
    # The next night is a new night.
    system = FakeSystem(now=NIGHT + timedelta(days=1), pending=(), reboot_reason="noyau")
    _, state = run_main(tmp_path, "planifie", system, previous)
    assert state["outcome"] == "redemarrage"


@pytest.mark.parametrize("pending, outcome", [
    ((), "reporte"),
    (("openssl.aarch64",), "hors_fenetre"),
])
def test_the_clock_is_read_after_the_last_write(tmp_path, pending, outcome):
    system = FakeSystem(now=datetime(2026, 12, 13, 3, 19, 59, tzinfo=timezone.utc),
                        pending=pending, reboot_reason="noyau")
    path = tmp_path / "upgrade.json"
    original = upgrade.write_atomic

    def slow_write(target, state):
        system.now += timedelta(seconds=2)
        original(target, state)

    upgrade.write_atomic, saved = slow_write, upgrade.write_atomic
    try:
        code, state = run_main(tmp_path, "planifie", system)
    finally:
        upgrade.write_atomic = saved
    assert code == 0 and state["outcome"] == outcome and system.actions == []
    assert state["reboot"] is None and state["transaction"] is None
    assert upgrade.read_state(str(path))[1] is None


def test_a_task_started_while_the_request_is_written_holds_the_reboot(tmp_path):
    system = FakeSystem(pending=(), reboot_reason="noyau")
    original = upgrade.write_atomic

    def write_then_task_starts(target, state):
        original(target, state)
        if state["outcome"] == "redemarrage":
            system._busy = ["pokeprice-backup.service"]

    upgrade.write_atomic, saved = write_then_task_starts, upgrade.write_atomic
    try:
        code, state = run_main(tmp_path, "planifie", system)
    finally:
        upgrade.write_atomic = saved
    assert code == 0 and "reboot" not in system.actions and state["reboot"] is None
    assert state["reason"] == "redémarrage reporté : tâche en cours : pokeprice-backup.service"


def test_the_clock_is_read_after_the_slow_probes(tmp_path):
    system = FakeSystem(now=datetime(2026, 12, 13, 3, 19, 59, tzinfo=timezone.utc),
                        pending=(), reboot_reason="noyau")
    original = system.calm

    def slow_calm():
        system.now += timedelta(seconds=3)
        return original()

    system.calm = slow_calm
    _, state = run_main(tmp_path, "planifie", system)
    assert state["reason"] == "redémarrage reporté : fenêtre de nuit passée"
    assert "reboot" not in system.actions
    # The transaction too: a slow package query past the window starts nothing.
    system = FakeSystem(now=datetime(2026, 12, 13, 3, 19, 59, tzinfo=timezone.utc))
    query = system.pending

    def slow_pending():
        system.now += timedelta(seconds=3)
        return query()

    system.pending = slow_pending
    _, state = run_main(tmp_path, "planifie", system)
    assert state["outcome"] == "hors_fenetre" and system.actions == []


# --- Failures ---------------------------------------------------------------


def test_a_failure_stops_the_timer_and_fails_the_unit(tmp_path):
    system = FakeSystem(upgrade_ok=False)
    code, state = run_main(tmp_path, "planifie", system)
    assert code == 1 and state["failure"]["reason"] == "transaction dnf en échec"
    code, again = run_main(tmp_path, "planifie", FakeSystem(now=NIGHT + timedelta(minutes=20)))
    assert code == 1 and again["outcome"] == "bloque" and again["failure"] == state["failure"]


def test_only_a_persons_pass_that_ends_well_clears_a_failure(tmp_path):
    failure = {"since": NIGHT.isoformat(), "reason": "transaction dnf en échec"}
    previous = {"format": 1, "failure": failure}
    code, state = run_main(tmp_path, "maintenant",
                           FakeSystem(now=DAY, backup="sauvegarde introuvable"), previous)
    assert code == 1 and state["outcome"] == "bloque" and state["failure"] == failure
    system = FakeSystem(now=DAY)
    system.healthy = False
    _, state = run_main(tmp_path, "maintenant", system)
    assert state["outcome"] == "a_jour" and state["failure"] == failure  # Site not answering.
    system = FakeSystem(now=DAY)
    code, state = run_main(tmp_path, "maintenant", system)
    assert code == 0 and state["failure"] is None
    assert system.actions == ["upgrade", "reset-failed"]  # The failed night pass too.


def test_an_interrupted_transaction_waits_for_a_person(tmp_path):
    previous = {"format": 1, "transaction": "en_cours"}
    system = FakeSystem()
    code, state = run_main(tmp_path, "planifie", system, previous)
    assert code == 1 and system.actions == [] and state["outcome"] == "bloque"
    assert state["failure"]["reason"] == "transaction dnf interrompue"
    code, state = run_main(tmp_path, "maintenant", FakeSystem(now=DAY))
    assert code == 0 and state["outcome"] == "a_jour" and state["failure"] is None


def test_an_error_after_the_transaction_keeps_it_and_waits_for_a_person(tmp_path):
    system = FakeSystem()
    system.explode = RuntimeError("needs-restarting -s: code 2")
    code, state = run_main(tmp_path, "planifie", system)
    assert code == 1 and state["transaction"] == "success"
    assert state["last_upgrade"]["candidates"] == ["openssl.aarch64"]
    assert state["failure"]["reason"].startswith("erreur RuntimeError")


@pytest.mark.parametrize("mode", ["maintenant", "demarrage"])
def test_an_interrupted_transaction_is_kept_before_anything_else(tmp_path, mode):
    system = FakeSystem(now=DAY, pending=())
    system.explode = RuntimeError("needs-restarting -s: code 2")
    code, state = run_main(tmp_path, mode, system, {"format": 1, "transaction": "en_cours"})
    assert code == 1 and state["failure"]["reason"] == "transaction dnf interrompue"


def test_an_error_before_any_change_fails_the_unit_without_blocking(tmp_path):
    system = FakeSystem(pending=())
    system.explode = RuntimeError("needs-restarting -s: code 2")
    code, state = run_main(tmp_path, "planifie", system)
    assert code == 1 and state["outcome"] == "erreur" and state["failure"] is None
    # The previous pass's transaction does not make the error a failure.
    after_update = {"format": 1, "outcome": "a_jour", "transaction": "success"}
    broken = FakeSystem(now=NIGHT + timedelta(minutes=20), pending=())
    broken.explode = TimeoutError("needs-restarting -r")
    elsewhere = tmp_path / "autre"
    elsewhere.mkdir()
    code, other = run_main(elsewhere, "planifie", broken, after_update)
    assert code == 1 and other["outcome"] == "erreur" and other["failure"] is None
    # The next pass may succeed: the error stays on record for the brief.
    code, state = run_main(tmp_path, "planifie", FakeSystem(now=NIGHT + timedelta(minutes=20),
                                                             pending=()))
    assert code == 0 and state["last_error"]["reason"].startswith("erreur RuntimeError")


@pytest.mark.parametrize("content, problem", [
    ("{ pas du json", "état précédent illisible"),
    (json.dumps({"format": 2}), "état précédent invalide"),
    (json.dumps({"format": 1, "failure": "oui"}), "état précédent invalide"),
    (json.dumps({"format": 1, "reboot": {"requested_at": "hier"}}), "état précédent invalide"),
    (json.dumps({"format": 1, "transaction": "failed"}), "état précédent invalide"),
    (json.dumps({"format": 1, "outcome": "redemarrage"}), "état précédent invalide"),
    (json.dumps({"format": 1, "outcome": "echec"}), "état précédent invalide"),
    (json.dumps({"format": 1, "outcome": "rien", "reboot": {
        "requested_at": NIGHT.isoformat(), "boot_id": "b"}}), "état précédent invalide"),
])
def test_a_damaged_state_is_copied_then_replaced_by_a_failure(tmp_path, content, problem):
    system = FakeSystem()
    code, state = run_main(tmp_path, "planifie", system, content)
    assert code == 1 and state["failure"]["reason"] == problem and system.actions == []
    copies = list(tmp_path.glob("upgrade.json.illisible-*"))
    assert [copy.read_text() for copy in copies] == [content]


# --- A person's passes ------------------------------------------------------


def test_now_updates_by_day_and_leaves_the_reboot_to_a_person(tmp_path):
    system = FakeSystem(now=DAY, reboot_reason="noyau", calm=False)
    code, state = run_main(tmp_path, "maintenant", system)
    assert code == 0 and state["outcome"] == "redemarrage_du" and system.actions == ["upgrade"]
    system = FakeSystem(now=DAY, pending=(), reboot_reason="noyau", calm=False)
    code, state = run_main(tmp_path, "redemarrage", system)
    assert code == "redémarré" and system.actions == ["reboot"]
    assert state["reboot"]["mode"] == "redemarrage"
    system = FakeSystem(now=DAY, pending=(), reboot_reason="noyau", busy=["pokeprice-prices.service"])
    _, state = run_main(tmp_path, "redemarrage", system, {"format": 1})
    assert state["outcome"] == "reporte"  # A running task still comes first.


# --- Reboot and boot --------------------------------------------------------


@pytest.mark.parametrize("mode", ["demarrage", "planifie"])
def test_the_boot_check_runs_first_whichever_pass_comes(tmp_path, mode):
    system = FakeSystem()
    system.boot = "boot-2"
    code, state = run_main(tmp_path, mode, system, asked_reboot())
    assert code == 0 and state["outcome"] == "redemarre" and state["last_reboot"]["ok"]
    assert state["reboot"] is None and system.actions == []


def test_a_failure_survives_the_timers_reboot_but_not_one_a_person_asked_for(tmp_path):
    failure = {"since": NIGHT.isoformat(), "reason": "transaction dnf en échec"}
    system = FakeSystem()
    system.boot = "boot-2"
    code, state = run_main(tmp_path, "demarrage", system, asked_reboot(failure=failure))
    assert code == 1 and state["outcome"] == "redemarre" and state["failure"] == failure
    asked = asked_reboot(failure=failure)
    asked["reboot"]["mode"] = "redemarrage"
    code, state = run_main(tmp_path, "demarrage", system, asked)
    assert code == 0 and state["failure"] is None


def test_an_error_in_the_boot_check_keeps_the_reboot_and_blocks_a_second_one(tmp_path):
    system = FakeSystem()
    system.boot = "boot-2"

    def broken():
        raise RuntimeError("systemctl is-active: délai dépassé")

    system.site_ok = broken
    code, state = run_main(tmp_path, "demarrage", system, asked_reboot())
    assert code == 1 and state["reboot"] is None
    assert state["last_reboot"]["at"] == NIGHT.isoformat()
    assert state["failure"]["reason"] == "contrôle du site après le redémarrage inachevé"
    night = FakeSystem(now=NIGHT + timedelta(minutes=20), pending=(), reboot_reason="noyau")
    night.boot = "boot-2"
    code, state = run_main(tmp_path, "planifie", night)
    assert code == 1 and state["outcome"] == "bloque" and night.actions == []


def test_an_unreadable_boot_keeps_the_reboot_and_blocks_a_second_one(tmp_path):
    system = FakeSystem()

    def broken():
        raise OSError("boot_id")

    system.boot_id = broken
    code, state = run_main(tmp_path, "demarrage", system, asked_reboot())
    assert code == 1 and state["reboot"]["requested_at"] == NIGHT.isoformat()
    assert state["failure"]["reason"].startswith("erreur OSError")
    night = FakeSystem(now=NIGHT + timedelta(minutes=20), pending=(), reboot_reason="noyau")
    night.boot = "boot-2"
    code, state = run_main(tmp_path, "planifie", night)
    assert code == 1 and night.actions == [] and state["failure"]
    assert state["last_reboot"]["at"] == NIGHT.isoformat()


def test_a_pass_that_waits_on_a_failed_reboot_keeps_the_unit_failed(tmp_path):
    system = FakeSystem(pending=(), reboot_reason="noyau")

    def broken():
        raise TimeoutError("systemctl reboot")

    system.reboot = broken
    run_main(tmp_path, "planifie", system)
    code, state = run_main(tmp_path, "planifie", FakeSystem(now=NIGHT + timedelta(minutes=5)))
    assert code == 1 and state["reboot"] and state["failure"]


def test_a_reboot_command_that_breaks_leaves_a_readable_failure(tmp_path):
    system = FakeSystem(pending=(), reboot_reason="noyau")

    def broken():
        raise TimeoutError("systemctl reboot")

    system.reboot = broken
    code, state = run_main(tmp_path, "planifie", system)
    assert code == 1 and state["outcome"] == "echec" and state["reboot"]
    assert upgrade.read_state(str(tmp_path / "upgrade.json"))[1] is None
    # Whether it happened is read at the next boot.
    later = FakeSystem(now=NIGHT + timedelta(minutes=5))
    later.boot = "boot-2"
    code, state = run_main(tmp_path, "demarrage", later)
    assert state["outcome"] == "redemarre" and state["failure"]  # Still for a person.


def test_a_persons_pass_goes_on_after_the_boot_check(tmp_path):
    system = FakeSystem(now=DAY)
    system.boot = "boot-2"
    _, state = run_main(tmp_path, "maintenant", system, asked_reboot())
    assert state["outcome"] == "a_jour" and state["last_reboot"]["ok"]


def test_a_site_missing_after_the_reboot_is_a_failure(tmp_path):
    system = FakeSystem()
    system.boot, system.healthy = "boot-2", False
    code, state = run_main(tmp_path, "demarrage", system, asked_reboot())
    assert code == 1 and state["failure"]["reason"] == "site absent après le redémarrage"
    assert system.now >= NIGHT + timedelta(seconds=upgrade.BOOT_WAIT_SECONDS)


def test_a_failure_is_alerted_again_after_any_reboot(tmp_path):
    failure = {"since": NIGHT.isoformat(), "reason": "transaction dnf en échec"}
    code, state = run_main(tmp_path, "demarrage", FakeSystem(), {"format": 1, "failure": failure})
    assert code == 1 and state["outcome"] == "bloque"


def test_a_reboot_under_way_is_left_alone_then_a_lost_one_is_a_failure(tmp_path):
    code, state = run_main(tmp_path, "maintenant", FakeSystem(now=NIGHT + timedelta(minutes=5)),
                           asked_reboot())
    assert code == 0 and state["reboot"]["requested_at"] == NIGHT.isoformat()  # Untouched.
    code, state = run_main(tmp_path, "planifie", FakeSystem(now=NIGHT + timedelta(minutes=20)))
    assert code == 1 and state["failure"]["reason"] == "redémarrage demandé sans effet"


def test_a_normal_boot_writes_nothing(tmp_path):
    code, state = run_main(tmp_path, "demarrage", FakeSystem())
    assert code == 0 and state is None


# --- Packaging ----------------------------------------------------------------


def test_the_program_keeps_to_the_standard_library_and_python_3_9_grammar():
    source = (ROOT / "src/pokeprice/upgrade.py").read_text()
    assert "from ." not in source and "import pokeprice" not in source
    ast.parse(source, feature_version=(3, 9))


@pytest.mark.skipif(not shutil.which("python3.9"), reason="pas de Python 3.9 sur ce poste")
def test_the_program_runs_under_python_3_9(tmp_path):
    # A whole night pass under the production interpreter, with a fake server.
    script = f"""
import json, os, subprocess
from datetime import datetime, timezone
exec(open({str(ROOT / "src/pokeprice/upgrade.py")!r}).read().replace(
    'if __name__ == "__main__":', 'if False:'))
night = datetime(2026, 12, 13, 2, 35, tzinfo=timezone.utc)
outputs = {{"repoquery": (0, "openssl.aarch64\\n"), "-y": (0, ""), "-r": (1, ""),
           "-s": (0, ""), "list-units": (0, ""), "show": (0, "success\\n"),
           "-u": (0, ""), "-Htn": (0, ""), "reboot": (0, "")}}
state = {str(tmp_path / "u.json")!r}
def runner(command, timeout=None):
    key = command[2] if command[:2] == ["dnf", "-q"] else command[1]
    if key == "reboot":  # systemd stops the pass as the server goes down.
        print("arrêt", json.load(open(state))["outcome"], flush=True)
        os._exit(0)
    code, out = outputs[key]
    return subprocess.CompletedProcess(command, code, out, "")
status = {str(tmp_path / "backup.json")!r}
json.dump({{"local": {{"verified_at": "2026-12-13T02:00:00+00:00"}}}}, open(status, "w"))
System.backup.__defaults__ = (status,)
system = System(runner=runner, clock=lambda: night, health=lambda: True)
system.boot_id = lambda: "boot-1"
system.disk_full = lambda path="/": False
main(["planifie", "--state", state, "--lock", {str(tmp_path / "lock")!r}], system)
"""
    out = subprocess.run(["python3.9", "-I", "-c", script], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().splitlines()[-1] == "arrêt redemarrage"


def test_units_run_the_root_copy_at_night_and_never_cut_a_transaction():
    service = (ROOT / "deploy/pokeprice-upgrade@.service").read_text()
    timer = (ROOT / "deploy/pokeprice-upgrade.timer").read_text()
    assert "ExecStart=/usr/bin/python3 -I /usr/local/libexec/pokeprice-upgrade %i" in service
    assert "TimeoutStartSec=infinity" in service
    assert not any(line.startswith("User=") for line in service.splitlines())
    assert "Unit=pokeprice-upgrade@planifie.service" in timer
    passes = [line.split()[1] for line in timer.splitlines() if line.startswith("OnCalendar=")]
    assert passes == ["03:35:00", "03:55:00"]
    assert all(upgrade.in_window(datetime(2026, 12, 13, 2, int(t[3:5]), tzinfo=timezone.utc))
               for t in passes)


# --- What the brief makes of it ---------------------------------------------


def write(tmp_path, report, state):
    (tmp_path / "maintenance.json").write_text(json.dumps(report))
    if state is not None:
        (tmp_path / "upgrade.json").write_text(state if isinstance(state, str) else json.dumps(state))
    return tmp_path / "maintenance.json"


def maintenance_report(**changes):
    now = datetime.now(timezone.utc)
    base = {"format": maintenance.FORMAT, "checked_at": now.isoformat(), "errors": {},
            "security": {"advisories": 2, "by_severity": {**dict.fromkeys(maintenance.SEVERITIES, 0),
                                                          "Important": 2}, "critical": []},
            "updates": 7, "reboot_needed": True, "failed_units": [],
            "backup": {"result": "success", "verified_at": now.isoformat(), "error": None},
            "disk_percent": 10, "crypto_policy": "DEFAULT:PQ"}
    base.update(changes)
    return base


def upgrade_state(**changes):
    now = datetime.now(timezone.utc)
    base = {"format": 1, "checked_at": now.isoformat(), "outcome": "a_jour", "failure": None,
            "reason": None, "last_upgrade": {"at": now.isoformat(), "candidates": ["a", "b"]},
            "last_reboot": {"at": now.isoformat(), "ok": True}}
    base.update(changes)
    return base


def test_without_the_night_update_the_server_line_asks_as_before(tmp_path):
    line = maintenance.server_line(write(tmp_path, maintenance_report(), None))
    assert "2 avis de sécurité" in line and "redémarrage nécessaire" in line


def test_with_the_night_update_routine_updates_leave_the_line(tmp_path):
    path = write(tmp_path, maintenance_report(), upgrade_state())
    assert maintenance.server_line(path) is None
    assert maintenance.server_news(path) == "Serveur : mise à jour dnf réussie, redémarré."


def test_a_critical_advisory_still_asks_a_person(tmp_path):
    critical = {"advisories": 1, "by_severity": {**dict.fromkeys(maintenance.SEVERITIES, 0),
                                                 "Critical": 1}, "critical": ["ELSA-9"]}
    path = write(tmp_path, maintenance_report(security=critical), upgrade_state())
    assert "1 avis de sécurité critique(s), à appliquer avant la nuit ?" in maintenance.server_line(path)


@pytest.mark.parametrize("state, expected", [
    (upgrade_state(failure={"since": "t", "reason": "transaction dnf en échec"}),
     "mise à jour automatique en échec (transaction dnf en échec)"),
    (upgrade_state(outcome="bloque", reason="sauvegarde introuvable"),
     "mise à jour bloquée (sauvegarde introuvable)"),
    (upgrade_state(outcome="reporte", reason="redémarrage reporté : site occupé"),
     "redémarrage reporté : site occupé"),
    (upgrade_state(outcome="redemarrage_du"), "redémarrage du serveur à décider"),
    (upgrade_state(outcome="rien", last_error={"at": datetime.now(timezone.utc).isoformat(),
                                               "reason": "erreur RuntimeError : x"}),
     "mise à jour automatique en erreur (erreur RuntimeError : x)"),
    (upgrade_state(checked_at=(datetime.now(timezone.utc) - timedelta(hours=31)).isoformat()),
     "mises à jour automatiques arrêtées depuis 31 h"),
    ("{ abîmé", "état des mises à jour automatiques illisible"),
    (upgrade_state(outcome="reporte", reason="redémarrage reporté : site occupé",
                   last_error={"at": datetime.now(timezone.utc).isoformat(), "reason": "délai"}),
     "redémarrage reporté : site occupé, mise à jour automatique en erreur (délai)"),
])
def test_what_the_night_update_leaves_to_a_person_is_in_the_line(tmp_path, state, expected):
    line = maintenance.server_line(write(tmp_path, maintenance_report(), state))
    assert expected in line


def test_a_failed_night_update_is_alerted_as_a_failed_unit():
    report = maintenance_report(failed_units=["pokeprice-upgrade@planifie.service"])
    assert maintenance.alert_keys(report) == ["service:pokeprice-upgrade@planifie.service"]
