import { MODALITY_MONTHS, paymentPerCycle } from '~/utils/hostingModality'

describe('hostingModality', () => {
  // Fails if a modality charges other months than the ones the server uses to derive the payment.
  it.each([
    ['monthly', '50000.00'],
    ['quarterly', '150000.00'],
    ['semiannual', '300000.00'],
    ['nine_month', '450000.00'],
    ['annual', '600000.00'],
  ])('charges every month of the %s modality', (modality, total) => {
    expect(paymentPerCycle('50000.00', modality)).toBe(total)
  })

  it('knows exactly the modalities of the backend', () => {
    // Fails if a modality is added or renamed here without its months on the server.
    expect(MODALITY_MONTHS).toEqual({
      monthly: 1, quarterly: 3, semiannual: 6, nine_month: 9, annual: 12,
    })
  })

  it('keeps the cents of the monthly value', () => {
    // Fails if floating point turns 3 months of $33.333,33 into $99.999,98 or $100.000.
    expect(paymentPerCycle(33333.33, 'quarterly')).toBe('99999.99')
  })

  it('tells an incomplete form from a payment of $0', () => {
    // Fails if an empty monthly value, or an unknown modality, announces a payment of $0.
    const proposed = [['', 'quarterly'], [null, 'quarterly'], ['50000.00', 'weekly'], [0, 'quarterly']]
      .map(([monthly, modality]) => paymentPerCycle(monthly, modality))

    expect(proposed).toEqual([null, null, null, '0.00'])
  })
})
