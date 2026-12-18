'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');
const path = require('node:path');

async function virtualPad(page) {
  await page.addInitScript(() => {
    const controller = { connected: true, mapping:'standard', index:0, axes:[0,0,0,0],
      buttons:Array.from({length:17},()=>({pressed:false})) };
    Object.defineProperty(navigator,'getGamepads',{value:()=>[controller]});
    window.press = async n => {
      const tick = () => new Promise(resolve => requestAnimationFrame(resolve));
      controller.buttons[n].pressed = true;
      await tick(); await tick();
      controller.buttons[n].pressed = false;
      await tick(); await tick();
    };
  });
  return (...keys) => page.evaluate(async keys => { for (const n of keys) await window.press(n); },keys);
}

test('Controller-only navigation, keyboard, selections, dialogs, scroll and disconnect', async t => {
  const browser = await chromium.launch({executablePath:process.env.CHROMIUM_PATH});
  t.after(()=>browser.close());
  const page = await browser.newPage({viewport:{width:960,height:540}});
  const errors = [];
  page.on('pageerror', e=>errors.push(e.message));
  const press = await virtualPad(page);
  await page.goto('data:text/html,<input type=password maxlength=10><select><option>A</option><option>B</option></select><input type=range value=20><button onclick="document.querySelector(\'dialog\').showModal()">Open</button><dialog><button onclick="this.parentNode.close()">Answer</button></dialog><div style="height:1800px"></div>');
  await page.addScriptTag({path:path.join(__dirname,'../web/gamepad.js')});
  await press(3,1,0,0,15,0,2,9);
  assert.equal(await page.locator('input').first().inputValue(),'1');
  await press(5,0,13,0);
  assert.equal(await page.locator('select').inputValue(),'B');
  await press(5,15);
  assert.equal(await page.locator('[type=range]').inputValue(),'21');
  await press(5,0);
  assert.ok(await page.locator('body > dialog').isVisible());
  await press(0,7);
  assert.ok(await page.locator('body > dialog').isHidden());
  assert.ok(await page.evaluate(()=>scrollY > 0));
  await page.evaluate(()=>{ navigator.getGamepads()[0].connected=false; });
  await page.waitForFunction(()=>!document.documentElement.classList.contains('pad-active'));
  assert.deepEqual(errors,[]);
});
