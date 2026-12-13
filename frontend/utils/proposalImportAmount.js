const CANONICAL_AMOUNT = /^(-?)(\d+)(?:\.(\d{1,2}))?$/;
const LEGACY_AMOUNT = /^(?:(COP|USD|US\$|\$)\s*)?(-?\d[\d.,]*)(?:\s+(COP|USD))?$/i;
const SPANISH_AMOUNT = /^-?(?:\d{1,3}(?:\.\d{3})+|\d+)(?:,\d{1,2})?$/;
const ENGLISH_GROUPED_AMOUNT = /^-?\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?$/;

function hasAmount(value) {
  return value != null && (typeof value !== 'string' || value.trim() !== '');
}

export function normalizeProposalAmount(value) {
  if (typeof value !== 'string' && !Number.isFinite(value)) return null;

  const match = CANONICAL_AMOUNT.exec(String(value).trim());
  if (!match) return null;

  const [, sign, digits, fraction = ''] = match;
  const integer = digits.replace(/^0+(?=\d)/, '');
  if (integer.length > 10) return null;

  const decimal = fraction.padEnd(2, '0');
  const prefix = integer === '0' && decimal === '00' ? '' : sign;
  return prefix + integer + '.' + decimal;
}

function normalizeLegacyAmount(value, currency) {
  if (typeof value !== 'string') return normalizeProposalAmount(value);

  const match = LEGACY_AMOUNT.exec(value.trim());
  if (!match) return null;

  const [, leadingUnit, amount, trailingUnit] = match;
  if (leadingUnit && trailingUnit) return null;
  const unit = (leadingUnit || trailingUnit)?.toUpperCase();
  const currencyCode = unit === 'US$' ? 'USD' : unit;
  if (currencyCode && currencyCode !== '$' && currencyCode !== String(currency).toUpperCase()) return null;

  const canonical = normalizeProposalAmount(amount);
  if (canonical !== null) return canonical;
  if (SPANISH_AMOUNT.test(amount)) {
    return normalizeProposalAmount(amount.replaceAll('.', '').replace(',', '.'));
  }
  if (ENGLISH_GROUPED_AMOUNT.test(amount)) {
    return normalizeProposalAmount(amount.replaceAll(',', ''));
  }
  return null;
}

export function readProposalImportAmount(metadata, investment, currency) {
  const exportedAmount = metadata.total_investment;
  if (hasAmount(exportedAmount)) return normalizeProposalAmount(exportedAmount);

  const templateAmount = metadata.optional_metadata?.total_investment;
  // The downloaded template supplies a numeric zero as its placeholder.
  if (hasAmount(templateAmount) && templateAmount !== 0) {
    return normalizeProposalAmount(templateAmount);
  }

  const legacyAmount = investment?.totalInvestment;
  if (hasAmount(legacyAmount)) return normalizeLegacyAmount(legacyAmount, currency);

  return undefined;
}
