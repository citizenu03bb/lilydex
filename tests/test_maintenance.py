import ast
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pokeprice import maintenance
from pokeprice.manage import send_brief, send_maintenance_alert
from test_todo import Channel
from test_reservations import shop  # noqa: F401 - fixture

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 5, 6, 10, tzinfo=timezone.utc)

def live_report(**changes):
    """A fresh report on the real clock, for paths that read ``datetime.now``."""
    now = datetime.now(timezone.utc)
    return report(checked_at=now.isoformat(),
                  backup={"result": "success", "verified_at": now.isoformat(), "error": None},
                  **changes)


UPDATEINFO = """\
ELSA-2026-20114   Critical/Sec.  NetworkManager-1:1.48.10-5.0.3.el9_9.aarch64
ELSA-2026-20114   Critical/Sec.  NetworkManager-libnm-1:1.48.10-5.0.3.el9_9.aarch64
ELSA-2026-9317    Important/Sec. openssl-1:3.5.1-4.0.1.el9_9.aarch64
ELSA-2026-9320    Moderate/Sec.  curl-7.76.1-35.el9_9.aarch64
ELSA-2026-9321    Low/Sec.       vim-minimal-2:8.2.2637-23.el9_9.aarch64
ELSA-2026-9322    Unknown/Sec.   tzdata-2026c-1.el9.noarch
"""

UPGRADES = """\
NetworkManager.aarch64
kernel-uek-modules-extra-netfilter.aarch64
openssl.aarch64
openssl.aarch64

"""


def report(**changes):
    base = {
        "format": maintenance.FORMAT,
        "checked_at": (NOW - timedelta(hours=1)).isoformat(),
        "errors": {},
        "security": {"advisories": 0, "by_severity": dict.fromkeys(maintenance.SEVERITIES, 0),
                     "critical": []},
        "updates": 0,
        "reboot_needed": False,
        "failed_units": [],
        "backup": {"result": "success", "verified_at": (NOW - timedelta(hours=3)).isoformat(),
                   "error": None},
        "disk_percent": 40,
        "crypto_policy": "DEFAULT:PQ",
    }
    base.update(changes)
    return base


def written(tmp_path, data):
    path = tmp_path / "maintenance.json"
    path.write_text(json.dumps(data))
    return path


def test_security_advisories_are_counted_once_per_severity():
    parsed = maintenance.parse_security(UPDATEINFO)
    assert parsed["advisories"] == 5
    assert parsed["by_severity"] == {"Critical": 1, "Important": 1, "Moderate": 1, "Low": 1,
                                     "Unknown": 1}
    assert parsed["critical"] == ["ELSA-2026-20114"]
    assert maintenance.parse_security("") == {
        "advisories": 0, "by_severity": dict.fromkeys(maintenance.SEVERITIES, 0), "critical": []}


def test_pending_updates_count_each_package_once_whatever_its_name_length():
    assert maintenance.parse_upgrades(UPGRADES) == 3
    assert maintenance.parse_upgrades("") == 0


def test_failed_units_keep_only_their_names():
    text = "pokeprice-media-cache.service loaded failed failed Nettoyage\n● dnf-makecache.service loaded failed failed x\n"
    assert maintenance.parse_failed_units(text) == ["dnf-makecache.service",
                                                    "pokeprice-media-cache.service"]


class Runner:
    """dnf, needs-restarting, systemctl and update-crypto-policies, scripted."""

    def __init__(self, broken=(), show=0):
        self.broken, self.show = broken, show

    def __call__(self, command, timeout=600):
        name = command[0] if command[0] != "dnf" else command[2]
        if name in self.broken:
            raise subprocess.TimeoutExpired(command, timeout)
        outputs = {
            "updateinfo": (0, UPDATEINFO),
            "repoquery": (0, UPGRADES),
            "needs-restarting": (1, "Reboot is required to fully utilize these updates.\n"),
            "update-crypto-policies": (0, "DEFAULT:PQ\n"),
        }
        if command[:2] == ["systemctl", "show"]:
            returncode, stdout = self.show, "exit-code\n"
        elif command[0] == "systemctl":
            returncode, stdout = 0, "pokeprice-media-cache.service loaded failed failed x\n"
        else:
            returncode, stdout = outputs[name]
        return subprocess.CompletedProcess(command, returncode, stdout, "")


def test_collect_records_every_probe_and_survives_a_broken_one(tmp_path):
    status = tmp_path / "backup-status.json"
    status.write_text(json.dumps({"local": {"verified_at": "2026-12-05T02:03:00+00:00"},
                                  "last_error": None}))
    data = maintenance.collect(str(status), runner=Runner(broken=("updateinfo",)),
                               clock=lambda: NOW)
    assert data["format"] == maintenance.FORMAT
    assert data["checked_at"] == "2026-12-05T06:10:00+00:00"
    assert data["security"] is None and data["errors"] == {"security": "TimeoutExpired"}
    assert data["updates"] == 3 and data["reboot_needed"] is True
    assert data["failed_units"] == ["pokeprice-media-cache.service"]
    assert data["backup"] == {"result": "exit-code", "verified_at": "2026-12-05T02:03:00+00:00",
                              "error": None}
    assert 0 <= data["disk_percent"] <= 100 and data["crypto_policy"] == "DEFAULT:PQ"


def test_the_file_is_replaced_atomically_and_readable_by_all(tmp_path):
    path = tmp_path / "maintenance.json"
    path.write_text("{}")
    maintenance.write_atomic(str(path), report())
    assert json.loads(path.read_text())["crypto_policy"] == "DEFAULT:PQ"
    assert path.stat().st_mode & 0o777 == 0o644
    assert [p.name for p in tmp_path.iterdir()] == ["maintenance.json"]


def test_nothing_to_do_adds_no_server_line(tmp_path):
    assert maintenance.server_line(written(tmp_path, report()), NOW) is None


def test_the_server_line_counts_what_needs_action(tmp_path):
    security = maintenance.parse_security(UPDATEINFO)
    data = report(security=security, updates=3, reboot_needed=True,
                  failed_units=["pokeprice-media-cache.service"], disk_percent=91,
                  crypto_policy="DEFAULT",
                  backup={"result": "success", "verified_at": (NOW - timedelta(hours=40)).isoformat(),
                          "error": None})
    line = maintenance.server_line(written(tmp_path, data), NOW)
    assert line == (
        "Serveur : 5 avis de sécurité (1 critique, 1 important, 1 modéré, 1 faible, 1 sans niveau), "
        "3 paquet(s) à mettre à jour, redémarrage nécessaire, 1 service(s) en échec, "
        "sauvegarde vieille de 40 h, disque plein à 91 %, "
        "politique crypto DEFAULT au lieu de DEFAULT:PQ."
    )
    assert "media-cache" not in line  # Numbers only, as for the rest of the brief.


def test_plain_updates_and_thresholds_alone_stay_quiet(tmp_path):
    data = report(updates=12, disk_percent=85,
                  backup={"result": "success", "verified_at": (NOW - timedelta(hours=35)).isoformat(),
                          "error": None})
    assert maintenance.server_line(written(tmp_path, data), NOW) is None


@pytest.mark.parametrize("data,expected", [
    (None, "Serveur : état de maintenance absent."),
    ("{not json", "Serveur : état de maintenance illisible."),
    (report(checked_at=(NOW - timedelta(hours=49)).isoformat()),
     "Serveur : état de maintenance vieux de 49 h."),
    (report(errors={"updates": "RuntimeError"}, updates=None),
     "Serveur : 1 vérification(s) en échec."),
    (report(backup={"result": "exit-code", "verified_at": NOW.isoformat(), "error": None}),
     "Serveur : dernière sauvegarde en échec."),
    (report(backup={"result": "success", "verified_at": None, "error": "missing"}),
     "Serveur : sauvegarde introuvable."),
    (report(format=None), "Serveur : collecteur de maintenance à réinstaller (format différent)."),
])
def test_missing_stale_or_broken_states_are_said(tmp_path, data, expected):
    path = tmp_path / "maintenance.json"
    if isinstance(data, dict):
        path.write_text(json.dumps(data))
    elif data is not None:
        path.write_text(data)
    assert maintenance.server_line(path, NOW) == expected


def test_the_brief_ends_with_the_server_line_only_when_configured(shop, tmp_path):
    _, store, _ = shop
    path = written(tmp_path, live_report(reboot_needed=True))
    assert "Serveur" not in send_brief(store, maintenance="")["text"]
    text = send_brief(store, maintenance=str(path))["text"]
    assert text.splitlines()[-1] == "Serveur : redémarrage nécessaire."
    missing = send_brief(store, maintenance=str(tmp_path / "absent.json"))["text"]
    assert missing.splitlines()[-1] == "Serveur : état de maintenance absent."


def test_the_alert_leaves_once_per_new_state(tmp_path):
    state = tmp_path / "alerts.json"
    critical = maintenance.parse_security(UPDATEINFO)
    path = written(tmp_path, report(security=critical, failed_units=["a.service"]))
    push = Channel("webpush")
    first = send_maintenance_alert(None, str(path), str(state), channels=[push], now=NOW)
    assert first["new"] == 2 and first["notified"] == ["webpush"]
    assert push.sent[0][:2] == ("Le serveur demande une intervention",
                                "Serveur : 1 avis de sécurité critique(s), 1 service(s) en échec.\n/gestion")
    # Same state the next day: nothing is sent again.
    assert send_maintenance_alert(None, str(path), str(state), channels=[push], now=NOW)["new"] == 0
    assert len(push.sent) == 1
    # Resolved, then failing again: a new alert.
    written(tmp_path, report())
    send_maintenance_alert(None, str(path), str(state), channels=[push], now=NOW)
    written(tmp_path, report(failed_units=["a.service"]))
    send_maintenance_alert(None, str(path), str(state), channels=[push], now=NOW)
    assert len(push.sent) == 2


def test_an_unsent_alert_is_tried_again(tmp_path):
    state = tmp_path / "alerts.json"
    path = written(tmp_path, report(failed_units=["a.service"]))
    with pytest.raises(RuntimeError, match="non envoyée"):
        send_maintenance_alert(None, str(path), str(state), channels=[Channel("ntfy", fail=True)],
                               now=NOW)
    assert not state.exists()
    push = Channel("webpush")
    assert send_maintenance_alert(None, str(path), str(state), channels=[push], now=NOW)["new"] == 1


def test_a_stale_or_missing_report_sends_nothing(tmp_path):
    state = tmp_path / "alerts.json"
    push = Channel("webpush")
    stale = written(tmp_path, report(failed_units=["a.service"],
                                     checked_at=(NOW - timedelta(hours=60)).isoformat()))
    assert send_maintenance_alert(None, str(stale), str(state), channels=[push], now=NOW) == {
        "skipped": "stale"}
    assert send_maintenance_alert(None, str(tmp_path / "none.json"), str(state), channels=[push],
                                  now=NOW) == {"skipped": "missing"}
    assert push.sent == []


def test_units_run_the_root_copy_before_the_brief():
    service = (ROOT / "deploy/pokeprice-maintenance.service").read_text()
    timer = (ROOT / "deploy/pokeprice-maintenance.timer").read_text()
    alert = (ROOT / "deploy/pokeprice-maintenance-alert.service").read_text()
    brief = (ROOT / "deploy/pokeprice-brief.service").read_text()
    lines = service.splitlines()
    assert not any(line.startswith("User=") for line in lines)
    assert not any(line.startswith("Exec") and "/opt/pokeprice" in line for line in lines)
    assert "ExecStart=/usr/bin/python3 -I /usr/local/libexec/pokeprice-maintenance" in service
    assert "01,07,13,19:10:00 Europe/Paris" in timer and "Persistent=true" in timer
    assert "User=pokeprice" in alert and "maintenance-alert" in alert
    assert "POKEPRICE_MAINTENANCE_FILE=/var/lib/pokeprice/maintenance.json" in brief


def test_the_collector_stays_runnable_by_the_system_python():
    # Oracle Linux 9 runs it with Python 3.9 and no virtual environment.
    source = (ROOT / "src/pokeprice/maintenance.py").read_text()
    assert "from ." not in source and "import pokeprice" not in source
    ast.parse(source, feature_version=(3, 9))


def test_severities_agree_with_their_count(tmp_path):
    security = {"advisories": 4, "critical": [],
                "by_severity": {"Critical": 0, "Important": 2, "Moderate": 1, "Low": 0, "Unknown": 1}}
    line = maintenance.server_line(written(tmp_path, report(security=security)), NOW)
    assert line == "Serveur : 4 avis de sécurité (2 importants, 1 modéré, 1 sans niveau)."


def test_an_alert_waits_for_a_collector_of_the_same_format(tmp_path):
    push = Channel("webpush")
    path = written(tmp_path, report(failed_units=["a.service"], format=None))
    assert send_maintenance_alert(None, str(path), str(tmp_path / "alerts.json"), channels=[push],
                                  now=NOW) == {"skipped": "format"}
    assert push.sent == []


def test_a_backup_probe_failure_is_a_check_failure_not_a_failed_backup(tmp_path):
    status = tmp_path / "backup-status.json"
    status.write_text(json.dumps({"local": {"verified_at": NOW.isoformat()}, "last_error": None}))
    data = maintenance.collect(str(status), runner=Runner(show=1), clock=lambda: NOW)
    assert data["backup"] is None and data["errors"] == {"backup": "RuntimeError"}
    line = maintenance.server_line(written(tmp_path, report(backup=None, errors=data["errors"])), NOW)
    assert line == "Serveur : sauvegarde introuvable, 1 vérification(s) en échec."


def test_the_title_names_the_server_when_nothing_else_waits(shop, tmp_path):
    _, store, _ = shop
    path = written(tmp_path, live_report(reboot_needed=True))
    assert send_brief(store, maintenance=str(path))["title"] == "Le serveur demande une action"
    quiet = written(tmp_path, live_report())
    assert send_brief(store, maintenance=str(quiet))["title"] == "Rien ne t’attend aujourd’hui"


def test_the_alert_unit_never_alerts_about_itself(tmp_path):
    data = report(failed_units=[maintenance.ALERT_UNIT, "a.service"])
    assert maintenance.alert_keys(data) == ["service:a.service"]
    assert maintenance.action_items(data, NOW) == ["2 service(s) en échec"]


def test_a_damaged_state_or_report_never_silences_alerts_for_good(tmp_path):
    state = tmp_path / "alerts.json"
    state.write_text("{tronqu")
    push = Channel("webpush")
    path = written(tmp_path, report(failed_units=["a.service"]))
    assert send_maintenance_alert(None, str(path), str(state), channels=[push], now=NOW)["new"] == 1
    assert json.loads(state.read_text()) == {"notified": ["service:a.service"]}
    path.write_text(json.dumps({"format": maintenance.FORMAT}))
    assert send_maintenance_alert(None, str(path), str(state), channels=[push],
                                  now=NOW) == {"skipped": "unreadable"}
