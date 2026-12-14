# -*- coding: utf-8 -*-
# MODELO do instalador standalone gerado pelo MW1 Translation Studio (Aba 3) — Call of Duty 4: Modern Warfare.
# Não execute este arquivo diretamente: o Studio substitui os marcadores __NOME__
# (título, autor, caminhos...) e gera o script final antes de chamar o PyInstaller.
import os
import re
import sys
import json
import time
import hashlib
import struct
import shutil
import zipfile
import tempfile
import traceback
import threading
import subprocess
import webbrowser
from concurrent.futures import ThreadPoolExecutor, as_completed
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

try:
    from PIL import Image, ImageTk, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

WINDOW_TITLE = __WINDOW_TITLE__
WIZARD_HEADER_TITLE = __WIZARD_HEADER_TITLE__
TRANSLATION_VERSION = __TRANSLATION_VERSION__
AUTHOR_NAME = __AUTHOR_NAME__
DISCORD_LABEL = __DISCORD_LABEL__
DISCORD_URL = __DISCORD_URL__

STATUS_FILENAME = "cod4_traducao_status.json"
BACKUP_DIRNAME = "_backup_original_cod4_ptbr"
PAYLOAD_FILENAME = "cod4_ptbr_payload.dat"

# O jogo: Call of Duty 4: Modern Warfare (2007, motor IW3)
GAME_NAME = "Call of Duty 4: Modern Warfare"
GAME_EXE = "iw3sp.exe"
GAME_EXES = ("iw3sp.exe", "iw3mp.exe")
OAT_GAME_DIRNAME = "iw3"
# .FF com o video/subtitles.csv (legendas das cinemáticas); no MW2 era o common.ff
VIDEO_CSV_FF = "code_post_gfx"
GAME_FOLDER_NAMES = ("Call of Duty 4", "Call of Duty 4 Modern Warfare", "Call of Duty 4 - Modern Warfare")
# Tempo máximo de cada Linker/Unlinker (um .FF grande leva segundos; sem limite, um OAT travado prendia o instalador)
OAT_TIMEOUT_SECONDS = 15 * 60

INSTALLER_WIDTH = 520
INSTALLER_HEIGHT = 380
SIDEBAR_WIDTH = 168
BODY_HEIGHT = 325
FOOTER_HEIGHT = 55


class CoD4ClassicInstaller:
    def __init__(self, root):
        self.root = root
        self.is_frozen = getattr(sys, "frozen", False)

        self.root.title(WINDOW_TITLE)
        self.root.geometry(f"{INSTALLER_WIDTH}x{INSTALLER_HEIGHT}")
        self.root.resizable(False, False)
        self.root.configure(bg="#f0f0f0")

        self.base_dir = os.path.dirname(os.path.abspath(sys.executable if self.is_frozen else __file__))
        self.meipass_dir = getattr(sys, "_MEIPASS", self.base_dir)

        self.dev_oat_dir = tk.StringVar()
        self.dev_payload_path = tk.StringVar()
        self.dev_image_path = tk.StringVar()
        self.dev_ico_path = tk.StringVar()

        self.game_dir_var = tk.StringVar()
        self.operation_mode_var = tk.StringVar(value="install")
        self.launch_after_var = tk.BooleanVar(value=True)
        # Backup dos .FF originais é opcional: vem DESMARCADO e o jogador marca se quiser
        self.backup_originals_var = tk.BooleanVar(value=False)
        self._backup_this_run = False
        self._backup_verify_original = False

        self.sidebar_photo = None
        self.icon_photo = None
        self.is_working = False
        self.cancel_requested = False
        self.current_page = 0
        self.can_proceed_install = False

        self.op_start_time = 0.0
        self.done_ffs_count = 0
        self.total_ffs_count = 0
        self.done_bytes = 0
        self.total_bytes = 0
        self.estimated_total_sec = None
        self.timer_job = None
        self.progress_lock = threading.Lock()

        self._init_paths()
        self._setup_styles()
        self._build_main_layout()
        self._load_and_fit_sidebar_image()
        self._auto_locate_game_on_startup()
        self.show_page(0)
        # O "X" da janela segue as mesmas regras do botão Cancelar: durante a instalação ele só pede para
        # interromper com segurança (antes fechava na hora e deixava o jogo meio traduzido, sem arquivo de status)
        self.root.protocol("WM_DELETE_WINDOW", self.on_window_close)

    def _init_paths(self):
        candidates_payload = [
            os.path.join(self.meipass_dir, PAYLOAD_FILENAME),
            os.path.join(self.base_dir, PAYLOAD_FILENAME),
            os.path.join(self.base_dir, "Pacote_Instalador", PAYLOAD_FILENAME),
            __DEV_DEFAULT_PAYLOAD__,
        ]
        found_payload = next((p for p in candidates_payload if p and os.path.isfile(p)), "")
        self.dev_payload_path.set(found_payload)

        image_names = [
            "lateral.jpg", "lateral.png", "lateral.jpeg",
            "bg.jpg", "bg.png", "bg.jpeg",
            "banner.jpg", "banner.png", "cod4.jpg", "mw.jpg", "cod4.png", "mw.png"
        ]
        candidates_img = [__DEV_DEFAULT_IMAGE__]
        for d in (self.meipass_dir, self.base_dir):
            for name in image_names:
                candidates_img.append(os.path.join(d, name))
        found_img = next((p for p in candidates_img if p and os.path.isfile(p)), "")
        self.dev_image_path.set(found_img)

        candidates_ico = [
            __DEV_DEFAULT_ICO__,
            os.path.join(self.meipass_dir, "icone_studio.ico"),
            os.path.join(self.base_dir, "icone_studio.ico"),
            os.path.join(self.meipass_dir, "icone.ico"),
            os.path.join(self.base_dir, "icone.ico"),
            os.path.join(self.meipass_dir, "mw.ico"),
            os.path.join(self.base_dir, "mw.ico"),
        ]
        # Qualquer .ico embutido pelo construtor (o nome segue o arquivo escolhido no Studio)
        if os.path.isdir(self.meipass_dir):
            for fn in sorted(os.listdir(self.meipass_dir)):
                if fn.lower().endswith(".ico"):
                    candidates_ico.append(os.path.join(self.meipass_dir, fn))
        found_ico = next((p for p in candidates_ico if p and os.path.isfile(p)), "")
        self.dev_ico_path.set(found_ico)
        if found_ico:
            try:
                self.root.iconbitmap(found_ico)
            except Exception:
                pass

        candidates_oat = [
            os.path.join(self.meipass_dir, "oat"),
            self.meipass_dir,
            __DEV_DEFAULT_OAT__,
            os.path.join(self.base_dir, "oat"),
            self.base_dir,
            r"D:\OAT",
            r"C:\OAT",
        ]
        found_oat = next(
            (d for d in candidates_oat if d and os.path.isfile(os.path.join(d, "Linker.exe"))),
            ""
        )
        self.dev_oat_dir.set(found_oat)

        default_game = __DEV_DEFAULT_GAME__
        if default_game and os.path.isdir(default_game):
            self.game_dir_var.set(default_game)

    def _load_and_fit_sidebar_image(self):
        img_path = self.dev_image_path.get().strip()
        self.sidebar_canvas.delete("all")

        if img_path and os.path.isfile(img_path) and HAS_PIL:
            try:
                pil_img = Image.open(img_path).convert("RGB")
                resample_filter = getattr(Image, "Resampling", Image).LANCZOS
                fitted_img = ImageOps.fit(
                    pil_img,
                    (SIDEBAR_WIDTH, BODY_HEIGHT),
                    method=resample_filter,
                    centering=(0.5, 0.25)
                )
                self.sidebar_photo = ImageTk.PhotoImage(fitted_img)
                self.sidebar_canvas.create_image(0, 0, anchor="nw", image=self.sidebar_photo)

                if not self.dev_ico_path.get().strip():
                    icon_pil = ImageOps.fit(pil_img, (32, 32), method=resample_filter)
                    self.icon_photo = ImageTk.PhotoImage(icon_pil)
                    self.root.iconphoto(True, self.icon_photo)
                return
            except Exception:
                pass

        self.sidebar_canvas.create_rectangle(0, 0, SIDEBAR_WIDTH, BODY_HEIGHT, fill="#e8ece8", outline="")
        self.sidebar_canvas.create_text(
            SIDEBAR_WIDTH // 2, BODY_HEIGHT // 2 - 20,
            text="CALL OF DUTY", fill="#222222", font=("Impact", 18)
        )
        self.sidebar_canvas.create_text(
            SIDEBAR_WIDTH // 2, BODY_HEIGHT // 2 + 12,
            text="CoD4", fill="#4ca618", font=("Impact", 26)
        )

    def _setup_styles(self):
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "xpnative" in style.theme_names():
            style.theme_use("xpnative")
        else:
            style.theme_use("clam")

        style.configure("White.TFrame", background="#ffffff")
        style.configure("Footer.TFrame", background="#f0f0f0")
        style.configure("White.TRadiobutton", background="#ffffff", foreground="#000000", font=("Segoe UI", 9))
        style.configure("White.TCheckbutton", background="#ffffff", foreground="#000000", font=("Segoe UI", 9))

    def _build_main_layout(self):
        self.body_frame = tk.Frame(self.root, bg="#ffffff", width=INSTALLER_WIDTH, height=BODY_HEIGHT)
        self.body_frame.pack(side="top", fill="x")
        self.body_frame.pack_propagate(False)

        self.sidebar_frame = tk.Frame(self.body_frame, bg="#ffffff", width=SIDEBAR_WIDTH, height=BODY_HEIGHT)
        self.sidebar_frame.pack(side="left", fill="y")
        self.sidebar_frame.pack_propagate(False)

        self.sidebar_canvas = tk.Canvas(
            self.sidebar_frame, width=SIDEBAR_WIDTH, height=BODY_HEIGHT,
            bg="#ffffff", highlightthickness=0, bd=0
        )
        self.sidebar_canvas.pack(fill="both", expand=True)

        tk.Frame(self.body_frame, bg="#ececec", width=1, height=BODY_HEIGHT).pack(side="left", fill="y")

        self.right_container = tk.Frame(
            self.body_frame, bg="#ffffff", width=INSTALLER_WIDTH - SIDEBAR_WIDTH - 1, height=BODY_HEIGHT
        )
        self.right_container.pack(side="left", fill="both", expand=True)
        self.right_container.pack_propagate(False)

        tk.Frame(self.root, bg="#d9d9d9", height=1).pack(side="top", fill="x")

        self.footer_frame = tk.Frame(self.root, bg="#f0f0f0", width=INSTALLER_WIDTH, height=FOOTER_HEIGHT - 1)
        self.footer_frame.pack(side="bottom", fill="x")
        self.footer_frame.pack_propagate(False)

        self.btn_cancel = ttk.Button(self.footer_frame, text="Cancelar", width=11, command=self.on_cancel_click)
        self.btn_cancel.pack(side="right", padx=(6, 14), pady=12)

        self.btn_next = ttk.Button(self.footer_frame, text="Próximo >", width=11, command=self.on_next_click)
        self.btn_next.pack(side="right", padx=4, pady=12)

        self.btn_back = ttk.Button(self.footer_frame, text="< Voltar", width=11, command=self.on_back_click)
        self.btn_back.pack(side="right", padx=4, pady=12)

        self.page_welcome = tk.Frame(self.right_container, bg="#ffffff", padx=18, pady=16)
        self.page_select = tk.Frame(self.right_container, bg="#ffffff", padx=18, pady=14)
        self.page_progress = tk.Frame(self.right_container, bg="#ffffff", padx=18, pady=14)
        self.page_finish = tk.Frame(self.right_container, bg="#ffffff", padx=18, pady=16)

        self._build_page_welcome()
        self._build_page_select()
        self._build_page_progress()
        self._build_page_finish()

    def _build_page_welcome(self):
        p = self.page_welcome
        tk.Label(
            p, text=WIZARD_HEADER_TITLE, bg="#ffffff", fg="#000000",
            font=("Segoe UI", 11, "bold"), justify="left", anchor="w", wraplength=310
        ).pack(fill="x", pady=(0, 12))

        body_txt = (
            f"Este assistente o guiará durante a instalação de {WINDOW_TITLE}.\n\n"
            "É recomendado fechar todos os outros programas antes de iniciar a instalação. "
            "Isto possibilitará atualizar os arquivos de sistemas relevantes sem reiniciar o computador.\n\n"
            "Clique em Próximo para continuar."
        )
        tk.Label(
            p, text=body_txt, bg="#ffffff", fg="#111111",
            font=("Segoe UI", 9), justify="left", anchor="w", wraplength=310
        ).pack(fill="x")

        cred_box = tk.Frame(p, bg="#ffffff")
        cred_box.pack(side="bottom", fill="x", pady=(8, 0))
        tk.Frame(cred_box, bg="#eeeeee", height=1).pack(fill="x", pady=(0, 6))
        tk.Label(
            cred_box, text=f"Autor da Tradução: {AUTHOR_NAME}",
            bg="#ffffff", fg="#222222", font=("Segoe UI", 9, "bold"), anchor="w"
        ).pack(fill="x")
        lbl_discord = tk.Label(
            cred_box, text=DISCORD_LABEL, bg="#ffffff", fg="#0055cc",
            font=("Segoe UI", 9, "bold", "underline"), cursor="hand2", anchor="w"
        )
        lbl_discord.pack(anchor="w", pady=(2, 0))
        lbl_discord.bind("<Button-1>", lambda e: webbrowser.open(DISCORD_URL))

    def _build_page_select(self):
        p = self.page_select
        tk.Label(
            p, text="Localização do Jogo Call of Duty 4", bg="#ffffff", fg="#000000",
            font=("Segoe UI", 10, "bold"), anchor="w"
        ).pack(fill="x", pady=(0, 6))

        tk.Label(
            p, text=f"Selecione a pasta onde está o executável '{GAME_EXE}':", bg="#ffffff",
            fg="#222222", font=("Segoe UI", 8), anchor="w"
        ).pack(fill="x", pady=(0, 4))

        path_row = tk.Frame(p, bg="#ffffff")
        path_row.pack(fill="x", pady=(0, 10))

        self.ent_game_dir = ttk.Entry(path_row, textvariable=self.game_dir_var, font=("Segoe UI", 8))
        self.ent_game_dir.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.ent_game_dir.bind("<KeyRelease>", lambda e: self.validate_selected_game_path())

        ttk.Button(path_row, text="Procurar...", width=10, command=self.browse_game_exe).pack(side="left")

        diag_box = tk.LabelFrame(
            p, text=" Diagnóstico da Instalação ", bg="#ffffff", fg="#333333",
            font=("Segoe UI", 8, "bold"), padx=8, pady=6
        )
        diag_box.pack(fill="x", pady=(0, 10))

        self.lbl_diag_exe = tk.Label(
            diag_box, text="• Executável: Aguardando...", bg="#ffffff", fg="#444444",
            font=("Segoe UI", 8), anchor="w", justify="left", wraplength=290
        )
        self.lbl_diag_exe.pack(fill="x", pady=1)

        self.lbl_diag_arch = tk.Label(
            diag_box, text="• Arquitetura: —", bg="#ffffff", fg="#444444",
            font=("Segoe UI", 8), anchor="w", justify="left", wraplength=290
        )
        self.lbl_diag_arch.pack(fill="x", pady=1)

        self.lbl_diag_status = tk.Label(
            diag_box, text="• Status Atual: —", bg="#ffffff", fg="#000000",
            font=("Segoe UI", 8, "bold"), anchor="w", justify="left", wraplength=290
        )
        self.lbl_diag_status.pack(fill="x", pady=(4, 1))

        op_box = tk.LabelFrame(
            p, text=" Operação Desejada ", bg="#ffffff", fg="#333333",
            font=("Segoe UI", 8, "bold"), padx=8, pady=6
        )
        op_box.pack(fill="x")

        self.rb_install = ttk.Radiobutton(
            op_box, text="Instalar / Atualizar Tradução Português (BR)",
            variable=self.operation_mode_var, value="install",
            style="White.TRadiobutton", command=self._update_footer_buttons_for_select_page
        )
        self.rb_install.pack(anchor="w", pady=2)

        self.rb_restore = ttk.Radiobutton(
            op_box, text="Restaurar Idioma Inglês Original (Backup integrado)",
            variable=self.operation_mode_var, value="restore",
            style="White.TRadiobutton", command=self._update_footer_buttons_for_select_page
        )
        self.rb_restore.pack(anchor="w", pady=2)

        self.chk_backup = ttk.Checkbutton(
            op_box, text="Opcional: guardar cópia dos .FF originais (restauração exata; ocupa espaço extra)",
            variable=self.backup_originals_var, style="White.TCheckbutton"
        )
        self.chk_backup.pack(anchor="w", pady=(4, 0))

    def _build_page_progress(self):
        p = self.page_progress
        self.lbl_prog_title = tk.Label(
            p, text="Instalando Tradução Português (BR)...", bg="#ffffff", fg="#000000",
            font=("Segoe UI", 10, "bold"), anchor="w"
        )
        self.lbl_prog_title.pack(fill="x", pady=(0, 4))

        self.lbl_curr_file = tk.Label(
            p, text="Preparando arquivos...", bg="#ffffff", fg="#333333",
            font=("Segoe UI", 8), anchor="w"
        )
        self.lbl_curr_file.pack(fill="x", pady=(0, 2))

        self.progress_var = tk.DoubleVar(value=0.0)
        self.pbar = ttk.Progressbar(p, variable=self.progress_var, maximum=100.0)
        self.pbar.pack(fill="x", pady=(0, 3))

        self.lbl_timer = tk.Label(
            p,
            text="⏱️ Decorrido: 00:00   |   ⏳ Restante: Calculando...",
            bg="#ffffff",
            fg="#004d99",
            font=("Segoe UI", 8, "bold"),
            anchor="w"
        )
        self.lbl_timer.pack(fill="x", pady=(0, 5))

        log_container = tk.Frame(p, bg="#cccccc", bd=1, relief="solid")
        log_container.pack(fill="both", expand=True)

        self.txt_log = tk.Text(
            log_container, font=("Consolas", 8), bg="#f9f9f9", fg="#111111",
            wrap="word", relief="flat", height=9
        )
        log_scroll = ttk.Scrollbar(log_container, orient="vertical", command=self.txt_log.yview)
        self.txt_log.configure(yscrollcommand=log_scroll.set)
        self.txt_log.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        log_scroll.pack(side="right", fill="y")

    def _build_page_finish(self):
        p = self.page_finish
        self.lbl_finish_title = tk.Label(
            p, text="Instalação Concluída com Sucesso!", bg="#ffffff", fg="#000000",
            font=("Segoe UI", 11, "bold"), justify="left", anchor="w", wraplength=310
        )
        self.lbl_finish_title.pack(fill="x", pady=(0, 10))

        self.lbl_finish_body = tk.Label(
            p, text="", bg="#ffffff", fg="#111111",
            font=("Segoe UI", 9), justify="left", anchor="w", wraplength=310
        )
        self.lbl_finish_body.pack(fill="x", pady=(0, 12))

        self.chk_launch = ttk.Checkbutton(
            p, text=f"Iniciar {GAME_NAME} agora",
            variable=self.launch_after_var, style="White.TCheckbutton"
        )
        self.chk_launch.pack(anchor="w", pady=4)

        cred_box = tk.Frame(p, bg="#ffffff")
        cred_box.pack(side="bottom", fill="x", pady=(8, 0))
        tk.Frame(cred_box, bg="#eeeeee", height=1).pack(fill="x", pady=(0, 6))
        tk.Label(
            cred_box, text=f"Tradução por: {AUTHOR_NAME}",
            bg="#ffffff", fg="#222222", font=("Segoe UI", 9, "bold"), anchor="w"
        ).pack(fill="x")
        lbl_discord_end = tk.Label(
            cred_box, text=DISCORD_LABEL, bg="#ffffff", fg="#0055cc",
            font=("Segoe UI", 9, "bold", "underline"), cursor="hand2", anchor="w"
        )
        lbl_discord_end.pack(anchor="w", pady=(2, 0))
        lbl_discord_end.bind("<Button-1>", lambda e: webbrowser.open(DISCORD_URL))

    def show_page(self, idx):
        for page in (self.page_welcome, self.page_select, self.page_progress, self.page_finish):
            page.pack_forget()
        self.current_page = idx

        if idx == 0:
            self.page_welcome.pack(fill="both", expand=True)
            self.btn_back.config(state="disabled")
            self.btn_next.config(text="Próximo >", state="normal")
            self.btn_cancel.config(text="Cancelar", state="normal")
            self.btn_next.focus_set()
        elif idx == 1:
            self.page_select.pack(fill="both", expand=True)
            self.btn_back.config(state="normal")
            self.btn_cancel.config(text="Cancelar", state="normal")
            self.validate_selected_game_path()
        elif idx == 2:
            self.page_progress.pack(fill="both", expand=True)
            self.btn_back.config(state="disabled")
            self.btn_next.config(text="Próximo >", state="disabled")
            self.btn_cancel.config(text="Cancelar", state="normal")
        elif idx == 3:
            self.page_finish.pack(fill="both", expand=True)
            self.btn_back.config(state="disabled")
            self.btn_next.config(text="Concluir", state="normal")
            self.btn_cancel.config(state="disabled")
            self.btn_next.focus_set()

    def _update_footer_buttons_for_select_page(self):
        if self.current_page != 1:
            return
        if self.operation_mode_var.get() == "restore":
            self.btn_next.config(text="Restaurar >", state="normal" if self.can_proceed_install else "disabled")
        else:
            self.btn_next.config(text="Instalar >", state="normal" if self.can_proceed_install else "disabled")

    def on_back_click(self):
        if self.is_working:
            return
        if self.current_page == 1:
            self.show_page(0)
        elif self.current_page == 2:
            # Após um erro, volta para a seleção da pasta/operação
            self.show_page(1)

    def on_next_click(self):
        if self.current_page == 0:
            self.show_page(1)
        elif self.current_page == 1:
            self.start_patch_operation(mode=self.operation_mode_var.get())
        elif self.current_page == 3:
            if self.launch_after_var.get():
                self.launch_game()
            else:
                self.root.destroy()

    def on_cancel_click(self):
        if self.is_working:
            if messagebox.askyesno("Cancelar", "Deseja realmente interromper o processo atual?"):
                self.cancel_requested = True
                self._append_log("\n[!] Cancelando após concluir os arquivos em andamento...")
        else:
            if messagebox.askyesno("Sair do Instalador", "Deseja sair do Assistente de Instalação?"):
                self.root.destroy()

    def on_window_close(self):
        if self.is_working:
            if self.cancel_requested:
                messagebox.showinfo(
                    "Aguarde",
                    "O cancelamento já foi pedido. Aguarde os arquivos em andamento terminarem; "
                    "fechar agora deixaria o jogo com arquivos pela metade."
                )
                return
            self.on_cancel_click()
            return
        if self.current_page == 3:
            self.root.destroy()
            return
        self.on_cancel_click()

    def _auto_locate_game_on_startup(self):
        curr = self.game_dir_var.get().strip()
        if curr and os.path.isfile(os.path.join(curr, GAME_EXE)):
            return
        common_subpaths = []
        for name in GAME_FOLDER_NAMES:
            common_subpaths += [
                os.path.join("Program Files (x86)", "Steam", "steamapps", "common", name),
                os.path.join("Program Files", "Steam", "steamapps", "common", name),
                os.path.join("SteamLibrary", "steamapps", "common", name),
                os.path.join("Steam", "steamapps", "common", name),
                os.path.join("Program Files (x86)", "Activision", name),
                os.path.join("Program Files", "Activision", name),
                os.path.join("Games", name),
                name,
            ]
        for drive_letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
            drive = f"{drive_letter}:\\"
            if not os.path.isdir(drive):
                continue
            for sub in common_subpaths:
                cand = os.path.join(drive, sub)
                if os.path.isfile(os.path.join(cand, GAME_EXE)):
                    self.game_dir_var.set(cand)
                    return

    def browse_game_exe(self):
        file_p = filedialog.askopenfilename(
            title=f"Selecione o executável '{GAME_EXE}' na pasta do seu {GAME_NAME}",
            filetypes=[(f"Executável do CoD4 ({GAME_EXE})", GAME_EXE), ("Executáveis", "*.exe")]
        )
        if file_p:
            self.game_dir_var.set(os.path.dirname(os.path.abspath(file_p)))
            self.validate_selected_game_path()

    def _detect_pe_architecture(self, exe_path):
        try:
            with open(exe_path, "rb") as f:
                if f.read(2) != b"MZ":
                    return "unknown"
                f.seek(0x3C)
                pe_offset = struct.unpack("<I", f.read(4))[0]
                f.seek(pe_offset)
                if f.read(4) != b"PE\x00\x00":
                    return "unknown"
                machine = struct.unpack("<H", f.read(2))[0]
                if machine == 0x014C:
                    return "32bit"
                elif machine == 0x8664:
                    return "64bit"
                return "other"
        except Exception:
            return "error"


    @staticmethod
    def _is_game_process_running(proc_name=GAME_EXE):
        try:
            r = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {proc_name}"], capture_output=True, text=True, errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            )
            return proc_name.lower() in (r.stdout or "").lower()
        except Exception:
            return False

    @staticmethod
    def _is_same_file(p1, p2):
        if not p1 or not p2:
            return False
        if os.path.normcase(os.path.abspath(p1)) == os.path.normcase(os.path.abspath(p2)):
            return True
        try:
            if os.path.exists(p1) and os.path.exists(p2):
                return os.path.samefile(p1, p2)
        except Exception:
            pass
        return False

    def validate_selected_game_path(self):
        raw_path = self.game_dir_var.get().strip().strip('"')
        if raw_path.lower().endswith(".exe") and os.path.isfile(raw_path):
            game_dir = os.path.dirname(raw_path)
            self.game_dir_var.set(game_dir)
        else:
            game_dir = raw_path

        exe_path = os.path.join(game_dir, GAME_EXE) if game_dir else ""
        zone_dir = os.path.join(game_dir, "zone", "english") if game_dir else ""
        status_file = os.path.join(zone_dir, STATUS_FILENAME) if zone_dir else ""

        self.can_proceed_install = False

        if not game_dir or not os.path.isdir(game_dir):
            self.lbl_diag_exe.config(text="• Executável: ❌ Pasta não encontrada.", fg="#cc0000")
            self.lbl_diag_arch.config(text="• Arquitetura: —", fg="#555555")
            self.lbl_diag_status.config(text="• Status Atual: Indique a pasta do jogo.", fg="#555555")
            self._update_footer_buttons_for_select_page()
            return

        arch = "unknown"
        if os.path.isfile(exe_path):
            self.lbl_diag_exe.config(text=f"• Executável: ✅ {GAME_EXE} encontrado", fg="#1b7e1b")
            arch = self._detect_pe_architecture(exe_path)
            if arch == "32bit":
                self.lbl_diag_arch.config(text="• Arquitetura: ✅ 32-bits Clássico (Compatível)", fg="#1b7e1b")
            elif arch == "64bit":
                self.lbl_diag_arch.config(text="• Arquitetura: ❌ 64-bits Detectado (Use a versão 32-bits!)", fg="#cc0000")
            else:
                self.lbl_diag_arch.config(text="• Arquitetura: Verificada", fg="#444444")
        else:
            self.lbl_diag_exe.config(text=f"• Executável: ⚠️ {GAME_EXE} não achado nesta pasta", fg="#b36b00")
            self.lbl_diag_arch.config(text="• Arquitetura: —", fg="#555555")

        if os.path.isdir(zone_dir):
            ff_files = [f for f in os.listdir(zone_dir) if f.lower().endswith(".ff")]
            self.can_proceed_install = (arch != "64bit") and len(ff_files) > 0
        else:
            self.lbl_diag_exe.config(text="• Pasta 'zone\\english' não encontrada neste local!", fg="#cc0000")
            self.can_proceed_install = False

        if os.path.isfile(status_file):
            self.lbl_diag_status.config(text="• Status Atual: 🟢 Tradução PT-BR já instalada", fg="#1b7e1b")
            self.operation_mode_var.set("restore")
        else:
            self.lbl_diag_status.config(text="• Status Atual: ⚪ Idioma Inglês Original", fg="#222222")
            self.operation_mode_var.set("install")

        self._update_footer_buttons_for_select_page()

    @staticmethod
    def _format_seconds(seconds):
        sec = max(0, int(round(seconds)))
        mins, s = divmod(sec, 60)
        hrs, m = divmod(mins, 60)
        if hrs > 0:
            return f"{hrs:02d}:{m:02d}:{s:02d}"
        return f"{m:02d}:{s:02d}"

    def _start_realtime_timer(self):
        self.op_start_time = time.time()
        self.done_ffs_count = 0
        self.done_bytes = 0
        self.estimated_total_sec = None
        self._tick_timer()

    def _stop_realtime_timer(self):
        if self.timer_job is not None:
            try:
                self.root.after_cancel(self.timer_job)
            except Exception:
                pass
            self.timer_job = None

    def _tick_timer(self):
        if not self.is_working:
            return
        now = time.time()
        elapsed = max(0.0, now - self.op_start_time)
        elapsed_str = self._format_seconds(elapsed)

        with self.progress_lock:
            done_cnt = self.done_ffs_count
            tot_cnt = self.total_ffs_count
            est_sec = self.estimated_total_sec

        if done_cnt == 0 or tot_cnt == 0:
            eta_str = "Calculando..."
        elif done_cnt >= tot_cnt:
            eta_str = "00:00"
        else:
            if est_sec is not None:
                rem = max(1.0, est_sec - elapsed)
            else:
                frac = done_cnt / max(1, tot_cnt)
                rem = max(1.0, (elapsed / frac) - elapsed)
            eta_str = f"~{self._format_seconds(rem)}"

        if self.lbl_timer.winfo_exists():
            self.lbl_timer.config(text=f"⏱️ Decorrido: {elapsed_str}   |   ⏳ Restante: {eta_str}")
        self.timer_job = self.root.after(500, self._tick_timer)

    def _record_ff_completed(self, file_bytes):
        now = time.time()
        with self.progress_lock:
            self.done_ffs_count += 1
            self.done_bytes += max(0, file_bytes)
            elapsed_so_far = max(0.1, now - self.op_start_time)

            frac_count = self.done_ffs_count / max(1, self.total_ffs_count)
            if self.total_bytes > 0 and self.done_bytes > 0:
                frac_bytes = min(1.0, self.done_bytes / self.total_bytes)
                progress_fraction = (0.7 * frac_bytes) + (0.3 * frac_count)
            else:
                progress_fraction = frac_count

            if progress_fraction > 0.01:
                self.estimated_total_sec = elapsed_so_far / progress_fraction

            done_cnt = self.done_ffs_count
            tot_cnt = self.total_ffs_count

        pct = (done_cnt / max(1, tot_cnt)) * 100.0
        self.root.after(0, lambda p=pct: self.progress_var.set(p))

    def _append_log(self, msg):
        self.root.after(0, self._write_log_ui, msg)

    def _write_log_ui(self, msg):
        if self.txt_log.winfo_exists():
            self.txt_log.insert("end", msg + "\n")
            self.txt_log.see("end")

    @staticmethod
    def _find_version_mismatches(payload_path, zone_dir):
        """Compara o tamanho dos .FF do usuário com o registrado no pacote (manifest 'orig_size')."""
        try:
            with zipfile.ZipFile(payload_path, "r") as zf:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
        except Exception:
            return []
        out = []
        for ff in manifest.get("fastfiles", []):
            expected = ff.get("orig_size")
            if not expected:
                continue
            p = os.path.join(zone_dir, f"{ff['ff_name']}.ff")
            if os.path.isfile(p) and os.path.getsize(p) != expected:
                out.append(f"{ff['ff_name']}.ff ({os.path.getsize(p):,} bytes; esperado {expected:,})")
        return out

    def _backup_dir(self, zone_dir):
        return os.path.join(zone_dir, BACKUP_DIRNAME)

    def start_patch_operation(self, mode="install"):
        if self.is_working:
            return
        game_dir = self.game_dir_var.get().strip()
        zone_dir = os.path.join(game_dir, "zone", "english")
        payload_path = self.dev_payload_path.get().strip()
        oat_dir = self.dev_oat_dir.get().strip()
        linker_exe = os.path.join(oat_dir, "Linker.exe")
        unlinker_exe = os.path.join(oat_dir, "Unlinker.exe")

        if not os.path.isfile(payload_path):
            messagebox.showerror("Pacote .DAT Ausente", f"O arquivo '{PAYLOAD_FILENAME}' não foi encontrado!")
            return
        if not os.path.isfile(linker_exe):
            messagebox.showerror("Erro", f"O compilador 'Linker.exe' não foi encontrado em:\n{oat_dir}")
            return

        running = [p for p in GAME_EXES if self._is_game_process_running(p)]
        if running:
            messagebox.showwarning(
                "Jogo em Execução",
                f"O jogo {GAME_NAME} ({', '.join(running)}) está em execução!\n\n"
                "Por favor, feche o jogo completamente antes de instalar ou restaurar as legendas."
            )
            return

        already_installed = os.path.isfile(os.path.join(zone_dir, STATUS_FILENAME))
        if mode == "install" and not already_installed:
            # Jogo ainda em Inglês: confere se os .FF são da mesma versão usada para gerar a tradução
            mismatched = self._find_version_mismatches(payload_path, zone_dir)
            if mismatched:
                lista = "\n".join(f"• {m}" for m in mismatched[:8])
                mais = f"\n... e mais {len(mismatched) - 8}" if len(mismatched) > 8 else ""
                if not messagebox.askyesno(
                    "Versão Diferente do Jogo",
                    "Alguns arquivos .FF do seu jogo são diferentes da versão usada para criar a tradução "
                    "(outra versão/patch, outro idioma ou arquivos já modificados):\n\n"
                    f"{lista}{mais}\n\n"
                    "A instalação pode falhar ou deixar textos incorretos nesses arquivos.\n\n"
                    "Deseja continuar mesmo assim?",
                    icon="warning"
                ):
                    return

        # Backup só faz sentido de arquivos ainda em Inglês (senão copiaria arquivos já traduzidos).
        # Instalação anterior PARCIAL (cancelada/com erro): os .FF que não chegaram a ser alterados também
        # ganham backup, mas só se o hash confirmar que são os originais (antes ficavam sem backup).
        previous_partial = False
        if already_installed:
            try:
                with open(os.path.join(zone_dir, STATUS_FILENAME), "r", encoding="utf-8") as sf:
                    previous_partial = bool(json.load(sf).get("partial"))
            except Exception:
                previous_partial = False
        self._backup_this_run = bool(
            mode == "install" and self.backup_originals_var.get() and (not already_installed or previous_partial))
        self._backup_verify_original = bool(already_installed)

        if mode == "restore":
            self.lbl_prog_title.config(text="Restaurando Idioma Inglês Original...")
        else:
            self.lbl_prog_title.config(text="Instalando Tradução Português (BR)...")

        self.txt_log.delete("1.0", "end")
        self.progress_var.set(0.0)
        self.lbl_timer.config(text="⏱️ Decorrido: 00:00   |   ⏳ Restante: Calculando...")
        self.is_working = True
        self.cancel_requested = False
        self.show_page(2)
        self._start_realtime_timer()

        threading.Thread(
            target=self._patch_worker,
            args=(mode, game_dir, zone_dir, payload_path, oat_dir, linker_exe, unlinker_exe),
            daemon=True
        ).start()

    def _process_single_ff_task(self, idx, total_ffs, ff_info, ff_payload_data, mode, game_dir, zone_dir, oat_dir, linker_exe, unlinker_exe, base_temp_dir):
        if self.cancel_requested:
            return False, 0

        ff_name = ff_info["ff_name"]
        is_common = (ff_name.lower() == VIDEO_CSV_FF)
        target_ff_path = os.path.join(zone_dir, f"{ff_name}.ff")

        if not os.path.isfile(target_ff_path):
            self._append_log(f"[{idx}/{total_ffs}] Pulando {ff_name}.ff (ausente)")
            self._record_ff_completed(0)
            return False, 0

        curr_ff_size = os.path.getsize(target_ff_path)
        backup_path = os.path.join(self._backup_dir(zone_dir), f"{ff_name}.ff")

        if mode == "restore" and os.path.isfile(backup_path):
            # Restauração exata: devolve o arquivo original guardado na instalação
            tmp_target = target_ff_path + f".ptbr_{idx}_tmp"
            shutil.copy2(backup_path, tmp_target)
            os.replace(tmp_target, target_ff_path)
            try:
                os.remove(backup_path)
            except OSError:
                pass
            self._record_ff_completed(curr_ff_size)
            self._append_log(f" -> OK [{idx}/{total_ffs}]: {ff_name}.ff (original restaurado da cópia)")
            return True, ff_info.get("translated_strings", 0)

        self.root.after(
            0,
            lambda f=ff_name: self.lbl_curr_file.config(text=f"Compilando em paralelo: {f}.ff...")
        )

        worker_dir = os.path.join(base_temp_dir, f"w_{ff_name}")
        ff_zraw_dir = os.path.join(worker_dir, "zone_raw", ff_name)
        ff_zsrc_dir = os.path.join(ff_zraw_dir, "zone_source")
        ff_loc_dir = os.path.join(ff_zraw_dir, "english", "localizedstrings")
        temp_out_dir = os.path.join(worker_dir, "zone_out")
        os.makedirs(ff_zsrc_dir, exist_ok=True)
        os.makedirs(ff_loc_dir, exist_ok=True)
        os.makedirs(temp_out_dir, exist_ok=True)

        try:
            zone_text = ff_payload_data["zone_text"]
            zone_text = re.sub(r'(?i)^\s*rawfile\s*,\s*video/subtitles\.csv\s*$\n?', '', zone_text, flags=re.MULTILINE)

            csv_bytes = ff_payload_data.get("csv_bytes")
            if is_common and csv_bytes is not None:
                ff_vid_dir = os.path.join(ff_zraw_dir, "video")
                os.makedirs(ff_vid_dir, exist_ok=True)
                with open(os.path.join(ff_vid_dir, "subtitles.csv"), "wb") as fc:
                    fc.write(csv_bytes)
                if not re.search(r'^\s*stringtable\s*,\s*video/subtitles\.csv\s*$', zone_text, flags=re.MULTILINE | re.IGNORECASE):
                    if not zone_text.endswith("\n"):
                        zone_text += "\n"
                    zone_text += "stringtable,video/subtitles.csv\n"
            else:
                zone_text = re.sub(r'(?i)^\s*stringtable\s*,\s*video/subtitles\.csv\s*$\n?', '', zone_text, flags=re.MULTILINE)

            zone_bytes = zone_text.encode("utf-8")
            with open(os.path.join(ff_zsrc_dir, f"{ff_name}.zone"), "wb") as fz:
                fz.write(zone_bytes)

            for sfname, sbytes in ff_payload_data["strs"].items():
                with open(os.path.join(ff_loc_dir, sfname), "wb") as fs:
                    fs.write(sbytes)

            built_ff = os.path.join(temp_out_dir, f"{ff_name}.ff")

            cmd_linker = [
                linker_exe, "-v",
                "--load", target_ff_path,
                "--base-folder", worker_dir,
                "--output-folder", temp_out_dir,
                ff_name
            ]

            res = subprocess.run(
                cmd_linker, cwd=oat_dir, capture_output=True, text=True, errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                timeout=OAT_TIMEOUT_SECONDS
            )

            if (not os.path.isfile(built_ff) or res.returncode != 0) and os.path.isfile(unlinker_exe):
                zone_dump_dir = os.path.join(worker_dir, "zone_dump")
                main_search = os.path.join(game_dir, "main")
                subprocess.run(
                    [unlinker_exe, target_ff_path, "--search-path", main_search],
                    cwd=worker_dir, capture_output=True, text=True, errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    timeout=OAT_TIMEOUT_SECONDS
                )

                cands = [
                    os.path.join(zone_dump_dir, OAT_GAME_DIRNAME, ff_name),
                    os.path.join(zone_dump_dir, "zone_raw", ff_name),
                    os.path.join(zone_dump_dir, ff_name),
                ]
                ext_dir = next((c for c in cands if os.path.isdir(c)), None)
                if ext_dir:
                    shutil.rmtree(ff_zraw_dir, ignore_errors=True)
                    shutil.move(ext_dir, ff_zraw_dir)
                    shutil.rmtree(os.path.join(ff_zraw_dir, "ui"), ignore_errors=True)
                    os.makedirs(ff_zsrc_dir, exist_ok=True)
                    with open(os.path.join(ff_zsrc_dir, f"{ff_name}.zone"), "wb") as fz:
                        fz.write(zone_bytes)
                    shutil.rmtree(ff_loc_dir, ignore_errors=True)
                    os.makedirs(ff_loc_dir, exist_ok=True)
                    for sfname, sbytes in ff_payload_data["strs"].items():
                        with open(os.path.join(ff_loc_dir, sfname), "wb") as fs:
                            fs.write(sbytes)
                    if is_common and csv_bytes is not None:
                        ff_vid_dir = os.path.join(ff_zraw_dir, "video")
                        os.makedirs(ff_vid_dir, exist_ok=True)
                        with open(os.path.join(ff_vid_dir, "subtitles.csv"), "wb") as fc:
                            fc.write(csv_bytes)

                shutil.rmtree(zone_dump_dir, ignore_errors=True)
                res = subprocess.run(
                    cmd_linker, cwd=oat_dir, capture_output=True, text=True, errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    timeout=OAT_TIMEOUT_SECONDS
                )

            if os.path.isfile(built_ff) and res.returncode == 0 and os.path.getsize(built_ff) > 64:
                if (self._backup_this_run and not os.path.isfile(backup_path)
                        and self._is_verified_original(target_ff_path, ff_info)):
                    os.makedirs(os.path.dirname(backup_path), exist_ok=True)
                    tmp_bkp = backup_path + ".tmp"
                    shutil.copy2(target_ff_path, tmp_bkp)
                    os.replace(tmp_bkp, backup_path)
                tmp_target = target_ff_path + f".ptbr_{idx}_tmp"
                shutil.copy2(built_ff, tmp_target)
                os.replace(tmp_target, target_ff_path)
                self._record_ff_completed(curr_ff_size)
                self._append_log(f" -> OK [{idx}/{total_ffs}]: {ff_name}.ff")
                return True, ff_info.get("translated_strings", 0)
            else:
                err_out = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
                raise RuntimeError(f"Erro em '{ff_name}.ff':\n{err_out}")
        except subprocess.TimeoutExpired:
            raise RuntimeError(
                f"Erro em '{ff_name}.ff': o compilador (OAT) passou de {OAT_TIMEOUT_SECONDS // 60} minutos sem "
                "terminar e foi interrompido. Feche outros programas pesados e tente de novo.")
        finally:
            shutil.rmtree(worker_dir, ignore_errors=True)

    def _is_verified_original(self, ff_path, ff_info):
        """Na primeira instalação todo .FF é o original. Ao retomar uma instalação parcial, só é original o
        .FF cujo tamanho/hash confere com o registrado no pacote (sem esse registro, não arrisca o backup)."""
        if not getattr(self, "_backup_verify_original", False):
            return True
        size, sha1 = ff_info.get("orig_size"), ff_info.get("orig_sha1")
        if not size or not sha1 or os.path.getsize(ff_path) != size:
            return False
        h = hashlib.sha1()
        with open(ff_path, "rb") as f:
            for block in iter(lambda: f.read(4 * 1024 * 1024), b""):
                h.update(block)
        return h.hexdigest() == sha1

    def _patch_worker(self, mode, game_dir, zone_dir, payload_path, oat_dir, linker_exe, unlinker_exe):
        temp_work_dir = tempfile.mkdtemp(prefix="CoD4_Setup_")
        modified_count = 0
        total_strings_applied = 0

        try:
            str_subfolder = "str_pt" if mode == "install" else "str_en"
            vid_subfolder = "video_pt" if mode == "install" else "video_en"

            status_file = os.path.join(zone_dir, STATUS_FILENAME)

            preloaded_tasks = []
            with zipfile.ZipFile(payload_path, "r") as zf:
                namelist_set = set(zf.namelist())
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                fastfiles = manifest.get("fastfiles", [])
                total_ffs = len(fastfiles)
                self.total_ffs_count = total_ffs

                if total_ffs == 0:
                    raise RuntimeError("Nenhum arquivo .FF listado no pacote de tradução.")

                total_b = 0
                for f_item in fastfiles:
                    p_ff = os.path.join(zone_dir, f"{f_item['ff_name']}.ff")
                    if os.path.isfile(p_ff):
                        total_b += os.path.getsize(p_ff)
                self.total_bytes = total_b

                for idx, ff_info in enumerate(fastfiles, start=1):
                    ff_name = ff_info["ff_name"]
                    is_common = (ff_name.lower() == VIDEO_CSV_FF)
                    str_files = ff_info.get("str_files", [])

                    zone_text = zf.read(f"{ff_name}/zone_source/{ff_name}.zone").decode("utf-8", errors="replace")
                    csv_arc_path = f"{ff_name}/{vid_subfolder}/subtitles.csv"
                    csv_bytes = zf.read(csv_arc_path) if (is_common and csv_arc_path in namelist_set) else None

                    strs_dict = {}
                    for sfname in str_files:
                        strs_dict[sfname] = zf.read(f"{ff_name}/{str_subfolder}/{sfname}")

                    preloaded_tasks.append((idx, ff_info, {
                        "zone_text": zone_text,
                        "csv_bytes": csv_bytes,
                        "strs": strs_dict
                    }))

            cpu_cores = os.cpu_count() or 2
            max_workers = max(1, min(6, int(cpu_cores * 0.75)))
            self._append_log(f"🚀 Iniciando compilação paralela ({max_workers} núcleos ativos)...")

            ff_errors = []
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(
                        self._process_single_ff_task,
                        idx, total_ffs, ff_info, ff_data,
                        mode, game_dir, zone_dir, oat_dir, linker_exe, unlinker_exe, temp_work_dir
                    )
                    for (idx, ff_info, ff_data) in preloaded_tasks
                ]

                for fut in as_completed(futures):
                    try:
                        ok, str_cnt = fut.result()
                    except Exception as ff_err:
                        # Um .FF com erro não interrompe a contagem dos demais (que já podem ter sido gravados)
                        ff_errors.append(str(ff_err))
                        self._append_log(f"\n[ERRO]: {ff_err}")
                        continue
                    if ok:
                        modified_count += 1
                        total_strings_applied += str_cnt

            is_partial = bool(ff_errors) or self.cancel_requested
            if mode == "install":
                # Grava o status sempre que algum .FF/arquivo foi alterado, mesmo em instalação parcial,
                # para que o assistente ofereça a restauração do Inglês na próxima abertura.
                if modified_count > 0:
                    with open(status_file, "w", encoding="utf-8") as sf:
                        json.dump({
                            "project": WINDOW_TITLE,
                            "version": TRANSLATION_VERSION,
                            "author": AUTHOR_NAME,
                            "installed_at": time.strftime("%d/%m/%Y %H:%M:%S"),
                            "modified_ffs": modified_count,
                            "partial": is_partial
                        }, sf, indent=2, ensure_ascii=False)
            else:
                # Só considera o jogo 100% em Inglês se a restauração terminou sem falhas
                if not is_partial and os.path.isfile(status_file):
                    os.remove(status_file)
                bkp_dir = self._backup_dir(zone_dir)
                if not is_partial and os.path.isdir(bkp_dir) and not os.listdir(bkp_dir):
                    os.rmdir(bkp_dir)

            if ff_errors:
                raise RuntimeError(
                    f"{len(ff_errors)} arquivo(s) falharam ({modified_count} .FF atualizados).\n\n"
                    + "\n\n".join(ff_errors[:3])
                )

            self.root.after(0, self._on_operation_complete, mode, modified_count, total_strings_applied, None)

        except Exception as e:
            err_trace = traceback.format_exc()
            self._append_log("\n[ERRO]:\n" + err_trace)
            try:
                with open(os.path.join(self.base_dir, "install_crash.log"), "a", encoding="utf-8") as cf:
                    cf.write(f"\n--- {time.strftime('%d/%m/%Y %H:%M:%S')} ---\n{err_trace}\n")
            except Exception:
                pass
            self.root.after(0, self._on_operation_complete, mode, modified_count, total_strings_applied, str(e))
        finally:
            shutil.rmtree(temp_work_dir, ignore_errors=True)
            self.is_working = False

    def _on_operation_complete(self, mode, modified_count, total_strings, error_msg):
        self.is_working = False
        self._stop_realtime_timer()
        total_elapsed_str = self._format_seconds(time.time() - self.op_start_time)

        partial_note = ""
        if modified_count > 0:
            partial_note = (
                f"\n\nAtenção: {modified_count} arquivo(s) .FF já foram alterados. "
                "Execute a operação novamente ou use 'Restaurar Idioma Inglês Original'."
            )

        if self.cancel_requested:
            messagebox.showinfo("Cancelado", "A operação foi interrompida pelo usuário." + partial_note)
            self.show_page(1)
            return

        if error_msg:
            messagebox.showerror(
                "Erro na Instalação",
                f"Ocorreu um erro:\n{error_msg}{partial_note}\n\nClique em '< Voltar' para tentar novamente."
            )
            self.btn_back.config(state="normal")
            self.btn_cancel.config(text="Sair", state="normal")
            return

        self.progress_var.set(100.0)
        if mode == "install":
            self.lbl_finish_title.config(text="Tradução BR Instalada com Sucesso!")
            self.lbl_finish_body.config(
                text=(
                    f"O Assistente concluiu a instalação de {WINDOW_TITLE} no seu computador.\n\n"
                    f"• Arquivos .FF atualizados: {modified_count}\n"
                    f"• Linhas traduzidas aplicadas: {total_strings:,}\n"
                    + f"• Tempo total decorrido: {total_elapsed_str}\n\n"
                    "Para voltar ao idioma Inglês original no futuro, basta abrir este mesmo instalador novamente."
                )
            )
        else:
            self.lbl_finish_title.config(text="Idioma Inglês Original Restaurado!")
            self.lbl_finish_body.config(
                text=(
                    f"Todos os {modified_count} arquivos do jogo foram restaurados para o Inglês original de fábrica.\n\n"
                    + f"• Tempo total decorrido: {total_elapsed_str}\n\n"
                    "Clique em Concluir para encerrar o assistente."
                )
            )
        self.show_page(3)

    def launch_game(self):
        exe_path = os.path.join(self.game_dir_var.get().strip(), GAME_EXE)
        if os.path.isfile(exe_path):
            try:
                subprocess.Popen([exe_path], cwd=self.game_dir_var.get().strip())
            except Exception:
                pass
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    app = CoD4ClassicInstaller(root)
    root.mainloop()
