import test from 'node:test'
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'

const appSourcePath = fileURLToPath(new URL('./main.jsx', import.meta.url))

async function readAppSource() {
  return readFile(appSourcePath, 'utf8')
}

test('Policy Monitor loads automatically whenever its workspace becomes active', async () => {
  const source = await readAppSource()
  assert.match(
    source,
    /useEffect\(\(\) => \{\s*if \(activeNav !== 'Policy monitor'\) return\s*void loadPolicyMonitor\(policyMonitorFilters, policyMonitorPage\)\s*\}, \[activeNav, policyMonitorFilters, policyMonitorPage, loadPolicyMonitor\]\)/,
  )
})

test('Policy Monitor loading is independent of the global workspace bootstrap', async () => {
  const source = await readAppSource()
  const refreshStart = source.indexOf('  async function refresh() {')
  const refreshEnd = source.indexOf('\n  async function changeAuditPage', refreshStart)
  assert.notEqual(refreshStart, -1)
  assert.notEqual(refreshEnd, -1)
  assert.doesNotMatch(source.slice(refreshStart, refreshEnd), /loadPolicyMonitor\(/)
})

test('newer Policy Monitor requests supersede older in-flight responses', async () => {
  const source = await readAppSource()
  assert.match(source, /const policyMonitorRequestRef = useRef\(0\)/)
  assert.match(source, /policyMonitorRequestRef\.current !== requestId/)
  assert.match(source, /policyMonitorRequestRef\.current === requestId\) setPolicyMonitorLoading\(false\)/)
})
