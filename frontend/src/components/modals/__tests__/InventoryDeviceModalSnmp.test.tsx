/** SNMP polling and LLDP discovery in the device sheet. */
import { describe, it, expect, beforeEach, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { InventoryDeviceModal } from '../InventoryDeviceModal'
import type { InventoryEntry } from '@/types'

const mockMetrics = vi.fn()
const mockPoll = vi.fn()
const mockDiscover = vi.fn()

vi.mock('@/api/client', () => ({
  scanApi: { updatePending: vi.fn() },
  snmpPollApi: {
    metrics: (...a: unknown[]) => mockMetrics(...a),
    poll: (...a: unknown[]) => mockPoll(...a),
    discover: (...a: unknown[]) => mockDiscover(...a),
    neighbors: vi.fn(),
  },
}))
vi.mock('sonner', async () => (await import('@/test/mocks')).mockSonner())

import { toast } from 'sonner'

function makeDevice(overrides: Partial<InventoryEntry> = {}): InventoryEntry {
  return {
    id: 'dev-1', ip: '192.168.1.2', mac: 'aa:bb:cc:dd:ee:ff', hostname: 'sw1', os: null,
    services: [], suggested_type: 'switch', status: 'pending', discovered_at: '2024-01-15T10:30:00Z',
    ...overrides,
  }
}

const noop = { onClose: vi.fn(), onApprove: vi.fn(), onHide: vi.fn(), onIgnore: vi.fn() }
const metric = { oid: '1.3.6.1.2.1.1.5.0', label: 'sysName', value: 'core-sw', value_type: 'string', polled_at: '2026-12-20T00:00:00Z' }

beforeEach(() => {
  vi.clearAllMocks()
  mockMetrics.mockResolvedValue({ data: [] })
})

describe('InventoryDeviceModal — SNMP', () => {
  it('says SNMP is off until the device opts in', () => {
    render(<InventoryDeviceModal {...noop} device={makeDevice()} />)
    expect(screen.getByText('SNMP not enabled — turn on in Edit.')).toBeInTheDocument()
    expect(screen.queryByText('Poll now')).toBeNull()
  })

  it('loads the stored metrics for an SNMP device', async () => {
    mockMetrics.mockResolvedValue({ data: [metric] })
    render(<InventoryDeviceModal {...noop} device={makeDevice({ snmp_enabled: true })} />)
    expect(await screen.findByText('sysName')).toBeInTheDocument()
    expect(screen.getByText('core-sw')).toBeInTheDocument()
    expect(mockMetrics).toHaveBeenCalledWith('dev-1')
  })

  it('polls now and shows what came back', async () => {
    mockPoll.mockResolvedValue({ data: [metric] })
    render(<InventoryDeviceModal {...noop} device={makeDevice({ snmp_enabled: true })} />)
    fireEvent.click(await screen.findByText('Poll now'))
    expect(await screen.findByText('core-sw')).toBeInTheDocument()
    expect(toast.success).toHaveBeenCalledWith('SNMP polled')
  })

  it('reports a failed poll', async () => {
    mockPoll.mockRejectedValue(new Error('timeout'))
    render(<InventoryDeviceModal {...noop} device={makeDevice({ snmp_enabled: true })} />)
    fireEvent.click(await screen.findByText('Poll now'))
    await waitFor(() => expect(toast.error).toHaveBeenCalledWith('SNMP poll failed'))
  })

  it('discovers the topology and says how many edges it drew', async () => {
    mockDiscover.mockResolvedValue({
      data: { neighbors: [{ sys_name: 'core', chassis_id: '00:11:22:33:44:55', port_id: 'Gi1' }], edges_created: 2 },
    })
    render(<InventoryDeviceModal {...noop} device={makeDevice({ snmp_enabled: true })} />)
    fireEvent.click(await screen.findByText('Discover topology'))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Topology discovered — 2 edges created'))
    expect(await screen.findByText('00:11:22:33:44:55')).toBeInTheDocument()
  })

  it('says when discovery found neighbours but drew nothing new', async () => {
    mockDiscover.mockResolvedValue({ data: { neighbors: [{ sys_name: 'core' }], edges_created: 0 } })
    render(<InventoryDeviceModal {...noop} device={makeDevice({ snmp_enabled: true })} />)
    fireEvent.click(await screen.findByText('Discover topology'))
    await waitFor(() => expect(toast.success).toHaveBeenCalledWith('Found 1 neighbor, no new edges'))
  })
})
