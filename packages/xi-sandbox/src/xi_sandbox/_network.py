from microsandbox import (
    Action,
    Destination,
    Network,
    NetworkPolicy,
    Protocol,
    Rule,
    TlsConfig,
)


def guest_network(hosts: tuple[str, ...]) -> Network:
    if not hosts:
        return Network.none()
    rules = tuple(
        Rule.allow(
            destination=Destination.domain(host), protocol=Protocol.TCP, port=443
        )
        for host in hosts
    )
    return Network(
        # Strict hostname rules need the HTTPS request authority.
        tls=TlsConfig(),
        policy=NetworkPolicy(
            default_ingress=Action.DENY,
            default_egress=Action.DENY,
            rules=(*Rule.allow_dns(), *rules),
        ),
    )
