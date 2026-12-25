from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
import ctypes
from datetime import date, timedelta
import json
import os
import socket
import subprocess
import threading
import time
import urllib.request
import webbrowser
import psutil
from edupage_api import Edupage

# Suradnice pre pocasie (Pezinok) 
LAT = 48.2899
LON = 17.2666

# EduPage prihlasovacie udaje
EDUPAGE_SUBDOMAIN = "nazov.skoly"  # iba nazov pred .edupage.org
EDUPAGE_USERNAME = "tvoje.meno"
EDUPAGE_PASSWORD = "tvoje.heslo"

# Virtualne klavesy pre Windows
VK_SHIFT = 0x10
VK_N = 0x4E
VK_P = 0x50
VK_K = 0x4B  # Play/Pause priamo v YouTube

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

def find_youtube_hwnd():
    found_hwnd = None

    EnumWindows = ctypes.windll.user32.EnumWindows
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    GetWindowText = ctypes.windll.user32.GetWindowTextW
    GetWindowTextLength = ctypes.windll.user32.GetWindowTextLengthW
    IsWindowVisible = ctypes.windll.user32.IsWindowVisible

    def callback(hwnd, lParam):
        nonlocal found_hwnd
        if IsWindowVisible(hwnd):
            length = GetWindowTextLength(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                GetWindowText(hwnd, buf, length + 1)
                if "YouTube" in buf.value:
                    found_hwnd = hwnd
                    return False
        return True

    EnumWindows(EnumWindowsProc(callback), 0)
    return found_hwnd

def press_key(vk_code, extended=False):
    flags_down = KEYEVENTF_EXTENDEDKEY if extended else 0
    flags_up = flags_down | KEYEVENTF_KEYUP
    ctypes.windll.user32.keybd_event(vk_code, 0, flags_down, 0)
    time.sleep(0.03)
    ctypes.windll.user32.keybd_event(vk_code, 0, flags_up, 0)

def send_youtube_shortcut(action):
    hwnd = find_youtube_hwnd()
    if hwnd:
        if ctypes.windll.user32.IsIconic(hwnd):
            ctypes.windll.user32.ShowWindow(hwnd, 9)
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        time.sleep(0.08)

    if action == 'playpause':
        press_key(VK_K)
    elif action == 'next':
        ctypes.windll.user32.keybd_event(VK_SHIFT, 0, 0, 0)
        time.sleep(0.02)
        press_key(VK_N)
        ctypes.windll.user32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
    elif action == 'prev':
        ctypes.windll.user32.keybd_event(VK_SHIFT, 0, 0, 0)
        time.sleep(0.02)
        press_key(VK_P)
        ctypes.windll.user32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)

def launch_app(app):
    try:
        if app == "vscode":
            subprocess.Popen("code", shell=True)
        elif app == "discord":
            local_app = os.environ.get("LOCALAPPDATA", "")
            update_exe = os.path.join(local_app, "Discord", "Update.exe")
            if os.path.exists(update_exe):
                subprocess.Popen([update_exe, "--processStart", "Discord.exe"])
            else:
                subprocess.Popen("start discord:", shell=True)
        elif app == "gemini":
            webbrowser.open("https://gemini.google.com")
        elif app == "lock":
            ctypes.windll.user32.LockWorkStation()
    except Exception as e:
        print("Chyba pri spustani:", app, e)

def get_youtube_title():
    found_title = ""

    EnumWindows = ctypes.windll.user32.EnumWindows
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    GetWindowText = ctypes.windll.user32.GetWindowTextW
    GetWindowTextLength = ctypes.windll.user32.GetWindowTextLengthW
    IsWindowVisible = ctypes.windll.user32.IsWindowVisible

    def callback(hwnd, lParam):
        nonlocal found_title
        if IsWindowVisible(hwnd):
            length = GetWindowTextLength(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                GetWindowText(hwnd, buf, length + 1)
                title = buf.value
                if "YouTube" in title:
                    clean = title
                    for suffix in [" - Brave", " - Google Chrome", " - Microsoft Edge", " - Mozilla Firefox", " - Opera"]:
                        if clean.endswith(suffix):
                            clean = clean[:-len(suffix)]
                    if clean.endswith(" - YouTube"):
                        clean = clean[:-10]
                    if clean.strip() and clean.strip() != "YouTube":
                        found_title = clean.strip()
                        return False
        return True

    EnumWindows(EnumWindowsProc(callback), 0)
    return found_title if found_title else "Nič nehrá"

def fetch_edupage():
    if EDUPAGE_SUBDOMAIN == "tvojaskola" or EDUPAGE_USERNAME == "tvoje.meno":
        return {
            "timetable": [],
            "substitution": ["Nastav EDUPAGE údaje v widget.py"],
            "error": "Nastav EDUPAGE údaje v widget.py"
        }
    try:
        edupage = Edupage()
        edupage.login(EDUPAGE_USERNAME, EDUPAGE_PASSWORD, EDUPAGE_SUBDOMAIN)
        today = date.today()
        monday = today - timedelta(days=today.weekday())
        day_names = ["Po", "Ut", "St", "Št", "Pi"]

        timetable_grid = []
        for i in range(5):
            current_day = monday + timedelta(days=i)
            tt = edupage.get_my_timetable(current_day)
            lessons_map = {}
            if tt and tt.lessons:
                for lesson in tt.lessons:
                    try:
                        p = int(lesson.period)
                    except Exception:
                        continue
                    subject = ""
                    if lesson.subject:
                        subject = getattr(lesson.subject, "short", None) or getattr(lesson.subject, "name", "")
                    room = ""
                    if getattr(lesson, "classrooms", None):
                        room = lesson.classrooms[0].name
                    teacher = ""
                    if getattr(lesson, "teachers", None):
                        t = lesson.teachers[0]
                        teacher = getattr(t, "short", None) or ""
                    lessons_map[p] = {
                        "period": p,
                        "subject": subject,
                        "room": room,
                        "teacher": teacher
                    }

            row_cells = []
            p = 0
            while p <= 8:
                if p in lessons_map:
                    cur = lessons_map[p]
                    span = 1
                    while (p + span) <= 8 and (p + span) in lessons_map:
                        nxt = lessons_map[p + span]
                        if nxt["subject"] == cur["subject"] and nxt["room"] == cur["room"]:
                            span += 1
                        else:
                            break
                    row_cells.append({
                        "subject": cur["subject"],
                        "room": cur["room"],
                        "teacher": cur["teacher"],
                        "span": span
                    })
                    p += span
                else:
                    row_cells.append({
                        "subject": "",
                        "room": "",
                        "teacher": "",
                        "span": 1
                    })
                    p += 1

            timetable_grid.append({
                "day": day_names[i],
                "cells": row_cells
            })

        sub_items = []
        subs = edupage.get_missing_teachers(today)
        if subs:
            for teacher in subs:
                sub_items.append(str(teacher))
        else:
            sub_items.append("Dnes žiadne suplovanie")

        return {
            "timetable": timetable_grid,
            "substitution": sub_items[:6],
            "error": ""
        }
    except Exception as e:
        print("EDUPAGE CHYBA:", type(e).__name__, e)
        return {
            "timetable": [],
            "substitution": [f"Chyba: {e}"],
            "error": f"Chyba: {e}"
        }

# Globalne premenne, ktore aktualizuje vlakno na pozadi
current_cpu = 0
current_ram = 0
current_gpu = "0%"
current_down = "0 KB/s"
current_up = "0 KB/s"
current_title = "Nič nehrá"
current_edupage = {
    "timetable": [],
    "substitution": ["Načítavam..."],
    "error": "Načítavam..."
}

def format_speed(bytes_per_sec):
    mb = bytes_per_sec / (1024 * 1024)
    if mb >= 1.0:
        return f"{mb:.1f} MB/s"
    kb = bytes_per_sec / 1024
    return f"{int(round(kb))} KB/s"

def background_worker():
    global current_cpu, current_ram, current_gpu, current_down, current_up, current_title, current_edupage
    psutil.cpu_percent(interval=None)
    prev_net = psutil.net_io_counters()
    prev_time = time.time()
    counter = 0

    while True:
        try:
            now_time = time.time()
            dt = max(0.1, now_time - prev_time)
            net = psutil.net_io_counters()
            down_bps = (net.bytes_recv - prev_net.bytes_recv) / dt
            up_bps = (net.bytes_sent - prev_net.bytes_sent) / dt
            prev_net = net
            prev_time = now_time

            current_down = format_speed(max(0, down_bps))
            current_up = format_speed(max(0, up_bps))
            current_cpu = int(round(psutil.cpu_percent(interval=None)))
            current_ram = int(round(psutil.virtual_memory().percent))
            current_title = get_youtube_title()
        except Exception:
            pass

        if counter % 3 == 0:
            try:
                cmd = 'powershell -NoProfile -Command "(Get-Counter \'\\GPU Engine(*engtype_3D)\\Utilization Percentage\' -ErrorAction SilentlyContinue).CounterSamples | Measure-Object -Property CookedValue -Sum | Select-Object -ExpandProperty Sum"'
                out = subprocess.check_output(
                    cmd,
                    shell=True,
                    stderr=subprocess.DEVNULL,
                    timeout=4
                ).decode(errors="ignore").strip().replace(",", ".")
                if out:
                    current_gpu = str(min(100, int(round(float(out))))) + "%"
            except Exception:
                pass

        if counter % 300 == 0:
            current_edupage = fetch_edupage()

        counter += 1
        time.sleep(1)

HTML = """
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<meta name="apple-mobile-web-app-capable" content="yes">
<title>PC Widget</title>
<style>
  * {
    box-sizing: border-box;
    -webkit-tap-highlight-color: transparent;
  }
  body {
    margin: 0;
    background: #0d1117;
    color: #fff;
    font-family: -apple-system, sans-serif;
    overflow: hidden;
  }
  .pages {
    display: flex;
    width: 100vw;
    height: 100vh;
    overflow-x: auto;
    overflow-y: hidden;
    scroll-snap-type: x mandatory;
    -webkit-overflow-scrolling: touch;
  }
  .pages::-webkit-scrollbar {
    display: none;
  }
  .page {
    flex: 0 0 100vw;
    width: 100vw;
    height: 100vh;
    scroll-snap-align: start;
    padding: 14px;
  }

  /* 1. STRANA: HODINY + DATUM */
  .clock-page {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    height: 100%;
  }
  #clock {
    font-size: 98px;
    font-weight: bold;
    letter-spacing: 3px;
    line-height: 1;
  }
  #date {
    font-size: 28px;
    color: #8b949e;
    margin-top: 12px;
  }

  /* 2. STRANA: VYKON + SIET + POCASIE */
  .stats-grid {
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    grid-template-rows: repeat(2, 1fr);
    gap: 12px;
    height: 100%;
  }
  .card {
    background: #161b22;
    border-radius: 18px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    text-align: center;
    padding: 10px;
  }
  .label {
    font-size: 13px;
    color: #8b949e;
    margin-bottom: 6px;
    letter-spacing: 1px;
  }
  .val {
    font-size: 30px;
    font-weight: bold;
    color: #58a6ff;
  }
  .val-net {
    font-size: 24px;
    font-weight: bold;
    color: #3fb950;
  }

  /* 3. STRANA: STREAM DECK */
  .deck-page {
    display: flex;
    align-items: center;
    justify-content: center;
    height: 100%;
    width: 100%;
  }
  .deck-grid {
    display: grid;
    grid-template-columns: repeat(2, 1fr);
    grid-template-rows: repeat(2, 1fr);
    gap: 16px;
    width: 72%;
    max-width: 340px;
    height: 68%;
    max-height: 220px;
  }
  .deck-btn {
    background: #161b22;
    color: #fff;
    border: none;
    border-radius: 18px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 6px;
    font-size: 16px;
    font-weight: bold;
    cursor: pointer;
    touch-action: manipulation;
    user-select: none;
    -webkit-user-select: none;
  }
  .deck-btn:active {
    background: #21262d;
    transform: scale(0.95);
  }
  .deck-icon {
    font-size: 28px;
  }
  .deck-vscode { color: #38bdf8; }
  .deck-discord { color: #818cf8; }
  .deck-gemini { color: #60a5fa; }
  .deck-lock { color: #f87171; }

  /* 4. STRANA: YOUTUBE OVLADAC */
  .media-page {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 20px;
    height: 100%;
  }
  #track-title {
    font-size: 24px;
    font-weight: bold;
    color: #fff;
    text-align: center;
    max-width: 96%;
    line-height: 1.25;
    display: -webkit-box;
    -webkit-line-clamp: 2;
    -webkit-box-orient: vertical;
    overflow: hidden;
  }
  .controls {
    display: flex;
    align-items: stretch;
    justify-content: center;
    gap: 14px;
    width: 100%;
    height: 130px;
  }
  .btn {
    background: #161b22;
    color: #fff;
    border: none;
    border-radius: 22px;
    font-size: 40px;
    flex: 1;
    display: flex;
    align-items: center;
    justify-content: center;
    cursor: pointer;
    touch-action: manipulation;
    user-select: none;
    -webkit-user-select: none;
  }
  .btn:active {
    background: #21262d;
    transform: scale(0.96);
  }
  .btn-play {
    background: #ff0033;
    font-size: 46px;
    flex: 1.4;
  }
  .btn-play:active {
    background: #cc0029;
  }

  /* 5. STRANA: EDUPAGE */
  .edu-page {
    display: flex;
    flex-direction: column;
    justify-content: flex-start;
    gap: 8px;
    height: 100%;
  }
  .edu-tabs {
    display: flex;
    gap: 8px;
    flex-shrink: 0;
  }
  .edu-tab {
    flex: 1;
    background: #161b22;
    color: #8b949e;
    border: none;
    border-radius: 12px;
    padding: 7px;
    font-size: 14px;
    font-weight: bold;
    cursor: pointer;
  }
  .edu-tab.active {
    background: #58a6ff;
    color: #0d1117;
  }
  .tt-wrap {
    flex: 1;
    display: flex;
    flex-direction: column;
    gap: 4px;
    overflow: hidden;
  }
  .tt-row {
    flex: 1;
    display: grid;
    grid-template-columns: 32px repeat(9, 1fr);
    gap: 4px;
  }
  .tt-header {
    flex: 0 0 24px;
  }
  .tt-head-cell {
    background: transparent;
    color: #8b949e;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    font-size: 11px;
    font-weight: bold;
    line-height: 1.1;
  }
  .tt-head-time {
    font-size: 7px;
    font-weight: normal;
    opacity: 0.7;
  }
  .tt-day {
    background: #161b22;
    color: #fff;
    border-radius: 8px;
    display: flex;
    align-items: center;
    justify-content: center;
    font-size: 13px;
    font-weight: bold;
  }
  .tt-cell {
    background: #161b22;
    border-radius: 8px;
    padding: 2px 4px;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    position: relative;
    overflow: hidden;
  }
  .tt-cell.empty {
    background: #161b22;
    opacity: 0.25;
  }
  .tt-subj {
    font-size: 13px;
    font-weight: bold;
    color: #58a6ff;
    white-space: nowrap;
  }
  .tt-meta {
    width: 100%;
    display: flex;
    justify-content: space-between;
    font-size: 8px;
    color: #8b949e;
    position: absolute;
    bottom: 2px;
    left: 0;
    padding: 0 4px;
  }
  .edu-list {
    display: flex;
    flex-direction: column;
    gap: 8px;
    overflow-y: auto;
  }
  .edu-item {
    background: #161b22;
    border-radius: 12px;
    padding: 10px 14px;
    font-size: 14px;
    line-height: 1.4;
  }
</style>
</head>
<body>
  <div class="pages">
    <!-- 1. stranka: Cas a datum -->
    <div class="page">
      <div class="clock-page">
        <div id="clock">--:--</div>
        <div id="date">---</div>
      </div>
    </div>

    <!-- 2. stranka: Vykon + Siet + Pocasie -->
    <div class="page">
      <div class="stats-grid">
        <div class="card">
          <div class="label">CPU</div>
          <div class="val" id="cpu">0%</div>
        </div>
        <div class="card">
          <div class="label">RAM</div>
          <div class="val" id="ram">0%</div>
        </div>
        <div class="card">
          <div class="label">GPU</div>
          <div class="val" id="gpu">--%</div>
        </div>
        <div class="card">
          <div class="label">POČASIE</div>
          <div class="val" id="weather">--°C</div>
        </div>
        <div class="card">
          <div class="label">DOWNLOAD</div>
          <div class="val-net" id="net-down">0 KB/s</div>
        </div>
        <div class="card">
          <div class="label">UPLOAD</div>
          <div class="val-net" id="net-up">0 KB/s</div>
        </div>
      </div>
    </div>

    <!-- 3. stranka: Stream Deck -->
    <div class="page">
      <div class="deck-page">
        <div class="deck-grid">
          <button class="deck-btn" onclick="launchApp(event, 'vscode')">
            <span class="deck-icon deck-vscode">💻</span>
            <span>VS Code</span>
          </button>
          <button class="deck-btn" onclick="launchApp(event, 'discord')">
            <span class="deck-icon deck-discord">💬</span>
            <span>Discord</span>
          </button>
          <button class="deck-btn" onclick="launchApp(event, 'gemini')">
            <span class="deck-icon deck-gemini">✨</span>
            <span>Gemini</span>
          </button>
          <button class="deck-btn" onclick="launchApp(event, 'lock')">
            <span class="deck-icon deck-lock">🔒</span>
            <span>Zamknúť PC</span>
          </button>
        </div>
      </div>
    </div>

    <!-- 4. stranka: YouTube ovladac -->
    <div class="page">
      <div class="media-page">
        <div id="track-title">Nič nehrá</div>
        <div class="controls">
          <button class="btn" onpointerdown="sendMedia(event, 'prev')">⏮</button>
          <button class="btn btn-play" onpointerdown="sendMedia(event, 'playpause')">⏯</button>
          <button class="btn" onpointerdown="sendMedia(event, 'next')">⏭</button>
        </div>
      </div>
    </div>

    <!-- 5. stranka: EduPage -->
    <div class="page">
      <div class="edu-page">
        <div class="edu-tabs">
          <button class="edu-tab active" id="tab-timetable" onclick="setEduMode('timetable')">Rozvrh</button>
          <button class="edu-tab" id="tab-substitution" onclick="setEduMode('substitution')">Suplovanie</button>
        </div>
        <div id="edu-content" class="tt-wrap">
          <div class="edu-item">Načítavam...</div>
        </div>
      </div>
    </div>
  </div>

<script>
  let eduMode = 'timetable';
  let eduData = { timetable: [], substitution: ["Načítavam..."], error: "Načítavam..." };

  const PERIOD_TIMES = [
    "7:10", "8:00", "8:50", "9:45", "10:35", "11:50", "12:40", "13:30", "14:20"
  ];

  function renderEdu() {
    let container = document.getElementById('edu-content');
    container.innerHTML = "";

    if (eduMode === 'timetable') {
      container.className = 'tt-wrap';
      if (!eduData.timetable || eduData.timetable.length === 0) {
        let div = document.createElement('div');
        div.className = 'edu-item';
        div.innerText = eduData.error || "Žiadny rozvrh";
        container.appendChild(div);
        return;
      }

      let headRow = document.createElement('div');
      headRow.className = 'tt-row tt-header';
      let emptyCorner = document.createElement('div');
      headRow.appendChild(emptyCorner);
      for (let h = 0; h <= 8; h++) {
        let hc = document.createElement('div');
        hc.className = 'tt-head-cell';
        hc.innerHTML = `<span>${h}</span><span class="tt-head-time">${PERIOD_TIMES[h]}</span>`;
        headRow.appendChild(hc);
      }
      container.appendChild(headRow);

      for (let i = 0; i < eduData.timetable.length; i++) {
        let dayObj = eduData.timetable[i];
        let row = document.createElement('div');
        row.className = 'tt-row';

        let dayCell = document.createElement('div');
        dayCell.className = 'tt-day';
        dayCell.innerText = dayObj.day;
        row.appendChild(dayCell);

        for (let j = 0; j < dayObj.cells.length; j++) {
          let c = dayObj.cells[j];
          let cell = document.createElement('div');
          cell.className = c.subject ? 'tt-cell' : 'tt-cell empty';
          if (c.span > 1) {
            cell.style.gridColumn = `span ${c.span}`;
          }
          if (c.subject) {
            let subj = document.createElement('div');
            subj.className = 'tt-subj';
            subj.innerText = c.subject;
            cell.appendChild(subj);

            let meta = document.createElement('div');
            meta.className = 'tt-meta';
            meta.innerHTML = `<span>${c.room || ''}</span><span>${c.teacher || ''}</span>`;
            cell.appendChild(meta);
          }
          row.appendChild(cell);
        }
        container.appendChild(row);
      }
    } else {
      container.className = 'edu-list';
      let items = eduData.substitution || [];
      for (let i = 0; i < items.length; i++) {
        let div = document.createElement('div');
        div.className = 'edu-item';
        div.innerText = items[i];
        container.appendChild(div);
      }
    }
  }

  function setEduMode(mode) {
    eduMode = mode;
    document.getElementById('tab-timetable').className = mode === 'timetable' ? 'edu-tab active' : 'edu-tab';
    document.getElementById('tab-substitution').className = mode === 'substitution' ? 'edu-tab active' : 'edu-tab';
    renderEdu();
  }

  function updateClock() {
    let now = new Date();
    let h = String(now.getHours()).padStart(2, '0');
    let m = String(now.getMinutes()).padStart(2, '0');
    document.getElementById('clock').innerText = h + ":" + m;
    document.getElementById('date').innerText = now.toLocaleDateString('sk-SK', {
      weekday: 'long', day: 'numeric', month: 'long'
    });
  }

  async function updateStats() {
    try {
      let res = await fetch('/stats');
      let data = await res.json();
      document.getElementById('cpu').innerText = data.cpu + "%";
      document.getElementById('ram').innerText = data.ram + "%";
      document.getElementById('gpu').innerText = data.gpu;
      document.getElementById('net-down').innerText = data.down;
      document.getElementById('net-up').innerText = data.up;
      document.getElementById('track-title').innerText = data.title;
    } catch (e) {}
  }

  async function updateWeather() {
    try {
      let res = await fetch('/weather');
      let data = await res.json();
      document.getElementById('weather').innerText = data.temp;
    } catch (e) {}
  }

  async function updateEdupage() {
    try {
      let res = await fetch('/edupage');
      eduData = await res.json();
      renderEdu();
    } catch (e) {}
  }

  function sendMedia(e, action) {
    if (e) e.preventDefault();
    fetch('/media/' + action + '?t=' + Date.now(), { cache: 'no-store' });
  }

  function launchApp(e, app) {
    if (e) e.preventDefault();
    fetch('/launch/' + app + '?t=' + Date.now(), { cache: 'no-store' });
  }

  updateClock();
  updateStats();
  updateWeather();
  updateEdupage();
  setInterval(updateClock, 1000);
  setInterval(updateStats, 1500);
  setInterval(updateWeather, 600000);
  setInterval(updateEdupage, 60000);
</script>
</body>
</html>
"""

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            path = self.path.split('?')[0]
            if path == '/stats':
                data = json.dumps({
                    "cpu": current_cpu,
                    "ram": current_ram,
                    "gpu": current_gpu,
                    "down": current_down,
                    "up": current_up,
                    "title": current_title
                })
                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                self.wfile.write(data.encode())
            elif path == '/weather':
                temp_text = "--°C"
                try:
                    url = f"https://api.open-meteo.com/v1/forecast?latitude={LAT}&longitude={LON}&current_weather=true"
                    with urllib.request.urlopen(url, timeout=5) as response:
                        weather = json.loads(response.read().decode())
                        temp = round(weather["current_weather"]["temperature"])
                        temp_text = f"{temp}°C"
                except Exception:
                    pass
                data = json.dumps({"temp": temp_text})
                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                self.wfile.write(data.encode())
            elif path == '/edupage':
                data = json.dumps(current_edupage)
                self.send_response(200)
                self.send_header("Content-type", "application/json")
                self.end_headers()
                self.wfile.write(data.encode())
            elif path.startswith('/media/'):
                action = path.split('/')[-1]
                send_youtube_shortcut(action)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            elif path.startswith('/launch/'):
                app = path.split('/')[-1]
                launch_app(app)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")
            else:
                self.send_response(200)
                self.send_header("Content-type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(HTML.encode())
        except (ConnectionAbortedError, BrokenPipeError, ConnectionResetError):
            pass

    def log_message(self, format, *args):
        pass

threading.Thread(target=background_worker, daemon=True).start()

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
try:
    s.connect(("8.8.8.8", 80))
    ip = s.getsockname()[0]
finally:
    s.close()

print("Otvor na mobile v prehliadaci presne tuto adresu:")
print("http://" + ip + ":5000")
ThreadingHTTPServer(("0.0.0.0", 5000), Handler).serve_forever()
