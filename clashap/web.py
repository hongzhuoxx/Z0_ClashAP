"""Lightweight mobile-friendly bilingual Web Management UI for Z0_ClashAP (port 8088)."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

from .api import MihomoAPI, format_speed
from .config import has_user_config, load_settings, read_user_config, save_settings, write_user_config
from . import i18n
from .nodes import get_groups
from .system import (
    get_status,
    is_ap_running,
    is_vpn_running,
    reload_vpn,
    start_ap,
    start_vpn,
    stop_ap,
    stop_vpn,
    update_subscription,
)

HTML_PAGE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1" />
<title>Z0_ClashAP · Cardputer Zero 软路由管理</title>
<style>
  :root {
    --bg: #0b1120; --card: #131c31; --border: #24324d;
    --text: #e2e8f0; --muted: #94a3b8;
    --green: #10b981; --blue: #38bdf8; --indigo: #6366f1; --red: #ef4444; --amber: #f59e0b;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", "Noto Sans CJK SC", sans-serif;
    background: var(--bg); color: var(--text); line-height: 1.5; padding: 14px;
  }
  .wrap { max-width: 760px; margin: 0 auto; }
  header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; gap: 8px; flex-wrap: wrap; }
  .header-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  #langBtn { padding: 4px 10px; font-size: 12px; border: 1px solid var(--blue); color: var(--blue); }
  h1 { font-size: 20px; margin: 0; letter-spacing: 0.3px; }
  .badge { font-size: 12px; padding: 3px 9px; border-radius: 999px; font-weight: 600; background: #1e293b; color: var(--muted); }
  .badge.on { background: rgba(16,185,129,.18); color: var(--green); }
  .badge.ap { background: rgba(56,189,248,.18); color: var(--blue); }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 12px; margin-bottom: 14px; }
  .card {
    background: var(--card); border: 1px solid var(--border); border-radius: 12px;
    padding: 14px; margin-bottom: 12px;
  }
  .card h2 { font-size: 15px; margin: 0 0 10px 0; color: #f8fafc; display: flex; justify-content: space-between; align-items: center; }
  .kv { display: flex; justify-content: space-between; font-size: 13px; color: var(--muted); margin: 4px 0; }
  .kv strong { color: var(--text); font-weight: 600; }
  .row { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  button {
    border: 0; border-radius: 8px; padding: 9px 14px; font-size: 13px; font-weight: 600;
    cursor: pointer; background: #1e293b; color: var(--text); transition: opacity .15s;
  }
  button:hover { opacity: .9; }
  button.primary { background: var(--indigo); color: #fff; }
  button.green { background: var(--green); color: #052e16; }
  button.blue { background: var(--blue); color: #082f49; }
  button.danger { background: rgba(239,68,68,.2); color: #fca5a5; border: 1px solid rgba(239,68,68,.35); }
  button.active { outline: 2px solid var(--blue); background: rgba(56,189,248,.2); color: var(--blue); }
  input, textarea, select {
    width: 100%; background: #0f172a; color: var(--text); border: 1px solid var(--border);
    border-radius: 8px; padding: 9px 10px; font-size: 13px; font-family: inherit; margin-top: 6px;
  }
  textarea { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; min-height: 150px; }
  label { font-size: 12px; color: var(--muted); display: block; margin-top: 8px; }
  .toast {
    position: fixed; left: 50%; bottom: 18px; transform: translateX(-50%);
    background: #1e293b; color: #f8fafc; border: 1px solid var(--blue);
    padding: 9px 16px; border-radius: 999px; font-size: 13px; display: none; z-index: 99;
    box-shadow: 0 8px 24px rgba(0,0,0,.45);
  }
  .nodes { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; margin-top: 8px; }
  .node {
    background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px;
    font-size: 12px; cursor: pointer; display: flex; justify-content: space-between; align-items: center;
  }
  .node.sel { border-color: var(--green); background: rgba(16,185,129,.12); }
  .cli-row {
    display: grid; grid-template-columns: 1.1fr 1.2fr 1.3fr; gap: 6px; align-items: center;
    background: #0f172a; border: 1px solid var(--border); border-radius: 8px;
    padding: 7px 10px; font-size: 12px; margin-top: 6px;
  }
  .cli-row .mono { font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .ip-chip {
    background: #0f172a; border: 1px solid var(--border); border-radius: 8px; padding: 8px 10px;
  }
  .ip-chip .lbl { font-size: 11px; color: var(--muted); }
  .ip-chip .val { font-size: 16px; font-weight: 700; color: #f8fafc; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; }
  .delay { font-size: 11px; color: var(--muted); margin-left: 6px; white-space: nowrap; }
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Z0_ClashAP · Cardputer Zero</h1>
    <div class="header-actions">
      <span id="vpnBadge" class="badge">VPN 关闭</span>
      <span id="apBadge" class="badge">AP 关闭</span>
      <button id="langBtn" type="button" onclick="toggleLanguage()" data-no-i18n aria-label="中文 / English">中文 / English</button>
    </div>
  </header>

  <div class="grid">
    <div class="card">
      <h2>Clash Meta 代理 <span id="speed" style="font-size:12px;color:var(--blue)">↑0B ↓0B</span></h2>
      <div class="kv"><span>当前模式</span><strong id="modeText">-</strong></div>
      <div class="kv"><span>订阅状态</span><strong id="subText">-</strong></div>
      <div class="row">
        <button class="green" onclick="post('/api/vpn',{action:'on'})">开启代理</button>
        <button class="danger" onclick="post('/api/vpn',{action:'off'})">关闭</button>
        <button onclick="post('/api/vpn',{action:'reload'})">重载配置</button>
      </div>
      <div class="row">
        <button id="m-rule" onclick="post('/api/mode',{mode:'rule'})">规则 Rule</button>
        <button id="m-global" onclick="post('/api/mode',{mode:'global'})">全局 Global</button>
        <button id="m-direct" onclick="post('/api/mode',{mode:'direct'})">直连 Direct</button>
      </div>
    </div>

    <div class="card">
      <h2>Wi-Fi 热点 (AP)</h2>
      <div class="kv"><span>热点名称</span><strong id="ssidText">-</strong></div>
      <div class="kv"><span>热点 IP / 上行</span><strong id="netText">-</strong></div>
      <div class="kv"><span>已连接设备</span><strong id="clientsText">0 台</strong></div>
      <div class="row">
        <button class="blue" onclick="post('/api/ap',{action:'on'})">开启热点</button>
        <button class="danger" onclick="post('/api/ap',{action:'off'})">关闭热点</button>
      </div>
    </div>
  </div>

  <div class="card">
    <h2>本机 IP 与已连接热点设备 <span id="cliCount" style="font-size:12px;color:var(--blue)">0 台</span></h2>
    <div id="localIps" class="nodes"></div>
    <div style="font-size:12px;color:var(--muted);margin-top:10px">已连接热点设备</div>
    <div id="clientList"></div>
  </div>

  <div class="card">
    <h2>订阅链接导入</h2>
    <label>Clash Meta / mihomo 订阅链接 (URL)</label>
    <input id="subUrl" type="url" placeholder="https://your-airport.example/api/v1/client/subscribe?token=..." />
    <div class="row">
      <button class="primary" onclick="updateSub()">下载并应用订阅</button>
    </div>
  </div>

  <div class="card" id="nodesCard">
    <h2>节点选择与测速 <span id="nodesSrc" style="font-size:12px;color:var(--muted)"></span></h2>
    <div id="nodesNotice" style="font-size:12px;color:var(--amber);margin-bottom:6px"></div>
    <div class="row" style="margin-top:0">
      <select id="groupSel" style="width:auto;margin:0;padding:6px 8px" onchange="onGroupChange()"></select>
      <button onclick="testAll()">测试本组延迟</button>
      <button class="green" id="startVpnBtn" style="display:none" onclick="post('/api/vpn',{action:'on'})">启动 Clash Meta</button>
    </div>
    <div id="nodesList" class="nodes"></div>
  </div>

  <div class="card">
    <h2>Wi-Fi 热点设置</h2>
    <label>热点名称 (SSID)</label>
    <input id="apSsid" type="text" placeholder="CardputerAP" />
    <label>热点密码 (WPA2，至少 8 位)</label>
    <input id="apPass" type="text" placeholder="cardputer" />
    <div class="row">
      <button class="primary" onclick="saveAp()">保存热点设置</button>
    </div>
  </div>

  <div class="card">
    <h2>手动粘贴 / 编辑 user_config.yaml</h2>
    <textarea id="yamlBox" placeholder="直接粘贴 Clash Meta YAML 配置..."></textarea>
    <div class="row">
      <button class="primary" onclick="saveYaml()">保存并应用 YAML</button>
      <button onclick="loadYaml()">读取当前配置</button>
    </div>
  </div>
</div>

<div id="toast" class="toast"></div>


<div id="languagePicker" data-no-i18n style="display:none;position:fixed;inset:0;z-index:200;background:rgba(3,7,18,.82);align-items:center;justify-content:center;padding:16px">
  <div role="dialog" aria-modal="true" aria-labelledby="languagePickerTitle" style="width:100%;max-width:360px;background:var(--card);border:1px solid var(--border);border-radius:14px;padding:22px;text-align:center">
    <h2 id="languagePickerTitle" style="font-size:19px;margin:0 0 18px">选择语言 / Choose language</h2>
    <div style="display:flex;gap:10px">
      <button id="chooseZh" type="button" class="primary" style="flex:1;padding:16px 8px;font-size:16px" onclick="chooseInitialLanguage('zh')">中文</button>
      <button id="chooseEn" type="button" class="primary" style="flex:1;padding:16px 8px;font-size:16px" onclick="chooseInitialLanguage('en')">English</button>
    </div>
    <p id="languagePickerError" role="alert" style="display:none;color:#fca5a5;font-size:12px"></p>
    <p style="margin:16px 0 0;color:var(--muted);font-size:12px">之后可随时切换<br>You can change this later</p>
    <button type="button" style="margin-top:12px;font-size:12px" onclick="skipInitialLanguage()">暂用中文 / Use Chinese for now</button>
  </div>
</div>

<script>
const I18N = __CLASHAP_I18N__;
let currentLang = I18N.lang;
const i18nPatterns = I18N.patterns.map(p => ({key:p.key, re:new RegExp('^(?:' + p.source + ')$', 's'), indices:p.indices}));
function fmt(template, args) {
  let out = ''; let pos = 0; while (pos < template.length) { const start = template.indexOf('{', pos); const end = start < 0 ? -1 : template.indexOf('}', start + 1); if (start < 0 || end < 0) break; const key = template.slice(start + 1, end); out += template.slice(pos, start); out += /^[0-9]+$/.test(key) ? String(args[Number(key)]) : template.slice(start, end + 1); pos = end + 1; } return out + template.slice(pos);
}
function tr(text, ...args) {
  if (typeof text !== 'string') return text;
  const selected = currentLang === 'en' && Object.prototype.hasOwnProperty.call(I18N.en, text) ? I18N.en[text] : text;
  return args.length ? fmt(selected, args) : selected;
}
function translate(text, depth=0) {
  if (typeof text !== 'string' || currentLang !== 'en' || !text) return text;
  if (Object.prototype.hasOwnProperty.call(I18N.en, text)) return I18N.en[text];
  if (depth > 4) return text;
  for (const p of i18nPatterns) {
    const m = p.re.exec(text);
    if (!m) continue;
    const args = [];
    p.indices.forEach((idx, i) => {
      args[idx] = I18N.nested.includes(p.key) ? translate(m[i+1], depth+1) : m[i+1];
    });
    return fmt(I18N.en[p.key], args);
  }
  return text;
}
const staticTexts = [];
const staticAttrs = [];
(function collectStaticText() {
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n;
  while ((n = walker.nextNode())) {
    const parent = n.parentElement;
    if (!parent || parent.closest('script,style,textarea,[data-no-i18n],#vpnBadge,#apBadge,#clientsText,#cliCount,#localIps,#clientList,#nodesList,#nodesNotice')) continue;
    const value = n.nodeValue;
    const key = value.trim();
    if (/[\u4e00-\u9fff]/.test(key)) staticTexts.push({node:n, value:value, key:key});
  }
  document.querySelectorAll('[placeholder]').forEach(el => {
    const value = el.getAttribute('placeholder');
    if (/[\u4e00-\u9fff]/.test(value)) staticAttrs.push({el:el, value:value});
  });
})();
const originalTitle = document.title;
function applyLanguage(lang, rerender=true) {
  if (lang !== 'zh' && lang !== 'en') return;
  const changed = currentLang !== lang || !window._languageApplied;
  currentLang = lang;
  window._languageApplied = true;
  document.documentElement.lang = lang === 'en' ? 'en' : 'zh-CN';
  document.title = tr(originalTitle);
  document.getElementById('langBtn').textContent = lang === 'en' ? 'English → 中文' : '中文 → English';
  if (!changed) return;
  for (const item of staticTexts) {
    item.node.nodeValue = item.value.replace(item.key, () => tr(item.key));
  }
  for (const item of staticAttrs) item.el.setAttribute('placeholder', tr(item.value));
  if (rerender && typeof window.onLanguageChanged === 'function') window.onLanguageChanged();
}
let languageSaving = false;
let languageRevision = 0;
async function toggleLanguage() {
  if (languageSaving) return;
  languageSaving = true;
  languageRevision++;
  const lang = currentLang === 'en' ? 'zh' : 'en';
  try {
    const r = await fetch('/api/language', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({language:lang})
    });
    const d = await r.json();
    if (!r.ok || !d.ok) throw new Error(translate(d.message || '操作失败'));
    applyLanguage(d.language);
    showLanguagePicker(false);
  } catch(e) {
    if (typeof toast === 'function') toast(tr('保存语言设置失败: {0}', e.message || e));
  } finally {
    languageSaving = false;
  }
}
let initialLanguageSkipped = false;
function showLanguagePicker(show) {
  document.getElementById('languagePicker').style.display = show && !initialLanguageSkipped ? 'flex' : 'none';
  const wrap = document.querySelector('.wrap');
  if (wrap) wrap.inert = show && !initialLanguageSkipped;
}
function skipInitialLanguage() {
  initialLanguageSkipped = true;
  showLanguagePicker(false);
}
async function chooseInitialLanguage(lang) {
  if (languageSaving) return;
  languageSaving = true;
  languageRevision++;
  const error = document.getElementById('languagePickerError');
  error.style.display = 'none';
  try {
    const r = await fetch('/api/language', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body:JSON.stringify({language:lang})
    });
    const d = await r.json();
    if (!r.ok || !d.ok) throw new Error(d.message || 'Failed');
    applyLanguage(d.language);
    showLanguagePicker(false);
  } catch(e) {
    error.textContent = '保存失败 / Save failed: ' + (e.message || e);
    error.style.display = 'block';
  } finally {
    languageSaving = false;
  }
}
document.addEventListener('keydown', e => {
  if (e.key === 'Escape' && document.getElementById('languagePicker').style.display !== 'none') {
    skipInitialLanguage();
  }
});
async function syncLanguage() {
  if (languageSaving) return;
  const revision = languageRevision;
  try {
    const r = await fetch('/api/language', {cache:'no-store'});
    const d = await r.json();
    if (!languageSaving && revision === languageRevision && r.ok) { applyLanguage(d.language); showLanguagePicker(d.chosen === false); }
  } catch(e) {}
}
</script>
<script>
let groupsData = [];
function esc(t) {
  return String(t == null ? '' : t).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
}
function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  clearTimeout(window._t);
  window._t = setTimeout(() => el.style.display = 'none', 3200);
}
async function post(url, body) {
  toast(tr('处理中...'));
  try {
    const r = await fetch(url, {
      method: 'POST', headers: {'Content-Type':'application/json'},
      body: JSON.stringify(body || {})
    });
    const d = await r.json();
    toast(translate(d.message) || (d.ok ? tr('操作成功') : tr('操作失败')));
    await refresh();
  } catch (e) { toast(tr('请求失败: {0}', e)); }
}
async function updateSub() {
  const url = document.getElementById('subUrl').value.trim();
  if (!url) return toast(tr('请先输入订阅链接'));
  await post('/api/subscription', {url});
}
async function saveAp() {
  const ap_ssid = document.getElementById('apSsid').value.trim();
  const ap_password = document.getElementById('apPass').value.trim();
  if (ap_password.length < 8) return toast(tr('密码至少需要 8 位字符'));
  await post('/api/settings', {ap_ssid, ap_password});
}
async function loadYaml() {
  const r = await fetch('/api/yaml');
  const d = await r.json();
  document.getElementById('yamlBox').value = d.yaml || '';
  toast(tr('已加载当前配置'));
}
async function saveYaml() {
  const yaml = document.getElementById('yamlBox').value;
  await post('/api/yaml', {yaml});
}
let selectedGroup = null;
let vpnOn = false;
let testingAll = false;
const localDelays = {};
function onGroupChange() {
  selectedGroup = document.getElementById('groupSel').value;
  renderNodes();
}
function delayText(n) {
  const d = (n.name in localDelays) ? localDelays[n.name] : n.delay;
  if (d === undefined || d === null) return '';
  return d > 0 ? (d + 'ms') : tr('超时');
}
function renderNodes() {
  const sel = document.getElementById('groupSel');
  const g = groupsData.find(x => x.name === sel.value) || groupsData[0];
  const box = document.getElementById('nodesList');
  box.innerHTML = '';
  if (!g) return;
  for (const n of g.nodes) {
    const div = document.createElement('div');
    div.className = 'node' + (n.name === g.now ? ' sel' : '');
    const left = document.createElement('span');
    left.textContent = n.name + (n.name === g.now ? ' ✓' : '');
    const right = document.createElement('span');
    right.className = 'delay';
    right.textContent = delayText(n);
    div.appendChild(left);
    div.appendChild(right);
    div.title = n.type || '';
    div.onclick = async () => {
      if (!vpnOn) return toast(tr('请先启动 Clash Meta 再切换节点'));
      if (g.selectable === false) return toast(tr('该组为自动选择组，请切换到手动选择组'));
      if (n.name.startsWith('[provider]')) return;
      await post('/api/select', {group: g.name, name: n.name});
      await loadNodes();
    };
    box.appendChild(div);
  }
}
async function loadNodes() {
  const pr = await fetch('/api/proxies');
  const pd = await pr.json();
  groupsData = pd.groups || [];
  vpnOn = !!pd.vpn_on;
  const src = document.getElementById('nodesSrc');
  const notice = document.getElementById('nodesNotice');
  const startBtn = document.getElementById('startVpnBtn');
  src.textContent = pd.source === 'live' ? tr('实时') : (pd.source === 'config' ? tr('来自订阅配置') : '');
  startBtn.style.display = vpnOn ? 'none' : '';
  if (!groupsData.length) {
    notice.textContent = pd.has_user_config ? tr('订阅中没有解析到节点，请检查订阅内容后重新更新') : tr('尚未导入订阅，请先在上方填写订阅链接');
  } else if (!vpnOn) {
    notice.textContent = tr('Clash Meta 未启动：以下为订阅配置中的节点，启动后即可切换与测速');
  } else {
    notice.textContent = '';
  }
  const sel = document.getElementById('groupSel');
  const prev = selectedGroup || sel.value;
  sel.innerHTML = groupsData.map(g => {
    const tag = g.selectable === false ? tr(' [自动]') : '';
    return '<option value="' + esc(g.name) + '">' + esc(g.name) + tag + (g.now ? ' → ' + esc(g.now) : '') + ' (' + g.nodes.length + ')</option>';
  }).join('');
  if (prev && groupsData.some(g => g.name === prev)) sel.value = prev;
  selectedGroup = sel.value;
  renderNodes();
}
async function testAll() {
  if (testingAll) return;
  if (!vpnOn) return toast(tr('请先启动 Clash Meta 再测速'));
  const sel = document.getElementById('groupSel');
  const g = groupsData.find(x => x.name === sel.value) || groupsData[0];
  if (!g) return;
  testingAll = true;
  toast(tr('正在测试 {0} 个节点...', g.nodes.length));
  try {
    const r = await fetch('/api/delay', {
      method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({names: g.nodes.map(n => n.name).filter(n => !n.startsWith('[provider]'))})
    });
    const d = await r.json();
    Object.assign(localDelays, d.delays || {});
    renderNodes();
    toast(tr('测速完成'));
  } catch (e) { toast(tr('测速失败: {0}', e)); }
  testingAll = false;
}
async function refresh() {
  try {
    const r = await fetch('/api/status');
    const s = await r.json();
    const vb = document.getElementById('vpnBadge');
    vb.textContent = s.vpn_on ? tr('VPN 运行中') : tr('VPN 关闭');
    vb.className = 'badge' + (s.vpn_on ? ' on' : '');
    const ab = document.getElementById('apBadge');
    ab.textContent = s.ap_on ? tr('AP 运行中') : tr('AP 关闭');
    ab.className = 'badge' + (s.ap_on ? ' ap' : '');
    document.getElementById('speed').textContent = '↑' + s.up_text + ' ↓' + s.down_text;
    document.getElementById('modeText').textContent = s.mode.toUpperCase();
    document.getElementById('subText').textContent = s.has_user_config ? (s.sub_updated_at || tr('已导入本地配置')) : tr('未导入订阅');
    document.getElementById('ssidText').textContent = s.ap_ssid;
    document.getElementById('netText').textContent = s.ap_ip + ' / ' + s.upstream;
    document.getElementById('clientsText').textContent = tr('{0} 台', s.ap_clients);
    ['rule','global','direct'].forEach(m => {
      document.getElementById('m-' + m).className = (s.mode === m) ? 'active' : '';
    });
    if (!document.getElementById('subUrl').value && s.sub_url) document.getElementById('subUrl').value = s.sub_url;
    if (!document.getElementById('apSsid').value) document.getElementById('apSsid').value = s.ap_ssid;
    if (!document.getElementById('apPass').value) document.getElementById('apPass').value = s.ap_password;

    // 本机 IP + 已连接热点设备
    const ipBox = document.getElementById('localIps');
    const ips = s.local_ips || [];
    ipBox.innerHTML = ips.length ? ips.map(it =>
      '<div class="ip-chip"><div class="lbl">' + esc(tr(it.label)) + ' · ' + esc(it.iface) + '</div><div class="val">' + esc(it.ip) + '</div></div>'
    ).join('') : '<div class="ip-chip"><div class="lbl">' + esc(tr('本机')) + '</div><div class="val">' + esc(tr('无网络 IP')) + '</div></div>';
    const clients = s.ap_client_list || [];
    document.getElementById('cliCount').textContent = tr('{0} 台', clients.length);
    const cBox = document.getElementById('clientList');
    if (!s.ap_on) {
      cBox.innerHTML = '<div class="kv"><span>' + esc(tr('热点未开启')) + '</span></div>';
    } else if (!clients.length) {
      cBox.innerHTML = '<div class="kv"><span>' + esc(tr('暂无设备连接热点')) + '</span></div>';
    } else {
      cBox.innerHTML = clients.map(c =>
        '<div class="cli-row"><span class="mono"><strong>' + esc(c.ip || tr('未分配 IP')) + '</strong></span>' +
        '<span>' + esc(c.hostname || tr('未知设备')) + '</span>' +
        '<span class="mono" style="color:var(--muted)">' + esc(c.mac || '') + '</span></div>'
      ).join('');
    }

    await loadNodes();
  } catch (e) {}
}
window.onLanguageChanged = () => {
  document.getElementById('toast').style.display = 'none';
  refresh();
};
applyLanguage(currentLang, false);
showLanguagePicker(I18N.chosen === false);
refresh();
setInterval(refresh, 5000);
setInterval(syncLanguage, 1500);
</script>
</body>
</html>
"""


class ClashAPWebHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        return

    def _send_json(self, code: int, obj: Any) -> None:
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0 or length > 4 * 1024 * 1024:
            return {}
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            data = json.loads(raw)
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/" or path == "/index.html":
            catalog = i18n.web_catalog()
            catalog["lang"] = i18n.get_lang()
            catalog["chosen"] = i18n.has_saved_lang()
            embedded = json.dumps(catalog, ensure_ascii=False).replace("<", "\\u003c")
            body = HTML_PAGE.replace("__CLASHAP_I18N__", embedded).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/language":
            self._send_json(200, {"ok": True, "language": i18n.get_lang(), "chosen": i18n.has_saved_lang()})
            return

        if path == "/api/status":
            st = get_status()
            st["up_text"] = format_speed(int(st.get("up_bps", 0)))
            st["down_text"] = format_speed(int(st.get("down_bps", 0)))
            self._send_json(200, st)
            return

        if path == "/api/proxies":
            settings = load_settings()
            api = MihomoAPI(
                host=str(settings.get("api_host", "127.0.0.1")),
                port=int(settings.get("api_port", 9090)),
                secret=str(settings.get("api_secret", "")),
            )
            res = get_groups(api, is_vpn_running())
            res["vpn_on"] = is_vpn_running()
            res["has_user_config"] = has_user_config()
            self._send_json(200, res)
            return

        if path == "/api/yaml":
            self._send_json(200, {"yaml": read_user_config()})
            return

        self._send_json(404, {"ok": False, "message": "Not Found"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        data = self._read_json()

        if path == "/api/language":
            lang = data.get("language")
            if lang not in ("zh", "en"):
                self._send_json(400, {"ok": False, "message": "无效语言"})
                return
            try:
                i18n.save_lang(lang)
            except OSError as exc:
                self._send_json(500, {"ok": False, "message": f"保存语言设置失败: {exc}"})
                return
            self._send_json(200, {"ok": True, "language": lang})
            return

        if path == "/api/vpn":
            act = str(data.get("action", "toggle"))
            if act == "on":
                ok, msg = start_vpn()
            elif act == "off":
                ok, msg = stop_vpn()
            elif act == "reload":
                ok, msg = reload_vpn()
            else:
                ok, msg = stop_vpn() if is_vpn_running() else start_vpn()
            self._send_json(200 if ok else 500, {"ok": ok, "message": msg})
            return

        if path == "/api/ap":
            act = str(data.get("action", "toggle"))
            if act == "on":
                ok, msg = start_ap()
            elif act == "off":
                ok, msg = stop_ap()
            else:
                ok, msg = stop_ap() if is_ap_running() else start_ap()
            self._send_json(200 if ok else 500, {"ok": ok, "message": msg})
            return

        if path == "/api/mode":
            mode = str(data.get("mode", "rule")).lower()
            if mode not in ("rule", "global", "direct"):
                self._send_json(400, {"ok": False, "message": "无效模式"})
                return
            settings = save_settings({"mode": mode})
            if is_vpn_running():
                api = MihomoAPI(
                    host=str(settings.get("api_host", "127.0.0.1")),
                    port=int(settings.get("api_port", 9090)),
                    secret=str(settings.get("api_secret", "")),
                )
                api.set_mode(mode)
            self._send_json(200, {"ok": True, "message": f"代理模式已切换为 {mode.upper()}"})
            return

        if path == "/api/subscription":
            url = str(data.get("url", "")).strip()
            ok, msg = update_subscription(url)
            self._send_json(200 if ok else 400, {"ok": ok, "message": msg})
            return

        if path == "/api/settings":
            ssid = str(data.get("ap_ssid", "")).strip()
            pwd = str(data.get("ap_password", "")).strip()
            if not ssid:
                self._send_json(400, {"ok": False, "message": "热点名称不能为空"})
                return
            if len(pwd) < 8:
                self._send_json(400, {"ok": False, "message": "热点密码至少 8 位"})
                return
            save_settings({"ap_ssid": ssid, "ap_password": pwd})
            if is_ap_running():
                ok, msg = start_ap()
                self._send_json(200 if ok else 500, {"ok": ok, "message": f"设置已保存；{msg}"})
                return
            self._send_json(200, {"ok": True, "message": "热点设置已保存"})
            return

        if path == "/api/yaml":
            yaml_text = str(data.get("yaml", ""))
            try:
                write_user_config(yaml_text)
                ok, msg = reload_vpn()
                self._send_json(200 if ok else 500, {"ok": ok, "message": f"YAML 已保存；{msg}"})
            except Exception as exc:
                self._send_json(400, {"ok": False, "message": f"YAML 无效: {exc}"})
            return

        if path == "/api/delay":
            names = data.get("names") or []
            if not isinstance(names, list):
                names = []
            names = [str(n) for n in names][:200]
            settings = load_settings()
            api = MihomoAPI(
                host=str(settings.get("api_host", "127.0.0.1")),
                port=int(settings.get("api_port", 9090)),
                secret=str(settings.get("api_secret", "")),
            )
            delays: dict[str, int] = {}
            from concurrent.futures import ThreadPoolExecutor

            def _one(n: str) -> tuple[str, int]:
                return n, api.test_delay(n)

            if names:
                with ThreadPoolExecutor(max_workers=8) as pool:
                    for n, ms in pool.map(_one, names):
                        delays[n] = ms
            self._send_json(200, {"ok": True, "delays": delays})
            return

        if path == "/api/select":
            group = str(data.get("group", ""))
            name = str(data.get("name", ""))
            settings = load_settings()
            api = MihomoAPI(
                host=str(settings.get("api_host", "127.0.0.1")),
                port=int(settings.get("api_port", 9090)),
                secret=str(settings.get("api_secret", "")),
            )
            ok = api.select_proxy(group, name)
            self._send_json(200 if ok else 500, {"ok": ok, "message": f"已切换到 {name}" if ok else "切换节点失败"})
            return

        self._send_json(404, {"ok": False, "message": "Not Found"})


def run_server(host: str = "0.0.0.0", port: int | None = None) -> None:
    settings = load_settings()
    listen_port = int(port or settings.get("web_port", 8088))
    server = ThreadingHTTPServer((host, listen_port), ClashAPWebHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else None
    run_server(port=p)
