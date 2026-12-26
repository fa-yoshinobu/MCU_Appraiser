"""MCU鑑定 / MCU Appraiser - Windowsアプリ本体
SPDX-License-Identifier: MIT"""
import csv
import json
import os
import platform
import queue
import subprocess
import sys
import threading
import time
import traceback
import webbrowser

for _n in ("stdout", "stderr"):  # 窓だけの起動では標準出力がない
    if getattr(sys, _n) is None:
        setattr(sys, _n, open(os.devnull, "w", encoding="utf-8"))

import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from mcuid import guide, identify, lang, usbscan
from mcuid.lang import tr
from mcuid.model import READ, SPEC, SELF, UNK
from mcuid.version import AUTHOR, URL, VERSION

NAME = "MCU鑑定"
DATA = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "McuIdentifier")
BG, PANEL, INK, SUB, LINE = "#0F1622", "#161F2E", "#E8EEF6", "#9AA9BE", "#2A394F"
HEAD, SEL, BTN, BTNH, ACC, ACCH, HOT, BAND = "#1C2839", "#1B3550", "#24344A", "#2E425D", "#1A73B5", "#2387D0", "#BFE6FF", "#0B1320"
COL = {READ: INK, SPEC: "#8FBCFF", SELF: "#E3C878", UNK: "#FF9A9A"}
REBOOTS = {0x303A, 0x2E8A, 0x2886, 0x2341, 0x2A03, 0x1B4F}  # 調べると再起動してUSBから一度消える系統


def load_settings():
    try:
        with open(os.path.join(DATA, "settings.json"), encoding="utf-8") as f:
            d = json.load(f)
            return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(d):
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "settings.json"), "w", encoding="utf-8") as f:
            json.dump(d, f)
    except OSError:
        pass


def system_lang():
    """Windowsの表示言語が日本語なら日本語、それ以外は英語で始める"""
    try:
        import ctypes
        return "ja" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x11 else "en"
    except (AttributeError, OSError):
        return "ja"


class History:
    """固有番号ごとに結果と自分用メモを残す"""

    def __init__(self):
        self.path = os.path.join(DATA, "history.json")
        self.items = {}
        try:
            with open(self.path, encoding="utf-8") as f:
                self.items = json.load(f)
        except (OSError, ValueError):
            pass

    def save(self):
        os.makedirs(DATA, exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, self.path)

    def put(self, r):
        if not (r.ok and r.uid):
            return None
        old = self.items.get(r.uid, {})
        pick = lambda *k: next((x.value for x in r.rows if any(s in x.label for s in k) and x.kind != UNK), "")
        self.items[r.uid] = {"chip": r.chip, "maker": r.maker, "uid": r.uid, "flash": pick("フラッシュ容量", "内蔵フラッシュ", "RRAM"),
                             "ram": pick("内蔵RAM"), "memo": old.get("memo", ""), "last": time.strftime("%Y-%m-%d %H:%M"),
                             "rows": [[x.label, x.value, x.kind] for x in r.rows], "notes": list(r.notes)}
        self.save()
        return old


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        dpi = self.winfo_fpixels("1i") / 72
        try:
            self.iconbitmap(default=os.path.join(HERE, "icon.ico"))
        except tk.TclError:
            pass
        self.k = max(1.0, dpi / (96 / 72))
        self.tk.call("tk", "scaling", dpi)
        # 小さい画面や拡大表示でもはみ出さないようにする
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(int(1060 * self.k), int(sw * 0.96)), min(int(800 * self.k), int(sh * 0.88))
        self.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 3)}")
        self.minsize(min(int(940 * self.k), w), min(int(600 * self.k), h))
        self.configure(bg=BG)
        fams = set(tkfont.families())
        fam = next((f for f in ("Yu Gothic UI", "Meiryo UI", "Noto Sans CJK JP") if f in fams), "TkDefaultFont")
        self.f = {"n": (fam, 10), "b": (fam, 10, "bold"), "h": (fam, 19, "bold"), "t": (fam, 12, "bold"), "s": (fam, 9), "x": (fam, 24, "bold")}
        self.scale = min((100, 125, 150, 175, 200, 250, 300), key=lambda v: abs(v / 100 - self.k))
        self.style()
        self.q = queue.Queue()
        self.busy = False
        self.devs, self.results, self.seen = [], {}, set()
        self.pending = []
        self.done_at = 0.0
        self.last = None  # 直前に調べた (Dev, Result)
        self.cur = None
        self.shown = None
        self.guide_name = guide.ESP
        self.status = "USB機器を探しています…"
        self.hist = History()
        self.conf = load_settings()
        lang.current = self.conf.get("lang") if self.conf.get("lang") in ("ja", "en") else system_lang()
        self.auto = tk.BooleanVar(value=True)
        self.build()
        self.dark_title(self)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.first = True
        threading.Thread(target=self.watch, daemon=True).start()
        self.after(100, self.pump)

    def px(self, n):
        return int(n * self.k)

    def dark_title(self, win):
        try:
            import ctypes
            win.update_idletasks()
            v = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(ctypes.windll.user32.GetParent(win.winfo_id())), 20, ctypes.byref(v), 4)
        except (AttributeError, OSError):
            pass  # 古いWindowsでは普通のタイトルバーのまま

    def image(self, name):
        try:
            return tk.PhotoImage(file=os.path.join(HERE, "img", f"{name}_{self.scale}.png"))
        except tk.TclError:
            return None  # 絵がなくても使える

    def style(self):
        s, p = ttk.Style(self), self.px
        s.theme_use("clam")
        s.configure(".", background=BG, foreground=INK, font=self.f["n"], borderwidth=0, bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL,
                    troughcolor=PANEL, focuscolor=ACC, insertcolor=INK, selectbackground=ACC, selectforeground="#FFFFFF")
        s.configure("TFrame", background=BG)
        s.configure("P.TFrame", background=PANEL)
        s.configure("P.TLabel", background=PANEL)
        s.configure("Sub.TLabel", foreground=SUB)
        s.configure("Stat.TLabel", foreground=HOT)
        s.configure("PSub.TLabel", background=PANEL, foreground=SUB)
        for n, bg, hot, fg in (("TButton", BTN, BTNH, INK), ("A.TButton", ACC, ACCH, "#FFFFFF"), ("On.TButton", SEL, SEL, INK), ("Off.TButton", PANEL, HEAD, SUB)):
            s.configure(n, background=bg, foreground=fg, padding=(p(12), p(6)), relief="flat", bordercolor=bg, lightcolor=bg, darkcolor=bg)
            s.map(n, background=[("disabled", "#1A2433"), ("active", hot)], foreground=[("disabled", "#5F6E84")],
                  bordercolor=[("disabled", "#1A2433"), ("focus", HOT), ("active", hot)], lightcolor=[("disabled", "#1A2433"), ("active", hot)], darkcolor=[("disabled", "#1A2433"), ("active", hot)])
        s.configure("A.TButton", font=self.f["b"], padding=(p(18), p(6)))
        for n in ("On.TButton", "Off.TButton"):
            s.configure(n, padding=(p(10), p(4)), width=7)
        s.configure("TNotebook", background=BG, tabmargins=(0, 0, 0, 0), bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL)
        pad = (p(16), p(7))
        s.configure("TNotebook.Tab", background=BG, padding=pad, foreground=SUB, bordercolor=LINE, lightcolor=BG, darkcolor=BG)
        s.map("TNotebook.Tab", padding=[("selected", pad)], expand=[("selected", (0, 0, 0, 0))], background=[("selected", PANEL), ("active", HEAD)],
              foreground=[("selected", INK)], lightcolor=[("selected", PANEL)], darkcolor=[("selected", PANEL)])
        s.configure("Treeview", background=PANEL, fieldbackground=PANEL, rowheight=p(28), foreground=INK, bordercolor=LINE, lightcolor=LINE, darkcolor=LINE)
        s.map("Treeview", background=[("selected", SEL)], foreground=[("selected", INK)])
        s.configure("Dev.Treeview", rowheight=p(48))
        s.configure("Treeview.Heading", background=HEAD, foreground=SUB, font=self.f["s"], relief="flat", padding=p(5), bordercolor=HEAD, lightcolor=HEAD, darkcolor=HEAD)
        s.map("Treeview.Heading", background=[("active", HEAD)])
        s.configure("TEntry", fieldbackground=BG, foreground=INK, bordercolor=LINE, lightcolor=BG, darkcolor=BG, padding=p(5), borderwidth=1, insertcolor=INK)
        s.map("TEntry", fieldbackground=[("disabled", PANEL)], foreground=[("disabled", SUB)], bordercolor=[("focus", ACC)])
        s.configure("Vertical.TScrollbar", background=BTN, troughcolor=PANEL, arrowcolor=SUB, bordercolor=PANEL, lightcolor=BTN, darkcolor=BTN, gripcount=0)
        s.map("Vertical.TScrollbar", background=[("disabled", PANEL), ("active", BTNH)], arrowcolor=[("disabled", PANEL)],
              lightcolor=[("disabled", PANEL)], darkcolor=[("disabled", PANEL)])

    # ── 画面づくり ──
    def band(self):
        p = self.px
        self.art = self.image("banner")
        if not self.art:
            return
        hh = self.art.height()
        c = tk.Canvas(self.root, height=hh, bg=BAND, highlightthickness=0, bd=0)
        c.pack(fill="x")
        pic = c.create_image(0, 0, image=self.art, anchor="ne")
        n = c.create_text(p(22), hh * 0.40, text=tr(NAME), anchor="w", fill="#FFFFFF", font=self.f["x"])
        c.create_text(c.bbox(n)[2] + p(10), hh * 0.46, text=f"v{VERSION}", anchor="w", fill=SUB, font=self.f["s"])
        c.create_text(p(24), hh * 0.73, text=tr("同じ姿でも、正体は見抜ける。"), anchor="w", fill=HOT, font=self.f["n"])
        c.bind("<Configure>", lambda e: c.coords(pic, e.width, 0))

    def build(self):
        """画面を作る。言語を切り替えた時は作り直す"""
        p = self.px
        self.title(tr(NAME))
        self.root = ttk.Frame(self)
        self.root.pack(fill="both", expand=True)
        self.band()
        top = ttk.Frame(self.root, padding=(p(16), p(12), p(16), p(10)))
        top.pack(fill="x")
        self.go = ttk.Button(top, text=tr("鑑定する"), style="A.TButton", command=self.ask, state="disabled")
        self.go.pack(side="left")
        self.c0, self.c1 = self.image("check0"), self.image("check1")
        kw = dict(indicatoron=False, image=self.c0, selectimage=self.c1, compound="left", offrelief="flat", overrelief="flat", relief="flat") if self.c0 and self.c1 else {}
        tk.Checkbutton(top, text=("  " if kw else "") + tr("挿したら自動で鑑定"), variable=self.auto, bg=BG, activebackground=BG, selectcolor=BG, fg=INK, activeforeground=INK,
                       font=self.f["n"], bd=0, highlightthickness=0, **kw).pack(side="left", padx=p(14))
        ttk.Button(top, text=tr("情報"), command=self.about).pack(side="right", padx=(p(8), 0))
        seg = tk.Frame(top, bg=LINE, padx=1, pady=1)
        seg.pack(side="right")
        self.langs = []
        for code, name in (("ja", "日本語"), ("en", "English")):
            b = ttk.Button(seg, text=name, style=("On" if lang.current == code else "Off") + ".TButton", command=lambda c=code: self.set_lang(c))
            b.pack(side="left")
            self.langs.append(b)
        self.stat = ttk.Label(top, text=tr(self.status), style="Stat.TLabel")
        self.stat.pack(side="left", padx=p(6))

        body = ttk.Frame(self.root, padding=(p(16), 0, p(16), p(14)))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body, width=p(290))
        left.pack(side="left", fill="y", padx=(0, p(14)))
        left.pack_propagate(False)
        ttk.Label(left, text=tr("つながっている機器"), font=self.f["b"]).pack(anchor="w", pady=(p(8), p(8)))
        ttk.Label(left, text=tr("鑑定中、ボードは一度再起動します。\nフラッシュの書き換えや消去はしません。"), style="Sub.TLabel",
                  font=self.f["s"], justify="left", wraplength=p(285)).pack(side="bottom", anchor="w", pady=(p(8), 0))
        self.lst = ttk.Treeview(left, show="tree", selectmode="browse", style="Dev.Treeview")
        self.lst.pack(fill="both", expand=True)
        self.lst.bind("<<TreeviewSelect>>", self.pick)

        self.nb = nb = ttk.Notebook(body)
        nb.pack(side="left", fill="both", expand=True)
        self.t_res, self.t_gui, self.t_his = (ttk.Frame(nb, style="P.TFrame", padding=p(18)) for _ in range(3))
        for t, n in ((self.t_res, "鑑定結果"), (self.t_gui, "つなぎ方"), (self.t_his, "履歴")):
            nb.add(t, text=tr(n))
        self.build_res()
        self.build_guide()
        self.build_hist()

    def set_lang(self, code):
        if self.busy or code == lang.current:
            return
        lang.current = code
        self.conf["lang"] = code
        save_settings(self.conf)
        tab, memo, cur = self.nb.index("current"), self.memo.get(), self.cur
        self.root.destroy()
        self.build()
        self.shown = None if not cur else self.shown
        self.redraw()
        if cur:
            self.show(cur)
            if str(self.memo["state"]) == "normal":  # 書きかけのメモを消さない
                self.memo.delete(0, "end")
                self.memo.insert(0, memo)
        self.nb.select(tab)

    def say(self, s):
        self.status = s
        self.stat.configure(text=tr(s))

    def build_res(self):
        p, f = self.px, self.t_res
        self.chip = ttk.Label(f, text=tr("ボードをUSBで挿してください"), style="P.TLabel", font=self.f["h"], wraplength=p(680), justify="left")
        self.chip.pack(anchor="w")
        self.sub = ttk.Label(f, text=tr("挿すと自動で鑑定します。BOOT操作が必要な機種は「つなぎ方」にまとめてあります。"), style="PSub.TLabel", wraplength=p(680), justify="left")
        self.sub.pack(anchor="w", pady=(p(2), p(10)))
        bar = ttk.Frame(f, style="P.TFrame")
        bar.pack(side="bottom", fill="x", pady=(p(12), 0))
        self.b_how = ttk.Button(bar, text=tr("この機種のつなぎ方"), command=lambda: self.cur and self.show_guide(self.cur.guide))
        self.b_copy = ttk.Button(bar, text=tr("結果をコピー"), command=self.copy)
        self.b_report = ttk.Button(bar, text=tr("報告用データ"), command=self.report)
        self.b_memo = ttk.Button(bar, text=tr("メモを保存"), command=self.save_memo)
        for b in (self.b_how, self.b_report, self.b_copy, self.b_memo):  # ボタンを先に置き、狭い時は入力欄の方を縮める
            b.pack(side="right", padx=(p(8), 0))
        ttk.Label(bar, text=tr("メモ"), style="P.TLabel").pack(side="left")
        self.memo = ttk.Entry(bar, width=8, font=self.f["n"])
        self.memo.pack(side="left", padx=(p(8), 0), fill="x", expand=True)
        self.memo.bind("<Return>", lambda e: self.save_memo())
        self.note = ttk.Label(f, style="P.TLabel", wraplength=p(680), justify="left")
        self.tab = self.tree(f, (("k", "項目", 200), ("v", "値", 185), ("s", "根拠", 100)), "v")
        for kind, c in COL.items():
            self.tab.tag_configure(kind, foreground=c)
        f.bind("<Configure>", self.wrap)
        self.enable(False)

    def tree(self, parent, cols, grow):
        fr = ttk.Frame(parent, style="P.TFrame")
        fr.pack(fill="both", expand=True)
        t = ttk.Treeview(fr, columns=[c[0] for c in cols], show="headings", selectmode="browse")
        for c, n, w in cols:
            t.heading(c, text=tr(n), anchor="w")
            t.column(c, width=self.px(w), minwidth=self.px(60), stretch=c == grow, anchor="w")
        sb = ttk.Scrollbar(fr, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        return t

    def build_guide(self):
        p, f = self.px, self.t_gui
        ls = tk.Listbox(f, font=self.f["n"], width=32, activestyle="none", exportselection=False, relief="flat", bd=0, highlightthickness=0,
                        bg=PANEL, fg=INK, selectbackground=SEL, selectforeground=INK)
        ls.pack(side="left", fill="y", padx=(0, p(18)))
        for g in guide.GUIDES:
            ls.insert("end", "  " + tr(g[0]))
        self.gls = ls
        fr = ttk.Frame(f, style="P.TFrame")
        fr.pack(side="left", fill="both", expand=True)
        sb = ttk.Scrollbar(fr, orient="vertical")
        sb.pack(side="right", fill="y")
        t = tk.Text(fr, font=self.f["n"], bg=PANEL, fg=INK, relief="flat", bd=0, wrap="word" if lang.current == "en" else "char", highlightthickness=0,
                    spacing1=p(3), spacing3=p(5), yscrollcommand=sb.set, cursor="arrow", width=10, height=5)
        sb.configure(command=t.yview)
        t.pack(side="left", fill="both", expand=True)
        t.tag_configure("h", font=self.f["t"])
        t.tag_configure("e", font=self.f["b"], foreground="#7FD6A8")
        t.tag_configure("b", font=self.f["b"], foreground="#FFB36B")
        t.tag_configure("s", foreground=SUB)
        t.tag_configure("li", lmargin1=p(4), lmargin2=p(26))
        self.gtx = t
        ls.bind("<<ListboxSelect>>", lambda e: ls.curselection() and self.show_guide(guide.GUIDES[ls.curselection()[0]][0], False))
        self.show_guide(self.guide_name, False)

    def show_guide(self, name, jump=True):
        i = next((n for n, g in enumerate(guide.GUIDES) if g[0] == name), None)
        if i is None:
            return
        self.guide_name = name
        head, need, tgt, steps, tail = guide.GUIDES[i]
        self.gls.selection_clear(0, "end")
        self.gls.selection_set(i)
        t = self.gtx
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", tr(head) + "\n", "h")
        if need:
            t.insert("end", tr(need) + "\n", "b" if need == guide.BOOT else "e")
        t.insert("end", tr(tgt) + "\n\n", "s")
        for n, s in enumerate(steps, 1):
            t.insert("end", f"{n}.  {tr(s)}\n", "li")
        if tail:
            t.insert("end", "\n" + tr(tail), "s")
        t.configure(state="disabled")
        if jump:
            self.nb.select(self.t_gui)

    def build_hist(self):
        p, f = self.px, self.t_his
        ttk.Label(f, text=tr("固有番号を読めたボードを記録します。ダブルクリックすると、鑑定した時の内容を見られます。"), style="PSub.TLabel",
                  wraplength=p(560), justify="left").pack(anchor="w", pady=(0, p(10)))
        bar = ttk.Frame(f, style="P.TFrame")
        bar.pack(side="bottom", fill="x", pady=(p(12), 0))
        ttk.Button(bar, text=tr("詳細を見る"), command=self.detail).pack(side="left", padx=(0, p(8)))
        ttk.Button(bar, text=tr("CSVに保存"), command=self.csv).pack(side="left")
        ttk.Button(bar, text=tr("選んだ1件を消す"), command=self.forget).pack(side="left", padx=p(8))
        self.ht = self.tree(f, (("memo", "メモ", 160), ("chip", "チップ", 125), ("flash", "フラッシュ", 75), ("uid", "固有番号", 140), ("last", "最後に鑑定した日時", 125)), "uid")
        self.ht.bind("<Double-1>", lambda e: self.ht.identify_row(e.y) and self.detail(self.ht.identify_row(e.y)))
        self.ht.bind("<Return>", lambda e: self.detail())
        self.fill_hist()

    def fill_hist(self):
        self.ht.delete(*self.ht.get_children())
        for u, h in sorted(self.hist.items.items(), key=lambda x: x[1].get("last", ""), reverse=True):
            self.ht.insert("", "end", iid=u, values=[h.get("memo", "")] + [tr(h.get(c, "")) for c in ("chip", "flash", "uid", "last")])

    def center(self, w):
        w.update_idletasks()
        w.geometry(f"+{max(0, self.winfo_rootx() + (self.winfo_width() - w.winfo_reqwidth()) // 2)}+{max(0, self.winfo_rooty() + (self.winfo_height() - w.winfo_reqheight()) // 3)}")
        w.deiconify()
        self.dark_title(w)
        w.grab_set()

    def detail(self, uid=None):
        """履歴の1件について、最後に鑑定した時の内容を別の窓で見せる"""
        uid = uid or next(iter(self.ht.selection()), None)
        h = self.hist.items.get(uid)
        if not h:
            self.say("履歴から1件選んでください")
            return
        p = self.px
        w = self.detail_win = tk.Toplevel(self, bg=PANEL)
        w.withdraw()
        w.title(tr("履歴の詳細"))
        w.transient(self)
        w.minsize(p(560), p(360))
        f = ttk.Frame(w, style="P.TFrame", padding=p(20))
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=tr(h.get("chip", "")), style="P.TLabel", font=self.f["h"]).pack(anchor="w")
        ttk.Label(f, text="   ".join(x for x in (tr(h.get("maker", "")), tr(f"{h.get('last', '')} に鑑定した内容")) if x), style="PSub.TLabel").pack(anchor="w", pady=(p(2), p(10)))
        rows, notes = h.get("rows") or [], h.get("notes") or []
        bar = ttk.Frame(f, style="P.TFrame")
        bar.pack(side="bottom", fill="x", pady=(p(12), 0))
        stat = ttk.Label(f, text="", style="PSub.TLabel")
        stat.pack(side="bottom", anchor="w", pady=(p(8), 0))
        if notes:
            ttk.Label(f, text="\n".join(tr(n) for n in notes), style="P.TLabel", wraplength=p(620), justify="left").pack(anchor="w", pady=(0, p(10)))
        t = self.tree(f, (("k", "項目", 200), ("v", "値", 330), ("s", "根拠", 100)), "v")
        t.configure(height=min(16, max(6, len(rows))))
        for kind, c in COL.items():
            t.tag_configure(kind, foreground=c)
        for a, b, k in rows:
            t.insert("", "end", values=(tr(a), tr(b), tr(k)), tags=(k,))

        def save(_=None):
            self.set_memo(uid, memo.get().strip())
            stat.configure(text=tr("メモを保存しました"))

        def copy():
            self.to_clip(tr(h.get("chip", "")), rows, notes)
            stat.configure(text=tr("結果をコピーしました"))
        ttk.Button(bar, text=tr("閉じる"), style="A.TButton", command=w.destroy).pack(side="right", padx=(p(8), 0))
        ttk.Button(bar, text=tr("結果をコピー"), command=copy).pack(side="right", padx=(p(8), 0))
        ttk.Button(bar, text=tr("メモを保存"), command=save).pack(side="right", padx=(p(8), 0))
        ttk.Label(bar, text=tr("メモ"), style="P.TLabel").pack(side="left")
        memo = self.detail_memo = ttk.Entry(bar, width=16, font=self.f["n"])
        memo.insert(0, h.get("memo", ""))
        memo.pack(side="left", padx=(p(8), 0), fill="x", expand=True)
        memo.bind("<Return>", save)
        w.bind("<Escape>", lambda e: w.destroy())
        self.center(w)
        t.focus_set()

    def about(self):
        p = self.px
        w = tk.Toplevel(self, bg=PANEL)
        w.withdraw()
        w.title(tr("情報"))
        w.transient(self)
        w.resizable(False, False)
        f = ttk.Frame(w, style="P.TFrame", padding=p(24))
        f.pack()
        self.logo = self.image("logo")
        if self.logo:
            ttk.Label(f, image=self.logo, style="P.TLabel").grid(row=0, column=0, rowspan=3, padx=(0, p(18)), sticky="n")
        ttk.Label(f, text=tr(NAME), style="P.TLabel", font=self.f["h"]).grid(row=0, column=1, sticky="w")
        ttk.Label(f, text=tr(f"バージョン {VERSION}"), style="P.TLabel").grid(row=1, column=1, sticky="w")
        ttk.Label(f, text=f"MIT License   Copyright (c) 2026 {AUTHOR}", style="PSub.TLabel").grid(row=2, column=1, sticky="w")
        link = ttk.Label(f, text=URL, style="P.TLabel", foreground="#8FBCFF", cursor="hand2")
        link.grid(row=3, column=0, columnspan=2, sticky="w", pady=(p(16), 0))
        link.bind("<Button-1>", lambda e: webbrowser.open(URL))
        ttk.Label(f, text=tr("本体はMITライセンスです。同梱しているesptoolなどの部品には、それぞれのライセンスが適用されます。"), style="PSub.TLabel",
                  wraplength=p(420), justify="left").grid(row=4, column=0, columnspan=2, sticky="w", pady=(p(8), p(18)))
        b = ttk.Frame(f, style="P.TFrame")
        b.grid(row=5, column=0, columnspan=2, sticky="e")
        ttk.Button(b, text=tr("GitHubを開く"), command=lambda: webbrowser.open(URL)).pack(side="left")
        ttk.Button(b, text=tr("ライセンスを見る"), command=self.licenses).pack(side="left", padx=p(8))
        close = ttk.Button(b, text=tr("閉じる"), style="A.TButton", command=w.destroy)
        close.pack(side="left")
        w.bind("<Escape>", lambda e: w.destroy())
        self.center(w)
        close.focus_set()
        self.about_win = w

    def licenses(self):
        d = os.path.join(os.path.dirname(HERE), "licenses")
        try:
            os.startfile(d)
        except (OSError, AttributeError):
            webbrowser.open(URL)

    # ── 機器の監視 ──
    def watch(self):
        while True:
            if not self.busy:
                try:
                    t0 = time.time()
                    self.q.put(("scan", usbscan.scan(), t0))
                except Exception:
                    traceback.print_exc()
            time.sleep(1.0)

    def pump(self):
        try:
            while True:
                kind, *a = self.q.get_nowait()
                getattr(self, "on_" + kind)(*a)
        except queue.Empty:
            pass
        self.after(120, self.pump)

    def on_scan(self, devs, t0=None):
        if self.busy or (t0 or time.time()) < self.done_at:
            return  # 調べている間に撮った古い一覧は使わない
        new = [d for d in devs if d.key not in self.seen]
        keys = {d.key for d in devs}
        gone = [k for k in self.seen if k not in keys]
        if not (new or gone or self.first):
            if self.pending:
                self.start(self.pending.pop(0))
            return
        for k in gone:
            self.results.pop(k, None)
        self.pending = [d for d in self.pending if d.key in keys]
        self.seen = keys
        self.devs = devs
        self.redraw()
        if self.first:  # 起動前から挿してあった機器には勝手に触らない
            self.first = False
            self.say("一覧から選んで「鑑定する」を押してください" if devs else "ボードを挿すのを待っています")
            return
        new = [d for d in new if not self.came_back(d)]
        if new and self.auto.get():
            self.pending += new
            self.start(self.pending.pop(0))
        elif not devs:
            self.say("ボードを挿すのを待っています")

    def came_back(self, d):
        """調べた後の再起動でUSBに戻ってきた同じボードなら、調べ直さない。
        結果を引き継ぐのは、USBシリアル番号が一致して同じ個体と言い切れる時だけ"""
        if not self.last or d.vid not in REBOOTS or d.vid != self.last[0].vid or time.time() - self.done_at > 12:
            return False
        o, r = self.last
        if d.serial and r.uid and d.serial.upper() == r.uid.upper():  # RP2040などは固有番号をUSBシリアル番号にも使う
            self.results[d.key] = r
            self.redraw()
            return True
        if d.drive and not o.drive and not r.ok:
            return False  # RESET 2回押しでUF2ドライブが現れた。今度は読める
        if d.serial and o.serial and d.serial != o.serial:
            return r.ok and d.pid != o.pid  # 番号も種類も違えば書き込みモードの同じ基板かもしれず、種類が同じなら別の基板
        if d.serial and d.pid == o.pid:
            self.results[d.key] = r
            self.redraw()
            return True
        return d.pid == o.pid or r.ok

    def redraw(self):
        sel = self.lst.selection()
        self.lst.delete(*self.lst.get_children())
        for d in self.devs:
            r = self.results.get(d.key)
            line2 = tr(r.chip if r and r.ok else "操作が必要です" if r else "まだ鑑定していません")
            self.lst.insert("", "end", iid=d.key, text=f" {tr(d.title)}\n {line2}")
        keep = [s for s in sel if self.lst.exists(s)] or [k for k in (self.shown,) if k and self.lst.exists(k)] or [d.key for d in self.devs[-1:]]
        if keep:
            self.lst.selection_set(keep[0])
        self.go.configure(state="normal" if self.devs and not self.busy else "disabled")
        for b in self.langs:
            b.configure(state="disabled" if self.busy else "normal")

    def dev(self):
        s = self.lst.selection()
        return next((d for d in self.devs if s and d.key == s[0]), None)

    def pick(self, _=None):
        d = self.dev()
        if d and not self.busy:
            r = self.results.get(d.key)
            if r:
                self.shown = d.key
                if r is not self.cur:
                    self.show(r)
            elif self.cur is not None or d.key != self.shown:
                self.shown = d.key
                self.cur = None
                self.chip.configure(text=tr(d.product or "未確認の機器"))
                self.sub.configure(text=tr(f"{d.port or d.drive or 'USB'}　USB ID {d.usbid}　「鑑定する」を押すとチップを読み出します。"))
                self.tab.delete(*self.tab.get_children())
                self.note.pack_forget()
                self.memo.configure(state="normal")
                self.memo.delete(0, "end")
                self.enable(False)

    def ask(self):
        d = self.dev()
        if d and not self.busy:
            self.start(d)

    def start(self, d):
        self.busy = True
        self.go.configure(state="disabled")
        for b in self.langs:
            b.configure(state="disabled")
        self.shown = d.key
        if self.lst.exists(d.key):
            self.lst.selection_set(d.key)
        self.nb.select(self.t_res)
        self.chip.configure(text=tr("鑑定しています…"))
        self.sub.configure(text=tr(d.title))
        self.tab.delete(*self.tab.get_children())
        self.note.pack_forget()
        self.enable(False)

        def run():
            r = identify.identify(d, lambda s: self.q.put(("log", s)))
            time.sleep(1.0)  # 再起動したボードがUSBに戻るのを待つ
            try:
                after = usbscan.scan()
            except Exception:
                after = None
            self.q.put(("done", d, r, after))
        threading.Thread(target=run, daemon=True).start()

    def on_log(self, s):
        self.say(s)

    def on_done(self, d, r, after):
        self.busy = False
        old = self.hist.put(r)
        self.fill_hist()
        self.done_at, self.last = time.time(), (d, r)
        self.results[d.key] = r
        if after is not None:
            now = {x.key for x in after}
            if d.key not in now and d.vid in REBOOTS:
                # 書き込みモードに移って別の機器に見えている場合。候補が1台だけの時に限り同じボードとみなす
                fresh = [x for x in after if x.key not in self.seen and x.vid == d.vid]
                if len(fresh) == 1:
                    self.results[fresh[0].key] = r
                    self.shown = fresh[0].key
            self.devs, self.seen = after, now
        self.show(r)
        self.redraw()
        self.show(r)
        s = "鑑定できました" if r.ok else "操作が必要か、対応していない機器です"
        self.say(f"{s}（{old['last']} に鑑定したボードです）" if old else s)

    def show(self, r):
        self.cur = r
        self.chip.configure(text=tr(r.chip if r.ok else "操作が必要です"))
        self.sub.configure(text=tr(r.maker) or "　")
        self.tab.delete(*self.tab.get_children())
        for x in r.rows:
            self.tab.insert("", "end", values=(tr(x.label), tr(x.value), tr(x.kind)), tags=(x.kind,))
        self.note.configure(text="\n".join(tr(n) for n in r.notes))
        if r.notes:
            self.note.pack(anchor="w", pady=(0, self.px(12)), before=self.tab.master)
        else:
            self.note.pack_forget()
        self.memo.configure(state="normal")
        self.memo.delete(0, "end")
        self.memo.insert(0, self.hist.items.get(r.uid, {}).get("memo", "") if r.uid else "")
        self.enable(True, bool(r.ok and r.uid))
        if r.guide:
            self.show_guide(r.guide, False)

    def enable(self, on, memo=False):
        for w in (self.b_copy, self.b_report, self.b_how):
            w.configure(state="normal" if on else "disabled")
        for w in (self.memo, self.b_memo):
            w.configure(state="normal" if memo else "disabled")

    def wrap(self, _=None):
        w = max(self.px(300), self.t_res.winfo_width() - self.px(44))
        for x in (self.chip, self.sub, self.note):
            x.configure(wraplength=w)

    # ── 操作 ──
    def set_memo(self, uid, s):
        self.hist.items[uid]["memo"] = s
        self.hist.save()
        sel = self.ht.selection()
        self.fill_hist()
        self.ht.selection_set([x for x in sel if self.ht.exists(x)])
        if self.cur and self.cur.uid == uid and self.memo.get().strip() != s:  # 結果画面に出ている同じボードのメモも合わせる
            self.memo.delete(0, "end")
            self.memo.insert(0, s)

    def save_memo(self):
        if self.cur and self.cur.uid in self.hist.items:
            self.set_memo(self.cur.uid, self.memo.get().strip())
            self.say("メモを保存しました")

    def as_text(self, chip, rows, notes):
        return "\n".join([f"{tr(NAME)} v{VERSION}", chip] + [f"{tr(a)}: {tr(b)} [{tr(k)}]" for a, b, k in rows] + [tr(n) for n in notes])

    def to_clip(self, chip, rows, notes):
        self.clipboard_clear()
        self.clipboard_append(self.as_text(chip, rows, notes))

    def report_text(self, r):
        body = self.as_text(tr(r.chip if r.ok else "特定できず"), [(x.label, x.value, x.kind) for x in r.rows], r.notes)
        env = f"{platform.platform()} / Python {platform.python_version()} / {lang.current}"
        return "\n".join([body, "", "--- environment ---", env, "", "--- raw log ---", *(r.raw or ["(none)"]), ""])

    def report(self):
        """不具合報告用のデータを見せる。送信はせず、コピーか保存だけ"""
        if not self.cur:
            return
        p, text = self.px, self.report_text(self.cur)
        w = tk.Toplevel(self, bg=PANEL)
        w.withdraw()
        w.title(tr("報告用データ"))
        w.transient(self)
        f = ttk.Frame(w, style="P.TFrame", padding=p(20))
        f.pack(fill="both", expand=True)
        ttk.Label(f, text=tr("鑑定結果と、ボードとの生のやり取りです。自動では送信しません。"), style="P.TLabel").pack(anchor="w")
        ttk.Label(f, text=tr("ボードの固有番号（MACアドレスなど）が含まれます。プログラムの中身や、動作中の出力は含みません。"), style="PSub.TLabel",
                  wraplength=p(720), justify="left").pack(anchor="w", pady=(p(4), p(12)))
        bar = ttk.Frame(f, style="P.TFrame")
        bar.pack(side="bottom", fill="x", pady=(p(12), 0))
        stat = ttk.Label(bar, text="", style="PSub.TLabel")
        stat.pack(side="left")
        box = ttk.Frame(f, style="P.TFrame")
        box.pack(fill="both", expand=True)
        t = tk.Text(box, width=96, height=22, wrap="none", bg=BAND, fg=INK, relief="flat", padx=p(10), pady=p(8), insertbackground=INK,
                    selectbackground=SEL, highlightthickness=1, highlightbackground=LINE, font=self.f["s"])
        sb = ttk.Scrollbar(box, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        t.pack(side="left", fill="both", expand=True)
        t.insert("1.0", text)
        t.configure(state="disabled")

        def copy():
            self.clipboard_clear()
            self.clipboard_append(text)
            stat.configure(text=tr("コピーしました"))

        def save():
            path = filedialog.asksaveasfilename(parent=w, defaultextension=".txt", initialfile="mcu-appraiser-report.txt", filetypes=[("Text", "*.txt")])
            if not path:
                return
            try:
                with open(path, "w", encoding="utf-8-sig") as o:
                    o.write(text)
                stat.configure(text=tr("保存しました"))
            except OSError as e:
                messagebox.showerror(tr(NAME), tr(f"保存できませんでした。Excelなどで開いている場合は閉じてください。\n{e}"), parent=w)
        ttk.Button(bar, text=tr("閉じる"), style="A.TButton", command=w.destroy).pack(side="right", padx=(p(8), 0))
        ttk.Button(bar, text=tr("GitHubで報告"), command=lambda: webbrowser.open(URL + "/issues/new/choose")).pack(side="right", padx=(p(8), 0))
        ttk.Button(bar, text=tr("ファイルに保存"), command=save).pack(side="right", padx=(p(8), 0))
        ttk.Button(bar, text=tr("コピー"), command=copy).pack(side="right", padx=(p(8), 0))
        w.bind("<Escape>", lambda e: w.destroy())
        self.center(w)
        t.focus_set()
        self.report_win = w

    def copy(self):
        if self.cur:
            r = self.cur
            self.to_clip(tr(r.chip if r.ok else "特定できず"), [(x.label, x.value, x.kind) for x in r.rows], r.notes)
            self.say("結果をコピーしました")

    def csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", initialfile="mcu-list.csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow([tr(x) for x in ("メモ", "チップ", "メーカー", "フラッシュ", "内蔵RAM", "固有番号", "最後に鑑定した日時")])
                for h in self.hist.items.values():
                    w.writerow([h.get("memo", "")] + [tr(h.get(c, "")) for c in ("chip", "maker", "flash", "ram", "uid", "last")])
            self.say("CSVに保存しました")
        except OSError as e:
            messagebox.showerror(tr(NAME), tr(f"保存できませんでした。Excelなどで開いている場合は閉じてください。\n{e}"))

    def forget(self):
        s = self.ht.selection()
        if s and messagebox.askyesno(tr(NAME), tr("この1件を履歴から消しますか？")):
            self.hist.items.pop(s[0], None)
            self.hist.save()
            self.fill_hist()


def selftest(out):
    """同梱物がそろっているかの点検（配布前の確認用）"""
    ok = []
    for m in ("pyocd.core.session", "pyocd.probe.aggregator", "libusb_package", "hid", "usb.core", "serial.tools.list_ports", "cryptography"):
        try:
            __import__(m)
            ok.append(f"OK {m}")
        except Exception as e:
            ok.append(f"NG {m}: {type(e).__name__} {e}")
    for n, fn in (("libusb backend", lambda: __import__("mcuid.usbio", fromlist=["x"]).backend()), ("scan", usbscan.scan), ("usb_all", lambda: __import__("mcuid.usbio", fromlist=["x"]).usb_all()),
                  ("probes", lambda: __import__("mcuid.proto", fromlist=["x"]).swd_probes())):
        try:
            ok.append(f"OK {n}: {fn()!r}"[:200])
        except Exception as e:
            ok.append(f"NG {n}: {type(e).__name__} {e}")
    p = subprocess.run([sys.executable, "-I", "-B", "-c", "import esptool.cmds"], stdin=subprocess.DEVNULL, capture_output=True)
    ok.append(("OK" if p.returncode == 0 else "NG") + " esptool (別プロセス)")
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(ok))


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
        sys.exit()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("MCU_Appraiser")  # タスクバーに自分のアイコンを出す
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
    App().mainloop()
