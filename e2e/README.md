# Browser tests

Drive the real UI in Chromium, against a running stack, and check every screen
for console errors and failed requests.

## Run

```bash
docker build -t homelable-e2e -f e2e/Dockerfile e2e        # or podman
mkdir -p e2e/report e2e/results
docker run --rm --network <network of the stack> --ipc=host \
  -e E2E_BASE_URL=http://<frontend container>:80 -e E2E_PASS=<admin password> \
  -v "$PWD/e2e/report:/e2e/report" -v "$PWD/e2e/results:/e2e/results" \
  homelable-e2e
```

The browser runs in a container (`e2e/Dockerfile`). Nothing is installed on the host.
The stack needs `AUTH_MODE=local` with a known password. The tests are read-only by default.
An empty stack has nothing to show, so add `-e E2E_SEED=1` for a throwaway stack: the setup
project then adds 3 devices. A stack that already has devices is never written to, with or
without the flag.

## What the tests check

- `fixtures.ts`: every test fails on a console error, an uncaught exception, or a
  request that fails or answers 4xx or 5xx. A test lists the expected ones with `allow(/pattern/)`.
- `importers.spec.ts`: builds its list from the "Import from…" picker, so a new importer is
  opened and checked with no new test.
- `settings.spec.ts`, `inventory.spec.ts`, `canvas.spec.ts`: the screens the importers feed.

Reports: `e2e/report/` (HTML) and `e2e/results/` (screenshots and traces of failures).
