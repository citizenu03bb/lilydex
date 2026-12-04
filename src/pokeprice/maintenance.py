"""Server maintenance state: collected as root, read by the brief as ``pokeprice``.

This file is both a module and a script. The root timer runs an installed,
root-owned copy with the system Python (3.9 on Oracle Linux 9), never the
application's virtual environment: keep it standard library only and 3.9-compatible.
It never calls the application, and a failing probe is recorded, not raised.
"""

import json
import os
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

# The root copy is reinstalled by hand: the brief refuses a file of another format.
FORMAT = 1
DEFAULT_OUTPUT = "/var/lib/pokeprice/maintenance.json"
BACKUP_STATUS = "/srv/pokeprice/inventory/backup-status.json"
EXPECTED_POLICY = "DEFAULT:PQ"
SEVERITIES = ("Critical", "Important", "Moderate", "Low", "Unknown")
STALE_HOURS = 48
BACKUP_HOURS = 36
DISK_PERCENT = 85


def now_utc():
    return datetime.now(timezone.utc)


def parse_security(text):
    """``dnf -q updateinfo list --security``: advisories counted once per severity."""
    advisories = {}
    for line in text.splitlines():
        fields = line.split()
        if len(fields) < 3 or not fields[1].endswith("/Sec."):
            continue
        severity = fields[1][: -len("/Sec.")]
        advisories[fields[0]] = severity if severity in SEVERITIES else "Unknown"
    counts = {severity: 0 for severity in SEVERITIES}
    for severity in advisories.values():
        counts[severity] += 1
    critical = sorted(name for name, severity in advisories.items() if severity == "Critical")
    return {"advisories": len(advisories), "by_severity": counts, "critical": critical}


def parse_check_update(text):
    """``dnf -q check-update``: one package per ``name.arch version repo`` line."""
    packages = set()
    for line in text.splitlines():
        if line.startswith("Obsoleting"):
            break  # The obsoletes section repeats packages already listed.
        fields = line.split()
        if len(fields) == 3 and "." in fields[0] and not line[0].isspace():
            packages.add(fields[0])
    return len(packages)


def parse_failed_units(text):
    """``systemctl list-units --failed --plain --no-legend``: the unit names."""
    names = (line.strip().lstrip("●*").split() for line in text.splitlines())
    return sorted(fields[0] for fields in names if fields)


def disk_percent(path="/"):
    """Used space as ``df`` counts it: blocks reserved for root are not available."""
    stat = os.statvfs(path)
    used = (stat.f_blocks - stat.f_bfree) * stat.f_frsize
    available = stat.f_bavail * stat.f_frsize
    return round(100 * used / (used + available)) if used + available else 0


def run(command, timeout=600):
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout,
                          env={"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C"})


def backup_state(status_path, systemctl=run):
    state = {"result": None, "verified_at": None, "error": None}
    try:
        shown = systemctl(["systemctl", "show", "pokeprice-backup.service",
                           "--property=Result", "--value"], timeout=30)
        state["result"] = shown.stdout.strip() or None
    except Exception as error:  # noqa: BLE001 - recorded, the file is still written.
        state["error"] = type(error).__name__
    try:
        with open(status_path, encoding="utf-8") as handle:
            status = json.load(handle)
        state["verified_at"] = (status.get("local") or {}).get("verified_at")
        if status.get("last_error"):
            state["error"] = "last_error"
    except FileNotFoundError:
        state["error"] = state["error"] or "missing"
    except Exception as error:  # noqa: BLE001
        state["error"] = type(error).__name__
    return state


def collect(backup_status=BACKUP_STATUS, runner=run, clock=now_utc):
    """Every probe on its own: one failure leaves the others' answers in place."""
    report = {"format": FORMAT, "checked_at": clock().isoformat(timespec="seconds"),
              "errors": {}}

    def probe(name, function):
        try:
            return function()
        except Exception as error:  # noqa: BLE001
            report["errors"][name] = type(error).__name__
            return None

    def security():
        result = runner(["dnf", "-q", "updateinfo", "list", "--security"])
        if result.returncode != 0:
            raise RuntimeError("dnf updateinfo")
        return parse_security(result.stdout)

    def updates():
        result = runner(["dnf", "-q", "check-update"])
        if result.returncode not in (0, 100):  # 100: updates are available.
            raise RuntimeError("dnf check-update")
        return parse_check_update(result.stdout)

    def reboot():
        result = runner(["needs-restarting", "-r"], timeout=120)
        if result.returncode not in (0, 1):
            raise RuntimeError("needs-restarting")
        return result.returncode == 1

    def failed():
        result = runner(["systemctl", "list-units", "--failed", "--plain", "--no-legend"],
                        timeout=30)
        if result.returncode != 0:
            raise RuntimeError("systemctl")
        return parse_failed_units(result.stdout)

    def policy():
        result = runner(["update-crypto-policies", "--show"], timeout=30)
        if result.returncode != 0:
            raise RuntimeError("update-crypto-policies")
        return result.stdout.strip()

    report["security"] = probe("security", security)
    report["updates"] = probe("updates", updates)
    report["reboot_needed"] = probe("reboot", reboot)
    report["failed_units"] = probe("failed_units", failed)
    report["backup"] = probe("backup", lambda: backup_state(backup_status, runner))
    report["disk_percent"] = probe("disk", disk_percent)
    report["crypto_policy"] = probe("crypto_policy", policy)
    return report


def write_atomic(path, report):
    """Readers see the old file or the new one, never half of it; mode 0644."""
    directory = os.path.dirname(os.path.abspath(path))
    descriptor, temporary = tempfile.mkstemp(prefix=".maintenance-", dir=directory)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=1, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    except BaseException:
        if os.path.exists(temporary):
            os.unlink(temporary)
        raise


def parse_time(value):
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def hours_since(value, now):
    return (now - parse_time(value)).total_seconds() / 3600


def read_report(path):
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def server_line(path, now=None):
    """The brief's "Serveur" line, or None when nothing needs action. Never raises."""
    now = now or now_utc()
    try:
        report = read_report(path)
        age = hours_since(report["checked_at"], now)
    except FileNotFoundError:
        return "Serveur : état de maintenance absent."
    except Exception:  # noqa: BLE001 - the brief always leaves.
        return "Serveur : état de maintenance illisible."
    if age > STALE_HOURS:
        return f"Serveur : état de maintenance vieux de {int(age)} h."
    if report.get("format") != FORMAT:
        return "Serveur : collecteur de maintenance à réinstaller (format différent)."
    try:
        items = action_items(report, now)
    except Exception:  # noqa: BLE001
        return "Serveur : état de maintenance illisible."
    return "Serveur : " + ", ".join(items) + "." if items else None


def action_items(report, now):
    items = []
    security = report.get("security")
    if security and security.get("advisories"):
        counts = security["by_severity"]
        labels = {"Critical": "critique", "Important": "important", "Moderate": "modéré",
                  "Low": "faible", "Unknown": "sans niveau"}

        def label(severity):
            word = labels[severity]
            return word + "s" if counts[severity] > 1 and severity != "Unknown" else word

        detail = ", ".join(f"{counts[s]} {label(s)}" for s in SEVERITIES if counts.get(s))
        items.append(f"{security['advisories']} avis de sécurité ({detail})")
        if report.get("updates"):
            items.append(f"{report['updates']} paquet(s) à mettre à jour")
    if report.get("reboot_needed"):
        items.append("redémarrage nécessaire")
    if report.get("failed_units"):
        items.append(f"{len(report['failed_units'])} service(s) en échec")
    backup = report.get("backup") or {}
    verified = backup.get("verified_at")
    if not verified:
        items.append("sauvegarde introuvable")
    else:
        age = hours_since(verified, now)
        if age > BACKUP_HOURS:
            items.append(f"sauvegarde vieille de {int(age)} h")
    # A missing status file is already "introuvable": one failure, one item.
    if backup.get("result") not in (None, "success") or backup.get("error") not in (None, "missing"):
        items.append("dernière sauvegarde en échec")
    disk = report.get("disk_percent")
    if disk is not None and disk > DISK_PERCENT:
        items.append(f"disque plein à {disk} %")
    policy = report.get("crypto_policy")
    if policy is not None and policy != EXPECTED_POLICY:
        items.append(f"politique crypto {policy} au lieu de {EXPECTED_POLICY}")
    unchecked = sorted(set(report.get("errors") or {}) - {"backup"})
    if unchecked:
        items.append(f"{len(unchecked)} vérification(s) en échec")
    return items


def alert_keys(report):
    """What deserves an immediate alert: Critical advisories and failed units."""
    security = report.get("security") or {}
    return sorted(["avis:" + name for name in security.get("critical") or []]
                  + ["service:" + name for name in report.get("failed_units") or []])


def alert_text(keys):
    critical = sum(key.startswith("avis:") for key in keys)
    failed = sum(key.startswith("service:") for key in keys)
    parts = []
    if critical:
        parts.append(f"{critical} avis de sécurité critique(s)")
    if failed:
        parts.append(f"{failed} service(s) en échec")
    return "Le serveur demande une intervention", "Serveur : " + ", ".join(parts) + "."


def main(argv=None):
    import argparse

    parser = argparse.ArgumentParser(description="État de maintenance du serveur (root).")
    parser.add_argument("--output", default=DEFAULT_OUTPUT)
    parser.add_argument("--backup-status", default=BACKUP_STATUS)
    args = parser.parse_args(argv)
    report = collect(args.backup_status)
    write_atomic(args.output, report)
    json.dump(report, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")


if __name__ == "__main__":
    main()
