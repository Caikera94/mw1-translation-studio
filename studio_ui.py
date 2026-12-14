# -*- coding: utf-8 -*-
"""Construção da interface (barra superior e abas)."""
from studio_common import *  # noqa: F401,F403
from studio_meta import ORIGIN_FILTERS


class UiMixin:
    def _setup_ui(self):
        ico_candidates = [
            os.path.join(getattr(sys, "_MEIPASS", ""), "icone_studio.ico"),
            os.path.join(self.base_dir, "icone_studio.ico"),
            os.path.join(self.base_dir, "icone.ico"),
            os.path.join(getattr(sys, "_MEIPASS", ""), "mw.ico"),
            os.path.join(self.base_dir, "mw.ico"),
        ]
        for ic in ico_candidates:
            if ic and os.path.isfile(ic):
                try:
                    self.root.iconbitmap(ic)
                    break
                except Exception:
                    pass

        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", rowheight=25, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"), padding=(12, 5))

        top_frame = ttk.LabelFrame(
            self.root,
            text="Configuração Geral de Pastas, Compilação 1:1 & Exportação para o Instalador",
            padding=8
        )
        top_frame.pack(fill="x", padx=10, pady=(5, 2))

        ttk.Label(top_frame, text="Pasta do CoD4:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(top_frame, textvariable=self.game_dir, width=48).grid(row=0, column=1, padx=5, pady=2)
        game_btn_frame = ttk.Frame(top_frame)
        game_btn_frame.grid(row=0, column=2, padx=5, pady=2, sticky="w")
        ttk.Button(game_btn_frame, text="Procurar...", command=self.browse_game_dir).pack(side="left", padx=(0, 2))
        ttk.Button(game_btn_frame, text="🔍 Detectar", command=self.auto_detect_game_dir).pack(side="left")

        # O OAT é sempre o da pasta OAT ao lado do Studio (cada Studio tem o seu): o campo é só para consulta
        ttk.Label(top_frame, text="Pasta do OAT (deste Studio):").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        ttk.Entry(top_frame, textvariable=self.oat_dir, width=48, state="readonly").grid(row=1, column=1, padx=5, pady=2)
        oat_btn_frame = ttk.Frame(top_frame)
        oat_btn_frame.grid(row=1, column=2, padx=5, pady=2, sticky="w")
        ttk.Button(oat_btn_frame, text="📂 Abrir Pasta", command=self.open_oat_folder).pack(side="left", padx=(0, 2))
        ttk.Button(oat_btn_frame, text="🔍 Verificar", command=self.auto_detect_oat_dir).pack(side="left")
        self.lbl_oat_status = ttk.Label(oat_btn_frame, text="", font=("Segoe UI", 9, "bold"))
        self.lbl_oat_status.pack(side="left", padx=(8, 0))

        top_btns = ttk.Frame(top_frame)
        top_btns.grid(row=0, column=3, rowspan=2, padx=10)

        ttk.Button(
            top_btns, text="🔄 Atualizar Lista .FF", command=self.refresh_ff_list
        ).grid(row=0, column=0, padx=3, pady=2, sticky="ew")
        ttk.Button(
            top_btns, text="📂 Abrir 'FF_Recompilados'", command=self.open_recompiled_folder
        ).grid(row=1, column=0, padx=3, pady=2, sticky="ew")

        ttk.Button(
            top_btns, text="🛠️ Compilar .FF Selecionado", command=self.compile_selected_ff_only
        ).grid(row=0, column=1, padx=3, pady=2, sticky="ew")
        ttk.Button(
            top_btns, text="🚀 Compilar Todos os .FF (Teste Local)", command=self.compile_all_translated_ffs
        ).grid(row=1, column=1, padx=3, pady=2, sticky="ew")

        ttk.Button(
            top_btns, text="📦 Exportar Pacote p/ Instalador (.DAT)", command=self.export_installer_payload
        ).grid(row=0, column=2, padx=6, pady=2, sticky="ew")
        ttk.Button(
            top_btns, text="🔨 Ir para Gerador de .EXE (Aba 3)", command=lambda: self.notebook.select(self.tab_exe)
        ).grid(row=1, column=2, padx=6, pady=2, sticky="ew")

        ttk.Button(
            top_btns, text="📊 Relatório da Campanha", command=self.show_campaign_report
        ).grid(row=0, column=3, padx=6, pady=2, sticky="ew")
        ttk.Button(
            top_btns, text="🔍 Auto-Detectar Tudo", command=self._auto_detect_all
        ).grid(row=1, column=3, padx=6, pady=2, sticky="ew")

        api_frame = ttk.LabelFrame(
            self.root,
            text="Motor de Tradução Automática (DeepL API / Google Tradutor)",
            padding=6
        )
        api_frame.pack(fill="x", padx=10, pady=2)

        ttk.Label(api_frame, text="Provedor de Tradução:", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(5, 4))
        self.api_combo = ttk.Combobox(
            api_frame,
            textvariable=self.api_provider_var,
            values=["DeepL API (PT-BR)", "Google Tradutor (Multi-Servidor)"],
            state="readonly",
            width=28
        )
        self.api_combo.pack(side="left", padx=4)
        self.api_combo.bind("<<ComboboxSelected>>", lambda e: self._save_config_and_memory())

        ttk.Separator(api_frame, orient="vertical").pack(side="left", fill="y", padx=10)

        ttk.Label(api_frame, text="DeepL API Key:").pack(side="left", padx=(2, 4))
        self.ent_deepl_key = ttk.Entry(api_frame, textvariable=self.deepl_key_var, width=42, show="*")
        self.ent_deepl_key.pack(side="left", padx=2)
        self.ent_deepl_key.bind("<FocusOut>", lambda e: self._save_config_and_memory())
        self.ent_deepl_key.bind("<Return>", lambda e: self.save_api_key_feedback())

        self.btn_toggle_key = ttk.Button(api_frame, text="👁 Mostrar", width=10, command=self.toggle_deepl_key_visibility)
        self.btn_toggle_key.pack(side="left", padx=2)

        ttk.Button(api_frame, text="💾 Salvar Key", command=self.save_api_key_feedback).pack(side="left", padx=2)
        ttk.Button(api_frame, text="📊 Ver Cota DeepL", command=self.check_deepl_usage).pack(side="left", padx=6)

        ttk.Checkbutton(
            api_frame, text="Usar glossário DeepL", variable=self.use_deepl_glossary_var,
            command=self._save_config_and_memory
        ).pack(side="left", padx=(6, 2))
        ttk.Button(api_frame, text="📝 Editar Glossário", command=self.open_deepl_glossary_file).pack(side="left", padx=2)

        self.lbl_api_status = ttk.Label(api_frame, text="", font=("Segoe UI", 9), foreground="#006600")
        self.lbl_api_status.pack(side="right", padx=8)

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=5)

        self.tab_str = ttk.Frame(self.notebook)
        self.tab_csv = ttk.Frame(self.notebook)
        self.tab_exe = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_str, text=" 📜 Aba 1: Arquivos .FF e Textos (.str) ")
        self.notebook.add(self.tab_csv, text=" 🎬 Aba 2: Legendas de Vídeos (video/subtitles.csv) ")
        self.notebook.add(self.tab_exe, text=" 📦 Aba 3: Construtor do Instalador ")

        self._build_tab_str()
        self._build_tab_csv()
        self._build_tab_exe()

        self.root.bind("<Control-s>", self._global_save_shortcut)
        self.root.bind("<Control-S>", self._global_save_shortcut)
        self.root.bind("<Control-h>", lambda e: (self.open_find_and_replace_dialog(), "break")[1])
        self.root.bind("<Control-H>", lambda e: (self.open_find_and_replace_dialog(), "break")[1])
        # Nas caixas de texto o Tk usa Ctrl+H como "apagar a letra anterior": o atalho apagava uma letra da
        # tradução antes de abrir o Localizar e Substituir. A ligação da classe roda antes e encerra o evento.
        for widget_class in ("Text", "Entry", "TEntry"):
            for seq in ("<Control-h>", "<Control-H>"):
                self.root.bind_class(widget_class, seq, lambda e: (self.open_find_and_replace_dialog(), "break")[1])
        self.root.bind("<Control-Shift-Z>", lambda e: (self.undo_last_bulk_action(), "break")[1])
        self.root.bind("<Control-Shift-z>", lambda e: (self.undo_last_bulk_action(), "break")[1])
        self.root.bind("<Control-Shift-B>", lambda e: (self.create_project_zip_backup(), "break")[1])
        self.root.bind("<Control-Shift-b>", lambda e: (self.create_project_zip_backup(), "break")[1])

    def _build_tab_str(self):
        main_paned = ttk.PanedWindow(self.tab_str, orient="horizontal")
        main_paned.pack(fill="both", expand=True, padx=4, pady=4)

        left_frame = ttk.LabelFrame(main_paned, text="1. Arquivos .FF do Jogo (Clique em ☑ para Marcar)", padding=6)
        main_paned.add(left_frame, weight=1)

        chk_bar = ttk.Frame(left_frame)
        chk_bar.pack(fill="x", pady=(0, 4))
        ttk.Button(chk_bar, text="☑ Todos", width=9, command=self.check_all_ffs).pack(side="left", padx=(0, 2))
        ttk.Button(chk_bar, text="☐ Limpar", width=9, command=self.uncheck_all_ffs).pack(side="left", padx=2)
        ttk.Button(
            chk_bar, text="☑ Marcar Shift", width=13, command=self.check_highlighted_ffs
        ).pack(side="left", padx=2)
        self.lbl_checked_count = ttk.Label(chk_bar, text="0 marcados", font=("Segoe UI", 8, "bold"), foreground="#004d99")
        self.lbl_checked_count.pack(side="right", padx=2)

        tree_ff_container = ttk.Frame(left_frame)
        tree_ff_container.pack(fill="both", expand=True)

        ff_cols = ("checked", "ff_name", "type_info", "size", "status")
        self.ff_tree = ttk.Treeview(tree_ff_container, columns=ff_cols, show="headings", selectmode="extended")
        self.ff_tree.heading("checked", text="☑")
        self.ff_tree.heading("ff_name", text="Arquivo .FF")
        self.ff_tree.heading("type_info", text="Conteúdo Compilado")
        self.ff_tree.heading("size", text="Tamanho")
        self.ff_tree.heading("status", text="Status")

        self.ff_tree.column("checked", width=34, anchor="center", stretch=False)
        self.ff_tree.column("ff_name", width=135, anchor="w")
        self.ff_tree.column("type_info", width=110, anchor="center")
        self.ff_tree.column("size", width=75, anchor="e")
        self.ff_tree.column("status", width=95, anchor="center")

        ff_scroll = ttk.Scrollbar(tree_ff_container, orient="vertical", command=self.ff_tree.yview)
        self.ff_tree.configure(yscrollcommand=ff_scroll.set)
        self.ff_tree.pack(side="left", fill="both", expand=True)
        ff_scroll.pack(side="right", fill="y")

        self.ff_tree.bind("<Button-1>", self.on_ff_tree_click)
        self.ff_tree.bind("<Double-1>", self.on_ff_tree_double_click)
        self.ff_tree.bind("<<TreeviewSelect>>", self.on_ff_tree_selection_change)

        left_btns = ttk.Frame(left_frame)
        left_btns.pack(fill="x", pady=(6, 0))

        self.lbl_compile_rule = ttk.Label(
            left_btns,
            text=f"ℹ️ Regra de Compilação:\n• {VIDEO_CSV_FF}.ff ➔ Compila .STR + video/subtitles.csv\n• Demais .ff ➔ Compilam SOMENTE .STR",
            font=("Segoe UI", 8, "bold"),
            foreground="#004d99",
            justify="left"
        )
        self.lbl_compile_rule.pack(fill="x", pady=(0, 4))

        ttk.Button(
            left_btns,
            text="1. 📂 Abrir / Descompactar .FF Selecionado",
            command=self.extract_or_open_selected_ff
        ).pack(fill="x", pady=2)

        self.btn_extract_batch = ttk.Button(
            left_btns,
            text="2. 📥 Extrair Textos dos .FF Marcados (Em Lote)",
            command=self.extract_checked_ffs_batch
        )
        self.btn_extract_batch.pack(fill="x", pady=2)

        ttk.Button(
            left_btns,
            text="3. 💾 Salvar Traduções no Banco JSON",
            command=lambda: self.save_translations_to_json(silent=False)
        ).pack(fill="x", pady=2)

        self.btn_compile_single = ttk.Button(
            left_btns,
            text="4. 🛠️ Compilar Somente Este .FF",
            command=self.compile_selected_ff_only
        )
        self.btn_compile_single.pack(fill="x", pady=2)

        ttk.Button(
            left_btns,
            text="5. 🚀 Compilar Todos os .FF Traduzidos",
            command=self.compile_all_translated_ffs
        ).pack(fill="x", pady=2)

        ttk.Button(
            left_btns,
            text="6. 📦 Exportar Pacote p/ Instalador (PT + Backup EN)",
            command=self.export_installer_payload
        ).pack(fill="x", pady=2)

        ttk.Button(
            left_btns,
            text="7. 📥 Portar Tradução Oficial do MW Remastered",
            command=self.import_mwr_translations
        ).pack(fill="x", pady=(4, 2))

        ttk.Separator(left_btns, orient="horizontal").pack(fill="x", pady=4)
        ttk.Button(
            left_btns,
            text="🛡️ Sanity Check (Verificar Integridade)",
            command=self.open_sanity_check_dialog
        ).pack(fill="x", pady=2)

        ttk.Button(
            left_btns,
            text="💾 Snapshot do Projeto (.ZIP)",
            command=self.create_project_zip_backup
        ).pack(fill="x", pady=2)

        ttk.Button(
            left_btns,
            text="📖 Glossário Militar CoD4",
            command=self.open_glossary_dialog
        ).pack(fill="x", pady=2)

        right_frame = ttk.Frame(main_paned)
        main_paned.add(right_frame, weight=3)

        filter_bar = ttk.LabelFrame(
            right_frame,
            text="2. Linhas de Texto Extraídas (.str) — Use Shift+Clique ou Ctrl+Clique para selecionar várias linhas",
            padding=6
        )
        filter_bar.pack(fill="x", pady=(0, 5))

        # Linha 1: .FF aberto + contagem (antes ficavam na linha dos botões e a contagem saía da janela
        # quando o nome do .FF era comprido). Linha 2: filtros e botões.
        info_row = ttk.Frame(filter_bar)
        info_row.pack(fill="x")
        controls = ttk.Frame(filter_bar)
        controls.pack(fill="x", pady=(4, 0))

        self.lbl_active_ff = ttk.Label(
            info_row, text="Nenhum .FF aberto", font=("Segoe UI", 9, "bold"), foreground="#004d99"
        )
        self.lbl_active_ff.pack(side="left", padx=(4, 8))

        self.lbl_progress = ttk.Label(info_row, text="0 / 0 (0.0%)", font=("Segoe UI", 9, "bold"))
        self.lbl_progress.pack(side="right", padx=4)

        ttk.Label(controls, text="Arquivo (.str):").pack(side="left", padx=2)
        self.str_filter_var = tk.StringVar(value="Todos")
        self.str_combo = ttk.Combobox(controls, textvariable=self.str_filter_var, state="readonly", width=18)
        self.str_combo["values"] = ["Todos"]
        self.str_combo.pack(side="left", padx=3)
        self.str_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_strings_table())

        ttk.Label(controls, text="Buscar:").pack(side="left", padx=(6, 2))
        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", self._on_search_str_changed)
        ttk.Entry(controls, textvariable=self.search_var, width=16).pack(side="left", padx=3)

        self.only_untrans_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            controls, text="Só não traduzidos", variable=self.only_untrans_var, command=self.refresh_strings_table
        ).pack(side="left", padx=4)

        self.only_tag_errors_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            controls, text="⚠️ Erros de Tags", variable=self.only_tag_errors_var, command=self.refresh_strings_table
        ).pack(side="left", padx=4)

        self.origin_filter_var = tk.StringVar(value=ORIGIN_FILTERS[0])
        self.origin_combo = ttk.Combobox(
            controls, textvariable=self.origin_filter_var, values=ORIGIN_FILTERS, state="readonly", width=22
        )
        self.origin_combo.pack(side="left", padx=3)
        self.origin_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_strings_table())

        self.btn_batch_sel = ttk.Button(
            controls, text="⚡ Traduzir Selecionadas (0)", command=self.start_selected_translation
        )
        self.btn_batch_sel.pack(side="left", padx=3)

        self.btn_batch = ttk.Button(
            controls, text="⚡ Traduzir Visíveis", command=self.start_batch_translation
        )
        self.btn_batch.pack(side="left", padx=3)

        self.btn_stop = ttk.Button(controls, text="⏹ Parar", command=self.stop_batch_translation, state="disabled")
        self.btn_stop.pack(side="left", padx=2)

        right_paned = ttk.PanedWindow(right_frame, orient="vertical")
        right_paned.pack(fill="both", expand=True)

        table_container = ttk.Frame(right_paned)
        right_paned.add(table_container, weight=3)

        cols = ("str_file", "ref", "en", "pt")
        self.tree = ttk.Treeview(table_container, columns=cols, show="headings", selectmode="extended")
        self.tree.heading("str_file", text="Arquivo (.str)")
        self.tree.heading("ref", text="ID (REFERENCE)")
        self.tree.heading("en", text="Texto Original (LANG_ENGLISH)")
        self.tree.heading("pt", text="Tradução (Português - BR)")

        self.tree.column("str_file", width=140, anchor="w")
        self.tree.column("ref", width=210, anchor="w")
        self.tree.column("en", width=320, anchor="w")
        self.tree.column("pt", width=320, anchor="w")

        str_scroll = ttk.Scrollbar(table_container, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=str_scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        str_scroll.pack(side="right", fill="y")

        # Cores por origem: verde = oficial MWR | laranja = automática | azul = manual | roxo = revisada | cinza = vazia
        self._configure_origin_tags(self.tree)
        self.tree.bind("<<TreeviewSelect>>", self.on_row_select)
        self.tree.bind("<Control-a>", self.select_all_rows_in_tree)
        self.tree.bind("<Control-A>", self.select_all_rows_in_tree)

        edit_frame = ttk.LabelFrame(right_paned, text="3. Editor de String Selecionada (.str)", padding=8)
        right_paned.add(edit_frame, weight=2)

        info_row = ttk.Frame(edit_frame)
        info_row.pack(fill="x", pady=(0, 4))
        self.lbl_ref_info = ttk.Label(
            info_row, text="Selecione uma ou mais linhas na tabela acima", font=("Consolas", 10, "bold")
        )
        self.lbl_ref_info.pack(side="left")
        self.lbl_origin_info = ttk.Label(info_row, text="", foreground="#4a4a4a", font=("Segoe UI", 9, "italic"))
        self.lbl_origin_info.pack(side="left", padx=(12, 0))
        self.lbl_tag_warn = ttk.Label(info_row, text="", foreground="#b30000", font=("Segoe UI", 9, "bold"))
        self.lbl_tag_warn.pack(side="right")
        self.lbl_glossary_hint = ttk.Label(info_row, text="", foreground="#1a5276", font=("Segoe UI", 9, "italic"))
        self.lbl_glossary_hint.pack(side="right", padx=(0, 10))

        boxes = ttk.Frame(edit_frame)
        boxes.pack(fill="both", expand=True)
        boxes.columnconfigure(0, weight=1)
        boxes.columnconfigure(1, weight=1)
        boxes.rowconfigure(1, weight=1)

        ttk.Label(boxes, text="Original (Inglês):").grid(row=0, column=0, sticky="w")
        ttk.Label(
            boxes, text="Tradução (PT-BR) — [Atualiza ao digitar | Ctrl+Enter salva no JSON e avança]:"
        ).grid(row=0, column=1, sticky="w", padx=(8, 0))

        self.txt_en = tk.Text(boxes, height=4, wrap="word", font=("Consolas", 10), state="disabled", bg="#f4f4f4")
        self.txt_en.grid(row=1, column=0, sticky="nsew", pady=4)
        self._setup_text_highlight_tags(self.txt_en)

        self.txt_pt = tk.Text(boxes, height=4, wrap="word", font=("Consolas", 10), undo=True)
        self.txt_pt.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=4)
        self._setup_text_highlight_tags(self.txt_pt)
        self.txt_pt.bind("<Control-Return>", self.save_row_and_next)
        self.txt_pt.bind("<KeyRelease>", self.on_pt_key_release)
        self.txt_pt.bind("<FocusOut>", lambda e: self._commit_current_row())
        self.txt_pt.bind("<Control-t>", lambda e: (self.auto_translate_current_row(), "break")[1])
        self.txt_pt.bind("<Control-T>", lambda e: (self.auto_translate_current_row(), "break")[1])
        self.txt_pt.bind("<Control-s>", lambda e: (self.save_translations_to_json(), "break")[1])
        self.txt_pt.bind("<Control-S>", lambda e: (self.save_translations_to_json(), "break")[1])
        self.txt_pt.bind("<Alt-Down>", lambda e: self._nav_str_row(1, e))
        self.txt_pt.bind("<Alt-Up>", lambda e: self._nav_str_row(-1, e))

        pt_case_frame = ttk.Frame(boxes)
        pt_case_frame.grid(row=2, column=1, sticky="e", padx=(8, 0), pady=(1, 2))
        ttk.Button(pt_case_frame, text="🔠 MAIÚSCULAS", command=self.convert_pt_to_uppercase).pack(side="right")
        ttk.Button(pt_case_frame, text="🔤 Primeira Maiúscula", command=self.convert_pt_to_titlecase).pack(side="right", padx=(0, 6))

        char_info_frame = ttk.Frame(edit_frame)
        char_info_frame.pack(fill="x", pady=(2, 4))
        self.lbl_char_count = ttk.Label(
            char_info_frame,
            text="📊 Total: 0 chars | 0 linha(s) | Maior linha: 0/75 chars",
            font=("Segoe UI", 9)
        )
        self.lbl_char_count.pack(side="left")

        self.btn_insert_glossary = ttk.Button(
            char_info_frame,
            text="➕ Inserir Termo",
            command=self.insert_detected_glossary_term,
            state="disabled"
        )
        self.btn_insert_glossary.pack(side="left", padx=(10, 0))

        ttk.Button(
            char_info_frame,
            text="↩️ Desfazer Ação em Lote (Ctrl+Shift+Z)",
            command=self.undo_last_bulk_action
        ).pack(side="right")

        ttk.Button(
            char_info_frame,
            text="🔍 Localizar & Substituir (Ctrl+H)",
            command=self.open_find_and_replace_dialog
        ).pack(side="right", padx=(0, 6))

        edit_btns = ttk.Frame(edit_frame)
        edit_btns.pack(fill="x", pady=(4, 0))
        ttk.Button(edit_btns, text="Copiar Inglês", command=self.copy_en_to_pt).pack(side="left", padx=(0, 6))
        ttk.Button(
            edit_btns, text="⚡ Auto-Traduzir Linha Atual", command=self.auto_translate_current_row
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            edit_btns, text="⚡ Auto-Traduzir Selecionadas (Shift/Ctrl)", command=self.start_selected_translation
        ).pack(side="left")
        ttk.Button(
            edit_btns, text="✔ Marcar Revisada", command=lambda: self.mark_selected_rows_reviewed(True)
        ).pack(side="left", padx=(12, 2))
        ttk.Button(
            edit_btns, text="✖ Desmarcar", command=lambda: self.mark_selected_rows_reviewed(False)
        ).pack(side="left", padx=2)
        ttk.Button(edit_btns, text="✅ Salvar Linha e Avançar (Ctrl+Enter)", command=self.save_row_and_next).pack(side="right")
        ttk.Button(
            edit_btns, text="💾 Salvar Agora no JSON", command=lambda: self.save_translations_to_json(silent=False)
        ).pack(side="right", padx=(0, 6))

    def _build_tab_csv(self):
        csv_main = ttk.Frame(self.tab_csv, padding=6)
        csv_main.pack(fill="both", expand=True)

        top_bar = ttk.LabelFrame(
            csv_main,
            text=f"Gerenciador Direto do 'video/subtitles.csv' (StringTable exclusiva do {VIDEO_CSV_FF}.ff)",
            padding=8
        )
        top_bar.pack(fill="x", pady=(0, 6))

        btn_row1 = ttk.Frame(top_bar)
        btn_row1.pack(fill="x", pady=(0, 6))

        ttk.Button(
            btn_row1,
            text=f"1. 🔄 Extrair subtitles.csv Puro do {VIDEO_CSV_FF}.ff do Jogo",
            command=self.extract_and_reload_csv_from_common
        ).pack(side="left", padx=(0, 4))

        ttk.Button(
            btn_row1,
            text="📂 Importar subtitles.csv do Disco...",
            command=self.browse_and_load_external_csv
        ).pack(side="left", padx=4)

        ttk.Button(
            btn_row1,
            text="🔗 Sincronizar Tudo com Banco JSON (VIDSUBTITLES_)",
            command=lambda: self.sync_csv_with_global_json(show_msg=True)
        ).pack(side="left", padx=4)

        ttk.Button(
            btn_row1,
            text="⚡ Auto-Traduzir Selecionadas / Faltantes (IA)",
            command=self.translate_csv_rows_batch
        ).pack(side="left", padx=4)

        ttk.Button(
            btn_row1,
            text=f"🛠️ Salvar CSV e Compilar {VIDEO_CSV_FF}.ff Agora (.STR + .CSV)",
            command=self.save_csv_and_compile_common_ff
        ).pack(side="right", padx=(4, 0))

        ttk.Button(
            btn_row1,
            text="💾 Salvar Tabela CSV",
            command=lambda: self.save_csv_translations(show_msg=True)
        ).pack(side="right", padx=4)

        filter_row = ttk.Frame(top_bar)
        filter_row.pack(fill="x")

        ttk.Label(filter_row, text="Filtrar por Vídeo (Map):").pack(side="left", padx=(0, 4))
        self.csv_movie_filter_var = tk.StringVar(value="Todos")
        self.csv_movie_combo = ttk.Combobox(filter_row, textvariable=self.csv_movie_filter_var, state="readonly", width=22)
        self.csv_movie_combo["values"] = ["Todos"]
        self.csv_movie_combo.pack(side="left", padx=(0, 10))
        self.csv_movie_combo.bind("<<ComboboxSelected>>", lambda e: self.refresh_csv_tree())

        ttk.Label(filter_row, text="Buscar Texto / ID:").pack(side="left", padx=(0, 4))
        self.csv_search_var = tk.StringVar()
        self.csv_search_var.trace_add("write", self._on_search_csv_changed)
        ttk.Entry(filter_row, textvariable=self.csv_search_var, width=24).pack(side="left", padx=(0, 10))

        self.csv_only_untrans_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filter_row,
            text="Apenas não traduzidas",
            variable=self.csv_only_untrans_var,
            command=self.refresh_csv_tree
        ).pack(side="left", padx=4)

        self.csv_only_tag_errors_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            filter_row,
            text="⚠️ Erros de Tags",
            variable=self.csv_only_tag_errors_var,
            command=self.refresh_csv_tree
        ).pack(side="left", padx=4)

        self.lbl_csv_status = ttk.Label(
            filter_row,
            text="0 / 0 linhas traduzidas",
            font=("Segoe UI", 9, "bold"),
            foreground="#004d99"
        )
        self.lbl_csv_status.pack(side="right", padx=4)

        csv_paned = ttk.PanedWindow(csv_main, orient="vertical")
        csv_paned.pack(fill="both", expand=True)

        csv_table_frame = ttk.Frame(csv_paned)
        csv_paned.add(csv_table_frame, weight=3)

        csv_cols = ("row_num", "movie", "time_range", "ref_id", "en", "pt")
        self.csv_tree = ttk.Treeview(csv_table_frame, columns=csv_cols, show="headings", selectmode="extended")
        self.csv_tree.heading("row_num", text="#")
        self.csv_tree.heading("movie", text="Vídeo (Bink)")
        self.csv_tree.heading("time_range", text="Tempo (s)")
        self.csv_tree.heading("ref_id", text=f"Chave Vinculada ({VIDEO_CSV_FF}.str)")
        self.csv_tree.heading("en", text="Fala Original no Vídeo (Inglês)")
        self.csv_tree.heading("pt", text="Tradução no Vídeo (Português - BR)")

        self.csv_tree.column("row_num", width=42, anchor="center", stretch=False)
        self.csv_tree.column("movie", width=145, anchor="w", stretch=False)
        self.csv_tree.column("time_range", width=95, anchor="center", stretch=False)
        self.csv_tree.column("ref_id", width=230, anchor="w", stretch=False)
        self.csv_tree.column("en", width=430, anchor="w")
        self.csv_tree.column("pt", width=430, anchor="w")

        csv_scroll = ttk.Scrollbar(csv_table_frame, orient="vertical", command=self.csv_tree.yview)
        self.csv_tree.configure(yscrollcommand=csv_scroll.set)
        self.csv_tree.pack(side="left", fill="both", expand=True)
        csv_scroll.pack(side="right", fill="y")

        self.csv_tree.bind("<<TreeviewSelect>>", self.on_csv_row_select)

        csv_edit_box = ttk.LabelFrame(csv_paned, text="Editor de Legenda de Vídeo (video/subtitles.csv)", padding=8)
        csv_paned.add(csv_edit_box, weight=2)

        csv_info_bar = ttk.Frame(csv_edit_box)
        csv_info_bar.pack(fill="x", pady=(0, 4))

        self.lbl_csv_row_info = ttk.Label(
            csv_info_bar,
            text="Selecione uma linha da tabela de vídeos acima para editar",
            font=("Consolas", 10, "bold")
        )
        self.lbl_csv_row_info.pack(side="left")

        self.lbl_csv_tag_warn = ttk.Label(csv_info_bar, text="", foreground="#b30000", font=("Segoe UI", 9, "bold"))
        self.lbl_csv_tag_warn.pack(side="right")
        self.lbl_csv_glossary_hint = ttk.Label(csv_info_bar, text="", foreground="#1a5276", font=("Segoe UI", 9, "italic"))
        self.lbl_csv_glossary_hint.pack(side="right", padx=(0, 10))

        csv_text_grid = ttk.Frame(csv_edit_box)
        csv_text_grid.pack(fill="both", expand=True)
        csv_text_grid.columnconfigure(0, weight=1)
        csv_text_grid.columnconfigure(1, weight=1)
        csv_text_grid.rowconfigure(1, weight=1)

        ttk.Label(csv_text_grid, text="Original no Vídeo (Inglês):").grid(row=0, column=0, sticky="w")
        ttk.Label(
            csv_text_grid,
            text="Tradução no Vídeo (PT-BR) — [Atualiza ao digitar | Ctrl+Enter salva na tabela + JSON e avança]:"
        ).grid(row=0, column=1, sticky="w", padx=(8, 0))

        self.txt_csv_en = tk.Text(csv_text_grid, height=4, wrap="word", font=("Consolas", 10), state="disabled", bg="#f4f4f4")
        self.txt_csv_en.grid(row=1, column=0, sticky="nsew", pady=4)
        self._setup_text_highlight_tags(self.txt_csv_en)

        self.txt_csv_pt = tk.Text(csv_text_grid, height=4, wrap="word", font=("Consolas", 10), undo=True)
        self.txt_csv_pt.grid(row=1, column=1, sticky="nsew", padx=(8, 0), pady=4)
        self._setup_text_highlight_tags(self.txt_csv_pt)
        self.txt_csv_pt.bind("<Control-Return>", self.save_csv_row_and_next)
        self.txt_csv_pt.bind("<KeyRelease>", self.on_csv_pt_key_release)
        self.txt_csv_pt.bind("<FocusOut>", lambda e: self._commit_current_csv_row())
        self.txt_csv_pt.bind("<Control-t>", lambda e: (self.auto_translate_current_csv_row(), "break")[1])
        self.txt_csv_pt.bind("<Control-T>", lambda e: (self.auto_translate_current_csv_row(), "break")[1])
        self.txt_csv_pt.bind("<Control-s>", lambda e: (self.save_csv_translations(), "break")[1])
        self.txt_csv_pt.bind("<Control-S>", lambda e: (self.save_csv_translations(), "break")[1])
        self.txt_csv_pt.bind("<Alt-Down>", lambda e: self._nav_csv_row(1, e))
        self.txt_csv_pt.bind("<Alt-Up>", lambda e: self._nav_csv_row(-1, e))

        csv_pt_case_frame = ttk.Frame(csv_text_grid)
        csv_pt_case_frame.grid(row=2, column=1, sticky="e", padx=(8, 0), pady=(1, 2))
        ttk.Button(csv_pt_case_frame, text="🔠 MAIÚSCULAS", command=self.convert_csv_pt_to_uppercase).pack(side="right")
        ttk.Button(csv_pt_case_frame, text="🔤 Primeira Maiúscula", command=self.convert_csv_pt_to_titlecase).pack(side="right", padx=(0, 6))

        csv_char_frame = ttk.Frame(csv_edit_box)
        csv_char_frame.pack(fill="x", pady=(2, 4))
        self.lbl_csv_char_count = ttk.Label(
            csv_char_frame,
            text="📊 Total: 0 chars | 0 linha(s) | Maior linha: 0/75 chars",
            font=("Segoe UI", 9)
        )
        self.lbl_csv_char_count.pack(side="left")

        ttk.Button(
            csv_char_frame,
            text="↩️ Desfazer Ação em Lote",
            command=self.undo_last_bulk_action
        ).pack(side="right")

        ttk.Button(
            csv_char_frame,
            text="🔍 Localizar & Substituir (Ctrl+H)",
            command=self.open_find_and_replace_dialog
        ).pack(side="right", padx=(0, 6))

        csv_edit_btns = ttk.Frame(csv_edit_box)
        csv_edit_btns.pack(fill="x", pady=(4, 0))

        ttk.Button(csv_edit_btns, text="Copiar Inglês", command=self.copy_csv_en_to_pt).pack(side="left", padx=(0, 6))
        ttk.Button(
            csv_edit_btns, text="⚡ Auto-Traduzir Linha Atual", command=self.auto_translate_current_csv_row
        ).pack(side="left", padx=(0, 6))
        ttk.Button(
            csv_edit_btns, text="✅ Salvar Linha de Vídeo e Avançar (Ctrl+Enter)", command=self.save_csv_row_and_next
        ).pack(side="right")

    def _build_tab_exe(self):
        exe_paned = ttk.PanedWindow(self.tab_exe, orient="horizontal")
        exe_paned.pack(fill="both", expand=True, padx=6, pady=6)

        left_col = ttk.Frame(exe_paned)
        exe_paned.add(left_col, weight=2)

        cfg_box = ttk.LabelFrame(
            left_col,
            text="1. Identidade Visual e Recursos do Instalador (Layout Clássico 520x380 px)",
            padding=10
        )
        cfg_box.pack(fill="x", pady=(0, 8))
        cfg_box.columnconfigure(1, weight=1)

        ttk.Label(cfg_box, text="Nome do .EXE Final:").grid(row=0, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(cfg_box, textvariable=self.inst_exe_name_var, width=42).grid(row=0, column=1, columnspan=2, sticky="ew", padx=4, pady=3)

        ttk.Label(cfg_box, text="Título da Janela:").grid(row=1, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(cfg_box, textvariable=self.inst_win_title_var, width=42).grid(row=1, column=1, columnspan=2, sticky="ew", padx=4, pady=3)

        ttk.Label(cfg_box, text="Cabeçalho Boas-Vindas:").grid(row=2, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(cfg_box, textvariable=self.inst_header_var, width=42).grid(row=2, column=1, columnspan=2, sticky="ew", padx=4, pady=3)

        ttk.Label(cfg_box, text="Versão / Autor:").grid(row=3, column=0, sticky="w", padx=4, pady=3)
        ver_auth_frame = ttk.Frame(cfg_box)
        ver_auth_frame.grid(row=3, column=1, columnspan=2, sticky="ew", padx=4, pady=3)
        ttk.Entry(ver_auth_frame, textvariable=self.inst_version_var, width=10).pack(side="left", padx=(0, 8))
        ttk.Label(ver_auth_frame, text="Autor:").pack(side="left", padx=(0, 4))
        ttk.Entry(ver_auth_frame, textvariable=self.inst_author_var, width=22).pack(side="left", fill="x", expand=True)

        ttk.Label(cfg_box, text="Discord (Texto / Link):").grid(row=4, column=0, sticky="w", padx=4, pady=3)
        disc_frame = ttk.Frame(cfg_box)
        disc_frame.grid(row=4, column=1, columnspan=2, sticky="ew", padx=4, pady=3)
        ttk.Entry(disc_frame, textvariable=self.inst_discord_lbl_var, width=18).pack(side="left", padx=(0, 6))
        ttk.Entry(disc_frame, textvariable=self.inst_discord_url_var, width=28).pack(side="left", fill="x", expand=True)

        ttk.Separator(cfg_box, orient="horizontal").grid(row=5, column=0, columnspan=3, sticky="ew", pady=6)

        ttk.Label(cfg_box, text="Pacote (.DAT):").grid(row=6, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(cfg_box, textvariable=self.inst_payload_path_var).grid(row=6, column=1, sticky="ew", padx=4, pady=3)
        ttk.Button(cfg_box, text="Procurar...", width=11, command=self._browse_inst_payload).grid(row=6, column=2, padx=4, pady=3)

        ttk.Label(cfg_box, text="Imagem Lateral (JPG/PNG):").grid(row=7, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(cfg_box, textvariable=self.inst_sidebar_img_var).grid(row=7, column=1, sticky="ew", padx=4, pady=3)
        ttk.Button(cfg_box, text="Procurar...", width=11, command=self._browse_inst_sidebar_img).grid(row=7, column=2, padx=4, pady=3)

        ttk.Label(cfg_box, text="Ícone do .EXE (.ICO):").grid(row=8, column=0, sticky="w", padx=4, pady=3)
        ttk.Entry(cfg_box, textvariable=self.inst_ico_path_var).grid(row=8, column=1, sticky="ew", padx=4, pady=3)
        ttk.Button(cfg_box, text="Procurar...", width=11, command=self._browse_inst_ico).grid(row=8, column=2, padx=4, pady=3)

        bottom_left = ttk.Frame(left_col)
        bottom_left.pack(fill="both", expand=True)

        preview_box = ttk.LabelFrame(bottom_left, text="Preview Lateral (168x325)", padding=6)
        preview_box.pack(side="left", fill="y", padx=(0, 8))

        self.inst_preview_canvas = tk.Canvas(
            preview_box, width=168, height=325, bg="#e8ece8", highlightthickness=1, highlightbackground="#cccccc"
        )
        self.inst_preview_canvas.pack()

        actions_box = ttk.LabelFrame(
            bottom_left,
            text="2. Ações de Empacotamento e Geração do Instalador (.EXE Multithread)",
            padding=10
        )
        actions_box.pack(side="left", fill="both", expand=True)

        info_txt = (
            "Fluxo Recomendado para Gerar o Instalador Final:\n\n"
            "1. Clique em 'Atualizar Pacote .DAT Agora' para embutir todos os\n"
            f"   arquivos .STR traduzidos + o video/subtitles.csv do {VIDEO_CSV_FF}.ff.\n"
            "2. Clique em 'Testar Instalador na Tela' se quiser inspecionar a\n"
            "   janela clássica 520x380 px antes de gerar o executável.\n"
            "3. Clique em 'Compilar Instalador Único (.EXE)' para empacotar\n"
            "   tudo com motor Multithread (até 6 núcleos) e limpeza automática!"
        )
        ttk.Label(actions_box, text=info_txt, font=("Segoe UI", 9), justify="left").pack(anchor="w", pady=(0, 12))

        ttk.Button(
            actions_box,
            text="🔄 1. Atualizar Pacote .DAT Agora (PT-BR + Backup EN + CSV)",
            command=self.export_installer_payload
        ).pack(fill="x", pady=4)

        ttk.Button(
            actions_box,
            text="👁️ 2. Testar Instalador na Tela (Abrir Assistente 520x380 px)",
            command=self.preview_standalone_installer_window
        ).pack(fill="x", pady=4)

        self.btn_build_exe = ttk.Button(
            actions_box,
            text="🔨 3. Compilar Instalador Único (.EXE) com PyInstaller",
            command=self.build_standalone_installer_exe
        )
        self.btn_build_exe.pack(fill="x", pady=6)

        folder_btns = ttk.Frame(actions_box)
        folder_btns.pack(fill="x", pady=(8, 0))
        ttk.Button(
            folder_btns, text="📂 Abrir Pasta 'dist' (.EXE Final)", command=self.open_dist_folder
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ttk.Button(
            folder_btns, text="📂 Abrir 'Pacote_Instalador'", command=self.open_installer_pkg_folder
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        right_col = ttk.LabelFrame(
            exe_paned,
            text="3. Console de Compilação do Instalador (PyInstaller & Verificação de Recursos)",
            padding=8
        )
        exe_paned.add(right_col, weight=3)

        self.txt_exe_log = tk.Text(
            right_col, font=("Consolas", 9), bg="#121417", fg="#7ed321", wrap="word"
        )
        exe_log_scroll = ttk.Scrollbar(right_col, orient="vertical", command=self.txt_exe_log.yview)
        self.txt_exe_log.configure(yscrollcommand=exe_log_scroll.set)
        self.txt_exe_log.pack(side="left", fill="both", expand=True)
        exe_log_scroll.pack(side="right", fill="y")
