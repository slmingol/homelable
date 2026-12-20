# Browser tests

Drive the real UI in Chromium, against a running stack, and check every screen
for console errors and failed requests.

## Run

```bash
make ui-test E2E_BASE_URL=http://frontend:80 E2E_PASS=<admin password> E2E_NETWORK=<podman network>
```

The browser runs in a container (`e2e/Dockerfile`). Nothing is installed on the host.
`E2E_NETWORK` is the podman network the stack's frontend is on, so the test container
reaches it by name.

## What the tests check

- `fixtures.ts`: every test fails on a console error, an uncaught exception, or a
  request that fails or answers 4xx or 5xx. A test lists the expected ones with `allow(/pattern/)`.
- `importers.spec.ts`: builds its list from the "Import from…" picker, so a new importer is
  opened and checked with no new test.
- `settings.spec.ts`, `inventory.spec.ts`, `canvas.spec.ts`: the screens the importers feed.

Reports: `e2e/report/` (HTML) and `e2e/results/` (screenshots and traces of failures).
