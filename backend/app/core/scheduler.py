"""APScheduler setup for background scan and status check jobs."""
import asyncio
import importlib
import logging
from datetime import datetime, timezone
from typing import Any, NamedTuple

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.database import AsyncSessionLocal
from app.db.models import InventoryDevice, Node
from app.services.status_broadcast import broadcast_service_status, broadcast_status
from app.services.status_checker import check_node, check_services

logger = logging.getLogger(__name__)

scheduler: AsyncIOScheduler = AsyncIOScheduler()


async def _nodes_by_device(db: AsyncSession) -> dict[str, list[str]]:
    """Map each device id to the nodes drawing it, across every canvas."""
    rows = (await db.execute(select(Node.id, Node.device_id).where(Node.device_id.is_not(None)))).all()
    out: dict[str, list[str]] = {}
    for node_id, device_id in rows:
        out.setdefault(device_id, []).append(node_id)
    return out


class _CheckOutcome(NamedTuple):
    device_id: str
    status: str
    response_time_ms: int | None
    checked_at: datetime


async def _check_single_device(
    device_id: str,
    node_ids: list[str],
    check_method: str,
    check_target: str | None,
    ip: str | None,
) -> _CheckOutcome | None:
    """Probe one device and broadcast the result; returns None if the probe failed.

    Accepts plain scalars — not an ORM object — so there is no risk of
    DetachedInstanceError when the originating session has already closed.

    It does not write: `_save_check_outcomes` persists the whole cycle at once.
    The broadcast goes out here, as soon as the probe answers, so a canvas is
    not kept waiting on the slowest device or on the database.
    """
    try:
        check_result = await check_node(check_method, check_target, ip)
    except Exception as exc:
        logger.error("Status check failed for device %s: %s", device_id, exc)
        return None
    raw_ms = check_result["response_time_ms"]
    outcome = _CheckOutcome(
        device_id=device_id,
        status=str(check_result["status"]),
        response_time_ms=raw_ms if isinstance(raw_ms, int) else None,
        checked_at=datetime.now(timezone.utc),
    )
    try:
        await broadcast_status(
            device_id=device_id,
            node_ids=node_ids,
            status=outcome.status,
            checked_at=outcome.checked_at.isoformat(),
            response_time_ms=outcome.response_time_ms,
        )
    except Exception as exc:
        logger.error("Status broadcast failed for device %s: %s", device_id, exc)
    return outcome


async def _save_check_outcomes(outcomes: list[_CheckOutcome]) -> None:
    """Persist a whole status cycle in one write transaction.

    One commit per device queued writers on SQLite's lock until "database is
    locked". The broadcasts have already gone out either way.
    """
    by_id = {o.device_id: o for o in outcomes}
    try:
        async with AsyncSessionLocal() as db:
            devices = (
                await db.execute(select(InventoryDevice).where(InventoryDevice.id.in_(by_id)))
            ).scalars().all()
            for device in devices:
                outcome = by_id[device.id]
                device.status_live = outcome.status
                device.response_time_ms = outcome.response_time_ms
                if outcome.status == "online":
                    device.last_seen = outcome.checked_at
            await db.commit()
    except Exception as exc:
        logger.error("Could not save the status of %d device(s): %s", len(outcomes), exc)


async def _run_status_checks() -> None:
    """Check every device once and broadcast the result to every canvas.

    Device-scoped, not node-scoped: a host drawn on three canvases used to be
    pinged three times and could report three different states. Hidden devices
    are skipped — hiding one is how a user says "stop showing me this".

    A device with no node at all is still checked, deliberately. The inventory
    row owns the device and shows its live status in the list and the detail
    modal, so a rack mount or an inventory-only entry reports state without
    being drawn anywhere — and deleting a node no longer silently stops
    monitoring the host. `hide` (or clearing the check method) is what ends the
    checks; the broadcast simply carries an empty `node_ids`.
    """
    if not settings.status_checker_enabled:
        return
    async with AsyncSessionLocal() as db:
        devices = (
            await db.execute(
                select(InventoryDevice).where(
                    InventoryDevice.check_method.is_not(None),
                    InventoryDevice.check_method != "",
                    InventoryDevice.status != "hidden",
                )
            )
        ).scalars().all()
        node_map = await _nodes_by_device(db)
        # Extract scalars while the session is open to avoid DetachedInstanceError
        checkable = [
            (d.id, node_map.get(d.id, []), d.check_method or "ping", d.check_target, d.ip)
            for d in devices
        ]

    if not checkable:
        return

    results = await asyncio.gather(*[
        _check_single_device(device_id, node_ids, method, target, ip)
        for device_id, node_ids, method, target, ip in checkable
    ])
    outcomes = [r for r in results if r is not None]
    if outcomes:
        await _save_check_outcomes(outcomes)


def _node_host(ip: str | None, hostname: str | None) -> str | None:
    """Pick the address to probe services on: first IP, else hostname."""
    if ip:
        first = ip.split(",")[0].strip()
        if first:
            return first
    return hostname or None


async def _run_service_checks() -> None:
    """Check every service of every device and broadcast per-service results.

    Device-scoped for the same reason as the status check: the services belong
    to the device, so one pass serves every canvas showing it.
    """
    if not (settings.status_checker_enabled and settings.service_check_enabled):
        return
    async with AsyncSessionLocal() as db:
        devices = (
            await db.execute(select(InventoryDevice).where(InventoryDevice.status != "hidden"))
        ).scalars().all()
        node_map = await _nodes_by_device(db)
        checkable = [
            (d.id, node_map.get(d.id, []), _node_host(d.ip, d.hostname), list(d.services or []))
            for d in devices
            if d.services
        ]

    now = datetime.now(timezone.utc).isoformat()
    for device_id, node_ids, host, services in checkable:
        try:
            statuses = await check_services(host, services)
            await broadcast_service_status(
                device_id=device_id, node_ids=node_ids, services=statuses, checked_at=now
            )
        except Exception as exc:
            logger.error("Service checks failed for device %s: %s", device_id, exc)


def _add_service_check_job() -> None:
    scheduler.add_job(
        _run_service_checks,
        "interval",
        seconds=settings.service_check_interval,
        id="service_checks",
        max_instances=1,
        coalesce=True,
    )


# --- SNMP polling and LLDP discovery (fork feature) -----------------------------

async def _run_snmp_poll() -> None:
    """Poll SNMP-enabled devices and upsert current OID values into snmp_metrics."""
    from app.services.snmp_poll import poll_device

    async with AsyncSessionLocal() as db:
        devices = (
            await db.execute(
                select(InventoryDevice).where(
                    InventoryDevice.snmp_enabled.is_(True),
                    InventoryDevice.status != "hidden",
                )
            )
        ).scalars().all()
        checkable = [
            (d.id, d.ip, d.snmp_community, d.snmp_version, d.snmp_port, list(d.snmp_oids or []))
            for d in devices
            if d.ip
        ]

    if not checkable:
        return

    async def _poll_one(
        device_id: str,
        ip: str,
        community: str,
        version: str,
        port: int,
        oids: list[dict[str, str]],
    ) -> None:
        try:
            results = await poll_device(ip, community, version, port, oids or None)
            now = datetime.now(timezone.utc)
            async with AsyncSessionLocal() as db:
                for r in results:
                    await db.execute(
                        text(
                            "INSERT OR REPLACE INTO snmp_metrics "
                            "(device_id, oid, label, value, value_type, polled_at) "
                            "VALUES (:device_id, :oid, :label, :value, :value_type, :polled_at)"
                        ),
                        {
                            "device_id": device_id,
                            "oid": r["oid"],
                            "label": r.get("label"),
                            "value": r.get("value"),
                            "value_type": r.get("value_type"),
                            "polled_at": now,
                        },
                    )
                await db.commit()
        except Exception as exc:
            logger.error("SNMP poll failed for device %s: %s", device_id, exc)

    await asyncio.gather(*[
        _poll_one(device_id, ip, community, version, port, oids)
        for device_id, ip, community, version, port, oids in checkable
    ])


async def _run_lldp_discovery() -> None:
    """Walk LLDP/CDP neighbor tables on SNMP-enabled devices and auto-create canvas edges."""
    from app.db.models import Edge
    from app.services.lldp import discover_neighbors

    async with AsyncSessionLocal() as db:
        devices = (
            await db.execute(
                select(InventoryDevice).where(
                    InventoryDevice.snmp_enabled.is_(True),
                    InventoryDevice.status != "hidden",
                )
            )
        ).scalars().all()
        pollable = [
            (d.id, d.ip, d.snmp_community, d.snmp_port, d.mac, d.hostname, d.label)
            for d in devices
            if d.ip
        ]
        all_devices = (await db.execute(select(InventoryDevice))).scalars().all()
        node_map = await _nodes_by_device(db)

    if not pollable:
        return

    # Build lookup indexes for matching neighbors to inventory
    mac_index: dict[str, str] = {}
    hostname_index: dict[str, str] = {}
    ip_index: dict[str, str] = {}
    for d in all_devices:
        if d.mac:
            mac_index[_norm_mac(d.mac)] = d.id
        if d.hostname:
            hostname_index[d.hostname.lower()] = d.id
        if d.label:
            hostname_index[d.label.lower()] = d.id
        if d.ip:
            for ip in d.ip.split(","):
                ip = ip.strip()
                if ip:
                    ip_index[ip] = d.id

    for device_id, ip, community, port, *_ in pollable:
        host = ip.split(",")[0].strip()
        try:
            neighbors = await discover_neighbors(host, community or "public", port or 161)
        except Exception as exc:
            logger.error("LLDP discovery failed for %s: %s", device_id, exc)
            continue

        for neighbor in neighbors:
            neighbor_device_id = _match_neighbor(neighbor, mac_index, hostname_index, ip_index)
            if not neighbor_device_id or neighbor_device_id == device_id:
                continue

            src_nodes = node_map.get(device_id, [])
            tgt_nodes = node_map.get(neighbor_device_id, [])
            if not src_nodes or not tgt_nodes:
                continue

            src_node_id = src_nodes[0]
            tgt_node_id = tgt_nodes[0]

            async with AsyncSessionLocal() as db:
                existing = (
                    await db.execute(
                        select(Edge).where(
                            (
                                (Edge.source == src_node_id) & (Edge.target == tgt_node_id)
                            ) | (
                                (Edge.source == tgt_node_id) & (Edge.target == src_node_id)
                            )
                        )
                    )
                ).scalar_one_or_none()
                if existing:
                    continue

                src_node = await db.get(Node, src_node_id)
                design_id = src_node.design_id if src_node else None

                edge = Edge(
                    source=src_node_id,
                    target=tgt_node_id,
                    design_id=design_id,
                    type="ethernet",
                    label="LLDP",
                )
                db.add(edge)
                await db.commit()
                logger.info(
                    "LLDP: auto-created edge %s -> %s (devices %s <-> %s)",
                    src_node_id, tgt_node_id, device_id, neighbor_device_id,
                )


def _norm_mac(mac: str) -> str:
    return mac.lower().replace(":", "").replace("-", "").replace(".", "")


def _match_neighbor(
    neighbor: dict[str, Any],
    mac_index: dict[str, str],
    hostname_index: dict[str, str],
    ip_index: dict[str, str],
) -> str | None:
    chassis = neighbor.get("chassis_id") or ""
    if chassis:
        norm = _norm_mac(chassis)
        if norm in mac_index:
            return mac_index[norm]
        if chassis in ip_index:
            return ip_index[chassis]
    sys_name = (neighbor.get("sys_name") or "").lower()
    if sys_name and sys_name in hostname_index:
        return hostname_index[sys_name]
    return None


# --- Importer auto-sync --------------------------------------------------------
#
# Each importer's auto-sync is one interval job, ``{kind}_sync``, driven by the
# ``{kind}_sync_enabled`` / ``{kind}_sync_interval`` settings. The job calls the
# ``auto_sync()`` of the importer's route module (``app.api.routes.{kind}``),
# which reads its env config and records the run. Imported lazily: those
# modules import this one.

SYNC_IMPORTERS: dict[str, str] = {
    "proxmox": "Proxmox",
    "unraid": "Unraid",
    "zigbee": "Zigbee",
    "zwave": "Z-Wave",
    "unifi": "UniFi",
    "omada": "Omada",
    "tailscale": "Tailscale",
    "snmp": "SNMP",
    "opnsense": "OPNsense",
    "pfsense": "pfSense",
    "xcpng": "XCP-ng",
}
MIN_SYNC_INTERVAL = 300


def sync_interval(kind: str) -> int:
    """The configured interval, floored: .env and the settings file bypass the
    check the API makes on write."""
    configured: int = getattr(settings, f"{kind}_sync_interval")
    return max(MIN_SYNC_INTERVAL, configured)


async def _run_sync(kind: str) -> None:
    if not getattr(settings, f"{kind}_sync_enabled"):
        return
    await importlib.import_module(f"app.api.routes.{kind}").auto_sync()


def _add_sync_job(kind: str) -> None:
    scheduler.add_job(
        _run_sync,
        "interval",
        args=[kind],
        seconds=sync_interval(kind),
        id=f"{kind}_sync",
        max_instances=1,
        coalesce=True,
    )


def _add_snmp_poll_job() -> None:
    scheduler.add_job(
        _run_snmp_poll,
        "interval",
        seconds=settings.snmp_poll_interval,
        id="snmp_poll",
        max_instances=1,
        coalesce=True,
    )


def _add_lldp_discovery_job() -> None:
    scheduler.add_job(
        _run_lldp_discovery,
        "interval",
        seconds=settings.lldp_discovery_interval,
        id="lldp_discovery",
        max_instances=1,
        coalesce=True,
    )


def start_scheduler() -> None:
    global scheduler
    if scheduler.running:
        try:
            scheduler.shutdown(wait=False)
        except Exception as exc:
            logger.warning("Failed to shut down previous scheduler instance: %s", exc)
    scheduler = AsyncIOScheduler()
    if settings.status_checker_enabled:
        scheduler.add_job(
            _run_status_checks,
            "interval",
            seconds=settings.status_checker_interval,
            id="status_checks",
            max_instances=1,
            coalesce=True,
        )
        if settings.service_check_enabled:
            _add_service_check_job()
    for kind in SYNC_IMPORTERS:
        if getattr(settings, f"{kind}_sync_enabled"):
            _add_sync_job(kind)
    if settings.snmp_poll_enabled:
        _add_snmp_poll_job()
    if settings.lldp_discovery_enabled:
        _add_lldp_discovery_job()
    scheduler.start()
    if settings.status_checker_enabled:
        logger.info("Scheduler started — status checks every %ds", settings.status_checker_interval)
    else:
        logger.info("Scheduler started — status checks disabled (STATUS_CHECKER_ENABLED=false)")


def reschedule_snmp_poll(interval_seconds: int) -> None:
    """Update the SNMP poll interval on the running scheduler (if enabled)."""
    if interval_seconds < 60:
        raise ValueError(f"interval_seconds must be >= 60, got {interval_seconds}")
    if not scheduler.running:
        logger.warning("Scheduler not running, skipping reschedule")
        return
    if scheduler.get_job("snmp_poll"):
        scheduler.reschedule_job("snmp_poll", trigger="interval", seconds=interval_seconds)
        logger.info("SNMP poll rescheduled to every %ds", interval_seconds)


def set_snmp_poll_enabled(enabled: bool) -> None:
    """Add or remove the SNMP poll job on the running scheduler."""
    if not scheduler.running:
        return
    job = scheduler.get_job("snmp_poll")
    if enabled and not job:
        _add_snmp_poll_job()
        logger.info("SNMP poll enabled — every %ds", settings.snmp_poll_interval)
    elif not enabled and job:
        scheduler.remove_job("snmp_poll")
        logger.info("SNMP poll disabled")


def reschedule_lldp_discovery(interval_seconds: int) -> None:
    """Update the LLDP discovery interval on the running scheduler (if enabled)."""
    if interval_seconds < 300:
        raise ValueError(f"interval_seconds must be >= 300, got {interval_seconds}")
    if not scheduler.running:
        logger.warning("Scheduler not running, skipping reschedule")
        return
    if scheduler.get_job("lldp_discovery"):
        scheduler.reschedule_job("lldp_discovery", trigger="interval", seconds=interval_seconds)
        logger.info("LLDP discovery rescheduled to every %ds", interval_seconds)


def set_lldp_discovery_enabled(enabled: bool) -> None:
    """Add or remove the LLDP discovery job on the running scheduler."""
    if not scheduler.running:
        return
    job = scheduler.get_job("lldp_discovery")
    if enabled and not job:
        _add_lldp_discovery_job()
        logger.info("LLDP discovery enabled — every %ds", settings.lldp_discovery_interval)
    elif not enabled and job:
        scheduler.remove_job("lldp_discovery")
        logger.info("LLDP discovery disabled")


def reschedule_status_checks(interval_seconds: int) -> None:
    """Update the status check interval on the running scheduler."""
    if interval_seconds < 10:
        raise ValueError(f"interval_seconds must be >= 10, got {interval_seconds}")
    if not scheduler.running:
        logger.warning("Scheduler not running, skipping reschedule")
        return
    if not scheduler.get_job("status_checks"):
        logger.info("Status checks disabled — nothing to reschedule")
        return
    scheduler.reschedule_job("status_checks", trigger="interval", seconds=interval_seconds)
    logger.info("Status checks rescheduled to every %ds", interval_seconds)


def reschedule_service_checks(interval_seconds: int) -> None:
    """Update the service-check interval on the running scheduler (if enabled)."""
    if interval_seconds < 30:
        raise ValueError(f"interval_seconds must be >= 30, got {interval_seconds}")
    if not scheduler.running:
        logger.warning("Scheduler not running, skipping reschedule")
        return
    if scheduler.get_job("service_checks"):
        scheduler.reschedule_job("service_checks", trigger="interval", seconds=interval_seconds)
        logger.info("Service checks rescheduled to every %ds", interval_seconds)


def set_service_checks_enabled(enabled: bool) -> None:
    """Add or remove the service-check job on the running scheduler."""
    if not scheduler.running:
        return
    if enabled and not settings.status_checker_enabled:
        logger.info("Service checks stay off: STATUS_CHECKER_ENABLED=false")
        return
    job = scheduler.get_job("service_checks")
    if enabled and not job:
        _add_service_check_job()
        logger.info("Service checks enabled — every %ds", settings.service_check_interval)
    elif not enabled and job:
        scheduler.remove_job("service_checks")
        logger.info("Service checks disabled")


def reschedule_sync(kind: str, interval_seconds: int) -> None:
    """Update an importer's auto-sync interval on the running scheduler (if enabled)."""
    if interval_seconds < MIN_SYNC_INTERVAL:
        raise ValueError(f"interval_seconds must be >= {MIN_SYNC_INTERVAL}, got {interval_seconds}")
    if not scheduler.running:
        logger.warning("Scheduler not running, skipping reschedule")
        return
    if scheduler.get_job(f"{kind}_sync"):
        scheduler.reschedule_job(f"{kind}_sync", trigger="interval", seconds=interval_seconds)
        logger.info("%s auto-sync rescheduled to every %ds", SYNC_IMPORTERS[kind], interval_seconds)


def set_sync_enabled(kind: str, enabled: bool) -> None:
    """Add or remove an importer's auto-sync job on the running scheduler."""
    if not scheduler.running:
        return
    job = scheduler.get_job(f"{kind}_sync")
    if enabled and not job:
        _add_sync_job(kind)
        logger.info("%s auto-sync enabled — every %ds", SYNC_IMPORTERS[kind], sync_interval(kind))
    elif not enabled and job:
        scheduler.remove_job(f"{kind}_sync")
        logger.info("%s auto-sync disabled", SYNC_IMPORTERS[kind])


def stop_scheduler() -> None:
    if scheduler.running:
        scheduler.shutdown(wait=False)
