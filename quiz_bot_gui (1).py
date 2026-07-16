"""
Quiz Bot GUI — CDP-based, using exact JS selectors from page inspection
"""

import os, time, re, threading, json, subprocess, tkinter as tk
from tkinter import scrolledtext, filedialog, messagebox
import requests, websocket
import pyautogui, pytesseract, numpy as np
from PIL import Image
import mss

# ── KEY SYSTEM ───────────────────────────────────────────────────────────────
KEYS_URL     = "https://raw.githubusercontent.com/Tachyon-Official/Keys-wxsen/main/keys.json"
TIME_API_URL = "https://timeapi.io/api/Time/current/zone?timeZone=Asia/Kolkata"

def _get_secure_time():
    """Fetch current IST datetime from timeapi.io."""
    from datetime import datetime
    try:
        r = requests.get(TIME_API_URL, timeout=6)
        data = r.json()
        # timeapi.io returns: {"dateTime": "2026-01-15T10:30:00.000", ...}
        dt_str = data.get("dateTime") or data.get("datetime") or ""
        if dt_str:
            dt_str = dt_str[:19].replace("T", " ")
            return datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
    except Exception as e:
        raise RuntimeError(f"Could not fetch secure time from timeapi.io: {e}")
    raise RuntimeError("Could not parse time response. Check your internet connection.")

def _get_keys_json():
    """Fetch the keys JSON from GitHub (raw)."""
    r = requests.get(KEYS_URL, timeout=8)
    r.raise_for_status()
    return r.text.strip()

def validate_key(key: str) -> tuple[bool, str]:
    """
    Validate a key against GitHub JSON + secure time.
    Keys JSON format:  WOSEN-2026-KE15J -ExpiryKey:MM-DD-YY
    Returns (valid: bool, message: str)
    """
    from datetime import datetime
    key = key.strip()
    if not key:
        return False, "Please enter a key."

    try:
        raw = _get_keys_json()
    except Exception as e:
        return False, f"Could not reach key server: {e}"

    try:
        now = _get_secure_time()
    except Exception as e:
        return False, str(e)

    # Parse every line: "KEYVALUE -ExpiryKey:MM-DD-YY"
    for line in raw.splitlines():
        line = line.strip()
        if not line:
            continue
        # Split on " -ExpiryKey:"
        if " -ExpiryKey:" in line:
            parts = line.split(" -ExpiryKey:")
            stored_key = parts[0].strip()
            expiry_str = parts[1].strip() if len(parts) > 1 else ""
        else:
            stored_key = line
            expiry_str = ""

        if stored_key.lower() != key.lower():
            continue

        # Key matched — check expiry
        if expiry_str and expiry_str.upper() != "NEVER":
            try:
                # Format: MM-DD-YY
                exp = datetime.strptime(expiry_str, "%m-%d-%y")
                if now > exp.replace(hour=23, minute=59, second=59):
                    return False, f"Key expired on {exp.strftime('%B %d, %Y')}."
            except ValueError:
                try:
                    # Try MM-DD-YYYY fallback
                    exp = datetime.strptime(expiry_str, "%m-%d-%Y")
                    if now > exp.replace(hour=23, minute=59, second=59):
                        return False, f"Key expired on {exp.strftime('%B %d, %Y')}."
                except Exception:
                    pass  # If we can't parse expiry, still allow access

        days_left = ""
        if expiry_str and expiry_str.upper() != "NEVER":
            try:
                exp = datetime.strptime(expiry_str, "%m-%d-%y")
                delta = (exp - now).days + 1
                days_left = f" ({max(delta,0)} day{'s' if delta!=1 else ''} remaining)"
            except Exception:
                pass

        return True, f"Key valid!{days_left}"

    return False, "Invalid key. Key not found."


# ── LOGIN WINDOW ──────────────────────────────────────────────────────────────
class LoginWindow:
    def __init__(self, root: tk.Tk, on_success):
        self.root       = root
        self.on_success = on_success
        self.key_var    = tk.StringVar()
        self._build()

    def _build(self):
        r = self.root
        r.title("Quiz Bot — License")
        r.configure(bg=BG)
        r.resizable(False, False)
        r.geometry("420x340")
        # Center window
        r.update_idletasks()
        x = (r.winfo_screenwidth()  - 420) // 2
        y = (r.winfo_screenheight() - 340) // 2
        r.geometry(f"420x340+{x}+{y}")

        # Logo
        tk.Label(r, text="⚡ WoXsenLeaps Bypass", font=(MONO, 22, "bold"),
                 fg=ACCENT, bg=BG).pack(pady=(30, 2))
        tk.Label(r, text="by BBA + llb student", font=(MONO, 9),
                 fg=MUTED, bg=BG).pack()

        # Divider
        tk.Frame(r, bg=BORDER, height=1).pack(fill="x", padx=30, pady=20)

        # Key entry
        tk.Label(r, text="LICENSE KEY", font=(MONO, 8, "bold"),
                 fg=MUTED, bg=BG).pack(anchor="w", padx=30)
        entry_frame = tk.Frame(r, bg=BORDER, highlightbackground=BORDER,
                               highlightthickness=1)
        entry_frame.pack(fill="x", padx=30, pady=(6, 0))
        self.entry = tk.Entry(
            entry_frame, textvariable=self.key_var,
            font=(MONO, 11), bg=PANEL, fg=FG_BRIGHT,
            insertbackground=FG, relief="flat", bd=8,
            justify="center"
        )
        self.entry.pack(fill="x")
        self.entry.bind("<Return>", lambda e: self._submit())
        self.entry.focus_set()

        # Status label
        self.status_lbl = tk.Label(r, text="", font=(MONO, 8),
                                   fg=MUTED, bg=BG)
        self.status_lbl.pack(pady=(8, 0))

        # Activate button
        self.btn = tk.Button(
            r, text="ACTIVATE",
            font=(MONO, 11, "bold"), fg=BG, bg=ACCENT,
            relief="flat", bd=0, cursor="hand2",
            activebackground="#c73652", activeforeground=BG,
            padx=20, pady=10,
            command=self._submit
        )
        self.btn.pack(fill="x", padx=30, pady=14)

        tk.Label(r, text="To activate this program you require a key from the administator",
                 font=(MONO, 7), fg=MUTED, bg=BG).pack()

    def _set_status(self, msg, color=None):
        self.status_lbl.configure(text=msg, fg=color or MUTED)
        self.root.update()

    def _submit(self):
        key = self.key_var.get().strip()
        if not key:
            self._set_status("Enter your license key.", YELLOW)
            return

        self.btn.configure(state="disabled", text="Validating…", bg=BORDER, fg=MUTED)
        self._set_status("Checking key & fetching secure time…", MUTED)
        self.root.update()

        def _check():
            valid, msg = validate_key(key)
            def _done():
                if valid:
                    self._set_status(f"✓ {msg}", GREEN)
                    self.root.after(600, lambda: self.on_success(self.root))
                else:
                    self._set_status(f"✗ {msg}", ACCENT)
                    self.btn.configure(state="normal", text="ACTIVATE", bg=ACCENT, fg=BG)
            self.root.after(0, _done)

        threading.Thread(target=_check, daemon=True).start()

# ── AUTO-DETECT TESSERACT ─────────────────────────────────────────────────────
TESSERACT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    r"C:\Users\hp\AppData\Local\Programs\Tesseract-OCR\tesseract.exe",
]
def _find_tesseract():
    for p in TESSERACT_PATHS:
        if os.path.isfile(p): return p
    import shutil; return shutil.which("tesseract")
_tess = _find_tesseract()
if _tess: pytesseract.pytesseract.tesseract_cmd = _tess

# ── CONFIG ────────────────────────────────────────────────────────────────────
CDP_HOST           = "http://localhost:9222"
CHROME_EXE         = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
CHROME_PROFILE     = r"C:\ChromeDebug"
MONITOR_INDEX      = 1
LOOP_DELAY         = 1.5
CLICK_DELAY        = 0.4
PROGRESS_CHECK_INT = 2

# ── COLORS ────────────────────────────────────────────────────────────────────
BG="#0d1117"; PANEL="#161b22"; BORDER="#30363d"; ACCENT="#e94560"
GREEN="#39d353"; YELLOW="#e3b341"; MUTED="#8b949e"; FG="#c9d1d9"; FG_BRIGHT="#f0f6fc"
MONO="Consolas"

class BotState:
    SET_SPEED  = "SET_SPEED"
    SKIP_VIDEO = "SKIP_VIDEO"
    WAIT_VIDEO = "WAIT_VIDEO"
    TAKE_QUIZ  = "TAKE_QUIZ"
    ANSWER     = "ANSWER"
    NEXT_Q     = "NEXT_Q"
    SEE_RESULT = "SEE_RESULT"   # clicked once, wait for 2nd
    SEE_RESULT2= "SEE_RESULT2"  # click 2nd See Result → Next Chapter
    NEXT_CH    = "NEXT_CH"

STATE_LABELS = {
    BotState.SET_SPEED:  "Setting Speed",
    BotState.SKIP_VIDEO: "Skipping Video",
    BotState.WAIT_VIDEO: "Watching Video",
    BotState.TAKE_QUIZ:  "Taking Quiz",
    BotState.ANSWER:     "Answering",
    BotState.NEXT_Q:     "Next Question",
    BotState.SEE_RESULT: "See Result (1/2)",
    BotState.SEE_RESULT2:"See Result (2/2)",
    BotState.NEXT_CH:    "Next Chapter",
}
STATE_COLORS = {
    BotState.SET_SPEED:  YELLOW,
    BotState.SKIP_VIDEO: "#f78166",
    BotState.WAIT_VIDEO: "#58a6ff",
    BotState.TAKE_QUIZ:  ACCENT,
    BotState.ANSWER:     GREEN,
    BotState.NEXT_Q:     GREEN,
    BotState.SEE_RESULT: YELLOW,
    BotState.SEE_RESULT2:YELLOW,
    BotState.NEXT_CH:    ACCENT,
}

# ── CDP BRIDGE ────────────────────────────────────────────────────────────────
class CDP:
    def __init__(self):
        self.ws = None
        self._id = 0
        self._lock = threading.Lock()

    def launch_chrome(self):
        """Kill existing Chrome, relaunch with debug port using exact command."""
        # Kill existing Chrome
        subprocess.Popen(
            ["taskkill", "/F", "/IM", "chrome.exe"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        time.sleep(2.0)
        # Launch with exact flags
        subprocess.Popen(
            [
                CHROME_EXE,
                "--remote-debugging-port=9222",
                f"--user-data-dir={CHROME_PROFILE}",
                "--remote-allow-origins=*",
                "--no-first-run",
                "--no-default-browser-check",
            ],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        # Wait up to 10s for Chrome to be ready
        for _ in range(20):
            time.sleep(0.5)
            try:
                requests.get(f"{CDP_HOST}/json", timeout=1)
                return True
            except Exception:
                pass
        raise RuntimeError("Chrome did not start in time. Check the path in CHROME_EXE config.")

    def connect(self):
        resp = requests.get(f"{CDP_HOST}/json", timeout=5)
        tabs = [t for t in resp.json() if t.get("type") == "page"]
        if not tabs: raise RuntimeError("No Chrome page tabs found")
        ws_url = tabs[0]["webSocketDebuggerUrl"]
        self.ws = websocket.create_connection(
            ws_url, timeout=8,
            header={"Origin": "http://localhost:9222"}
        )

    def disconnect(self):
        if self.ws:
            try: self.ws.close()
            except: pass
            self.ws = None

    def eval(self, expression: str, timeout=6):
        with self._lock:
            self._id += 1
            msg_id = self._id
            self.ws.send(json.dumps({
                "id": msg_id,
                "method": "Runtime.evaluate",
                "params": {"expression": expression, "returnByValue": True, "awaitPromise": False}
            }))
            deadline = time.time() + timeout
            while time.time() < deadline:
                raw = self.ws.recv()
                data = json.loads(raw)
                if data.get("id") == msg_id:
                    r = data.get("result", {}).get("result", {})
                    t = r.get("type")
                    if t in ("string", "number", "boolean"): return r.get("value")
                    if r.get("subtype") == "null" or t == "undefined": return None
                    return r.get("value")
            return None

    # ── EXACT SELECTORS FROM PAGE INSPECTION ──────────────────────────────────

    def get_quiz_options(self):
        result = self.eval("""
            (function() {
                const options = document.querySelectorAll(".quiz-option");
                const out = [];
                options.forEach((option, i) => {
                    const letter = option.querySelector("div")?.textContent.trim();
                    const text   = option.querySelector("span")?.textContent.trim();
                    out.push({ index: i, label: letter || String.fromCharCode(65+i), text: text || "" });
                });
                return JSON.stringify(out);
            })()
        """)
        if not result: return []
        try:
            opts = json.loads(result)
            return [o for o in opts if len(o.get("text", "")) > 1]
        except: return []

    def click_option(self, index: int) -> bool:
        result = self.eval(f"""
            (function() {{
                const options = document.querySelectorAll(".quiz-option");
                const el = options[{index}];
                if (!el) return "not_found";
                el.scrollIntoView({{block:"center"}});
                el.click();
                return "clicked:" + (el.querySelector("span")?.textContent.trim() || "").substring(0,40);
            }})()
        """)
        return bool(result and not str(result).startswith("not_found"))

    def click_take_quiz(self) -> bool:
        result = self.eval("""
            (function() {
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.includes("Take Quiz"));
                if (!btn) return "not_found";
                btn.scrollIntoView({block:"center"});
                btn.click();
                return "clicked";
            })()
        """)
        return result == "clicked"

    def click_submit(self) -> bool:
        result = self.eval("""
            (function() {
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.trim() === "Submit");
                if (!btn) return "not_found";
                btn.scrollIntoView({block:"center"});
                btn.click();
                return "clicked";
            })()
        """)
        return result == "clicked"

    def click_next(self) -> bool:
        result = self.eval("""
            (function() {
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.trim() === "Next");
                if (!btn) return "not_found";
                btn.scrollIntoView({block:"center"});
                btn.click();
                return "clicked";
            })()
        """)
        return result == "clicked"

    def click_see_result(self) -> bool:
        result = self.eval("""
            (function() {
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.includes("See Result"));
                if (!btn) return "not_found";
                btn.scrollIntoView({block:"center"});
                btn.click();
                return "clicked";
            })()
        """)
        return result == "clicked"

    def click_next_chapter(self) -> bool:
        result = self.eval("""
            (function() {
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.includes("Next Chapter"));
                if (!btn) return "not_found";
                btn.scrollIntoView({block:"center"});
                btn.click();
                return "clicked";
            })()
        """)
        return result == "clicked"

    def button_exists(self, text: str) -> bool:
        result = self.eval(f"""
            (function() {{
                const t = {json.dumps(text)};
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.includes(t));
                return btn ? "yes" : "no";
            }})()
        """)
        return result == "yes"

    def set_video_speed(self, speed=2.0) -> bool:
        result = self.eval(f"""
            (function() {{
                const v = document.querySelector("video");
                if (!v) return "no_video";
                v.playbackRate = {speed};
                return "ok:" + v.playbackRate;
            }})()
        """)
        return bool(result and "no_video" not in str(result))

    def skip_video_to_end(self) -> bool:
        result = self.eval("""
            (function() {
                const v = document.querySelector("video");
                if (!v || !v.duration) return "no_video";
                v.currentTime = v.duration - 0.5;
                return "ok:" + v.duration;
            })()
        """)
        return bool(result and "no_video" not in str(result))

    def get_progress(self):
        js = r"""
            (function() {
                const m = document.body.innerText.match(/Watch\s+Progress[\:\s]+(\d+)\s*%/i);
                if (m) return m[1];
                const bar = document.querySelector('[class*="progress"] [style*="width"]');
                if (bar) {
                    const w = bar.style.width;
                    const m2 = w.match(/([\d.]+)%/);
                    if (m2) return m2[1];
                }
                return null;
            })()
        """
        result = self.eval(js)
        try: return int(float(result)) if result else None
        except: return None

    def click_speed_button(self, label="2x") -> bool:
        result = self.eval(f"""
            (function() {{
                const btn = [...document.querySelectorAll("button")]
                    .find(b => b.textContent.trim() === {json.dumps(label)});
                if (!btn) return "not_found";
                btn.click();
                return "clicked";
            }})()
        """)
        return result == "clicked"


# ── GUI APP ───────────────────────────────────────────────────────────────────
class QuizBotApp:
    def __init__(self, root):
        self.root = root
        self.running = False
        self.stop_event = threading.Event()
        self.tess_path    = tk.StringVar(value=_tess or "NOT FOUND — click Browse")
        self.state_var    = tk.StringVar(value="IDLE")
        self.progress_var = tk.StringVar(value="—")
        self.chapter_var  = tk.IntVar(value=0)
        self.question_var = tk.IntVar(value=0)
        self.answered_var = tk.IntVar(value=0)
        self.cdp_status   = tk.StringVar(value="● Not connected")
        self.cdp = CDP()
        self._build_ui()
        self.log_msg("Welcome To Woxsen Automatation Bot","accent")
        self.log_msg("By launching this program you're agreeing to the risks and taken initalizated and the programmer is not responsible for it", "accent") 
        self.log_msg("Click 'Launch Chrome' to start Chrome with debug port.", "accent")
        self.log_msg("Then navigate to your course and click ▶ START.", "info")
        if _tess: self.log_msg(f"✓ Tesseract: {_tess}", "success")
        else: self.log_msg("⚠  Tesseract not found (optional, for OCR fallback)", "warn")

    def _build_ui(self):
        r=self.root; r.title("woxsen leaps automation"); r.configure(bg=BG)
        r.resizable(False,False); r.geometry("560x820")

        hdr=tk.Frame(r,bg=BG); hdr.pack(fill="x",padx=20,pady=(18,0))
        tk.Label(hdr,text="⚡ Woxsen leaps  AUTOMATION",font=(MONO,20,"bold"),fg=ACCENT,bg=BG).pack(side="left")
        tk.Label(hdr,text="automation",font=(MONO,10),fg=MUTED,bg=BG).pack(side="left",padx=(8,0),pady=(6,0))

        pill=tk.Frame(r,bg=BG); pill.pack(fill="x",padx=20,pady=(12,0))
        tk.Label(pill,text="STATUS",font=(MONO,8,"bold"),fg=MUTED,bg=BG).pack(side="left")
        self.state_pill=tk.Label(pill,textvariable=self.state_var,
            font=(MONO,9,"bold"),fg=BG,bg=MUTED,padx=10,pady=3)
        self.state_pill.pack(side="left",padx=(8,0))

        stats=tk.Frame(r,bg=PANEL,highlightbackground=BORDER,highlightthickness=1)
        stats.pack(fill="x",padx=20,pady=12)
        for lbl,var in [("CHAPTER",self.chapter_var),("QUESTIONS",self.question_var),
                        ("ANSWERS",self.answered_var),("PROGRESS",None)]:
            cell=tk.Frame(stats,bg=PANEL); cell.pack(side="left",expand=True,pady=12,padx=8)
            v=self.progress_var if var is None else var
            tk.Label(cell,textvariable=v,font=(MONO,22,"bold"),fg=FG_BRIGHT,bg=PANEL).pack()
            tk.Label(cell,text=lbl,font=(MONO,7),fg=MUTED,bg=PANEL).pack()

        pb=tk.Frame(r,bg=BG); pb.pack(fill="x",padx=20,pady=(0,8))
        tk.Label(pb,text="VIDEO PROGRESS",font=(MONO,8),fg=MUTED,bg=BG).pack(anchor="w")
        self.pb_bg=tk.Frame(pb,bg=BORDER,height=6); self.pb_bg.pack(fill="x",pady=(4,0))
        self.pb_fill=tk.Frame(self.pb_bg,bg=ACCENT,height=6)
        self.pb_fill.place(x=0,y=0,relheight=1,width=0)

        # Chrome CDP row — Launch button + Connect button separate
        cdp_f=tk.Frame(r,bg=PANEL,highlightbackground=BORDER,highlightthickness=1)
        cdp_f.pack(fill="x",padx=20,pady=(0,4))
        tk.Label(cdp_f,text="CHROME CDP",font=(MONO,7,"bold"),fg=MUTED,bg=PANEL,padx=8).pack(side="left",pady=8)
        self.cdp_lbl=tk.Label(cdp_f,textvariable=self.cdp_status,font=(MONO,8),fg=ACCENT,bg=PANEL)
        self.cdp_lbl.pack(side="left",pady=8)
        tk.Button(cdp_f,text="Connect",font=(MONO,8),bg=BORDER,fg=FG,relief="flat",
                  cursor="hand2",padx=8,command=self._connect_cdp).pack(side="right",padx=(4,8),pady=6)
        tk.Button(cdp_f,text="Launch Chrome",font=(MONO,8),bg=ACCENT,fg=BG,relief="flat",
                  cursor="hand2",padx=8,command=self._launch_chrome).pack(side="right",padx=4,pady=6)

        tf=tk.Frame(r,bg=PANEL,highlightbackground=BORDER,highlightthickness=1)
        tf.pack(fill="x",padx=20,pady=(0,8))
        tk.Label(tf,text="TESSERACT",font=(MONO,7,"bold"),fg=MUTED,bg=PANEL,padx=8).pack(side="left",pady=8)
        tk.Entry(tf,textvariable=self.tess_path,font=(MONO,8),bg=BG,fg=FG,
                 insertbackground=FG,relief="flat",highlightthickness=0,width=36).pack(side="left",pady=8)
        tk.Button(tf,text="Browse",font=(MONO,8),bg=BORDER,fg=FG,relief="flat",
                  cursor="hand2",padx=6,command=self._browse_tess).pack(side="left",padx=6,pady=6)

        lf=tk.Frame(r,bg=BG); lf.pack(fill="both",expand=True,padx=20)
        tk.Label(lf,text="LOG",font=(MONO,8),fg=MUTED,bg=BG).pack(anchor="w",pady=(0,4))
        self.log=scrolledtext.ScrolledText(lf,bg=PANEL,fg=FG,font=(MONO,9),relief="flat",bd=0,
            state="disabled",highlightbackground=BORDER,highlightthickness=1,wrap="word",height=15)
        self.log.pack(fill="both",expand=True)
        for tag,col in [("info",FG),("success",GREEN),("warn",YELLOW),
                        ("error",ACCENT),("dim",MUTED),("accent","#f78166")]:
            self.log.tag_config(tag,foreground=col)

        btn_row=tk.Frame(r,bg=BG); btn_row.pack(fill="x",padx=20,pady=14)
        self.start_btn=tk.Button(btn_row,text="▶  START",font=(MONO,11,"bold"),
            fg=BG,bg=GREEN,relief="flat",bd=0,cursor="hand2",
            activebackground="#2ea043",activeforeground=BG,
            padx=20,pady=10,command=self.start_bot)
        self.start_btn.pack(side="left",expand=True,fill="x",padx=(0,6))
        self.stop_btn=tk.Button(btn_row,text="■  STOP",font=(MONO,11,"bold"),
            fg=FG,bg=BORDER,relief="flat",bd=0,cursor="hand2",
            activebackground=ACCENT,activeforeground=BG,
            padx=20,pady=10,state="disabled",command=self.stop_bot)
        self.stop_btn.pack(side="left",expand=True,fill="x",padx=(6,0))
        tk.Label(r,text="move mouse to top-left corner to emergency-stop",
                 font=(MONO,7),fg=MUTED,bg=BG).pack(pady=(0,10))

    # ── HELPERS ───────────────────────────────────────────────────────────────
    def _launch_chrome(self):
        self.cdp_status.set("● Launching…")
        self.cdp_lbl.configure(fg=YELLOW)
        self.root.update()
        def _do():
            try:
                self.cdp.launch_chrome()
                self.log_msg("✓ Chrome launched! Navigate to your course, then click Connect.", "success")
                self.root.after(0, lambda: self.cdp_status.set("● Launched"))
                self.root.after(0, lambda: self.cdp_lbl.configure(fg=YELLOW))
            except Exception as e:
                self.log_msg(f"Launch failed: {e}", "error")
                self.root.after(0, lambda: self.cdp_status.set("● Launch failed"))
                self.root.after(0, lambda: self.cdp_lbl.configure(fg=ACCENT))
        threading.Thread(target=_do, daemon=True).start()

    def _connect_cdp(self):
        try:
            self.cdp.connect()
            self.cdp_status.set("● Connected")
            self.cdp_lbl.configure(fg=GREEN)
            self.log_msg("✓ Connected to Chrome!", "success")
        except Exception as e:
            self.cdp_status.set("● Failed"); self.cdp_lbl.configure(fg=ACCENT)
            self.log_msg(f"Connect failed: {e}", "error")
            self.log_msg("Launch Chrome first, then click Connect.", "warn")

    def _browse_tess(self):
        p=filedialog.askopenfilename(title="Select tesseract.exe",
            filetypes=[("Executable","*.exe"),("All","*.*")],initialdir=r"C:\Program Files")
        if p:
            self.tess_path.set(p); pytesseract.pytesseract.tesseract_cmd=p
            self.log_msg(f"✓ Tesseract: {p}","success")

    def log_msg(self,msg,tag="info"):
        def _w():
            self.log.configure(state="normal")
            self.log.insert("end",f"[{time.strftime('%H:%M:%S')}] ","dim")
            self.log.insert("end",msg+"\n",tag)
            self.log.see("end"); self.log.configure(state="disabled")
        self.root.after(0,_w)

    def set_state(self,s):
        lbl=STATE_LABELS.get(s,s); col=STATE_COLORS.get(s,FG)
        self.root.after(0,lambda:(self.state_var.set(lbl.upper()),
                                  self.state_pill.configure(fg=BG,bg=col)))

    def set_progress(self,pct):
        def _u():
            self.progress_var.set(f"{pct}%" if pct is not None else "—")
            w=self.pb_bg.winfo_width()
            self.pb_fill.place(x=0,y=0,width=max(int(w*(pct or 0)/100),0),relheight=1)
        self.root.after(0,_u)

    def inc(self,var): self.root.after(0,lambda:var.set(var.get()+1))

    def start_bot(self):
        if not self.cdp.ws:
            messagebox.showerror("Not Connected",
                "Connect to Chrome first!\n1. Click 'Launch Chrome'\n2. Navigate to your course\n3. Click 'Connect'\n4. Click Start")
            return
        self.running=True; self.stop_event.clear()
        self.start_btn.configure(state="disabled",bg=BORDER,fg=MUTED)
        self.stop_btn.configure(state="normal",bg=ACCENT,fg=BG)
        self.log_msg("Bot starting…","accent")
        threading.Thread(target=self._run_bot,daemon=True).start()

    def stop_bot(self):
        self.stop_event.set(); self.running=False
        self.state_var.set("STOPPED"); self.state_pill.configure(fg=BG,bg=MUTED)
        self.start_btn.configure(state="normal",bg=GREEN,fg=BG)
        self.stop_btn.configure(state="disabled",bg=BORDER,fg=MUTED)
        self.log_msg("Bot stopped.","warn")

    def _drag_seekbar_fallback(self):
        with mss.MSS() as sct:
            mon=sct.monitors[MONITOR_INDEX]; raw=sct.grab(mon)
            img=Image.frombytes("RGB",raw.size,raw.bgra,"raw","BGRX")
        arr=np.array(img); h,w=arr.shape[:2]
        best=None
        for y in range(int(h*0.55),int(h*0.95)):
            row=arr[y].astype(int); diff=np.abs(row-row[0]).max(axis=1); mask=diff<25
            rl=rx=cl=cx2=0
            for x in range(w):
                if mask[x]:
                    if cl==0: cx2=x
                    cl+=1
                    if cl>rl: rl=cl; rx=cx2
                else: cl=0
            if rl>w*0.35:
                if best is None or rl>best[2]: best=(rx,y,rl)
        if not best: self.log_msg("Seekbar not found","warn"); return False
        bx,by,bw=best
        pyautogui.moveTo(bx+20,by,duration=0.3); time.sleep(0.2)
        pyautogui.mouseDown(); time.sleep(0.1)
        pyautogui.moveTo(bx+bw-4,by,duration=0.7); time.sleep(0.1)
        pyautogui.mouseUp(); time.sleep(1.2)
        self.log_msg(f"Seekbar dragged (y={by})","dim"); return True

    # ── MAIN BOT LOOP ─────────────────────────────────────────────────────────
    def _run_bot(self):
        state = BotState.SET_SPEED
        self._see_result_count = 0  # tracks which See Result we are on (0=1st, 1=2nd)
        self.log_msg("Bot running!", "success")

        while not self.stop_event.is_set():
            self.set_state(state)

            # ── SET SPEED ────────────────────────────────────────────────────
            if state == BotState.SET_SPEED:
                ok = self.cdp.set_video_speed(2.0)
                if ok: self.log_msg("Video playbackRate=2 via JS ✓", "success")
                else:
                    ok = self.cdp.click_speed_button("2x")
                    self.log_msg("Clicked 2x ✓" if ok else "2x not found", "success" if ok else "warn")
                state = BotState.SKIP_VIDEO; time.sleep(0.8)

            # ── SKIP VIDEO ───────────────────────────────────────────────────
            elif state == BotState.SKIP_VIDEO:
                ok = self.cdp.skip_video_to_end()
                if ok: self.log_msg("Jumped video to end via JS ✓", "success")
                else:
                    self.log_msg("JS skip failed, trying seekbar drag…", "warn")
                    self._drag_seekbar_fallback()
                state = BotState.WAIT_VIDEO; time.sleep(1.5)

            # ── WAIT VIDEO ───────────────────────────────────────────────────
            elif state == BotState.WAIT_VIDEO:
                pct = self.cdp.get_progress()
                self.set_progress(pct)
                self.log_msg(f"Watch Progress: {pct}%", "info")
                if pct is not None and pct >= 100:
                    self.log_msg("Video complete!", "success"); state = BotState.TAKE_QUIZ
                elif self.cdp.button_exists("Take Quiz"):
                    self.log_msg("Take Quiz appeared!", "success"); state = BotState.TAKE_QUIZ
                else:
                    time.sleep(PROGRESS_CHECK_INT)

            # ── TAKE QUIZ ────────────────────────────────────────────────────
            elif state == BotState.TAKE_QUIZ:
                ok = self.cdp.click_take_quiz()
                if ok:
                    self.log_msg("Clicked Take Quiz ✓", "success")
                    time.sleep(1.5); state = BotState.ANSWER
                else:
                    self.log_msg("Take Quiz not found, retrying…", "warn"); time.sleep(LOOP_DELAY)

            # ── ANSWER ───────────────────────────────────────────────────────
            # see_result_count tracks how many See Results we've clicked so far
            elif state == BotState.ANSWER:
                if self.cdp.button_exists("See Result"):
                    if self._see_result_count == 0:
                        self.log_msg("See Result (1/2) detected!", "accent")
                        self._see_result_count = 1
                        state = BotState.SEE_RESULT
                    else:
                        self.log_msg("See Result (2/2) detected!", "accent")
                        self._see_result_count = 0
                        state = BotState.SEE_RESULT2
                    continue
                if self.cdp.button_exists("Next Chapter"):
                    self.log_msg("Next Chapter detected!", "accent"); state = BotState.NEXT_CH; continue

                options = self.cdp.get_quiz_options()
                if not options:
                    self.log_msg("No .quiz-option elements found, retrying…", "warn")
                    time.sleep(LOOP_DELAY); continue

                self.log_msg(f"Found {len(options)} options:", "info")
                for o in options:
                    self.log_msg(f"  {o['label']}: {o['text'][:75]}", "dim")

                best = max(options, key=lambda o: len(o["text"]))
                self.log_msg(f"✓ Picking {best['label']}: \"{best['text'][:60]}\" ({len(best['text'])}ch)", "success")

                ok = self.cdp.click_option(best["index"])
                if not ok: self.log_msg("Option click failed, retrying…", "warn"); time.sleep(LOOP_DELAY); continue
                self.inc(self.question_var); time.sleep(0.5)

                ok = self.cdp.click_submit()
                if ok:
                    self.inc(self.answered_var)
                    self.log_msg("Submitted ✓", "success"); time.sleep(0.8); state = BotState.NEXT_Q
                else:
                    self.log_msg("Submit not found, retrying…", "warn"); time.sleep(LOOP_DELAY)

            # ── NEXT QUESTION ────────────────────────────────────────────────
            elif state == BotState.NEXT_Q:
                if self.cdp.button_exists("See Result"):
                    if self._see_result_count == 0:
                        self.log_msg("See Result (1/2)!", "accent")
                        self._see_result_count = 1
                        state = BotState.SEE_RESULT
                    else:
                        self.log_msg("See Result (2/2)!", "accent")
                        self._see_result_count = 0
                        state = BotState.SEE_RESULT2
                    continue
                if self.cdp.button_exists("Next Chapter"):
                    self.log_msg("Next Chapter!", "accent"); state = BotState.NEXT_CH; continue

                ok = self.cdp.click_next()
                if ok:
                    self.log_msg("Next question ✓", "info"); time.sleep(1.0); state = BotState.ANSWER
                else:
                    self.log_msg("Next button not found…", "warn"); time.sleep(LOOP_DELAY)

            # ── SEE RESULT 1/2 — click it, then go back to answering 2nd set ────
            elif state == BotState.SEE_RESULT:
                ok = self.cdp.click_see_result()
                if ok:
                    self.log_msg("Clicked See Result (1/2) ✓ — waiting for 2nd question set…", "success")
                    time.sleep(2.0)
                    # Go back to ANSWER to handle the 2nd set of questions
                    state = BotState.ANSWER
                else:
                    self.log_msg("See Result not found…", "warn"); time.sleep(LOOP_DELAY)

            # ── SEE RESULT 2/2 — click it, then go to Next Chapter ───────────
            elif state == BotState.SEE_RESULT2:
                ok = self.cdp.click_see_result()
                if ok:
                    self.log_msg("Clicked See Result (2/2) ✓ — heading to Next Chapter…", "success")
                    time.sleep(1.5); state = BotState.NEXT_CH
                else:
                    if self.cdp.button_exists("Next Chapter"):
                        self.log_msg("Next Chapter already available", "info")
                        state = BotState.NEXT_CH
                    else:
                        self.log_msg("Waiting for 2nd See Result…", "warn"); time.sleep(LOOP_DELAY)

            # ── NEXT CHAPTER ─────────────────────────────────────────────────
            elif state == BotState.NEXT_CH:
                ok = self.cdp.click_next_chapter()
                if ok:
                    self.inc(self.chapter_var)
                    self.log_msg("Next Chapter clicked ✓", "accent")
                    self._see_result_count = 0
                    self.set_progress(0); time.sleep(2.0); state = BotState.SET_SPEED
                else:
                    self.log_msg("Next Chapter not found…", "warn"); time.sleep(LOOP_DELAY)

        self.log_msg("Bot exited.", "dim")


if __name__ == "__main__":
    def launch_bot(root: tk.Tk):
        """Destroy login window widgets and launch the main bot UI in same window."""
        for w in root.winfo_children():
            w.destroy()
        root.geometry("560x820")
        # Re-center for bot window
        root.update_idletasks()
        x = (root.winfo_screenwidth()  - 560) // 2
        y = (root.winfo_screenheight() - 820) // 2
        root.geometry(f"560x820+{x}+{y}")
        QuizBotApp(root)

    root = tk.Tk()
    LoginWindow(root, on_success=launch_bot)
    root.mainloop()
