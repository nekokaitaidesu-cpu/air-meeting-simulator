"""
エア会議シミュレーター - Air Meeting Simulator
================================================
オンライン会議をしているふりをするためのジョークアプリ。
Zoom/Teams風のUIで、頷く人物動画をループ再生します。

必要ライブラリ:
  pip install opencv-python Pillow numpy

素材ファイルの配置:
  assets/
  ├── videos/
  │   ├── suits/          ... スーツのビジネスマン動画 (.mp4/.avi)
  │   ├── casual/         ... カジュアルなクリエイター動画
  │   └── international/  ... 国際色豊かなメンバー動画
  └── images/
      └── backgrounds/    ... バーチャル背景画像 (.png/.jpg)

各フォルダに短い（2〜5秒程度）頷き動画を複数配置してください。
動画がない場合はプレースホルダー（アバター画像）が表示されます。
"""

import tkinter as tk
from tkinter import ttk, filedialog
import cv2
import numpy as np
from PIL import Image, ImageTk, ImageDraw, ImageFont
import os
import random
import threading
import time
from pathlib import Path

BASE_DIR = Path(__file__).parent
ASSETS_DIR = BASE_DIR / "assets"
VIDEOS_DIR = ASSETS_DIR / "videos"
IMAGES_DIR = ASSETS_DIR / "images" / "backgrounds"

# 参加者タイプ別のフォルダ名
TYPE_FOLDERS = {
    "スーツのビジネスマン集団": "suits",
    "カジュアルなクリエイター集団": "casual",
    "国際色豊かなメンバー": "international",
}

# ダミー参加者名（タイプ別）
PARTICIPANT_NAMES = {
    "suits": [
        "田中 部長", "鈴木 課長", "佐藤 主任", "山田 係長",
        "高橋 マネージャー", "渡辺 ディレクター", "伊藤 リーダー",
        "中村 チーフ", "小林 エグゼクティブ",
    ],
    "casual": [
        "Yuki (Design)", "Ken (Dev)", "Mika (PM)", "Taro (UX)",
        "Sakura (Frontend)", "Ryo (Backend)", "Hana (QA)",
        "Sho (Infra)", "Aoi (Data)",
    ],
    "international": [
        "James Miller", "Maria García", "Chen Wei", "Priya Sharma",
        "Ahmed Hassan", "Sophie Dubois", "Yuki Tanaka",
        "Carlos Silva", "Anna Kowalski",
    ],
}

# アバターの色パレット
AVATAR_COLORS = [
    "#4A90D9", "#E67E22", "#2ECC71", "#9B59B6",
    "#E74C3C", "#1ABC9C", "#F39C12", "#3498DB", "#8E44AD",
]


def generate_avatar(width, height, name, color):
    """プレースホルダーアバター画像を生成"""
    img = Image.new("RGB", (width, height), "#2D2D2D")
    draw = ImageDraw.Draw(img)

    # 円形アバター
    cx, cy = width // 2, height // 2 - 15
    r = min(width, height) // 5
    draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=color)

    # イニシャル
    initials = "".join([c[0] for c in name.split()[:2]])
    try:
        font = ImageFont.truetype("arial.ttf", r)
    except (OSError, IOError):
        font = ImageFont.load_default()
    bbox = draw.textbbox((0, 0), initials, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text((cx - tw // 2, cy - th // 2), initials, fill="white", font=font)

    # 名前ラベル
    try:
        name_font = ImageFont.truetype("arial.ttf", 14)
    except (OSError, IOError):
        name_font = ImageFont.load_default()
    nb = draw.textbbox((0, 0), name, font=name_font)
    nw = nb[2] - nb[0]
    draw.text((cx - nw // 2, cy + r + 15), name, fill="white", font=name_font)

    return img


class VideoPlayer:
    """1つの参加者枠の動画再生を管理"""

    def __init__(self, video_path=None, start_delay=0.0):
        self.video_path = video_path
        self.cap = None
        self.start_delay = start_delay
        self.started = False
        self.start_time = time.time()

        if video_path and os.path.isfile(video_path):
            self.cap = cv2.VideoCapture(str(video_path))

    def get_frame(self, width, height):
        """現在のフレームを取得（リサイズ済み）。動画終了時はループ。"""
        if not self.cap or not self.cap.isOpened():
            return None

        # 開始ディレイ
        if not self.started:
            if time.time() - self.start_time < self.start_delay:
                return None
            self.started = True

        ret, frame = self.cap.read()
        if not ret:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ret, frame = self.cap.read()
            if not ret:
                return None

        frame = cv2.resize(frame, (width, height))
        frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return frame

    def release(self):
        if self.cap:
            self.cap.release()


class ParticipantTile(tk.Frame):
    """1人分の参加者タイル"""

    def __init__(self, parent, name, color, video_path=None, start_delay=0.0):
        super().__init__(parent, bg="#1E1E1E", highlightbackground="#3A3A3A",
                         highlightthickness=1)
        self.name = name
        self.color = color
        self.tile_width = 320
        self.tile_height = 240

        self.canvas = tk.Canvas(self, bg="#2D2D2D", highlightthickness=0)
        self.canvas.pack(fill=tk.BOTH, expand=True)

        # 名前ラベル（下部オーバーレイ）
        self.name_frame = tk.Frame(self, bg="#1E1E1E")
        self.name_label = tk.Label(
            self, text=f"  {name}", fg="white", bg="#1E1E1E",
            font=("Segoe UI", 9), anchor="w"
        )
        self.name_label.place(relx=0, rely=1.0, anchor="sw", relwidth=1)

        # ミュートアイコン表示（ランダムで一部をミュート状態に）
        self.is_muted = random.random() < 0.4
        if self.is_muted:
            self.mute_indicator = tk.Label(
                self, text="🔇", bg="#1E1E1E", fg="red", font=("Segoe UI", 10)
            )
            self.mute_indicator.place(relx=1.0, rely=1.0, anchor="se")

        self.player = VideoPlayer(video_path, start_delay)
        self.avatar_image = None
        self.current_image = None

    def update_frame(self):
        """フレームを更新"""
        w = self.canvas.winfo_width()
        h = self.canvas.winfo_height()
        if w < 10 or h < 10:
            return

        frame = self.player.get_frame(w, h)
        if frame is not None:
            img = Image.fromarray(frame)
        else:
            img = generate_avatar(w, h, self.name, self.color)

        self.current_image = ImageTk.PhotoImage(img)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self.current_image)

    def release(self):
        self.player.release()


class SettingsPanel(tk.Toplevel):
    """設定ウィンドウ"""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.title("会議設定")
        self.geometry("360x400")
        self.configure(bg="#2D2D2D")
        self.resizable(False, False)

        style = {"bg": "#2D2D2D", "fg": "white", "font": ("Segoe UI", 10)}
        pad = {"padx": 15, "pady": 8}

        # --- 参加人数 ---
        tk.Label(self, text="参加人数:", **style).pack(anchor="w", **pad)
        self.count_var = tk.StringVar(value=app.participant_count_label)
        count_options = ["1人", "2人", "4人 (2×2)", "6人 (3×2)", "9人 (3×3)"]
        count_menu = ttk.Combobox(
            self, textvariable=self.count_var, values=count_options,
            state="readonly", width=20
        )
        count_menu.pack(anchor="w", padx=15)

        # --- 会話相手のタイプ ---
        tk.Label(self, text="会話相手のタイプ:", **style).pack(anchor="w", **pad)
        self.type_var = tk.StringVar(value=app.participant_type)
        for t in TYPE_FOLDERS:
            tk.Radiobutton(
                self, text=t, variable=self.type_var, value=t,
                bg="#2D2D2D", fg="white", selectcolor="#3A3A3A",
                activebackground="#2D2D2D", activeforeground="white",
                font=("Segoe UI", 10)
            ).pack(anchor="w", padx=30)

        # --- 背景画像 ---
        tk.Label(self, text="バーチャル背景:", **style).pack(anchor="w", **pad)
        self.bg_path_var = tk.StringVar(value=app.background_image or "なし")
        tk.Label(self, textvariable=self.bg_path_var, bg="#2D2D2D",
                 fg="#AAAAAA", font=("Segoe UI", 9), wraplength=300).pack(
            anchor="w", padx=15
        )
        btn_frame = tk.Frame(self, bg="#2D2D2D")
        btn_frame.pack(anchor="w", padx=15, pady=5)
        tk.Button(
            btn_frame, text="画像を選択...", command=self.select_background,
            bg="#3A3A3A", fg="white", relief="flat", padx=10
        ).pack(side="left")
        tk.Button(
            btn_frame, text="リセット", command=self.reset_background,
            bg="#3A3A3A", fg="white", relief="flat", padx=10
        ).pack(side="left", padx=5)

        # --- 適用ボタン ---
        tk.Button(
            self, text="適用", command=self.apply_settings,
            bg="#0078D4", fg="white", font=("Segoe UI", 11, "bold"),
            relief="flat", padx=30, pady=5, cursor="hand2"
        ).pack(pady=20)

    def select_background(self):
        path = filedialog.askopenfilename(
            title="背景画像を選択",
            filetypes=[("画像ファイル", "*.png *.jpg *.jpeg *.bmp")]
        )
        if path:
            self.bg_path_var.set(path)

    def reset_background(self):
        self.bg_path_var.set("なし")

    def apply_settings(self):
        count_map = {
            "1人": 1, "2人": 2, "4人 (2×2)": 4,
            "6人 (3×2)": 6, "9人 (3×3)": 9,
        }
        self.app.participant_count = count_map.get(self.count_var.get(), 4)
        self.app.participant_count_label = self.count_var.get()
        self.app.participant_type = self.type_var.get()
        bg = self.bg_path_var.get()
        self.app.background_image = bg if bg != "なし" else None
        self.app.rebuild_grid()
        self.destroy()


class AirMeetingApp:
    """メインアプリケーション"""

    def __init__(self, root):
        self.root = root
        self.root.title("Air Meeting - オンライン会議中...")
        self.root.geometry("1024x700")
        self.root.configure(bg="#1E1E1E")
        self.root.minsize(800, 550)

        # 状態
        self.participant_count = 4
        self.participant_count_label = "4人 (2×2)"
        self.participant_type = "スーツのビジネスマン集団"
        self.background_image = None
        self.tiles = []
        self.is_muted = True
        self.is_video_on = False
        self.is_running = True
        self.meeting_start = time.time()

        self._build_ui()
        self.rebuild_grid()
        self._update_loop()

    def _build_ui(self):
        # ===== 上部ツールバー =====
        toolbar = tk.Frame(self.root, bg="#2D2D2D", height=42)
        toolbar.pack(fill=tk.X, side=tk.TOP)
        toolbar.pack_propagate(False)

        # 左側: 会議情報
        left = tk.Frame(toolbar, bg="#2D2D2D")
        left.pack(side=tk.LEFT, padx=10)
        tk.Label(
            left, text="🔒", bg="#2D2D2D", fg="#4ADE80", font=("Segoe UI", 12)
        ).pack(side=tk.LEFT)
        tk.Label(
            left, text=" Air Meeting", bg="#2D2D2D", fg="white",
            font=("Segoe UI", 11, "bold")
        ).pack(side=tk.LEFT)

        # 経過時間
        self.time_label = tk.Label(
            left, text="  00:00", bg="#2D2D2D", fg="#AAAAAA",
            font=("Segoe UI", 10)
        )
        self.time_label.pack(side=tk.LEFT, padx=10)

        # 右側: ダミーアイコン群
        right = tk.Frame(toolbar, bg="#2D2D2D")
        right.pack(side=tk.RIGHT, padx=10)

        icons = [
            ("👥 参加者", None),
            ("💬 チャット", None),
            ("📋 メモ", None),
            ("⚙ 設定", self._open_settings),
        ]
        for text, cmd in icons:
            btn = tk.Button(
                right, text=text, bg="#2D2D2D", fg="#CCCCCC",
                font=("Segoe UI", 9), relief="flat", padx=8,
                activebackground="#3A3A3A", activeforeground="white",
                cursor="hand2",
                command=cmd if cmd else lambda: None,
            )
            btn.pack(side=tk.LEFT, padx=2)

        # ===== メインエリア（動画グリッド） =====
        self.grid_frame = tk.Frame(self.root, bg="#1E1E1E")
        self.grid_frame.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)

        # ===== 下部コントロールバー =====
        controls = tk.Frame(self.root, bg="#2D2D2D", height=56)
        controls.pack(fill=tk.X, side=tk.BOTTOM)
        controls.pack_propagate(False)

        center = tk.Frame(controls, bg="#2D2D2D")
        center.pack(expand=True)

        # ミュートボタン
        self.mute_btn = tk.Button(
            center, text="🎤 ミュート解除", width=14,
            bg="#3A3A3A", fg="white", font=("Segoe UI", 10),
            relief="flat", cursor="hand2", command=self._toggle_mute
        )
        self.mute_btn.pack(side=tk.LEFT, padx=6, pady=10)

        # ビデオボタン
        self.video_btn = tk.Button(
            center, text="📷 ビデオの開始", width=14,
            bg="#3A3A3A", fg="white", font=("Segoe UI", 10),
            relief="flat", cursor="hand2", command=self._toggle_video
        )
        self.video_btn.pack(side=tk.LEFT, padx=6, pady=10)

        # 画面共有
        tk.Button(
            center, text="🖥 画面共有", width=12,
            bg="#3A3A3A", fg="white", font=("Segoe UI", 10),
            relief="flat", cursor="hand2",
            command=lambda: self._show_toast("画面共有はダミーです")
        ).pack(side=tk.LEFT, padx=6, pady=10)

        # リアクション
        tk.Button(
            center, text="👍 リアクション", width=14,
            bg="#3A3A3A", fg="white", font=("Segoe UI", 10),
            relief="flat", cursor="hand2",
            command=self._show_reaction
        ).pack(side=tk.LEFT, padx=6, pady=10)

        # 退出ボタン
        tk.Button(
            center, text="退出", width=8,
            bg="#D42020", fg="white", font=("Segoe UI", 10, "bold"),
            relief="flat", cursor="hand2", command=self._on_close
        ).pack(side=tk.LEFT, padx=20, pady=10)

        # ===== トースト表示用ラベル =====
        self.toast_label = tk.Label(
            self.root, text="", bg="#333333", fg="white",
            font=("Segoe UI", 10), padx=15, pady=6
        )

    def _get_video_files(self):
        """現在のタイプに対応する動画ファイル一覧を取得"""
        folder = TYPE_FOLDERS.get(self.participant_type, "suits")
        video_dir = VIDEOS_DIR / folder
        if not video_dir.exists():
            return []
        exts = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
        return [str(f) for f in video_dir.iterdir() if f.suffix.lower() in exts]

    def rebuild_grid(self):
        """参加者グリッドを再構築"""
        # 既存タイルを破棄
        for tile in self.tiles:
            tile.release()
            tile.destroy()
        self.tiles.clear()

        for w in self.grid_frame.winfo_children():
            w.destroy()

        count = self.participant_count
        # グリッドサイズ計算
        if count <= 1:
            cols, rows = 1, 1
        elif count <= 2:
            cols, rows = 2, 1
        elif count <= 4:
            cols, rows = 2, 2
        elif count <= 6:
            cols, rows = 3, 2
        else:
            cols, rows = 3, 3

        folder = TYPE_FOLDERS.get(self.participant_type, "suits")
        names = PARTICIPANT_NAMES.get(folder, PARTICIPANT_NAMES["suits"])
        videos = self._get_video_files()

        for i in range(count):
            r, c = divmod(i, cols)
            name = names[i % len(names)]
            color = AVATAR_COLORS[i % len(AVATAR_COLORS)]
            video_path = videos[i % len(videos)] if videos else None
            delay = random.uniform(0.0, 2.0)  # 再生タイミングをずらす

            tile = ParticipantTile(
                self.grid_frame, name, color, video_path, delay
            )
            tile.grid(row=r, column=c, sticky="nsew", padx=2, pady=2)
            self.tiles.append(tile)

        # グリッドの重み設定
        for c in range(cols):
            self.grid_frame.columnconfigure(c, weight=1)
        for r in range(rows):
            self.grid_frame.rowconfigure(r, weight=1)

    def _update_loop(self):
        """メインの更新ループ（約30fps相当）"""
        if not self.is_running:
            return

        for tile in self.tiles:
            tile.update_frame()

        # 経過時間更新
        elapsed = int(time.time() - self.meeting_start)
        m, s = divmod(elapsed, 60)
        h, m = divmod(m, 60)
        if h > 0:
            self.time_label.config(text=f"  {h:02d}:{m:02d}:{s:02d}")
        else:
            self.time_label.config(text=f"  {m:02d}:{s:02d}")

        self.root.after(33, self._update_loop)  # ~30fps

    def _toggle_mute(self):
        self.is_muted = not self.is_muted
        if self.is_muted:
            self.mute_btn.config(text="🎤 ミュート解除", bg="#3A3A3A")
            self._show_toast("ミュートしました")
        else:
            self.mute_btn.config(text="🔇 ミュート", bg="#D42020")
            self._show_toast("ミュート解除しました")

    def _toggle_video(self):
        self.is_video_on = not self.is_video_on
        if self.is_video_on:
            self.video_btn.config(text="📷 ビデオの停止", bg="#D42020")
            self._show_toast("ビデオをオンにしました（ダミー）")
        else:
            self.video_btn.config(text="📷 ビデオの開始", bg="#3A3A3A")
            self._show_toast("ビデオをオフにしました")

    def _show_reaction(self):
        reactions = ["👍", "👏", "😂", "❤️", "🎉", "🤔"]
        r = random.choice(reactions)
        self._show_toast(f"リアクション: {r}")

    def _show_toast(self, message):
        """画面下部に一時的なトースト通知"""
        self.toast_label.config(text=message)
        self.toast_label.place(relx=0.5, rely=0.85, anchor="center")
        self.root.after(2000, lambda: self.toast_label.place_forget())

    def _open_settings(self):
        SettingsPanel(self.root, self)

    def _on_close(self):
        self.is_running = False
        for tile in self.tiles:
            tile.release()
        self.root.destroy()


def main():
    root = tk.Tk()

    # ウィンドウアイコン（なくても動作）
    try:
        root.iconbitmap(default="")
    except tk.TclError:
        pass

    app = AirMeetingApp(root)
    root.protocol("WM_DELETE_WINDOW", app._on_close)
    root.mainloop()


if __name__ == "__main__":
    main()
