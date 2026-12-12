"""Immutable laboratory address boundaries."""
from ipaddress import IPv4Address, IPv4Network


EXCLUDED = {"192.168.56.1", "192.168.56.150"}
LAB = IPv4Network("192.168.56.0/24")


def scope(asset: IPv4Address) -> str | None:
    if str(asset) in EXCLUDED:
        return "Explicitly excluded address"
    if asset not in LAB or asset in (LAB.network_address, LAB.broadcast_address):
        return "Outside configured lab host scope"
    return None
