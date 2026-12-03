import test from 'node:test'
import assert from 'node:assert/strict'
import { buildCashFlowSeries } from './cash-flow.js'

const account = { account_id: 'acc-001', currency: 'EUR' }
const txn = (date, amount, overrides = {}) => ({
  transaction_id: `${date}-${amount}`,
  account_id: 'acc-001',
  occurred_at: `${date}T12:00:00`,
  amount_minor: amount,
  currency: 'EUR',
  status: 'BOOKED',
  ...overrides,
})

function localDate(year, month, day) {
  return new Date(year, month - 1, day, 12, 0, 0)
}

test('7D is a moving inclusive window and includes 27–28 November on 3 December', () => {
  const result = buildCashFlowSeries({
    accounts: [account],
    rangeDays: 7,
    now: localDate(2026, 12, 3),
    transactions: [
      txn('2026-11-26', -100),
      txn('2026-11-27', -250),
      txn('2026-11-28', -350),
      txn('2026-12-03', 1000),
      txn('2026-12-04', -500),
    ],
  })

  assert.equal(result.startLabel, '27 Nov')
  assert.equal(result.endLabel, '03 Dec')
  assert.equal(result.series[0].transactionCount, 3)
  assert.equal(result.series[0].totalInflowMinor, 1000)
  assert.equal(result.series[0].totalOutflowMinor, 600)
  assert.deepEqual(result.series[0].daily.map((day) => day.transactionCount), [1, 1, 0, 0, 0, 0, 1])
})

test('14D and 30D use rolling calendar windows including today', () => {
  const transactions = [
    txn('2026-11-19', -100),
    txn('2026-11-20', -200),
    txn('2026-11-04', -300),
    txn('2026-11-03', -400),
    txn('2026-12-03', -500),
  ]
  const fourteen = buildCashFlowSeries({ accounts: [account], rangeDays: 14, now: localDate(2026, 12, 3), transactions })
  const thirty = buildCashFlowSeries({ accounts: [account], rangeDays: 30, now: localDate(2026, 12, 3), transactions })

  assert.equal(fourteen.startLabel, '20 Nov')
  assert.equal(fourteen.series[0].transactionCount, 2)
  assert.equal(thirty.startLabel, '04 Nov')
  assert.equal(thirty.series[0].transactionCount, 4)
})

test('only booked transactions from selected accounts with valid dates and currencies are included', () => {
  const result = buildCashFlowSeries({
    accounts: [account],
    rangeDays: 7,
    now: localDate(2026, 12, 3),
    transactions: [
      txn('2026-12-01', -100),
      txn('2026-12-01', -200, { status: 'PENDING' }),
      txn('2026-12-01', -300, { account_id: 'acc-002' }),
      txn('2026-12-01', -400, { currency: 'invalid' }),
      txn('2026-12-01', -500, { occurred_at: null }),
    ],
  })

  assert.equal(result.series.length, 1)
  assert.equal(result.series[0].transactionCount, 1)
  assert.equal(result.series[0].totalOutflowMinor, 100)
})

test('currencies are kept in separate series and zero-net days retain both directions', () => {
  const result = buildCashFlowSeries({
    accounts: [account, { account_id: 'acc-002', currency: 'USD' }],
    rangeDays: 7,
    now: localDate(2026, 12, 3),
    transactions: [
      txn('2026-12-01', 1000),
      txn('2026-12-01', -1000),
      txn('2026-12-02', 500, { account_id: 'acc-002', currency: 'USD' }),
    ],
  })

  assert.deepEqual(result.series.map((item) => item.currency), ['EUR', 'USD'])
  assert.equal(result.series[0].netMinor, 0)
  assert.equal(result.series[0].daily[4].inflowMinor, 1000)
  assert.equal(result.series[0].daily[4].outflowMinor, 1000)
  assert.equal(result.series[1].totalInflowMinor, 500)
})

test('invalid rolling window sizes are rejected', () => {
  assert.throws(() => buildCashFlowSeries({ rangeDays: 0 }), RangeError)
  assert.throws(() => buildCashFlowSeries({ rangeDays: 1.5 }), RangeError)
})

test('calendar boundaries follow the configured business timezone', () => {
  const result = buildCashFlowSeries({
    accounts: [account],
    rangeDays: 7,
    timeZone: 'Europe/Prague',
    now: new Date('2026-12-03T23:30:00Z'),
    transactions: [
      txn('2026-11-27', -100, { occurred_at: '2026-11-26T23:30:00Z' }),
      txn('2026-11-28', -200, { occurred_at: '2026-11-27T23:30:00Z' }),
    ],
  })

  assert.equal(result.startLabel, '28 Nov')
  assert.equal(result.endLabel, '04 Dec')
  assert.equal(result.series[0].transactionCount, 1)
})


test('all-account selection includes transactions from the third demo account', () => {
  const accounts = [
    account,
    { account_id: 'acc-002', currency: 'EUR' },
    { account_id: 'acc-003', currency: 'EUR' },
  ]
  const result = buildCashFlowSeries({
    accounts,
    rangeDays: 7,
    now: localDate(2026, 12, 3),
    transactions: [
      txn('2026-12-01', -100, { account_id: 'acc-001' }),
      txn('2026-12-01', -200, { account_id: 'acc-002' }),
      txn('2026-12-01', -300, { account_id: 'acc-003' }),
    ],
  })

  assert.equal(result.series[0].transactionCount, 3)
  assert.equal(result.series[0].totalOutflowMinor, 600)
})


test('an invalid configured timezone falls back deterministically to UTC', () => {
  const result = buildCashFlowSeries({
    accounts: [account],
    rangeDays: 7,
    timeZone: 'Not/A_Timezone',
    now: new Date('2026-12-03T23:30:00Z'),
    transactions: [
      txn('2026-12-03', -100, { occurred_at: '2026-12-03T23:30:00Z' }),
    ],
  })

  assert.equal(result.startLabel, '27 Nov')
  assert.equal(result.endLabel, '03 Dec')
  assert.equal(result.series[0].transactionCount, 1)
})
