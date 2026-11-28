const IDENTIFIER_KEY = /(?:^|_)(?:id|digest|hash|reference)$/i
const CURRENCY_CODE = /^[A-Z]{3}$/
const MINOR_UNIT_KEY = /(?:^|_)\w+_minor$/i

function stringifyValue(value) {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try { return JSON.stringify(value) } catch { return '[unavailable]' }
}

function formatMinorAmount(value, currency) {
  const amount = typeof value === 'number' ? value : Number(value)
  if (!Number.isSafeInteger(amount)) return stringifyValue(value)
  if (typeof currency !== 'string' || !CURRENCY_CODE.test(currency)) {
    return `${amount.toLocaleString('en-IE')} minor units`
  }
  try {
    return new Intl.NumberFormat('en-IE', { style: 'currency', currency }).format(amount / 100)
  } catch {
    return `${(amount / 100).toFixed(2)} ${currency}`
  }
}

function flattenEntries(value, prefix = '', depth = 0, output = [], inheritedCurrency = null) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return output
  const localCurrency = typeof value.currency === 'string' && CURRENCY_CODE.test(value.currency)
    ? value.currency
    : inheritedCurrency
  for (const [key, child] of Object.entries(value)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (child && typeof child === 'object' && !Array.isArray(child) && depth < 1) {
      flattenEntries(child, path, depth + 1, output, localCurrency)
    } else {
      const isMinorAmount = MINOR_UNIT_KEY.test(key)
      const displayValue = isMinorAmount
        ? formatMinorAmount(child, localCurrency)
        : stringifyValue(child)
      const isIdentifier = IDENTIFIER_KEY.test(key) || /(?:workflow|transaction|preview|approval)_id$/i.test(key)
      output.push({
        key: path,
        label: isMinorAmount ? path.replace(/_minor$/i, '').replace(/_/g, ' ') : path.replace(/_/g, ' '),
        value: displayValue,
        wrap: !isMinorAmount && (isIdentifier || displayValue.length > 42),
      })
    }
  }
  return output
}

/** Convert audit JSON into stable key/value entries for readable rendering. */
export function auditDetailEntries(detail) {
  let value = detail
  if (typeof value === 'string') {
    try { value = JSON.parse(value) } catch {
      return value.trim() ? [{ key: 'details', label: 'details', value: value.trim(), wrap: value.length > 42 }] : []
    }
  }
  return flattenEntries(value && typeof value === 'object' ? value : {})
}
