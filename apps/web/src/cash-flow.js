function dateKeyParts(value, formatter) {
  const parts = Object.fromEntries(formatter.formatToParts(value).map((part) => [part.type, part.value]))
  return { year: Number(parts.year), month: Number(parts.month), day: Number(parts.day) }
}

function calendarDateKey(value) {
  const year = value.getUTCFullYear()
  const month = String(value.getUTCMonth() + 1).padStart(2, '0')
  const day = String(value.getUTCDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function calendarDateLabel(key) {
  const [year, month, day] = key.split('-').map(Number)
  const monthName = new Intl.DateTimeFormat('en-GB', {
    month: 'short', timeZone: 'UTC',
  }).format(new Date(Date.UTC(year, month - 1, 1)))
  return `${String(day).padStart(2, '0')} ${monthName}`
}

/**
 * Build rolling daily cash-flow series from booked transactions.
 *
 * Account balances are intentionally not reconstructed: the available demo
 * snapshots are current balances, not a complete historical balance ledger.
 * Results are split by currency so no implicit FX aggregation can occur.
 */
export function buildCashFlowSeries({
  transactions = [],
  accounts = [],
  rangeDays = 7,
  now = new Date(),
  timeZone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC',
} = {}) {
  const days = Number(rangeDays)
  if (!Number.isInteger(days) || days < 1 || days > 366) {
    throw new RangeError('rangeDays must be an integer between 1 and 366')
  }
  const instant = now instanceof Date ? now : new Date(now)
  if (Number.isNaN(instant.getTime())) throw new TypeError('now must be a valid date')
  let dateFormatter
  try {
    dateFormatter = new Intl.DateTimeFormat('en-CA', {
      timeZone,
      year: 'numeric',
      month: '2-digit',
      day: '2-digit',
    })
  } catch {
    // Never silently fall back to the browser's machine timezone: that could
    // disagree with the business date used by the backend transaction query.
    dateFormatter = new Intl.DateTimeFormat('en-CA', {
      timeZone: 'UTC', year: 'numeric', month: '2-digit', day: '2-digit',
    })
  }
  const today = dateKeyParts(instant, dateFormatter)
  const start = new Date(Date.UTC(today.year, today.month - 1, today.day - (days - 1)))
  const dayDates = Array.from({ length: days }, (_, index) => {
    return new Date(Date.UTC(start.getUTCFullYear(), start.getUTCMonth(), start.getUTCDate() + index))
  })
  const dayKeys = dayDates.map(calendarDateKey)
  const selectedAccountIds = new Set(
    (accounts || []).map((account) => String(account?.account_id || '')).filter(Boolean),
  )
  const byCurrency = new Map()

  for (const transaction of transactions || []) {
    if (String(transaction?.status || '').toUpperCase() !== 'BOOKED') continue
    if (!selectedAccountIds.has(String(transaction?.account_id || ''))) continue
    if (!transaction?.occurred_at) continue
    const occurred = new Date(transaction?.occurred_at)
    if (Number.isNaN(occurred.getTime())) continue
    const key = dateKeyParts(occurred, dateFormatter)
    const dateKey = `${key.year}-${String(key.month).padStart(2, '0')}-${String(key.day).padStart(2, '0')}`
    const dayIndex = dayKeys.indexOf(dateKey)
    if (dayIndex < 0) continue

    const currency = String(transaction?.currency || '').trim().toUpperCase()
    const amount = Number(transaction?.amount_minor)
    if (!/^[A-Z]{3}$/.test(currency) || !Number.isSafeInteger(amount)) continue

    if (!byCurrency.has(currency)) {
      byCurrency.set(currency, dayDates.map((date, index) => ({
        date: dayKeys[index],
        label: calendarDateLabel(dayKeys[index]),
        inflowMinor: 0,
        outflowMinor: 0,
        transactionCount: 0,
      })))
    }
    const bucket = byCurrency.get(currency)[dayIndex]
    if (amount >= 0) bucket.inflowMinor += amount
    else bucket.outflowMinor += Math.abs(amount)
    bucket.transactionCount += 1
  }

  const series = [...byCurrency.entries()].map(([currency, daily]) => {
    const totalInflowMinor = daily.reduce((total, item) => total + item.inflowMinor, 0)
    const totalOutflowMinor = daily.reduce((total, item) => total + item.outflowMinor, 0)
    return {
      currency,
      daily,
      totalInflowMinor,
      totalOutflowMinor,
      netMinor: totalInflowMinor - totalOutflowMinor,
      transactionCount: daily.reduce((total, item) => total + item.transactionCount, 0),
    }
  }).sort((left, right) => left.currency.localeCompare(right.currency))

  return {
    startDate: dayDates[0],
    endDate: dayDates[dayDates.length - 1],
    startLabel: calendarDateLabel(dayKeys[0]),
    endLabel: calendarDateLabel(dayKeys[dayKeys.length - 1]),
    series,
  }
}
