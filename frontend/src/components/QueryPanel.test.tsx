import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { QueryPanel } from './QueryPanel'
import { validateForm } from '../lib/formValidation'

const base = { mode: 'name' as const, target: 'M45', ra: '', dec: '', radius: '6', limit: '100', mag: '' }

describe('validateForm', () => {
  it('accepts a valid name query', () => expect(validateForm(base)).toEqual({}))
  it('rejects empty and unsafe names', () => {
    expect(validateForm({ ...base, target: '  ' }).target).toBeDefined()
    expect(validateForm({ ...base, target: '<script>' }).target).toBeDefined()
  })
  it('checks coordinate ranges', () => {
    const e = validateForm({ ...base, mode: 'coords', ra: '360', dec: '-91' })
    expect(e.ra).toMatch(/0, 360/)
    expect(e.dec).toMatch(/90/)
    expect(validateForm({ ...base, mode: 'coords', ra: '0', dec: '-90' })).toEqual({})
  })
  it('enforces server limits', () => {
    expect(validateForm({ ...base, radius: '31' }).radius).toMatch(/30 arcmin/)
    expect(validateForm({ ...base, radius: '0' }).radius).toBeDefined()
    expect(validateForm({ ...base, limit: '5001' }).limit).toMatch(/5000/)
    expect(validateForm({ ...base, limit: '2.5' }).limit).toBeDefined()
    expect(validateForm({ ...base, mag: '40' }).mag).toBeDefined()
  })
})

describe('QueryPanel', () => {
  it('submits a name query with numeric parameters', async () => {
    const onRun = vi.fn()
    render(<QueryPanel catalogues={undefined} running={false} onRun={onRun} onCancel={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    expect(onRun).toHaveBeenCalledWith(
      { target: 'Pleiades', radius_arcmin: 6, catalogue: 'gaia_dr3', limit: 2000, mag_limit: null },
      'Pleiades',
    )
  })

  it('shows validation errors and does not submit', async () => {
    const onRun = vi.fn()
    render(<QueryPanel catalogues={undefined} running={false} onRun={onRun} onCancel={vi.fn()} />)
    await userEvent.click(screen.getByRole('radio', { name: 'RA / Dec' }))
    const dec = screen.getByLabelText('Dec (ICRS, deg)')
    await userEvent.clear(dec)
    await userEvent.type(dec, '95')
    await userEvent.click(screen.getByRole('button', { name: 'Run query' }))
    expect(onRun).not.toHaveBeenCalled()
    expect(screen.getByRole('alert')).toHaveTextContent('Dec must be')
    expect(dec).toHaveAttribute('aria-invalid', 'true')
  })

  it('loads a guided example and shows its caveat', async () => {
    const onRun = vi.fn()
    render(<QueryPanel catalogues={undefined} running={false} onRun={onRun} onCancel={vi.fn()} />)
    await userEvent.click(screen.getByRole('button', { name: 'Sirius' }))
    expect(screen.getByTestId('example-note')).toHaveTextContent(/saturates Gaia/)
    expect(screen.getByLabelText('Object name or coordinates')).toHaveValue('Sirius')
  })

  it('can be operated from the keyboard', async () => {
    const onRun = vi.fn()
    render(<QueryPanel catalogues={undefined} running={false} onRun={onRun} onCancel={vi.fn()} />)
    await userEvent.click(screen.getByLabelText('Object name or coordinates'))
    await userEvent.keyboard('{Enter}')
    expect(onRun).toHaveBeenCalledTimes(1)
  })

  it('offers cancel while running', () => {
    render(<QueryPanel catalogues={undefined} running onRun={vi.fn()} onCancel={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Querying…' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Cancel' })).toBeInTheDocument()
  })
})
