#!/usr/bin/env node
// Compose magazine-grade Vietnamese typography + channel branding onto raw AI key art (16:9 & 9:16).
// Usage: node compose_thumbnail.mjs <spec.json>
// Spec JSON fields:
//   rawImage, outImage, aspect ("16:9"|"9:16"), seriesTitle, episodeBadge, hook, subtitle,
//   channelName, handle, logoPath, accentColor, goldColor
import fs from 'fs';
import path from 'path';
import { chromium } from 'playwright-core';

const specPath = process.argv[2];
if (!specPath || !fs.existsSync(specPath)) {
  console.error('Usage: node compose_thumbnail.mjs <spec.json>');
  process.exit(2);
}

const spec = JSON.parse(fs.readFileSync(specPath, 'utf8'));
const isWide = spec.aspect === '16:9';
const W = isWide ? 1280 : 1080;
const H = isWide ? 720 : 1920;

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

const bgUri = toDataUri(spec.rawImage);
const logoUri = toDataUri(spec.logoPath);
const accent = spec.accentColor || '#c82622';
const gold = spec.goldColor || '#e5c17b';
const channelName = esc(spec.channelName || '');
const episodeBadge = spec.episodeBadge === undefined ? 'TẬP 01' : esc(spec.episodeBadge);
const seriesTitle = esc(spec.seriesTitle || '');
const hookLines = String(spec.hook || '').split('\n').map(l => l.trim()).filter(Boolean);
const hookHtml = hookLines.map(l => `<span class="hook-line">${esc(l)}</span>`).join('');
const subtitle = esc(spec.subtitle || '');

const html16x9 = `<!doctype html><html><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { width: ${W}px; height: ${H}px; overflow: hidden; background: #07070c; font-family: "Helvetica Neue", "SF Pro Display", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; position: relative; }
  .bg { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: center center; }
  .scrim-left {
    position: absolute; inset: 0;
    background: linear-gradient(90deg, rgba(6,6,11,0.92) 0%, rgba(8,8,15,0.78) 38%, rgba(8,8,15,0.28) 62%, rgba(0,0,0,0.06) 100%);
  }
  .scrim-edge {
    position: absolute; inset: 0;
    background: radial-gradient(ellipse at 70% 48%, rgba(0,0,0,0) 35%, rgba(0,0,0,0.58) 100%);
  }
  .border-frame {
    position: absolute; inset: 16px; border: 1.5px solid rgba(229,193,123,0.32); pointer-events: none;
  }
  .brand {
    position: absolute; top: 34px; left: 42px; display: flex; align-items: center; gap: 14px;
  }
  .brand img {
    width: 56px; height: 56px; object-fit: contain; filter: drop-shadow(0 3px 10px rgba(0,0,0,0.85));
  }
  .brand-text {
    font-size: 20px; font-weight: 800; letter-spacing: 3px; text-transform: uppercase;
    color: ${gold}; text-shadow: 0 2px 10px rgba(0,0,0,0.95);
  }
  .content {
    position: absolute; left: 44px; top: 118px; width: 650px; display: flex; flex-direction: column; gap: 16px;
  }
  .ep-badge {
    display: inline-flex; align-items: center; gap: 10px; align-self: flex-start;
    padding: 9px 22px; border-radius: 6px;
    background: linear-gradient(135deg, ${accent} 0%, #831312 100%);
    border: 2px solid ${gold};
    box-shadow: 0 6px 24px rgba(200,38,34,0.55);
    color: #fff8eb; font-size: 26px; font-weight: 900; letter-spacing: 2.5px; text-transform: uppercase;
  }
  .hook {
    font-size: ${hookLines.some(l => l.length > 16) ? '68px' : '78px'};
    font-weight: 900; line-height: 1.18; letter-spacing: -0.3px; text-transform: uppercase;
    color: #fff3cf;
    -webkit-text-stroke: 3px rgba(12,6,6,0.95);
    paint-order: stroke fill;
    text-shadow: 0 5px 0 rgba(16,6,6,0.95), 0 10px 26px rgba(0,0,0,0.95), 0 0 38px rgba(200,38,34,0.72);
  }
  .hook-line { display: block; }
  .divider {
    display: flex; align-items: center; gap: 10px; width: 320px; margin: 2px 0;
  }
  .divider span { height: 2px; flex: 1; background: linear-gradient(90deg, ${gold}, rgba(229,193,123,0.1)); }
  .diamond { width: 10px; height: 10px; background: ${gold}; transform: rotate(45deg); box-shadow: 0 0 10px ${gold}; }
  .series {
    font-family: Georgia, "Times New Roman", serif;
    font-size: 32px; font-weight: 700; letter-spacing: 3px; text-transform: uppercase;
    color: ${gold}; text-shadow: 0 3px 14px rgba(0,0,0,0.95);
  }
  .sub {
    font-size: 22px; font-weight: 600; color: #ddd4c2; letter-spacing: 0.4px;
    text-shadow: 0 2px 10px rgba(0,0,0,0.95); max-width: 560px;
  }
</style></head><body>
  ${bgUri ? `<img class="bg" src="${bgUri}">` : ''}
  <div class="scrim-left"></div>
  <div class="scrim-edge"></div>
  <div class="border-frame"></div>
  ${(logoUri || channelName) ? `<div class="brand">${logoUri ? `<img src="${logoUri}">` : ''}<div class="brand-text">${channelName}</div></div>` : ''}
  <div class="content">
    ${episodeBadge ? `<div class="ep-badge">${episodeBadge}</div>` : ''}
    <div class="hook">${hookHtml}</div>
    <div class="divider"><div class="diamond"></div><span></span></div>
    <div class="series">${seriesTitle}</div>
    ${subtitle ? `<div class="sub">${subtitle}</div>` : ''}
  </div>
</body></html>`;

const html9x16 = `<!doctype html><html><head><meta charset="utf-8"><style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { width: ${W}px; height: ${H}px; overflow: hidden; background: #07070c; font-family: "Helvetica Neue", "SF Pro Display", -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; position: relative; }
  .bg { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover; object-position: center 35%; }
  .scrim-top {
    position: absolute; top: 0; left: 0; right: 0; height: 420px;
    background: linear-gradient(180deg, rgba(6,6,11,0.90) 0%, rgba(6,6,11,0.45) 55%, rgba(0,0,0,0) 100%);
  }
  .scrim-bot {
    position: absolute; bottom: 0; left: 0; right: 0; height: 820px;
    background: linear-gradient(0deg, rgba(5,5,9,0.97) 0%, rgba(7,7,13,0.90) 48%, rgba(8,8,14,0.40) 76%, rgba(0,0,0,0) 100%);
  }
  .border-frame {
    position: absolute; inset: 22px; border: 2px solid rgba(229,193,123,0.28); pointer-events: none;
  }
  .top-bar {
    position: absolute; top: 56px; left: 54px; right: 54px;
    display: flex; align-items: center; justify-content: space-between;
  }
  .brand { display: flex; align-items: center; gap: 16px; }
  .brand img { width: 72px; height: 72px; object-fit: contain; filter: drop-shadow(0 4px 14px rgba(0,0,0,0.9)); }
  .brand-text {
    font-size: 24px; font-weight: 800; letter-spacing: 3.5px; text-transform: uppercase;
    color: ${gold}; text-shadow: 0 2px 12px rgba(0,0,0,0.95);
  }
  .ep-badge {
    padding: 12px 28px; border-radius: 8px;
    background: linear-gradient(135deg, ${accent} 0%, #831312 100%);
    border: 2.5px solid ${gold};
    box-shadow: 0 8px 26px rgba(200,38,34,0.6);
    color: #fff8eb; font-size: 32px; font-weight: 900; letter-spacing: 2.5px; text-transform: uppercase;
  }
  /* Placed cleanly below character chest/hands and above bottom TikTok caption zone */
  .lower-block {
    position: absolute; left: 56px; right: 72px; bottom: 295px;
    display: flex; flex-direction: column; align-items: center; text-align: center; gap: 18px;
  }
  .series {
    font-family: Georgia, "Times New Roman", serif;
    font-size: 38px; font-weight: 700; letter-spacing: 4px; text-transform: uppercase;
    color: ${gold}; text-shadow: 0 4px 16px rgba(0,0,0,0.95);
  }
  .divider {
    display: flex; align-items: center; justify-content: center; gap: 14px; width: 420px;
  }
  .divider span { height: 2.5px; flex: 1; background: linear-gradient(90deg, rgba(229,193,123,0), ${gold}, rgba(229,193,123,0)); }
  .diamond { width: 12px; height: 12px; background: ${gold}; transform: rotate(45deg); box-shadow: 0 0 12px ${gold}; }
  .hook {
    font-size: ${hookLines.some(l => l.length > 15) ? '84px' : '94px'};
    font-weight: 900; line-height: 1.18; letter-spacing: -0.3px; text-transform: uppercase;
    color: #fff3cf;
    -webkit-text-stroke: 3.5px rgba(12,6,6,0.96);
    paint-order: stroke fill;
    text-shadow: 0 6px 0 rgba(16,6,6,0.96), 0 12px 28px rgba(0,0,0,0.96), 0 0 42px rgba(200,38,34,0.74);
  }
  .hook-line { display: block; }
  .sub {
    font-size: 30px; font-weight: 600; color: #e2d9c6; line-height: 1.3;
    text-shadow: 0 3px 14px rgba(0,0,0,0.95); max-width: 820px;
  }
</style></head><body>
  ${bgUri ? `<img class="bg" src="${bgUri}">` : ''}
  <div class="scrim-top"></div>
  <div class="scrim-bot"></div>
  <div class="border-frame"></div>
  <div class="top-bar">
    <div class="brand">${logoUri ? `<img src="${logoUri}">` : ''}<div class="brand-text">${channelName}</div></div>
    ${episodeBadge ? `<div class="ep-badge">${episodeBadge}</div>` : ''}
  </div>
  <div class="lower-block">
    <div class="series">${seriesTitle}</div>
    <div class="divider"><span></span><div class="diamond"></div><span></span></div>
    <div class="hook">${hookHtml}</div>
    ${subtitle ? `<div class="sub">${subtitle}</div>` : ''}
  </div>
</body></html>`;

const browser = await chromium.launch({ channel: process.env.CHROME_CHANNEL || 'chrome', executablePath: process.env.CHROME_PATH || undefined });
try {
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1 });
  await page.setContent(isWide ? html16x9 : html9x16, { waitUntil: 'load' });
  fs.mkdirSync(path.dirname(spec.outImage), { recursive: true });
  await page.screenshot({ path: spec.outImage, type: 'jpeg', quality: 94 });
  console.log('wrote', spec.outImage, `${W}x${H}`);
} finally {
  await browser.close();
}
