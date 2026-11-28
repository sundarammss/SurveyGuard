const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || 'playwright')
import assert from 'node:assert/strict'
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_EXECUTABLE || '/usr/bin/chromium', headless: true, args: ['--no-sandbox'] })
const context = await browser.newContext({ geolocation: { latitude: 12.97, longitude: 77.59 }, permissions: ['geolocation'] })
const page = await context.newPage()
page.on('pageerror', error => console.log('PAGE ERROR:', error.message))
const base = process.env.SURVEYGUARD_TEST_URL || 'http://127.0.0.1:8768'
const login = async name => {
  const result = await context.request.post(base + '/api/auth/login', { data: { email: `${name}@example.org`, password: 'test-password-123' } })
  assert.equal(result.status(), 200)
}
try {
  await login('field')
  await page.goto(base + '/enumerator/surveys/1')
  await page.evaluate(() => navigator.serviceWorker.ready)
  await page.reload()
  await page.getByRole('button', { name: 'Grant Location & Start Survey' }).click()
  await page.locator('textarea').fill('Fictional Rose Villa')
  await page.waitForFunction(() => new Promise(resolve => {
    const request = indexedDB.open('surveyguard-offline', 1)
    request.onsuccess = () => {
      const db = request.result
      const read = db.transaction('records').objectStore('records').get('draft:1:1')
      read.onsuccess = () => { resolve(read.result?.snapshot?.context?.currentAnswers?.[1] === 'Fictional Rose Villa'); db.close() }
    }
  }))
  await context.setOffline(true)
  await page.reload()
  await page.getByText('Resume saved interview').waitFor()
  await page.getByRole('button', { name: 'Grant Location & Start Survey' }).click()
  assert.equal(await page.locator('textarea').inputValue(), 'Fictional Rose Villa')
  await page.getByRole('button', { name: 'Next Question' }).click()
  await page.locator('textarea').fill('Offline feedback')
  await page.getByRole('button', { name: 'Submit Response' }).click()
  await page.getByRole('heading', { name: 'Interview Saved on This Device' }).waitFor()
  await page.getByRole('button', { name: 'Return to Dashboard' }).click()
  await page.getByText(/1 interviews awaiting sync/).waitFor()
  await page.reload()
  await page.getByText(/1 interviews awaiting sync/).waitFor()
  await context.setOffline(false)
  await page.getByRole('button', { name: 'Sync now' }).click()
  await page.getByText(/0 interviews awaiting sync/).waitFor()
  assert.equal((await (await context.request.get(base + '/api/_test/count')).json()).receipts, 1)
  await page.getByRole('button', { name: 'Sync now' }).click()
  assert.equal((await (await context.request.get(base + '/api/_test/count')).json()).receipts, 1)
  console.log('PASS: offline reload, draft recovery, completion, queue persistence, reconnect and repeat sync')

  await login('reviewer')
  await page.goto(base + '/admin/anonymization/1')
  await page.getByRole('button', { name: 'Review original and redacted data' }).click()
  for (let i = 0; i < 2; i++) {
    let row = page.getByRole('article').nth(i)
    await row.locator('input').fill('Address is visible; mask the entire answer')
    await row.getByRole('button', { name: 'Mask entire field' }).click()
    await row.locator('pre').nth(1).filter({ hasText: '<REDACTED_BY_REVIEW>' }).waitFor()
    row = page.getByRole('article').nth(i)
    await row.locator('input').fill('Checked masked result')
    await row.getByRole('button', { name: 'Mark reviewed' }).click()
    await row.getByRole('heading').filter({ hasText: 'reviewed' }).waitFor()
  }
  await page.getByRole('button', { name: 'Approve export' }).click()
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: 'Download JSON' }).click()
  const download = await downloadPromise
  const stream = await download.createReadStream()
  let text = ''; for await (const chunk of stream) text += chunk
  assert.ok(!text.includes('Rose Villa'))
  assert.ok(text.includes('<REDACTED_BY_REVIEW>'))
  console.log('PASS: original/processed review, masking, review approval and redacted JSON download')
} catch (error) {
  console.log('URL:', page.url())
  console.log((await page.locator('body').innerText()).slice(-7000))
  throw error
} finally { await browser.close() }
