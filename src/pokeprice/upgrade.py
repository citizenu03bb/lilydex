"""Nightly package update and reboot of the server, by fixed rules, as root.

Like ``maintenance.py``, this file is both a module and a script: the root
units run an installed, root-owned copy with the system Python (3.9 on Oracle
Linux 9). Keep it standard library only and 3.9-compatible.

The mode is the unit instance:

- ``planifie`` (timer, 03:35 and 03:55 Paris): updates every package, then
  reboots if anything asks for it, at most once a night, when the backup is
  fresh, no site task runs and the site is calm.
- ``maintenant`` (a person asked): updates now; never reboots, says if a
  reboot is due.
- ``redemarrage`` (a person agreed): updates now, then reboots if due, when
  the backup is fresh and no site task runs.
- ``demarrage`` (at boot): checks the site after a reboot this program asked
  for. Any other pass checks it first too, should it run before.

The state, ``/var/lib/pokeprice/upgrade.json``, is written before the dnf
transaction and before the reboot. A failure is kept in it: the timer then
does nothing, and the unit ends in failure, which the maintenance report
alerts on. Only a person's pass that ends well, site answering, clears it.
"""

import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime, timedelta, timezone

FORMAT = 1
STATE = "/var/lib/pokeprice/upgrade.json"
BACKUP_STATUS = "/srv/pokeprice/inventory/backup-status.json"
LOCK = "/run/pokeprice-upgrade.lock"
HEALTH_URL = "http://127.0.0.1:3820/health"
MODES = ("planifie", "maintenant", "redemarrage", "demarrage")
ASKED = ("maintenant", "redemarrage")

# 03:30-04:20 Paris: after the 03:00 backup, before the 04:30 cache upkeep.
WINDOW_START, WINDOW_END = (3, 30), (4, 20)
BACKUP_HOURS = 26
DISK_PERCENT = 90
CALM_MINUTES = 15
CALM_CONNECTIONS = 2
BOOT_WAIT_SECONDS = 300
# A requested reboot that left the boot unchanged this long did not happen.
REBOOT_LOST = timedelta(minutes=15)

# The application: a reboot is not delayed for it, it resumes on its own.
APP_UNITS = ("pokeprice.service", "pokeprice-import.service")
SITE_UNITS = APP_UNITS + ("caddy.service",)
SELF_PREFIX = "pokeprice-upgrade"
TRANSACTIONS = (None, "en_cours", "success", "failed")


def now_utc():
    return datetime.now(timezone.utc)


def paris(moment):
    from zoneinfo import ZoneInfo

    return moment.astimezone(ZoneInfo("Europe/Paris"))


def in_window(moment):
    local = paris(moment)
    minutes = local.hour * 60 + local.minute
    return WINDOW_START[0] * 60 + WINDOW_START[1] <= minutes < WINDOW_END[0] * 60 + WINDOW_END[1]


def run(command, timeout=600):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})


def parse_time(value):
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def stamp(moment):
    return moment.isoformat(timespec="seconds")


# --- What the system says -------------------------------------------------


def package_names(text):
    """``dnf -q repoquery --upgrades --qf %{name}.%{arch}``: one package per line."""
    return sorted({line.strip() for line in text.splitlines() if line.strip()})


def unit_names(text):
    """Unit names from ``systemctl list-units --plain --no-legend`` or ``needs-restarting -s``."""
    names = set()
    for line in text.splitlines():
        fields = line.strip().lstrip("●*").split()
        if fields and "." in fields[0]:
            names.add(fields[0])
    return sorted(names)


def post_count(journal):
    """POST requests in the application journal: an action by a person."""
    return sum('"POST ' in line for line in journal.splitlines())


def backup_problem(result, status, now):
    """Why the backup does not allow an update or a reboot, or None.

    ``status`` is ``backup-status.json``: a recorded ``last_error`` blocks even
    beside an older, still recent verification, as the maintenance report says.
    """
    if result != "success":
        return "dernière sauvegarde en échec" if result else "état de la sauvegarde inconnu"
    if not isinstance(status, dict):
        return "état de sauvegarde illisible"
    if status.get("last_error"):
        return "dernière sauvegarde en échec"
    verified = (status.get("local") or {}).get("verified_at")
    if not verified:
        return "sauvegarde introuvable"
    try:
        age = now - parse_time(verified)
    except (TypeError, ValueError):
        return "date de sauvegarde illisible"
    if age < timedelta(0):
        return "date de sauvegarde dans le futur"
    if age >= timedelta(hours=BACKUP_HOURS):
        return f"sauvegarde de {BACKUP_HOURS} h ou plus"
    return None


class System:
    """Every command this program runs, in one place, replaceable in tests."""

    def __init__(self, runner=run, clock=now_utc, sleep=time.sleep, health=None):
        self.runner = runner
        self.clock = clock
        self.sleep = sleep
        self.health = health or http_health

    def check(self, command, timeout=600, codes=(0,)):
        result = self.runner(command, timeout=timeout)
        if result.returncode not in codes:
            raise RuntimeError(" ".join(command[:2]) + f": code {result.returncode}")
        return result

    def pending(self):
        out = self.check(["dnf", "-q", "repoquery", "--upgrades", "--qf", "%{name}.%{arch}"])
        return package_names(out.stdout)

    def upgrade(self):
        """The transaction, never cut short: a killed rpm transaction is worse than a
        slow one. Its output goes to the unit's journal."""
        result = self.runner(["dnf", "-y", "upgrade"], timeout=None)
        sys.stdout.write(result.stdout[-4000:])
        sys.stderr.write(result.stderr[-4000:])
        return result.returncode == 0

    def reboot_reason(self):
        """Why a reboot is due, or None: the kernel or core libraries, or any
        running service still on an old file (the application included)."""
        kernel = self.check(["needs-restarting", "-r"], timeout=120, codes=(0, 1)).returncode == 1
        services = unit_names(self.check(["needs-restarting", "-s"], timeout=300).stdout)
        if kernel:
            return "noyau ou bibliothèque du système"
        if services:
            return "services à redémarrer : " + ", ".join(services[:10])
        return None

    def busy_units(self):
        """Site tasks running now, apart from the application and this program.

        The import worker is a permanent process: a binder import in it is not
        seen here. It resumes where it stopped after a reboot.
        """
        out = self.check(["systemctl", "list-units", "--type=service", "--state=active,activating",
                          "--plain", "--no-legend", "pokeprice*"], timeout=30)
        return [name for name in unit_names(out.stdout)
                if name not in APP_UNITS and not name.startswith(SELF_PREFIX)]

    def calm(self):
        journal = self.check(["journalctl", "-u", "pokeprice.service", "--since",
                              f"-{CALM_MINUTES}min", "-o", "cat", "--no-pager"], timeout=60)
        sockets = self.check(["ss", "-Htn", "state", "established", "( sport = :443 )"], timeout=30)
        connections = len([line for line in sockets.stdout.splitlines() if line.strip()])
        return post_count(journal.stdout) == 0 and connections <= CALM_CONNECTIONS

    def backup(self, status_path=BACKUP_STATUS):
        """None when fresh and successful, else the reason."""
        shown = self.check(["systemctl", "show", "pokeprice-backup.service",
                            "--property=Result", "--value"], timeout=30)
        try:
            with open(status_path, encoding="utf-8") as handle:
                status = json.load(handle)
        except (OSError, ValueError):
            status = None
        return backup_problem(shown.stdout.strip(), status, self.clock())

    def disk_full(self, path="/"):
        stat = os.statvfs(path)
        used = (stat.f_blocks - stat.f_bfree) * stat.f_frsize
        available = stat.f_bavail * stat.f_frsize
        return used + available > 0 and 100 * used / (used + available) >= DISK_PERCENT

    def boot_id(self):
        with open("/proc/sys/kernel/random/boot_id", encoding="ascii") as handle:
            return handle.read().strip()

    def site_ok(self):
        result = self.runner(["systemctl", "is-active", *SITE_UNITS], timeout=30)
        states = result.stdout.split()
        return self.health() and states == ["active"] * len(SITE_UNITS)

    def reboot(self):
        return self.runner(["systemctl", "reboot"], timeout=60).returncode == 0

    def clear_failed_passes(self):
        """The failure is settled: the report stops counting the failed passes."""
        self.runner(["systemctl", "reset-failed", SELF_PREFIX + "@*.service"], timeout=30)


def http_health(url=HEALTH_URL):
    try:
        with urllib.request.urlopen(url, timeout=10) as response:  # noqa: S310 - fixed local URL
            return response.status == 200
    except OSError:
        return False


# --- The state ------------------------------------------------------------


def valid(state):
    """The fields a pass relies on, with the types it expects, and consistent."""
    def moment(value):
        try:
            parse_time(value)
            return True
        except (TypeError, ValueError):
            return False

    def record(value, *times):
        return value is None or (isinstance(value, dict)
                                 and all(moment(value.get(key)) for key in times))

    failure = state.get("failure")
    reboot = state.get("reboot")
    outcome = state.get("outcome")
    if not (state.get("format") == FORMAT
            and state.get("transaction") in TRANSACTIONS
            and (failure is None or (isinstance(failure, dict)
                                     and isinstance(failure.get("reason"), str)))
            and record(reboot, "requested_at")
            and (reboot is None or isinstance(reboot.get("boot_id"), str))
            and record(state.get("last_reboot"), "at")
            and record(state.get("last_upgrade"), "at")
            and record(state.get("last_error"), "at")):
        return False
    if failure is None and (state.get("transaction") == "failed" or outcome == "echec"):
        return False  # A failed transaction, or a pass that failed, is a failure.
    if outcome == "redemarrage":
        return reboot is not None
    # Otherwise a reboot request stays only beside the failure of a pass that
    # could not tell whether it happened.
    return reboot is None or (outcome == "echec" and failure is not None)


def read_state(path):
    """(state, problem): an absent file is a first run; a damaged one is a problem."""
    try:
        with open(path, encoding="utf-8") as handle:
            state = json.load(handle)
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError):
        return {}, "état précédent illisible"
    if not isinstance(state, dict) or not valid(state):
        return {}, "état précédent invalide"
    return state, None


def write_atomic(path, state):
    """Readers see the old file or the new one, never half of it; mode 0644."""
    directory = os.path.dirname(os.path.abspath(path))
    descriptor, temporary = tempfile.mkstemp(prefix=".upgrade-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=1, sort_keys=True, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
        folder = os.open(directory, os.O_RDONLY)
        try:
            os.fsync(folder)  # The new name survives a power cut too.
        finally:
            os.close(folder)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def keep_aside(path, moment):
    """A copy of a damaged state for a person; the original is replaced after."""
    copy = f"{path}.illisible-{moment.strftime('%Y%m%dT%H%M%S')}"
    with open(path, "rb") as source, open(copy, "wb") as target:
        target.write(source.read())
    return copy


def new_state(mode, now, previous):
    """This pass's state: the last reboot, last update and failure carry over."""
    return {"format": FORMAT, "mode": mode, "checked_at": stamp(now), "outcome": "rien",
            "reason": None, "candidates": [], "transaction": None, "reboot": None,
            "last_upgrade": previous.get("last_upgrade"),
            "last_reboot": previous.get("last_reboot"),
            "last_error": previous.get("last_error"),
            "failure": previous.get("failure")}


def fail(state, reason):
    """Kept until a person's pass ends well; the unit ends in failure meanwhile."""
    state.update(outcome="echec", reason=reason)
    state["failure"] = {"since": state["checked_at"], "reason": reason}
    return state


# --- The pass -------------------------------------------------------------


def boot_check(system, state, asked, wait=BOOT_WAIT_SECONDS):
    """After a reboot this program asked for: is the site back?

    ``state`` is already saved with the reboot recorded and a failure set,
    so a pass stopped here neither forgets the reboot nor reboots again.
    """
    deadline = system.clock() + timedelta(seconds=wait)
    ok = system.site_ok()
    while not ok and system.clock() < deadline:
        system.sleep(10)
        ok = system.site_ok()
    state["checked_at"] = stamp(system.clock())
    state["last_reboot"].update(back_at=state["checked_at"], ok=ok)
    if not ok:
        return fail(state, "site absent après le redémarrage")
    state["outcome"] = "redemarre"
    return state


def update(mode, system, state, save):
    """The update and the reboot of one pass, on ``state``; returns it.

    ``save`` writes the state: before the transaction, after it, and before
    the reboot, so a pass stopped at any point leaves a true trace. The clock
    is read again after the slow probes, just before each step.
    """
    def late():
        return mode == "planifie" and not in_window(system.clock())

    if late():
        state.update(outcome="hors_fenetre")
        return state
    blocked = system.backup() or ("disque plein à 90 % ou plus" if system.disk_full() else None)
    if blocked:
        state.update(outcome="bloque", reason=blocked)
        return state

    pending = system.pending()
    if pending:
        # Read again after the package query, which may be slow.
        blocked = system.backup() or ("disque plein à 90 % ou plus" if system.disk_full() else None)
        if blocked:
            state.update(outcome="bloque", reason=blocked)
            return state
        state.update(candidates=pending, transaction="en_cours")
        save(state)
        if late():  # The clock last, after the write: nothing has moved yet.
            state.update(outcome="hors_fenetre", candidates=[], transaction=None)
            save(state)
            return state
        ok = system.upgrade()
        state["transaction"] = "success" if ok else "failed"
        if not ok:
            save(fail(state, "transaction dnf en échec"))
            return state
        # The candidates before the transaction: dnf may add dependencies.
        state.update(outcome="a_jour",
                     last_upgrade={"at": stamp(system.clock()), "candidates": pending})
        save(state)

    reason = system.reboot_reason()
    if not reason:
        return state
    if mode == "maintenant":
        state.update(outcome="redemarrage_du", reason=reason)
        return state
    last = (state["last_reboot"] or {}).get("at")
    if mode == "planifie" and last and \
            paris(parse_time(last)).date() == paris(system.clock()).date():
        return fail(state, "redémarrage encore demandé la même nuit : " + reason)

    # Every condition read again, just before the cut; the clock last.
    blocked = system.backup()
    busy = system.busy_units()
    if not blocked and busy:
        blocked = "tâche en cours : " + ", ".join(busy)
    if not blocked and mode == "planifie" and not system.calm():
        blocked = "site occupé"
    if not blocked and late():
        blocked = "fenêtre de nuit passée"
    if blocked:
        state.update(outcome="reporte", reason="redémarrage reporté : " + blocked)
        return state
    state.update(outcome="redemarrage", reason=reason,
                 reboot={"requested_at": stamp(system.clock()), "boot_id": system.boot_id(),
                         "reason": reason, "mode": mode})
    save(state)
    # After the write: a task started meanwhile, or the clock, still hold it back.
    busy = system.busy_units()
    blocked = ("tâche en cours : " + ", ".join(busy)) if busy else (
        "fenêtre de nuit passée" if late() else None)
    if blocked:
        state.update(outcome="reporte", reason="redémarrage reporté : " + blocked, reboot=None)
        save(state)
    return state


def one_pass(mode, system, previous, save):
    """The state this pass leaves, or None when it leaves the last one in place."""
    asked = previous.get("reboot")
    if asked:
        if system.boot_id() == asked["boot_id"]:
            if system.clock() - parse_time(asked["requested_at"]) < REBOOT_LOST:
                print("Redémarrage en cours : rien à faire.")
                return None
            return fail(new_state(mode, system.clock(), previous),
                        "redémarrage demandé sans effet")
        # Back from the reboot: recorded, and held as a failure until the
        # site answers, before anything else can go wrong.
        state = new_state(mode, system.clock(), previous)
        earlier = previous.get("failure")
        state["last_reboot"] = {"at": asked["requested_at"], "reason": asked.get("reason"),
                                "back_at": None, "ok": None}
        fail(state, "contrôle du site après le redémarrage inachevé")
        save(state)
        boot_check(system, state, asked)
        if state["outcome"] != "redemarre":
            return state
        # A reboot a person asked for may settle an earlier failure; the
        # timer's own may not.
        state["failure"] = None if asked.get("mode") in ASKED else earlier
        if mode not in ASKED:
            return state
        save(state)
        previous = state  # The person's pass goes on.

    state = new_state(mode, system.clock(), previous)
    if previous.get("transaction") == "en_cours" and not state["failure"]:
        # Kept at once; not fail(): a person's pass then goes on and may end well.
        state["failure"] = {"since": state["checked_at"], "reason": "transaction dnf interrompue"}
        save(state)
    if mode == "demarrage":
        if not state["failure"]:
            return None
        # A failure outlives the reboot: the boot pass fails too, so it is alerted.
        state.update(outcome="bloque", reason="échec à examiner : " + state["failure"]["reason"])
        return state
    if state["failure"] and mode not in ASKED:
        state.update(outcome="bloque", reason="échec à examiner : " + state["failure"]["reason"])
        return state
    return update(mode, system, state, save)


def main(argv=None, system=None):
    import argparse

    parser = argparse.ArgumentParser(description="Mises à jour et redémarrage du serveur (root).")
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--state", default=STATE)
    parser.add_argument("--lock", default=LOCK)
    args = parser.parse_args(argv)
    system = system or System()
    with open(args.lock, "w") as lock:
        try:
            # The timer skips its turn; a person's pass and the boot check wait.
            fcntl.flock(lock, fcntl.LOCK_EX | (fcntl.LOCK_NB if args.mode == "planifie" else 0))
        except BlockingIOError:
            print("Un autre passage est en cours.")
            return 0
        saved: dict = {}

        def save(state):
            write_atomic(args.state, state)
            saved.clear()
            saved.update(json.loads(json.dumps(state)))

        previous, problem = read_state(args.state)
        if problem:
            keep_aside(args.state, system.clock())
            save(fail(new_state(args.mode, system.clock(), {}), problem))
            return 1
        try:
            state = one_pass(args.mode, system, previous, save)
            if state is None:
                return 1 if previous.get("failure") else 0  # A failure keeps the unit failed.
            if (args.mode in ASKED and state["failure"] and state["outcome"] in ("rien", "a_jour")
                    and system.site_ok()):
                state["failure"] = None  # A person's pass ended well, the site answers.
                save(state)
                system.clear_failed_passes()
            if state != saved:
                save(state)
            if state["outcome"] == "redemarrage":
                if system.reboot():
                    # systemd stops this pass as the server goes down; still
                    # here a quarter of an hour later, the reboot did not happen.
                    system.sleep(REBOOT_LOST.total_seconds())
                    state["checked_at"] = stamp(system.clock())
                    fail(state, "redémarrage demandé sans effet")
                else:
                    fail(state, "commande de redémarrage refusée")
                state["reboot"] = None  # Not ours: a later boot is not checked as such.
                save(state)
        except Exception as error:  # noqa: BLE001 - recorded, then the unit fails.
            # From the last write of this pass, or else the previous state:
            # a reboot request it held is kept, to compare boots later.
            state = saved or dict(new_state(args.mode, system.clock(), previous),
                                  reboot=previous.get("reboot"))
            reason = f"erreur {type(error).__name__} : {error}"[:200]
            state["last_error"] = {"at": stamp(system.clock()), "reason": reason}
            if state.get("transaction") in ("en_cours", "success") or state.get("reboot"):
                # Packages moved, or a reboot may have happened: a person looks first.
                fail(state, reason)
            else:
                state.update(outcome="erreur", reason=reason)
            save(state)
            return 1
        json.dump(state, sys.stdout, indent=1, sort_keys=True, ensure_ascii=False)
        sys.stdout.write("\n")
        return 1 if state["failure"] else 0


if __name__ == "__main__":
    sys.exit(main())
