import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { AutoPlaceModal } from '../AutoPlaceModal'
import { useDesignStore } from '@/stores/designStore'

const mockAutoPlace = vi.fn()

vi.mock('@/api/client', () => ({
  designsApi: { autoPlace: (...a: unknown[]) => mockAutoPlace(...a) },
}))

const design = (id: string, name: string, design_type: 'network' | 'rack' = 'network') =>
  ({ id, name, design_type, icon: null, created_at: '', updated_at: '' }) as never

beforeEach(() => {
  vi.clearAllMocks()
  useDesignStore.setState({
    designs: [design('d1', 'Home'), design('d2', 'Lab'), design('r1', 'Rack', 'rack')],
    activeDesignId: 'd1',
  } as never)
})

describe('AutoPlaceModal', () => {
  it('lists only the network canvases and defaults to the active one', () => {
    render(<AutoPlaceModal open onClose={vi.fn()} onDone={vi.fn()} />)
    const select = screen.getByLabelText('Canvas') as HTMLSelectElement
    expect(select.value).toBe('d1')
    expect([...select.options].map((o) => o.text)).toEqual(['Home', 'Lab'])
  })

  it('places devices on the chosen canvas, then shows the counts and reloads', async () => {
    mockAutoPlace.mockResolvedValue({ data: { nodes_placed: 4, nodes_moved: 0, edges_created: 3, skipped: 2 } })
    const onDone = vi.fn()
    render(<AutoPlaceModal open onClose={vi.fn()} onDone={onDone} />)
    fireEvent.change(screen.getByLabelText('Canvas'), { target: { value: 'd2' } })
    fireEvent.click(screen.getByRole('button', { name: 'Place devices' }))

    expect(await screen.findByText('Nodes placed')).toBeInTheDocument()
    expect(mockAutoPlace).toHaveBeenCalledWith('d2', false)
    expect(screen.getByText('Edges created').nextSibling).toHaveTextContent('3')
    expect(screen.queryByText('Nodes repositioned')).toBeNull()
    expect(onDone).toHaveBeenCalled()
  })

  it('re-lays out the placed nodes when asked, and says how many moved', async () => {
    mockAutoPlace.mockResolvedValue({ data: { nodes_placed: 0, nodes_moved: 7, edges_created: 0, skipped: 0 } })
    render(<AutoPlaceModal open onClose={vi.fn()} onDone={vi.fn()} />)
    fireEvent.click(screen.getByLabelText('Re-layout existing nodes (topology-aware)'))
    fireEvent.click(screen.getByRole('button', { name: 'Place devices' }))

    expect(await screen.findByText('Nodes repositioned')).toBeInTheDocument()
    expect(mockAutoPlace).toHaveBeenCalledWith('d1', true)
  })

  it("shows the server's reason when the run fails, and does not reload", async () => {
    mockAutoPlace.mockRejectedValue({ response: { data: { detail: 'Design not found' } } })
    const onDone = vi.fn()
    render(<AutoPlaceModal open onClose={vi.fn()} onDone={onDone} />)
    fireEvent.click(screen.getByRole('button', { name: 'Place devices' }))

    expect(await screen.findByText('Design not found')).toBeInTheDocument()
    expect(onDone).not.toHaveBeenCalled()
  })

  it('closes from Cancel', () => {
    const onClose = vi.fn()
    render(<AutoPlaceModal open onClose={onClose} onDone={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(onClose).toHaveBeenCalled()
  })

  it('has nothing to place on when there is no network canvas', async () => {
    useDesignStore.setState({ designs: [design('r1', 'Rack', 'rack')], activeDesignId: null } as never)
    render(<AutoPlaceModal open onClose={vi.fn()} onDone={vi.fn()} />)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Place devices' })).toBeDisabled())
  })
})
