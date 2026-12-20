import { test as setup, expect } from '@playwright/test'

// A new stack has no devices, and half the screens have nothing to show without
// one. Add a few by hand through the API when the inventory is empty. A stack that
// already holds devices is left alone.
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
