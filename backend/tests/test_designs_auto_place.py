"""POST /api/v1/designs/{id}/auto-place."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

from httpx import AsyncClient

_RESULT = {"nodes_placed": 2, "nodes_moved": 0, "edges_created": 1, "skipped": 3}


async def test_requires_auth(client: AsyncClient) -> None:
    res = await client.post("/api/v1/designs/any/auto-place")
    assert res.status_code == 401


async def test_unknown_design_is_a_404(client: AsyncClient, headers: dict) -> None:
    with patch("app.api.routes.designs.run_auto_place", new_callable=AsyncMock) as run:
        res = await client.post("/api/v1/designs/nope/auto-place", headers=headers)
    assert res.status_code == 404
    run.assert_not_called()


async def test_runs_the_placer_on_the_design(client: AsyncClient, headers: dict) -> None:
    created = (await client.post("/api/v1/designs", headers=headers, json={"name": "Lab"})).json()
    with patch("app.api.routes.designs.run_auto_place", new_callable=AsyncMock, return_value=_RESULT) as run:
        res = await client.post(f"/api/v1/designs/{created['id']}/auto-place", headers=headers)
        forced = await client.post(f"/api/v1/designs/{created['id']}/auto-place?force=true", headers=headers)
    assert res.status_code == 200 and res.json() == _RESULT
    assert run.call_args_list[0].kwargs["force"] is False
    assert forced.status_code == 200
    assert run.call_args_list[1].kwargs["force"] is True
    assert run.call_args.kwargs["design_id"] == created["id"]
