"""Only allow an explicitly chosen private LAN address."""

from ipaddress import IPv4Address, IPv4Network

PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def local_address(value):
    address = IPv4Address(value)
    if not any(address in network for network in PRIVATE):
        raise ValueError("Escolha um IPv4 privado da rede local.")
    return str(address)
