import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
import { chromium } from 'playwright-core';

// Serve only built assets and synthetic chat data. No backend or network needed.
const origin = 'http://localhost';
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const session = id => ({ id, title: 'جلسة ' + id, last_active_at: new Date().toISOString() });
const source = { interval_id: 1, question: 'كيف أبدأ؟', video_title: 'مقدمة', url: 'https://example.org', start_seconds: 25 };

test('chat UI', async t => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'msedge' });
  t.after(() => browser.close());
  const page = await browser.newPage();
  page.setDefaultTimeout(4000);
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  const requests = [];
  let fail = true;
  await page.route('**/*', async route => {
    const { pathname, searchParams, origin: host } = new URL(route.request().url());
    if (host !== origin) return route.abort();
    if (!pathname.startsWith('/api/')) {
      const file = pathname === '/' ? 'index.html' : pathname.slice(1);
      if (!/^[\w.-]+\.(html|css|js)$/.test(file)) return route.fulfill({ status: 404 });
      const body = await readFile('dist/chat-ui/browser/' + file);
      const contentType = file.endsWith('js') ? 'application/javascript' : file.endsWith('css') ? 'text/css' : 'text/html';
      return route.fulfill({ body, contentType });
    }
    requests.push(pathname);
    if (pathname.endsWith('/sessions')) {
      const offset = Number(searchParams.get('offset'));
      const rows = Array.from({ length: 56 }, (_, i) => session(i + 1));
      const q = searchParams.get('q') || '';
      return route.fulfill({ json: rows.filter(row => row.title.includes(q)).slice(offset, offset + 51) });
    }
    if (pathname.endsWith('/turns')) {
      const older = searchParams.has('before');
      await wait(120);
      if (pathname.includes('/3/') && fail) {
        fail = false;
        return route.fulfill({ status: 500 });
      }
      if (pathname.includes('/8/')) {
        const start = Number(searchParams.get('before') || 71) - 10;
        const turns = Array.from({ length: 10 }, (_, i) => ({
          id: start + i, question: 'سؤال ' + (start + i), answer: '**جواب** '.repeat(40), sources: [source]
        }));
        return route.fulfill({ json: { turns, next_before: start > 1 ? start : null } });
      }
      const turns = Array.from({ length: 10 }, (_, i) => ({
        id: (older ? 1 : 11) + i, question: 'سؤال ' + i, answer: 'جواب '.repeat(40), sources: [source]
      }));
      if (older) turns.push({ ...turns[0], id: 11 });
      return route.fulfill({ json: { turns, next_before: older ? null : 11 } });
    }
    if (pathname === '/api/chat') {
      await wait(450);
      return route.fulfill({ json: { session_id: route.request().postDataJSON().session_id ?? 99, answer: 'تم', sources: [source] } });
    }
    return route.fulfill({ json: session(Number(pathname.split('/').at(-1))) });
  });
  await page.goto(origin);
  const row = id => page.getByText(session(id).title, { exact: true }).first();
  const box = page.locator('textarea');
  const scroll = page.locator('.scroll');
  const turns = page.locator('app-chat-turn');
  const top = () => scroll.evaluate(el => el.scrollTop = 0);
  const send = async text => {
    await box.fill(text);
    await page.locator('form button').click();
  };
  await t.test('duplicate selection and stable history anchor', async () => {
    await row(1).evaluate(el => { el.click(); el.click(); });
    await turns.nth(9).waitFor();
    await wait(220);
    assert.equal(requests.filter(url => url.endsWith('/turns')).length, 1);
    assert.equal(await turns.count(), 10);
    await top();
    await wait(180);
    const y = async i => turns.nth(i).evaluate(el => el.getBoundingClientRect().top);
    const before = await y(0);
    await page.locator('.older').click();
    await turns.nth(19).waitFor();
    await wait(220);
    assert.equal(await turns.count(), 20);
    const after = await y(10);
    assert.ok(Math.abs(after - before) < 3, 'anchor ' + before + ' -> ' + after);
  });
  await t.test('draft isolation, error retry, late answer', async () => {
    await box.fill('draft');
    await row(3).click();
    assert.equal(await box.inputValue(), '');
    await page.locator('app-retry button').click();
    await turns.first().waitFor();
    assert.equal(await turns.count(), 10);
    await row(1).click();
    assert.equal(await box.inputValue(), 'draft');
    await page.getByRole('button', { name: 'محادثة جديدة' }).click();
    await send('رسالة جديدة');
    await row(3).click();
    await page.getByText('رسالة جديدة', { exact: true }).waitFor();
    assert.equal(await page.locator('app-chat-page h2').innerText(), session(3).title);
    await send('سؤال آخر');
    await top();
    await wait(650);
    assert.equal(await scroll.evaluate(el => el.scrollTop), 0);
  });
  await t.test('long history, cache eviction and paging', async () => {
    await row(8).click();
    for (let i = 1; i <= 6; i++) {
      await page.locator('.older').waitFor();
      await top();
      await page.locator('.older').click();
      await turns.nth(i * 10).waitFor();
    }
    assert.equal(await turns.count(), 70);
    await page.waitForFunction(() => document.querySelectorAll('app-markdown-content').length < 20);
    const rendered = page.locator('app-markdown-content');
    await top();
    await turns.first().locator('app-result-item').waitFor();
    const height = await scroll.evaluate(el => el.scrollHeight);
    for (const index of [35, 69, 0]) {
      await turns.nth(index).evaluate(el => el.scrollIntoView({ block: 'center' }));
      await turns.nth(index).locator('app-result-item').waitFor();
      assert.ok(await rendered.count() < 20);
      assert.ok(Math.abs(await scroll.evaluate(el => el.scrollHeight) - height) < 3);
    }
    t.diagnostic('Rendered answers at the top of 70 loaded turns: ' + await rendered.count());
    const middle = turns.nth(35);
    await middle.evaluate(el => el.scrollIntoView({ block: 'start' }));
    await middle.locator('app-result-item').waitFor();
    await wait(180);
    const middleY = () => middle.evaluate(el => el.getBoundingClientRect().top - el.closest('.scroll').getBoundingClientRect().top);
    const beforeResize = await middleY();
    await page.setViewportSize({ width: 390, height: 844 });
    await wait(300);
    const afterResize = await middleY();
    assert.ok(Math.abs(afterResize - beforeResize) < 3, 'resize ' + beforeResize + ' -> ' + afterResize);
    await page.setViewportSize({ width: 1280, height: 720 });
    const count = () => requests.filter(url => url.endsWith('/8/turns')).length;
    assert.equal(count(), 7);
    await row(3).click();
    await row(8).click();
    await turns.first().waitFor();
    assert.equal(count(), 8);
    assert.equal(await turns.count(), 10);
    for (const id of [10, 11, 12, 13, 14, 15, 8]) {
      await row(id).click();
      await turns.first().waitFor();
    }
    assert.equal(count(), 9);
    await page.getByText('عرض المزيد').click();
    await row(56).waitFor();
    await row(3).click();
    await turns.first().waitFor();
  });
  await t.test('reload, stored sources, history search and mobile layout', async () => {
    await page.reload();
    await turns.first().waitFor();
    assert.equal(await page.locator('app-chat-page h2').innerText(), session(3).title);
    assert.equal(await page.locator('app-result-item').count(), 10);
    await page.locator('.search').click();
    await page.locator('input').fill('56');
    await row(56).click();
    await turns.first().waitFor();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole('button', { name: 'إخفاء المحادثات' }).click();
    await page.getByRole('button', { name: /التبديل للوضع/ }).click();
    assert.ok(await page.evaluate(() => [...document.querySelectorAll('form,app-nav-rail,app-result-item')].every(el => {
      const { left, right } = el.getBoundingClientRect();
      return left >= 0 && right <= innerWidth;
    })));
    assert.deepEqual(errors, []);
  });
  await t.test('sent text stays inside a left-aligned bubble with visible selection', async () => {
    for (const [width, message] of [[390, 'كيف أتعلم البرمجة؟'], [1280, 'Example' + 'x'.repeat(140)]]) {
      await page.setViewportSize({ width, height: 800 });
      await page.getByRole('button', { name: /التبديل للوضع/ }).click();
      await send(message);
      const text = turns.last().locator('p.question .text');
      await text.waitFor();
      assert.equal(await text.textContent(), message);
      assert.ok(await text.evaluate(el => {
        const bubble = el.parentElement;
        const turn = bubble.closest('app-chat-turn');
        return Math.abs(bubble.getBoundingClientRect().left - turn.getBoundingClientRect().left) < 1
          && el.scrollWidth <= el.clientWidth
          && getComputedStyle(el, '::selection').backgroundColor !== getComputedStyle(bubble).backgroundColor;
      }));
      const bounds = await text.boundingBox();
      await page.mouse.move(bounds.x + 3, bounds.y + 12);
      await page.mouse.down();
      await page.mouse.move(bounds.x + bounds.width - 3, bounds.y + 12, { steps: 8 });
      await page.mouse.up();
      assert.ok(await page.evaluate(() => window.getSelection().toString().length > 0));
      await turns.last().locator('app-markdown-content').waitFor();
    }
  });
});
