#!/usr/bin/env node
// Render a cinematic 16:9 (or 9:16) Chapter Intertitle Card image for seamless multi-chapter merging.
// Usage: node render_intertitle.mjs <spec.json>
import fs from 'fs';
import path from 'path';
import { chromium } from 'playwright-core';

const specPath = process.argv[2];
if (!specPath || !fs.existsSync(specPath)) {
  console.error('Usage: node render_intertitle.mjs <spec.json>');
  process.exit(2);
}

const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const W = spec.width || 1920;
const H = spec.height || 1080;
const isWide = W >= H;

function toDataUri(filePath) {
  if (!filePath || !fs.existsSync(filePath)) return '';
  const ext = path.extname(filePath).toLowerCase();
  const mime = ext === '.png' ? 'image/png' : ext === '.webp' ? 'image/webp' : 'image/jpeg';
  return `data:${mime};base64,${fs.readFileSync(filePath).toString('base64')}`;
}

function esc(s) {
  return String(s || '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

const logoUri = toDataUri(spec.logoPath);
const gold = spec.goldColor || '#e5c17b';
const accent = spec.accentColor || '#c82622';
const chapterLabel = esc(spec.chapterLabel || 'CHƯƠNG 02');
const chapterTitle = esc(spec.chapterTitle || '');
const seriesTitle = esc(spec.seriesTitle || '');
const channelName = esc(spec.channelName || '');

const html = `<!doctype html><html><head><meta charset="utf-8"><style>
  * { margin: 0; padding: 0; box-sizing: border-box; }
  body {
    width: ${W}px; height: ${H}px; overflow: hidden;
    background: radial-gradient(ellipse at 50% 48%, #191219 0%, #0b0a10 56%, #050508 100%);
    font-family: "Helvetica Neue", "SF Pro Display", -apple-system, BlinkMacSystemFont, sans-serif;
    display: flex; align-items: center; justify-content: center; position: relative;
  }
  .frame {
    position: absolute; inset: ${isWide ? 42 : 34}px;
    border: 1.5px solid rgba(229,193,123,0.28);
  }
  .frame-inner {
    position: absolute; inset: ${isWide ? 54 : 46}px;
    border: 1px solid rgba(229,193,123,0.12);
  }
  .corner { position: absolute; width: 28px; height: 28px; border-color: ${gold}; border-style: solid; opacity: 0.72; }
  .tl { top: ${isWide ? 36 : 28}px; left: ${isWide ? 36 : 28}px; border-width: 3px 0 0 3px; }
  .tr { top: ${isWide ? 36 : 28}px; right: ${isWide ? 36 : 28}px; border-width: 3px 3px 0 0; }
  .bl { bottom: ${isWide ? 36 : 28}px; left: ${isWide ? 36 : 28}px; border-width: 0 0 3px 3px; }
  .br { bottom: ${isWide ? 36 : 28}px; right: ${isWide ? 36 : 28}px; border-width: 0 3px 3px 0; }
  .wrap {
    display: flex; flex-direction: column; align-items: center; text-align: center;
    gap: ${isWide ? 24 : 28}px; max-width: ${isWide ? 1480 : 880}px; padding: 0 40px;
  }
  .brand-row { display: flex; align-items: center; gap: 14px; opacity: 0.85; }
  .brand-row img { width: 52px; height: 52px; object-fit: contain; filter: drop-shadow(0 0 18px rgba(200,38,34,0.45)); }
  .brand-row span {
    font-size: 20px; font-weight: 700; letter-spacing: 5px; text-transform: uppercase; color: ${gold};
  }
  .kicker {
    padding: 10px 30px; border-radius: 999px;
    background: rgba(200,38,34,0.20); border: 1.5px solid ${gold};
    color: #f8e8c6; font-size: ${isWide ? 24 : 26}px; font-weight: 800; letter-spacing: 6px; text-transform: uppercase;
  }
  .title {
    font-family: Georgia, "Times New Roman", serif;
    font-size: ${isWide ? 72 : 64}px; font-weight: 700; line-height: 1.22; letter-spacing: 2px;
    color: #fff6e0;
    text-shadow: 0 6px 26px rgba(0,0,0,0.92), 0 0 34px rgba(200,38,34,0.42);
  }
  .divider { display: flex; align-items: center; justify-content: center; gap: 16px; width: ${isWide ? 480 : 380}px; }
  .divider span { height: 2px; flex: 1; background: linear-gradient(90deg, rgba(229,193,123,0), ${gold}, rgba(229,193,123,0)); }
  .diamond { width: 12px; height: 12px; background: ${gold}; transform: rotate(45deg); box-shadow: 0 0 12px ${gold}; }
  .series {
    font-size: ${isWide ? 24 : 24}px; font-weight: 600; letter-spacing: 5px; text-transform: uppercase;
    color: #b7afa0;
  }
</style></head><body>
  <div class="frame"></div>
  <div class="frame-inner"></div>
  <div class="corner tl"></div><div class="corner tr"></div><div class="corner bl"></div><div class="corner br"></div>
  <div class="wrap">
    ${(logoUri || channelName) ? `<div class="brand-row">${logoUri ? `<img src="${logoUri}">` : ''}<span>${channelName}</span></div>` : ''}
    <div class="kicker">${chapterLabel}</div>
    <div class="title">${chapterTitle}</div>
    <div class="divider"><span></span><div class="diamond"></div><span></span></div>
    ${seriesTitle ? `<div class="series">${seriesTitle}</div>` : ''}
  </div>
</body></html>`;

const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome', executablePath: process.env.CHROME_PATH || undefined });
try {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.setContent(html, { waitUntil: 'load' });
  fs.mkdirSync(path.dirname(spec.outImage), { recursive: true });
  await page.screenshot({ path: spec.outImage, type: 'jpeg', quality: 94 });
  console.log('wrote intertitle', spec.outImage, `${W}x${H}`);
} finally {
  await browser.close();
}
