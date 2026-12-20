"""The UniFi topology the auto-placer reads: LLDP links, uplinks, STP priorities, clients."""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import httpx

from app.services.unifi_topology import fetch_unifi_topology

_DEVICES = [
    {"mac": "AA:00:00:00:00:01", "type": "udm", "name": "gateway"},
    {"mac": "AA:00:00:00:00:02", "type": "usw", "name": "core", "stp_priority": "4096",
     "uplink": {"mac": "AA:00:00:00:00:01"},
     "lldp_table": [{"chassis_id": "AA:00:00:00:00:03"}, {"chassis_id": "aa:00:00:00:00:02"}]},
    {"mac": "AA:00:00:00:00:03", "type": "uap", "name": "ap", "uplink": {"uplink_mac": "AA:00:00:00:00:02"}},
    {"mac": "AA:00:00:00:00:04", "type": "usw", "name": "edge", "config": {"stp_priority": 32768}},
    {"mac": "AA:00:00:00:00:05", "type": "usw", "name": "odd", "stp_priority": "not-a-number"},
]
_CLIENTS = [
    {"mac": "BB:00:00:00:00:01", "ap_mac": "AA:00:00:00:00:03"},
    {"mac": "BB:00:00:00:00:02", "sw_mac": "AA:00:00:00:00:02"},
    {"mac": "BB:00:00:00:00:03"},
    {"ap_mac": "AA:00:00:00:00:03"},
]


class _Controller:
    def __init__(self, *, login_ok: bool = True, devices: Any = None, clients: Any = None) -> None:
        self.login_ok = login_ok
        self.devices = _DEVICES if devices is None else devices
        self.clients = _CLIENTS if clients is None else clients
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path
        if request.method == "POST":
            if not self.login_ok:
                return httpx.Response(401, json={})
            return httpx.Response(200, json={}, headers={"set-cookie": "TOKEN=abc; Path=/"})
        if path.endswith("/stat/device"):
            return httpx.Response(200, json={"data": self.devices})
        if path.endswith("/stat/sta"):
            return httpx.Response(200, json={"data": self.clients})
        return httpx.Response(404)


def _patched(handler: _Controller) -> Any:
    real = httpx.AsyncClient

    def factory(**kwargs: Any) -> httpx.AsyncClient:
        kwargs.pop("verify", None)
        return real(transport=httpx.MockTransport(handler), **kwargs)

    return patch("app.services.unifi_topology.httpx.AsyncClient", factory)


async def _topology(handler: _Controller) -> dict[str, Any]:
    with _patched(handler):
        return await fetch_unifi_topology("ctl.lan", 443, "default", "user", "pw")


async def test_reads_links_uplinks_stp_and_clients() -> None:
    topo = await _topology(_Controller())
    assert topo["lldp_edges"] == [("aa:00:00:00:00:02", "aa:00:00:00:00:03")]  # a self-link is dropped
    assert topo["device_uplinks"] == {
        "aa:00:00:00:00:02": "aa:00:00:00:00:01",
        "aa:00:00:00:00:03": "aa:00:00:00:00:02",
    }
    assert topo["stp_priorities"] == {"aa:00:00:00:00:02": 4096, "aa:00:00:00:00:04": 32768}
    assert topo["infra_macs"]["aa:00:00:00:00:01"] == {"type": "router", "name": "gateway"}
    assert topo["infra_macs"]["aa:00:00:00:00:03"]["type"] == "ap"
    assert topo["client_uplinks"] == {
        "bb:00:00:00:00:01": "aa:00:00:00:00:03",
        "bb:00:00:00:00:02": "aa:00:00:00:00:02",
    }


async def test_only_the_login_writes() -> None:
    handler = _Controller()
    await _topology(handler)
    assert [r.method for r in handler.requests if r.method != "GET"] == ["POST"]


async def test_a_refused_login_gives_an_empty_topology() -> None:
    topo = await _topology(_Controller(login_ok=False))
    assert topo == {
        "lldp_edges": [], "client_uplinks": {}, "infra_macs": {}, "device_uplinks": {}, "stp_priorities": {},
    }


async def test_a_controller_with_no_devices_endpoint_is_empty_not_an_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(200, json={}, headers={"set-cookie": "TOKEN=abc; Path=/"})
        return httpx.Response(404)

    real = httpx.AsyncClient
    with patch(
        "app.services.unifi_topology.httpx.AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(handler), **{k: v for k, v in kw.items() if k != "verify"}),
    ):
        topo = await fetch_unifi_topology("ctl.lan", 443, "default", "user", "pw")
    assert topo["infra_macs"] == {} and topo["client_uplinks"] == {}
