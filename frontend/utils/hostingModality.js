/**
 * Months each hosting payment modality charges at once, mirroring
 * `HostingRecord.MODALITY_MONTHS` on the backend. Monthly and annual stay for
 * the records from before the current modalities.
 */
export const MODALITY_MONTHS = { monthly: 1, quarterly: 3, semiannual: 6, nine_month: 9, annual: 12 }

/**
 * Payment per cycle of a monthly value: the same figure the server derives for
 * a new hosting saved without one. Null while the monthly value is incomplete.
 */
export function paymentPerCycle(monthlyValue, modality) {
  const months = MODALITY_MONTHS[modality]
  if (!months || monthlyValue === '' || monthlyValue == null) return null
  const cents = Math.round(Number(monthlyValue) * 100)
  return cents >= 0 ? ((cents * months) / 100).toFixed(2) : null
}
