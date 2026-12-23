import { followTicket, issueError, issueRejection, issueSourcePayload, prefillIssueGuide } from '../../utils/issue-reports'

const form = (overrides = {}) => ({ description: '', steps_to_reproduce: [''], expected_behavior: '', environment: 'production', ...overrides })
const requirement = (overrides = {}) => ({ id: 7, source_publication_id: 18, source_requirement_version: 3, guide: { preparation: 'Sign in', data: 'Record A', steps: ['Open', 'Save'], expected_result: 'Saved', environment: 'staging' }, ...overrides })

describe('Issue context', () => {
  it('carries the original publication into submission', () => {
    expect(issueSourcePayload(requirement())).toEqual({ source_requirement_id: 7, source_publication_id: 18, source_requirement_version: 3 })
  })

  it('omits context for a general report', () => {
    expect(issueSourcePayload(null)).toEqual({})
  })

  it('prefills reproduction instructions from a guide', () => {
    const value = form()
    prefillIssueGuide(value, requirement())
    expect(value.steps_to_reproduce).toEqual(['Open', 'Save'])
    expect(value.expected_behavior).toBe('Saved')
    expect(value.description).toBe('Sign in\nRecord A')
    expect(value.environment).toBe('staging')
  })

  it('preserves the reporter edited instructions', () => {
    const value = form({ description: 'Actual data B', steps_to_reproduce: ['Reporter step'], expected_behavior: 'Reporter result' })
    prefillIssueGuide(value, requirement())
    expect(value.description).toBe('Actual data B')
    expect(value.steps_to_reproduce).toEqual(['Reporter step'])
    expect(value.expected_behavior).toBe('Reporter result')
  })

  it('shows field validation errors from the API', () => {
    expect(issueError({ response: { data: { source_requirement_id: ['Unavailable guide.'] } } }, 'Fallback')).toBe('Unavailable guide.')
  })

  // Falla si un rechazo porque el ticket cambió se confunde con otro: la pantalla no traería la versión nueva.
  it('tells a changed ticket from any other rejection', () => {
    expect(issueRejection({ response: { status: 409, data: { detail: 'El ticket cambió.' } } }, 'Fallback'))
      .toEqual({ success: false, message: 'El ticket cambió.', changed: true })
    expect(issueRejection({ response: { status: 400, data: { detail: 'Escribe un mensaje.' } } }, 'Fallback'))
      .toEqual({ success: false, message: 'Escribe un mensaje.', changed: false })
    expect(issueRejection(new Error('offline'), 'Fallback'))
      .toEqual({ success: false, message: 'Fallback', changed: false })
  })

  // Falla si responder un ticket que cambió deshace lo que hizo la otra persona, o pisa lo que se eligió acá.
  it('moves the untouched fields of an evaluation to the ticket as it is now', () => {
    const form = { status: 'resolved', estimated_time: '3 semanas', admin_response: 'Listo' }

    followTicket(
      form,
      { status: 'resolved', estimated_time: '2 semanas' },
      { status: 'confirmed', estimated_time: '4 semanas' },
    )

    expect(form).toEqual({ status: 'confirmed', estimated_time: '3 semanas', admin_response: 'Listo' })
  })
})
