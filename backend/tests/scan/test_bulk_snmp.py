"""POST /api/v1/scan/bulk-snmp: switch SNMP polling on or off for many devices."""

from __future__ import annotations

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import InventoryDevice


async def _add(db: AsyncSession, ip: str, status: str = "approved") -> InventoryDevice:
    row = InventoryDevice(ip=ip, status=status, discovery_source="scan", discovery_sources=["scan"])
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def test_requires_auth(client: AsyncClient) -> None:
    res = await client.post("/api/v1/scan/bulk-snmp", json={"device_ids": [], "snmp_enabled": True})
    assert res.status_code == 401


async def test_enables_the_listed_approved_devices(client: AsyncClient, headers: dict, db_session: AsyncSession) -> None:
    a, b = await _add(db_session, "10.0.0.1"), await _add(db_session, "10.0.0.2")
    res = await client.post(
        "/api/v1/scan/bulk-snmp", headers=headers,
        json={"device_ids": [a.id], "snmp_enabled": True, "snmp_community": "lab", "snmp_port": 1161},
    )
    assert res.json() == {"updated": 1, "snmp_enabled": True}
    await db_session.refresh(a)
    await db_session.refresh(b)
    assert (a.snmp_enabled, a.snmp_community, a.snmp_port) == (True, "lab", 1161)
    assert (b.snmp_enabled, b.snmp_community, b.snmp_port) == (False, "public", 161)


async def test_an_empty_list_means_every_approved_device(
    client: AsyncClient, headers: dict, db_session: AsyncSession
) -> None:
    approved = await _add(db_session, "10.0.0.1")
    pending = await _add(db_session, "10.0.0.2", status="pending")
    res = await client.post("/api/v1/scan/bulk-snmp", headers=headers, json={"device_ids": [], "snmp_enabled": True})
    assert res.json()["updated"] == 1
    await db_session.refresh(approved)
    await db_session.refresh(pending)
    assert approved.snmp_enabled is True
    assert pending.snmp_enabled is False


async def test_disables_and_leaves_the_community_alone(
    client: AsyncClient, headers: dict, db_session: AsyncSession
) -> None:
    row = await _add(db_session, "10.0.0.1")
    row.snmp_enabled = True
    row.snmp_community = "lab"
    await db_session.commit()
    await client.post("/api/v1/scan/bulk-snmp", headers=headers, json={"device_ids": [row.id], "snmp_enabled": False})
    await db_session.refresh(row)
    assert (row.snmp_enabled, row.snmp_community) == (False, "lab")
