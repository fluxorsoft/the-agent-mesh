"""Chapter 11's fix, as a test: only the gateway (and the agents' own services) share a network with the agents."""
import pathlib

import yaml

C = yaml.safe_load((pathlib.Path(__file__).parents[1] / "local" / "docker-compose.yml").read_text(encoding="utf-8"))
S = C["services"]


def nets(svc: str) -> set[str]:
    n = S[svc].get("networks", ["default"])
    return set(n if isinstance(n, list) else n.keys())


def test_agent_networks_are_internal():
    assert C["networks"]["fx_net"]["internal"] is True
    assert C["networks"]["mcp_net"]["internal"] is True


def test_agents_are_only_on_their_own_networks():
    assert nets("fx_agent") == {"fx_net"}
    assert nets("fx_rates_mcp") == {"mcp_net", "mcp_egress"}


def test_front_services_cannot_reach_the_agents():
    for svc in ("ask_fern", "guard", "tools", "postgres", "ollama"):
        assert not nets(svc) & {"fx_net", "mcp_net", "mcp_egress"}, svc


def test_only_the_mcp_server_uses_its_egress_network():
    assert [s for s in S if "mcp_egress" in nets(s)] == ["fx_rates_mcp"]


def test_ports_bind_to_loopback_only():
    for name, svc in S.items():
        for p in svc.get("ports", []):
            assert str(p).startswith("127.0.0.1:"), (name, p)
