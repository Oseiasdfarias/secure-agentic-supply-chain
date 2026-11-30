"""Network policy as code (lab challenge F): compose.yaml is checked on every CI run, so a new service on the
egress network, a port bound to 0.0.0.0 or masquerading switched back on fails the build."""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = yaml.safe_load((ROOT / "compose.yaml").read_text())
SERVICES = COMPOSE["services"]
EGRESS_GATEWAYS = {"egress-proxy"}
HOST_RELAYS = {"model-endpoint"}  # host network, binds only to the Docker gateway address
APP_SERVICES = sorted(set(SERVICES) - EGRESS_GATEWAYS - HOST_RELAYS)


def networks_of(name: str) -> set[str]:
    nets = SERVICES[name].get("networks", [])
    return set(nets if isinstance(nets, list) else nets.keys())


def test_private_network_has_no_route_out():
    private = COMPOSE["networks"]["private"]
    assert private["driver_opts"]["com.docker.network.bridge.enable_ip_masquerade"] == "false"


def test_only_the_egress_proxy_reaches_the_internet():
    on_egress = {name for name in SERVICES if "egress" in networks_of(name)}
    assert on_egress == EGRESS_GATEWAYS


@pytest.mark.parametrize("name", APP_SERVICES)
def test_every_service_is_on_the_private_network_only(name):
    assert networks_of(name) == {"private"}
    assert "network_mode" not in SERVICES[name]


@pytest.mark.parametrize("name", sorted(SERVICES))
def test_published_ports_bind_to_localhost(name):
    for port in SERVICES[name].get("ports", []):
        assert str(port).startswith("127.0.0.1:"), f"{name}: {port}"


@pytest.mark.parametrize("name", sorted(SERVICES))
def test_no_privilege_escalation(name):
    assert "no-new-privileges:true" in SERVICES[name].get("security_opt", [])


def test_the_host_relay_binds_only_to_the_docker_gateway():
    command = " ".join(SERVICES["model-endpoint"]["command"])
    assert "bind=172.31.250.1" in command
    assert "TCP:127.0.0.1:11434" in command


def test_the_allowlist_is_exactly_the_model_endpoint_and_openai():
    allow = (ROOT / "infra/egress-proxy/allowlist").read_text().split()
    assert allow == [r"^http://host\.docker\.internal:11435/", r"^api\.openai\.com:443$"]
    conf = (ROOT / "infra/egress-proxy/tinyproxy.conf").read_text()
    assert "FilterDefaultDeny Yes" in conf
    assert "FilterURLs On" in conf  # host-only filtering let any port of an allowed host through


# Exceptions are listed, not implied: these images write to their own filesystem (data, caches)
WRITABLE_ROOT = {"keycloak", "opensearch"}


@pytest.mark.parametrize("name", sorted(SERVICES))
def test_every_service_drops_all_capabilities(name):
    assert SERVICES[name].get("cap_drop") == ["ALL"], name


@pytest.mark.parametrize("name", sorted(set(SERVICES) - WRITABLE_ROOT))
def test_root_filesystems_are_read_only(name):
    assert SERVICES[name].get("read_only") is True, name


@pytest.mark.parametrize("name", sorted(n for n, s in SERVICES.items() if "build" in s))
def test_built_images_run_as_a_non_root_user(name):
    build = SERVICES[name]["build"]
    context = ROOT / (build["context"] if isinstance(build, dict) else build)
    dockerfile = (
        context / build.get("dockerfile", "Dockerfile") if isinstance(build, dict) else context / "Dockerfile"
    )
    users = [line.split()[1] for line in dockerfile.read_text().splitlines() if line.startswith("USER ")]
    assert users, f"{name}: no USER"
    assert users[-1] not in {"root", "0"}, name


def test_no_override_files_or_profiles_bypass_these_checks():
    assert not list(ROOT.glob("compose.override.y*ml"))
    assert not list(ROOT.glob("docker-compose*.y*ml"))
    assert not any("profiles" in s for s in SERVICES.values())


def test_external_dns_is_disabled_for_internal_services():
    for name in APP_SERVICES:
        assert SERVICES[name].get("dns") == ["127.0.0.1"], name


def test_the_relay_accepts_only_the_egress_network():
    egress = COMPOSE["networks"]["egress"]["ipam"]["config"][0]["subnet"]
    command = " ".join(SERVICES["model-endpoint"]["command"])
    assert f"range={egress}" in command
