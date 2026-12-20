import { test as setup, expect } from '@playwright/test'

// A new stack has no devices, and half the screens have nothing to show without
// one. A stack that already holds devices is never written to.
// An empty stack gets 3 devices, only when E2E_SEED=1. The default is read-only,
// so a run against a real instance cannot add rows by accident.
setup('seed the inventory', async ({ request }) => {
  const user = process.env.E2E_USER ?? 'admin'
  const pass = process.env.E2E_PASS
  if (!pass) throw new Error('Set E2E_PASS to the stack\'s admin password')

  const login = await request.post('/api/v1/auth/login', { data: { username: user, password: pass } })
  expect(login.ok(), 'login').toBeTruthy()
  const { access_token: token } = await login.json()
  const headers = { Authorization: `Bearer ${token}` }

  const existing = await request.get('/api/v1/scan/pending', { headers })
  expect(existing.ok(), 'list the inventory').toBeTruthy()
  if ((await existing.json()).length > 0) return

  if (process.env.E2E_SEED !== '1') {
    throw new Error(
      'The inventory is empty and E2E_SEED is not 1. Set E2E_SEED=1 to let the tests add 3 devices to a test stack.',
    )
  }

  const devices = [
    { hostname: 'e2e-firewall', ip: '10.254.0.1', mac: '02:00:5e:fe:00:01', suggested_type: 'firewall' },
    { hostname: 'e2e-switch', ip: '10.254.0.2', mac: '02:00:5e:fe:00:02', suggested_type: 'switch' },
    { hostname: 'e2e-server', ip: '10.254.0.10', mac: '02:00:5e:fe:00:03', suggested_type: 'server' },
  ]
  for (const device of devices) {
    const res = await request.post('/api/v1/scan/pending', { headers, data: device })
    expect(res.status(), `seed ${device.hostname}`).toBe(201)
  }
})
