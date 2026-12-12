"""Parse operator-imported Linux socket listing text as host-local evidence."""
from core.skill_interface import Skill


def review(records):
    listeners = []
    for record in records:
        for line in record["observation"].splitlines():
            cols = line.split()
            if len(cols) < 5 or cols[0] not in {"LISTEN", "UNCONN"}:
                continue
            address, sep, port = cols[3].rpartition(":")
            if sep and address and port.isascii() and port.isdecimal() and len(port) <= 5 and 1 <= int(port) <= 65535:
                listeners.append({"evidence_id": record["id"], "binding": address, "port": int(port),
                                  "local_state": cols[0], "remote_reachability": "unknown"})
    return {"local_sockets": listeners}


SKILL = Skill("scan-result-analysis", review)
