# -*- coding: utf-8 -*-
"""Aba 1: lista de .FF, tabela de strings (.str), editor e tradução em lote."""
from studio_common import *  # noqa: F401,F403


# "Primeira Maiúscula": palavras que ficam minúsculas no MEIO da frase (só ganham maiúscula ao abrir uma frase)
# Ex.: "Outro Dia, a Mesma Merda" | "Ponto de Encontro" | "Fogo e Movimento"
TITLECASE_SMALL_WORDS = {
    # artigos
    "a", "o", "as", "os", "um", "uma", "uns", "umas",
    # preposições
    "de", "em", "por", "para", "pra", "com", "sem", "sob", "sobre", "entre", "até", "ante", "após", "desde", "contra",
    # contrações
    "da", "do", "das", "dos", "na", "no", "nas", "nos", "ao", "aos", "à", "às", "pela", "pelo", "pelas", "pelos",
    "num", "numa", "nuns", "numas", "dum", "duma", "duns", "dumas", "pro", "pros", "pras",
    # conjunções
    "e", "ou", "nem",
}


class StrEditorMixin:
    # =========================================================================
    # CONTROLES DE CHECKBOXES E SELEÇÃO DOS ARQUIVOS .FF (ABA 1)
    # =========================================================================
    def _update_checked_ff_counter(self):
        cnt = len(self.checked_ffs)
        self.lbl_checked_count.config(text=f"{cnt} marcado(s)")
        self.btn_extract_batch.config(text=f"2. 📥 Extrair Textos dos .FF Marcados ({cnt})")

    def on_ff_tree_selection_change(self, event=None):
        sel = self.ff_tree.selection()
        if not sel:
            self.btn_compile_single.config(text="4. 🛠️ Compilar Somente Este .FF")
            return
        if len(sel) == 1:
            ff_name = sel[0]
            if is_video_csv_ff(ff_name):
                self.btn_compile_single.config(text=f"4. 🛠️ Compilar {ff_name}.ff (.STR + .CSV)")
            else:
                self.btn_compile_single.config(text=f"4. 🛠️ Compilar {ff_name}.ff (Somente .STR)")
        else:
            has_common = any(is_video_csv_ff(x) for x in sel)
            suffix = f".STR + {VIDEO_CSV_FF} .CSV" if has_common else "Somente .STR"
            self.btn_compile_single.config(text=f"4. 🛠️ Compilar {len(sel)} .FF ({suffix})")

    def on_ff_tree_click(self, event):
        region = self.ff_tree.identify("region", event.x, event.y)
        if region != "cell":
            return
        col = self.ff_tree.identify_column(event.x)
        row_id = self.ff_tree.identify_row(event.y)
        if not row_id:
            return
        if col == "#1":
            if row_id in self.checked_ffs:
                self.checked_ffs.remove(row_id)
                new_mark = "☐"
            else:
                self.checked_ffs.add(row_id)
                new_mark = "☑"
            vals = list(self.ff_tree.item(row_id, "values"))
            vals[0] = new_mark
            self.ff_tree.item(row_id, values=vals)
            self._update_checked_ff_counter()
            return "break"

    def on_ff_tree_double_click(self, event):
        col = self.ff_tree.identify_column(event.x)
        if col != "#1":
            self.extract_or_open_selected_ff()

    def check_all_ffs(self):
        for iid in self.ff_tree.get_children():
            self.checked_ffs.add(iid)
            vals = list(self.ff_tree.item(iid, "values"))
            vals[0] = "☑"
            self.ff_tree.item(iid, values=vals)
        self._update_checked_ff_counter()

    def uncheck_all_ffs(self):
        self.checked_ffs.clear()
        for iid in self.ff_tree.get_children():
            vals = list(self.ff_tree.item(iid, "values"))
            vals[0] = "☐"
            self.ff_tree.item(iid, values=vals)
        self._update_checked_ff_counter()

    def check_highlighted_ffs(self):
        sel = self.ff_tree.selection()
        if not sel:
            messagebox.showinfo("Aviso", "Selecione um ou mais arquivos .FF na lista (usando Shift ou Ctrl) primeiro!")
            return
        for iid in sel:
            self.checked_ffs.add(iid)
            vals = list(self.ff_tree.item(iid, "values"))
            vals[0] = "☑"
            self.ff_tree.item(iid, values=vals)
        self._update_checked_ff_counter()

    def is_valid_sp_specops_ff(self, filename):
        """.FF da campanha do CoD4 (common/code_post_gfx/ui e as missões). O multiplayer não é traduzido: mapas
        (mp_*.ff, *_load.ff), *_mp.ff e os textos do MP (localized_*_mp.ff) ficam fora da lista."""
        return filename.lower().endswith(".ff") and is_singleplayer_ff(filename)

    def refresh_ff_list(self):
        self.ff_tree.delete(*self.ff_tree.get_children())
        game_path = self.game_dir.get().strip()
        zone_dir = game_zone_dir(game_path)
        if not os.path.isdir(zone_dir):
            self.checked_ffs.clear()
            self._update_checked_ff_counter()
            return

        valid_ff_names = set()
        for fname in sorted(os.listdir(zone_dir)):
            if not self.is_valid_sp_specops_ff(fname):
                continue
            ff_name = os.path.splitext(fname)[0]
            valid_ff_names.add(ff_name)
            game_ff = os.path.join(zone_dir, fname)

            size_b = os.path.getsize(game_ff)
            size_str = f"{size_b} B" if size_b < 1024 else f"{size_b / 1024.0:,.1f} KB"

            type_info = "⭐ .STR + .CSV" if is_video_csv_ff(ff_name) else "Somente .STR"

            recomp_ff = os.path.join(self.recompiled_dir, fname)
            cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
            if os.path.isfile(recomp_ff):
                status = "✅ Compilado"
            elif os.path.isdir(cache_ff_str_dir) and any(f.lower().endswith(".str") for f in os.listdir(cache_ff_str_dir)):
                status = "📂 Extraído"
            else:
                status = "Não extraído"

            chk_mark = "☑" if ff_name in self.checked_ffs else "☐"
            self.ff_tree.insert("", "end", iid=ff_name, values=(chk_mark, fname, type_info, size_str, status))

        self.checked_ffs.intersection_update(valid_ff_names)
        self._update_checked_ff_counter()

    def _parse_str_file_entries(self, full_path):
        """Lê um .str e devolve (ordem, entradas). O parse do disco é cacheado por (mtime, tamanho);
        o campo 'pt' é sempre montado na hora a partir do banco global."""
        try:
            st = os.stat(full_path)
            sig = (st.st_mtime_ns, st.st_size)
        except OSError:
            sig = None
        cache = getattr(self, "_str_parse_cache", None)
        lock = getattr(self, "_str_parse_cache_lock", None)
        cached = None
        if cache is not None and sig is not None and lock is not None:
            with lock:
                cached = cache.get(full_path)
            if cached and cached[0] != sig:
                cached = None
        if cached is None:
            order, en_map = self._parse_str_file_raw(full_path)
            if cache is not None and sig is not None and lock is not None:
                with lock:
                    cache[full_path] = (sig, order, en_map)
        else:
            _, order, en_map = cached
        entries = {
            ref_id: {"en": en_map[ref_id], "pt": self.global_translations.get(ref_id, "")}
            for ref_id in order
        }
        return list(order), entries

    def _parse_str_file_raw(self, full_path):
        content = None
        for enc in ("utf-8", "windows-1252"):
            try:
                with open(full_path, "r", encoding=enc) as f:
                    content = f.read()
                break
            except UnicodeDecodeError:
                continue
        if content is None:
            with open(full_path, "r", encoding="windows-1252", errors="replace") as f:
                content = f.read()

        pattern = re.compile(r'REFERENCE\s+([^\n\r]+)\r?\nLANG_ENGLISH\s+"((?:[^"\\]|\\.)*)"')
        en_map = {}
        order = []
        for ref_raw, text_raw in pattern.findall(content):
            ref_id = ref_raw.strip()
            en_text = text_raw.replace("\r\n", "\\n").replace("\n", "\\n")
            if ref_id not in en_map:
                en_map[ref_id] = en_text
                order.append(ref_id)
        return order, en_map

    def _load_strs_into_table(self, ff_name, str_folder):
        self._commit_current_row()
        self.current_ff_name = ff_name
        self.current_str_files = {}
        self.current_selection = None

        if os.path.isdir(str_folder):
            str_filenames = [f for f in sorted(os.listdir(str_folder)) if f.lower().endswith(".str")]

            def _read_one(fname):
                full_p = os.path.join(str_folder, fname)
                order, entries = self._parse_str_file_entries(full_p)
                return fname, full_p, order, entries

            with ThreadPoolExecutor(max_workers=min(8, max(1, len(str_filenames)))) as ex:
                for fname, full_p, order, entries in ex.map(_read_one, str_filenames):
                    self.current_str_files[fname] = {
                        "path": full_p,
                        "order": order,
                        "entries": entries
                    }

        mode_label = ".STR + video/subtitles.csv" if is_video_csv_ff(ff_name) else "Somente .STR"
        self.lbl_active_ff.config(
            text=f".FF Aberto: {ff_name}.ff [{mode_label}] ({len(self.current_str_files)} arquivo(s) .str)"
        )
        self.str_combo["values"] = ["Todos"] + sorted(self.current_str_files.keys())
        self.str_filter_var.set("Todos")
        self.refresh_strings_table()

        if not self.current_str_files:
            messagebox.showinfo(
                "Sem Arquivos .STR",
                f"O arquivo '{ff_name}.ff' foi descompactado, mas não possui arquivos .str com legendas."
            )

    # =========================================================================
    # PASSO 2: EDIÇÃO E TRADUÇÃO (.STR) COM GRAVAÇÃO EM TEMPO REAL DESTRAVADA
    # =========================================================================
    def select_all_rows_in_tree(self, event=None):
        all_items = self.tree.get_children()
        if all_items:
            self.tree.selection_set(all_items)
            self.on_row_select(None)
        return "break"

    def _update_str_progress_label(self):
        total_global = len(self.global_translations)
        total_words = sum(len(v.split()) for v in self.global_translations.values() if v)

        if not self.current_ff_name:
            self.lbl_progress.config(
                text=f"Total Global no JSON: {total_global:,} traduzidas ({total_words:,} palavras)"
            )
            return

        total = 0
        translated = 0
        for fname, info in self.current_str_files.items():
            for ref_id in info["order"]:
                total += 1
                if info["entries"][ref_id]["pt"].strip():
                    translated += 1
        pct = (translated / total * 100.0) if total > 0 else 0.0
        self.lbl_progress.config(
            text=(
                f"Neste .FF: {translated}/{total} ({pct:.1f}%)  |  "
                f"Total Global: {total_global:,} strings ({total_words:,} palavras)"
            )
        )

    def refresh_strings_table(self):
        prev_sel = self.current_selection
        self.tree.delete(*self.tree.get_children())
        self.btn_batch_sel.config(text="⚡ Traduzir Selecionadas (0)")
        if not self.current_ff_name:
            self._update_str_progress_label()
            return

        sel_str = self.str_filter_var.get()
        query = self.search_var.get().lower().strip()
        only_untrans = self.only_untrans_var.get()
        only_tag_errors = getattr(self, "only_tag_errors_var", None) and self.only_tag_errors_var.get()
        origin_filter = self.origin_filter_var.get() if self.origin_filter_var is not None else None

        if getattr(self, "_tree_load_job", None) is not None:
            try:
                self.root.after_cancel(self._tree_load_job)
            except Exception:
                pass
            self._tree_load_job = None

        matched_items = []
        for fname, info in sorted(self.current_str_files.items()):
            for ref_id in info["order"]:
                item = info["entries"][ref_id]

                if sel_str != "Todos" and fname != sel_str:
                    continue
                if only_untrans and item["pt"].strip():
                    continue
                if only_tag_errors and not self._has_tag_divergence(item["en"], item["pt"]):
                    continue
                if query and (query not in ref_id.lower() and query not in item["en"].lower() and query not in item["pt"].lower()):
                    continue
                if origin_filter and not self._origin_matches_filter(ref_id, origin_filter):
                    continue

                iid = f"{fname}||{ref_id}"
                matched_items.append((iid, fname, ref_id, item["en"], item["pt"]))

        # Virtualização inteligente em lotes de inserção rápida
        self._tree_pending_items = matched_items
        initial_chunk = min(len(matched_items), 350)
        for i in range(initial_chunk):
            iid, fn, ref, en_val, pt_val = matched_items[i]
            self.tree.insert("", "end", iid=iid, values=(fn, ref, en_val, pt_val), tags=self._row_tags(ref, pt_val))
        self._tree_inserted_upto = initial_chunk

        def _insert_rest_chunks(start_idx):
            if start_idx != self._tree_inserted_upto:
                return
            end_idx = min(start_idx + 400, len(matched_items))
            for i in range(start_idx, end_idx):
                iid, fn, ref, en_val, pt_val = matched_items[i]
                self.tree.insert("", "end", iid=iid, values=(fn, ref, en_val, pt_val), tags=self._row_tags(ref, pt_val))
            self._tree_inserted_upto = end_idx
            if end_idx < len(matched_items):
                self._tree_load_job = self.root.after(10, lambda: _insert_rest_chunks(end_idx))
            else:
                self._tree_load_job = None

        if len(matched_items) > initial_chunk:
            self._tree_load_job = self.root.after(10, lambda: _insert_rest_chunks(initial_chunk))

        self._update_str_progress_label()

        if prev_sel:
            prev_iid = f"{prev_sel[0]}||{prev_sel[1]}"
            if self.tree.exists(prev_iid):
                self.tree.selection_set(prev_iid)
                self.tree.focus(prev_iid)

    def _refresh_str_editor_from_data(self):
        """Recarrega a caixa PT-BR da aba .str com o valor atual da linha selecionada (sem marcar como edição)."""
        if not self.current_selection:
            return
        fname, ref_id = self.current_selection
        entry = self.current_str_files.get(fname, {}).get("entries", {}).get(ref_id)
        if entry is None:
            return
        self._loading_row_text = True
        try:
            self.txt_pt.delete("1.0", "end")
            self.txt_pt.insert("1.0", entry.get("pt", ""))
            self._apply_text_highlighting(self.txt_pt)
        finally:
            self._loading_row_text = False
        self._str_editor_baseline = self.txt_pt.get("1.0", "end-1c")
        self._update_char_counter(entry.get("pt", ""), self.lbl_char_count)
        self.validate_tags(entry.get("en", ""), entry.get("pt", ""))

    def _ensure_all_tree_rows_loaded(self):
        """Insere imediatamente as linhas que ainda aguardam o carregamento em lotes da tabela .str."""
        pending = getattr(self, "_tree_pending_items", None) or []
        upto = getattr(self, "_tree_inserted_upto", len(pending))
        if upto >= len(pending):
            return
        if self._tree_load_job is not None:
            try:
                self.root.after_cancel(self._tree_load_job)
            except Exception:
                pass
            self._tree_load_job = None
        for i in range(upto, len(pending)):
            iid, fn, ref, en_val, pt_val = pending[i]
            if not self.tree.exists(iid):
                self.tree.insert("", "end", iid=iid, values=(fn, ref, en_val, pt_val), tags=self._row_tags(ref, pt_val))
        self._tree_inserted_upto = len(pending)

    def on_row_select(self, event):
        sel = self.tree.selection()
        num_sel = len(sel)
        self.btn_batch_sel.config(text=f"⚡ Traduzir Selecionadas ({num_sel})")

        if not sel:
            return

        fname, ref_id = sel[0].split("||", 1)
        self.current_selection = (fname, ref_id)
        entry = self.current_str_files[fname]["entries"][ref_id]

        if num_sel == 1:
            self.lbl_ref_info.config(text=f"Arquivo: {fname}   |   REFERENCE: {ref_id}")
        else:
            self.lbl_ref_info.config(
                text=f"📌 {num_sel} linhas selecionadas (Exibindo 1ª: {ref_id}) — Clique em '⚡ Traduzir Selecionadas ({num_sel})'"
            )

        self.txt_en.config(state="normal")
        self.txt_en.delete("1.0", "end")
        self.txt_en.insert("1.0", entry["en"])
        self._apply_text_highlighting(self.txt_en)
        self.txt_en.config(state="disabled")

        self._loading_row_text = True
        try:
            self.txt_pt.delete("1.0", "end")
            self.txt_pt.insert("1.0", entry["pt"])
            self._apply_text_highlighting(self.txt_pt)
        finally:
            self._loading_row_text = False
        self._str_editor_baseline = self.txt_pt.get("1.0", "end-1c")

        if num_sel == 1:
            self.txt_pt.focus_set()
        self._update_origin_info_label(fname, ref_id)
        self.validate_tags(entry["en"], entry["pt"])
        self._update_glossary_hint(entry["en"], self.lbl_glossary_hint)
        self._update_char_counter(entry.get("pt", ""), self.lbl_char_count)

    def on_pt_key_release(self, event=None):
        if self._loading_row_text or not self.current_selection:
            return
        self._apply_text_highlighting(self.txt_pt)
        fname, ref_id = self.current_selection
        en_text = self.current_str_files[fname]["entries"][ref_id]["en"]
        curr_pt = self.txt_pt.get("1.0", "end-1c")
        self.validate_tags(en_text, curr_pt)
        self._update_char_counter(curr_pt, self.lbl_char_count)
        self._commit_current_row()
        self._mark_dirty(True)
        self._schedule_auto_save()

    def validate_tags(self, en_text, pt_text):
        tokens = re.findall(r'(\^\d|&&\d+|\[\{[^\}]+\}\]|%[sdiuf])', en_text)
        missing = [t for t in set(tokens) if t not in pt_text]
        warnings = []
        if pt_text.strip() and missing:
            warnings.append(f"Códigos ausentes: {', '.join(missing)}")
        bad_chars = cp1252_unsupported_chars(pt_text)
        if bad_chars:
            warnings.append(f"Caracteres que o jogo mostra como '?': {' '.join(bad_chars)}")
        extra_glyphs = [g for g in cr_button_glyphs(pt_text) if g not in en_text]
        if extra_glyphs:
            warnings.append(f"Ícone de botão do MWR inválido no CoD4 ({glyph_names(extra_glyphs)})")
        self.lbl_tag_warn.config(text=("Atenção! " + " | ".join(warnings)) if warnings else "")

    @staticmethod
    def _to_upper_smart(text: str) -> str:
        if not text:
            return ""
        token_pattern = re.compile(r'(\[\{[^\}]*\}\]|%[0-9\.\-\$]*[a-zA-Z]|&&[0-9]+|\^[0-9]|\\[nrt\"])')
        tokens = []
        def repl_token(m):
            tokens.append(m.group(0))
            return f"\x00{len(tokens)-1}\x00"

        masked = token_pattern.sub(repl_token, text)
        upper = masked.upper()
        for i, tok in enumerate(tokens):
            upper = upper.replace(f"\x00{i}\x00", tok)
        return upper

    @staticmethod
    def _to_title_smart(text: str) -> str:
        if not text:
            return ""
        token_pattern = re.compile(r'(\[\{[^\}]*\}\]|%[0-9\.\-\$]*[a-zA-Z]|&&[0-9]+|\^[0-9]|\\[nrt\"])')
        tokens = []
        def repl_token(m):
            tokens.append(m.group(0))
            # marcador de 1 caractere da \u00E1rea de uso privado: nunca \u00E9 confundido com letra ou d\u00EDgito
            return chr(0xE000 + len(tokens) - 1)

        masked = token_pattern.sub(repl_token, text)

        def starts_sentence(before):
            """True se a palavra abre uma frase: in\u00EDcio do texto, depois de . ! ? : \u2026 , de uma quebra de
            linha (\\n) ou do prefixo de quem fala (^2Price: ^7). Aspas/travess\u00E3o de abertura s\u00E3o ignorados."""
            rest = before
            while True:
                stripped = rest.rstrip()
                if stripped and 0xE000 <= ord(stripped[-1]) < 0xF000:
                    if tokens[ord(stripped[-1]) - 0xE000] == "\\n":
                        return True
                    rest = stripped[:-1]
                    continue
                if stripped and stripped[-1] in "\"'\u201C\u2018\u00AB(-\u2014":
                    rest = stripped[:-1]
                    continue
                return not stripped or stripped[-1] in ".!?:\u2026"

        def cap_word(m):
            w = m.group(0)
            if w.isdigit():
                return w
            if w.lower() in TITLECASE_SMALL_WORDS and not starts_sentence(m.string[:m.start()]):
                return w.lower()
            return w[0].upper() + w[1:].lower()

        titled = re.sub(r'[a-zA-Z\u00C0-\u00FF0-9]+', cap_word, masked)
        for i, tok in enumerate(tokens):
            titled = titled.replace(chr(0xE000 + i), tok)
        return titled

    def copy_en_to_pt(self):
        if self.current_selection:
            fname, ref_id = self.current_selection
            self._loading_row_text = True
            try:
                self.txt_pt.delete("1.0", "end")
                self.txt_pt.insert("1.0", self.current_str_files[fname]["entries"][ref_id]["en"])
                self._apply_text_highlighting(self.txt_pt)
            finally:
                self._loading_row_text = False
            self._commit_current_row()
            self._mark_dirty(True)

    def convert_pt_to_uppercase(self):
        sel_tree = self.tree.selection()
        if len(sel_tree) > 1:
            snapshot = {}
            for iid in sel_tree:
                fname, ref_id = iid.split("||", 1)
                snapshot[iid] = self.current_str_files[fname]["entries"][ref_id]["pt"]
            if snapshot:
                self._push_bulk_undo("MAIÚSCULAS em Lote (.str)", snapshot, is_csv=False)
            for iid in sel_tree:
                fname, ref_id = iid.split("||", 1)
                curr = self.current_str_files[fname]["entries"][ref_id]["pt"]
                if curr:
                    new_val = self._to_upper_smart(curr)
                    self.current_str_files[fname]["entries"][ref_id]["pt"] = new_val
                    self.global_translations[ref_id] = new_val
                    self.tree.item(iid, values=(fname, ref_id, self.current_str_files[fname]["entries"][ref_id]["en"], new_val, "Traduzido"))
            # Atualiza o editor SEM deixá-lo "sujo" (senão o próximo commit marcaria a linha como manual)
            self._refresh_str_editor_from_data()
            self._propagate_refs_to_csv(iid.split("||", 1)[1] for iid in sel_tree)
            self._mark_dirty(True)
            self._schedule_auto_save()
            return

        if not self.current_selection:
            return
        fname, ref_id = self.current_selection
        try:
            sel_ranges = self.txt_pt.tag_ranges("sel")
            if sel_ranges:
                sel_text = self.txt_pt.get("sel.first", "sel.last")
                new_text = self._to_upper_smart(sel_text)
                self.txt_pt.replace("sel.first", "sel.last", new_text)
            else:
                curr_text = self.txt_pt.get("1.0", "end-1c")
                if not curr_text.strip():
                    return
                new_text = self._to_upper_smart(curr_text)
                self._loading_row_text = True
                try:
                    self.txt_pt.delete("1.0", "end")
                    self.txt_pt.insert("1.0", new_text)
                finally:
                    self._loading_row_text = False
            self._apply_text_highlighting(self.txt_pt)
            en_text = self.current_str_files[fname]["entries"][ref_id]["en"]
            self.validate_tags(en_text, self.txt_pt.get("1.0", "end-1c"))
            self._commit_current_row()
            self._mark_dirty(True)
            self._schedule_auto_save()
        except Exception as e:
            print(f"Erro ao converter para maiúsculas: {e}")

    def convert_pt_to_titlecase(self):
        sel_tree = self.tree.selection()
        if len(sel_tree) > 1:
            snapshot = {}
            for iid in sel_tree:
                fname, ref_id = iid.split("||", 1)
                snapshot[iid] = self.current_str_files[fname]["entries"][ref_id]["pt"]
            if snapshot:
                self._push_bulk_undo("Primeira Maiúscula em Lote (.str)", snapshot, is_csv=False)
            for iid in sel_tree:
                fname, ref_id = iid.split("||", 1)
                curr = self.current_str_files[fname]["entries"][ref_id]["pt"]
                if curr:
                    new_val = self._to_title_smart(curr)
                    self.current_str_files[fname]["entries"][ref_id]["pt"] = new_val
                    self.global_translations[ref_id] = new_val
                    self.tree.item(iid, values=(fname, ref_id, self.current_str_files[fname]["entries"][ref_id]["en"], new_val, "Traduzido"))
            # Atualiza o editor SEM deixá-lo "sujo" (senão o próximo commit marcaria a linha como manual)
            self._refresh_str_editor_from_data()
            self._propagate_refs_to_csv(iid.split("||", 1)[1] for iid in sel_tree)
            self._mark_dirty(True)
            self._schedule_auto_save()
            return

        if not self.current_selection:
            return
        fname, ref_id = self.current_selection
        try:
            sel_ranges = self.txt_pt.tag_ranges("sel")
            if sel_ranges:
                sel_text = self.txt_pt.get("sel.first", "sel.last")
                new_text = self._to_title_smart(sel_text)
                self.txt_pt.replace("sel.first", "sel.last", new_text)
            else:
                curr_text = self.txt_pt.get("1.0", "end-1c")
                if not curr_text.strip():
                    return
                new_text = self._to_title_smart(curr_text)
                self._loading_row_text = True
                try:
                    self.txt_pt.delete("1.0", "end")
                    self.txt_pt.insert("1.0", new_text)
                finally:
                    self._loading_row_text = False
            self._apply_text_highlighting(self.txt_pt)
            en_text = self.current_str_files[fname]["entries"][ref_id]["en"]
            self.validate_tags(en_text, self.txt_pt.get("1.0", "end-1c"))
            self._commit_current_row()
            self._mark_dirty(True)
            self._schedule_auto_save()
        except Exception as e:
            print(f"Erro ao converter para primeira letra maiúscula: {e}")

    def _commit_current_row(self):
        if self._loading_row_text:
            return
        if not self.current_selection or not self.current_ff_name:
            return
        if len(self.tree.selection()) > 1:
            return
        fname, ref_id = self.current_selection
        if fname not in self.current_str_files or ref_id not in self.current_str_files[fname]["entries"]:
            return

        editor_raw = self.txt_pt.get("1.0", "end-1c")
        # Só grava se o usuário realmente alterou o texto do editor. Assim um editor desatualizado
        # (após lote, LQA, unificação, importação...) nunca sobrescreve valores mais novos.
        if editor_raw == getattr(self, "_str_editor_baseline", None):
            return
        self._str_editor_baseline = editor_raw

        # Grava exatamente o texto digitado pelo usuário, com sanitização de travessões Unicode para hífen ASCII
        raw_pt = editor_raw.replace("\r\n", "\\n").replace("\n", "\\n").strip()
        new_pt = self._normalize_dashes(raw_pt)
        self.current_str_files[fname]["entries"][ref_id]["pt"] = new_pt

        if new_pt:
            self.global_translations[ref_id] = new_pt
        elif ref_id in self.global_translations:
            del self.global_translations[ref_id]
        # Texto digitado/alterado pelo usuário passa a ser "Manual" (protegido contra sobrescrita automática)
        self._set_origin(ref_id, "manual")

        if ref_id.startswith("VIDSUBTITLES_"):
            clean_csv_pt = self._sanitize_csv_subtitle_text(new_pt) if new_pt else ""
            self.csv_custom_pt_map[ref_id] = clean_csv_pt
            for item in self.csv_rows_data:
                if item["ref_id"] == ref_id:
                    item["pt"] = clean_csv_pt
                    self.csv_custom_pt_map[item["row_key"]] = clean_csv_pt
                    if self.current_csv_index == item["idx"]:
                        self._refresh_csv_editor_from_data()

        iid = f"{fname}||{ref_id}"
        if self.tree.exists(iid):
            en_val = self.current_str_files[fname]["entries"][ref_id]["en"]
            self.tree.item(iid, values=(fname, ref_id, en_val, new_pt))
        self._reflect_ref_in_other_str_files(ref_id, new_pt, fname)
        self._retag_all_rows_for_ref(ref_id)
        self._update_origin_info_label(fname, ref_id)
        self.validate_tags(self.current_str_files[fname]["entries"][ref_id]["en"], new_pt)
        self._update_str_progress_label()

    def _reflect_ref_in_other_str_files(self, ref_id, value, skip_fname=None):
        """A mesma REFERENCE pode estar em mais de um .str do .FF aberto. O banco guarda uma tradução por
        chave: as outras linhas passam a mostrar o mesmo texto (antes ficavam com o antigo)."""
        for other, info in self.current_str_files.items():
            if other == skip_fname or ref_id not in info["entries"]:
                continue
            info["entries"][ref_id]["pt"] = value
            o_iid = f"{other}||{ref_id}"
            if self.tree.exists(o_iid):
                self.tree.item(o_iid, values=(other, ref_id, info["entries"][ref_id]["en"], value))

    def save_row_and_next(self, event=None):
        if not self.current_selection:
            return "break"
        fname, ref_id = self.current_selection
        self._commit_current_row()
        self._save_config_and_memory()

        iid = f"{fname}||{ref_id}"
        self._ensure_all_tree_rows_loaded()
        children = self.tree.get_children()
        next_iid = None
        if iid in children:
            idx = children.index(iid)
            if idx + 1 < len(children):
                next_iid = children[idx + 1]

        if self.only_untrans_var.get():
            self.refresh_strings_table()

        if next_iid and self.tree.exists(next_iid):
            self.tree.selection_set(next_iid)
            self.tree.focus(next_iid)
            self.tree.see(next_iid)
            self.on_row_select(None)
        return "break"

    def _nav_str_row(self, direction=1, event=None):
        self._ensure_all_tree_rows_loaded()
        children = self.tree.get_children()
        if not children:
            return "break"
        if not self.current_selection:
            target_iid = children[0]
        else:
            fname, ref_id = self.current_selection
            iid = f"{fname}||{ref_id}"
            if iid in children:
                idx = children.index(iid)
                new_idx = max(0, min(len(children) - 1, idx + direction))
                target_iid = children[new_idx]
            else:
                target_iid = children[0]
        self.tree.selection_set(target_iid)
        self.tree.focus(target_iid)
        self.tree.see(target_iid)
        self.on_row_select(None)
        return "break"

    def auto_translate_current_row(self):
        if not self.current_selection or getattr(self, "_translating_single_row", False):
            return
        fname, ref_id = self.current_selection
        en_text = self.current_str_files[fname]["entries"][ref_id]["en"]
        if not en_text.strip():
            return

        if self._is_protected(ref_id) and not messagebox.askyesno(
            "Linha Protegida",
            f"Esta linha está como '{self._origin_label(ref_id)}'.\n\nDeseja substituí-la por uma tradução automática?"
        ):
            return

        self._translating_single_row = True
        engine_name = "DeepL" if self._is_deepl_selected() else "Google"
        origin = self._engine_origin()
        ctx_lines = self._context_lines_for_refs(fname, [ref_id])
        self.lbl_tag_warn.config(text=f"⏳ Traduzindo via {engine_name}...")
        self.root.config(cursor="watch")

        def _worker():
            try:
                pt_text = self.translate_preserving_cod_tokens(en_text, context_lines=ctx_lines, ref_id=ref_id)
                if not pt_text or not pt_text.strip():
                    # Antes uma resposta vazia apagava a tradução que a linha já tinha
                    raise RuntimeError("O tradutor devolveu um texto vazio; a linha não foi alterada.")
                pt_text = self._post_clean_text(pt_text, ref_id=ref_id, apply_overrides=False)
                def _apply():
                    if self.current_selection != (fname, ref_id) or len(self.tree.selection()) > 1:
                        # O usuário já foi para outra linha: grava direto nos dados (antes era descartada)
                        self._apply_translation_to_ref(fname, ref_id, en_text, pt_text, origin)
                        self.lbl_tag_warn.config(text=f"✅ {ref_id} traduzida via {engine_name}.")
                        self.root.after(2500, lambda: self.lbl_tag_warn.config(text=""))
                    else:
                        self._loading_row_text = True
                        try:
                            self.txt_pt.delete("1.0", "end")
                            self.txt_pt.insert("1.0", pt_text)
                            self._apply_text_highlighting(self.txt_pt)
                        finally:
                            self._loading_row_text = False
                        self._commit_current_row()
                        # Origem: tradução automática (o commit acima teria marcado como manual)
                        self._set_origin(ref_id, origin)
                        self._retag_all_rows_for_ref(ref_id)
                        self._update_origin_info_label(fname, ref_id)
                        self._update_char_counter(pt_text, self.lbl_char_count)
                        self.validate_tags(en_text, pt_text)
                        iid = f"{fname}||{ref_id}"
                        if self.tree.exists(iid):
                            vals = list(self.tree.item(iid, "values"))
                            if len(vals) >= 4:
                                vals[3] = pt_text
                                self.tree.item(iid, values=vals)
                        self.lbl_tag_warn.config(text=f"✅ Traduzido com sucesso via {engine_name}!")
                        self.root.after(2500, lambda: self.lbl_tag_warn.config(text=""))
                    self._schedule_auto_save()
                self.root.after(0, _apply)
            except Exception as e:
                err_msg = str(e)
                def _err():
                    self.lbl_tag_warn.config(text=f"❌ Erro: {err_msg[:60]}")
                    messagebox.showerror("Erro na Tradução", f"Falha ao traduzir via {engine_name}:\n{err_msg}")
                self.root.after(0, _err)
            finally:
                self._translating_single_row = False
                self.root.after(0, lambda: self.root.config(cursor=""))

        threading.Thread(target=_worker, daemon=True).start()

    def _apply_translation_to_ref(self, fname, ref_id, en_text, pt_text, origin):
        """Grava uma tradução automática numa linha que NÃO está aberta no editor."""
        file_info = self.current_str_files.get(fname)
        if file_info and ref_id in file_info["entries"]:
            file_info["entries"][ref_id]["pt"] = pt_text
        self.global_translations[ref_id] = pt_text
        self._reflect_ref_in_other_str_files(ref_id, pt_text, fname)
        self._set_origin(ref_id, origin)
        self._retag_all_rows_for_ref(ref_id)
        iid = f"{fname}||{ref_id}"
        if self.tree.exists(iid):
            self.tree.item(iid, values=(fname, ref_id, en_text, pt_text))
        self._propagate_refs_to_csv([ref_id])
        if self.current_selection == (fname, ref_id):
            self._refresh_str_editor_from_data()
            self._update_origin_info_label(fname, ref_id)
        self._update_str_progress_label()
        self._mark_dirty(True)

    def _context_lines_for_refs(self, fname, ref_ids, radius=3, limit=24):
        """Falas vizinhas (inglês) das linhas a traduzir, na ordem do arquivo .str — contexto da cena."""
        info = self.current_str_files.get(fname)
        if not info:
            return []
        order = info["order"]
        pos = {r: i for i, r in enumerate(order)}
        idxs = set()
        for r in ref_ids:
            if r in pos:
                i = pos[r]
                idxs.update(range(max(0, i - radius), min(len(order), i + radius + 1)))
        lines = [info["entries"][order[i]]["en"] for i in sorted(idxs)]
        return lines[:limit]

    def start_selected_translation(self):
        if self.is_batch_translating or not self.current_ff_name:
            return

        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(
                "Nenhuma Linha Selecionada",
                "Selecione as linhas que deseja traduzir na tabela (segure Shift ou Ctrl para selecionar várias)!"
            )
            return

        self._save_config_and_memory()
        if self._is_deepl_selected() and not self.deepl_key_var.get().strip():
            messagebox.showwarning(
                "DeepL API Key Necessária",
                "Você selecionou o motor 'DeepL API (PT-BR)', mas ainda não inseriu a sua DeepL API Key na barra superior!"
            )
            return

        all_selected = []
        untranslated_selected = []
        for iid in sel:
            fname, ref_id = iid.split("||", 1)
            curr_pt_val = self.current_str_files[fname]["entries"][ref_id]["pt"]
            all_selected.append((iid, fname, ref_id))
            if not curr_pt_val.strip():
                untranslated_selected.append((iid, fname, ref_id))

        already_trans_count = len(all_selected) - len(untranslated_selected)
        to_translate = all_selected

        if already_trans_count > 0 and len(untranslated_selected) > 0:
            resp = messagebox.askyesnocancel(
                "Linhas Já Traduzidas na Seleção",
                f"Você selecionou {len(all_selected)} linha(s), sendo que {already_trans_count} já possui(em) tradução.\n\n"
                f"• Clique em SIM para traduzir TODAS as {len(all_selected)} selecionadas (sobrescrever).\n"
                f"• Clique em NÃO para traduzir apenas as {len(untranslated_selected)} em branco."
            )
            if resp is None:
                return
            to_translate = all_selected if resp else untranslated_selected
        elif already_trans_count > 0 and len(untranslated_selected) == 0:
            if not messagebox.askyesno(
                "Retraduzir Selecionadas?",
                f"Todas as {len(all_selected)} linha(s) selecionadas já estão traduzidas.\nDeseja retraduzi-las usando {self.api_provider_var.get()}?"
            ):
                return
            to_translate = all_selected
        else:
            if not messagebox.askyesno(
                "Traduzir Linhas Selecionadas",
                f"Traduzir as {len(to_translate)} linha(s) selecionadas usando {self.api_provider_var.get()}?"
            ):
                return

        # Linhas oficiais do MWR, manuais ou revisadas não são sobrescritas sem confirmação explícita
        protected = [t for t in to_translate if self._is_protected(t[2])]
        if protected:
            resp = messagebox.askyesnocancel(
                "Linhas Protegidas na Seleção",
                f"{len(protected)} das {len(to_translate)} linha(s) são traduções oficiais do MWR, manuais ou revisadas.\n\n"
                "• SIM: retraduzir também essas linhas (sobrescrever)\n"
                "• NÃO: pular as linhas protegidas"
            )
            if resp is None:
                return
            if not resp:
                prot_ids = {t[0] for t in protected}
                to_translate = [t for t in to_translate if t[0] not in prot_ids]
        if not to_translate:
            messagebox.showinfo("Nada a Traduzir", "Nenhuma linha restou para traduzir.")
            return

        snapshot = {iid: self.current_str_files[f]["entries"][r]["pt"] for iid, f, r in to_translate}
        self._push_bulk_undo("Auto-Tradução Selecionada", snapshot, is_csv=False)
        self._launch_batch_thread(to_translate)

    def start_batch_translation(self):
        if self.is_batch_translating or not self.current_ff_name:
            return

        self._save_config_and_memory()
        if self._is_deepl_selected() and not self.deepl_key_var.get().strip():
            messagebox.showwarning(
                "DeepL API Key Necessária",
                "Você selecionou o motor 'DeepL API (PT-BR)', mas ainda não inseriu a sua DeepL API Key na barra superior!"
            )
            return

        self._ensure_all_tree_rows_loaded()
        items_in_view = self.tree.get_children()
        to_translate = []
        for iid in items_in_view:
            fname, ref_id = iid.split("||", 1)
            if not self.current_str_files[fname]["entries"][ref_id]["pt"].strip():
                to_translate.append((iid, fname, ref_id))

        if not to_translate:
            messagebox.showinfo("Aviso", "Todas as linhas visíveis já estão traduzidas!")
            return

        provider_label = self.api_provider_var.get()
        if not messagebox.askyesno(
            "Auto-Traduzir Visíveis",
            f"Traduzir automaticamente todas as {len(to_translate)} linhas em branco visíveis de '{self.current_ff_name}.ff' "
            f"usando {provider_label}?"
        ):
            return

        # Como em "Traduzir Selecionadas": Ctrl+Shift+Z desfaz o lote (antes não havia como voltar)
        self._push_bulk_undo(
            "Auto-Tradução Visíveis",
            {iid: self.current_str_files[f]["entries"][r]["pt"] for iid, f, r in to_translate}, is_csv=False)
        self._launch_batch_thread(to_translate)

    def _build_batch_plan(self, items):
        """Captura, na thread principal, o inglês e o contexto de cada bloco do lote.

        Assim a thread do lote não depende do .FF aberto: se o usuário abrir outro .FF no meio do lote,
        a tradução continua (antes dava KeyError, o lote morria em silêncio e os botões ficavam travados)."""
        use_deepl = self._is_deepl_selected()
        batch_size = 12 if use_deepl else 10
        chunks = []
        for start_idx in range(0, len(items), batch_size):
            sub_items = items[start_idx:start_idx + batch_size]
            en_list = [self.current_str_files[f]["entries"][r]["en"] for (_, f, r) in sub_items]
            first_file = sub_items[0][1]
            ctx_lines = self._context_lines_for_refs(
                first_file, [r for (_, f, r) in sub_items if f == first_file], radius=2)
            chunks.append((start_idx, sub_items, en_list, ctx_lines))
        return {"chunks": chunks, "delay": 0.25 if use_deepl else 0.8}

    def _launch_batch_thread(self, to_translate):
        plan = self._build_batch_plan(to_translate)
        self._batch_origin = self._engine_origin()
        self.is_batch_translating = True
        self.stop_batch_flag = False
        self.btn_batch.config(state="disabled")
        self.btn_batch_sel.config(state="disabled")
        self.btn_stop.config(state="normal")
        threading.Thread(target=self._batch_worker, args=(to_translate, plan), daemon=True).start()

    def stop_batch_translation(self):
        if self.is_batch_translating:
            self.stop_batch_flag = True

    def _batch_worker(self, items, plan=None):
        total = len(items)
        state = {"done": 0, "error": None}
        try:
            self._run_batch_chunks(items, plan or self._build_batch_plan(items), state)
        except Exception:
            # Qualquer falha inesperada encerra o lote com aviso (nunca deixa os botões travados)
            logging.error("Falha na tradução em lote:\n" + traceback.format_exc())
            state["error"] = traceback.format_exc().strip().splitlines()[-1]
        finally:
            self.root.after(0, self._finish_batch, state["done"], total, state["error"])

    def _run_batch_chunks(self, items, plan, state):
        total = len(items)
        delay_sec = plan["delay"]
        items_since_disk_save = 0

        for start_idx, sub_items, en_list, ctx_lines in plan["chunks"]:
            if self.stop_batch_flag:
                break

            pt_list = None
            max_retries = 2
            for attempt in range(max_retries + 1):
                if self.stop_batch_flag:
                    break
                try:
                    pt_list = self.translate_batch_chunk_preserving_tokens(
                        en_list, context_lines=ctx_lines, ref_ids=[r for (_, _f, r) in sub_items])
                    break
                except Exception as err:
                    err_msg = str(err)
                    if "403" in err_msg or "456" in err_msg or "vazia" in err_msg:
                        self.root.after(0, lambda m=err_msg: self.lbl_tag_warn.config(text=f"Aviso API: {m[:75]}"))
                        self.stop_batch_flag = True
                        break
                    if attempt < max_retries:
                        self.root.after(
                            0,
                            lambda a=attempt+1, m=err_msg: self.lbl_tag_warn.config(
                                text=f"Oscilação de rede ({m[:40]}). Tentativa {a}/{max_retries} em 2s..."
                            )
                        )
                        time.sleep(2.0)
                    else:
                        self.root.after(0, lambda m=err_msg: self.lbl_tag_warn.config(text=f"Aviso API: {m[:75]}"))

            if pt_list is None and not self.stop_batch_flag:
                pt_list = []
                for single_en, (_, _f, single_ref) in zip(en_list, sub_items):
                    if self.stop_batch_flag:
                        break
                    try:
                        single_res = self.translate_batch_chunk_preserving_tokens(
                            [single_en], context_lines=ctx_lines, ref_ids=[single_ref])
                        pt_list.append(single_res[0] if single_res else None)
                    except Exception:
                        # Falhou: deixa a linha SEM tradução (antes o inglês era gravado como se fosse a tradução)
                        pt_list.append(None)

            if pt_list is not None and len(pt_list) == len(sub_items):
                for offset, (iid, fname, ref_id) in enumerate(sub_items):
                    if not pt_list[offset] or not str(pt_list[offset]).strip():
                        continue  # tradução falhou: a linha continua em branco
                    pt_text = self._post_clean_text(pt_list[offset], ref_id=ref_id, apply_overrides=False)
                    en_text = en_list[offset]
                    state["done"] += 1
                    items_since_disk_save += 1
                    curr_num = start_idx + offset + 1
                    # Toda alteração de dados/UI acontece na thread principal do Tk
                    self.root.after(0, self._update_batch_row, iid, fname, ref_id, en_text, pt_text, curr_num, total)

                if items_since_disk_save >= 50:
                    # commit=False: o editor pode exibir o texto antigo da linha selecionada
                    self.root.after(0, lambda: self._save_config_and_memory(commit=False))
                    items_since_disk_save = 0
            elif self.stop_batch_flag:
                break

            time.sleep(delay_sec)

    def _update_batch_row(self, iid, fname, ref_id, en_text, pt_text, idx, total):
        file_info = self.current_str_files.get(fname)
        if file_info and ref_id in file_info["entries"]:
            file_info["entries"][ref_id]["pt"] = pt_text
        self.global_translations[ref_id] = pt_text
        self._reflect_ref_in_other_str_files(ref_id, pt_text, fname)
        self._set_origin(ref_id, getattr(self, "_batch_origin", None) or self._engine_origin())
        self._retag_all_rows_for_ref(ref_id)
        if ref_id.startswith("VIDSUBTITLES_"):
            clean_csv_pt = self._sanitize_csv_subtitle_text(pt_text)
            self.csv_custom_pt_map[ref_id] = clean_csv_pt
            for item in self.csv_rows_data:
                if item["ref_id"] == ref_id:
                    item["pt"] = clean_csv_pt
                    self.csv_custom_pt_map[item["row_key"]] = clean_csv_pt
                    if self.current_csv_index == item["idx"]:
                        self._refresh_csv_editor_from_data()
        # Se a linha traduzida é a que está aberta no editor, atualiza a caixa PT-BR
        if self.current_selection == (fname, ref_id):
            self._loading_row_text = True
            try:
                self.txt_pt.delete("1.0", "end")
                self.txt_pt.insert("1.0", pt_text)
                self._apply_text_highlighting(self.txt_pt)
            finally:
                self._loading_row_text = False
            self._update_char_counter(pt_text, self.lbl_char_count)
            self.validate_tags(en_text, pt_text)
            self._update_origin_info_label(fname, ref_id)
        self._mark_dirty(True)
        if self.tree.exists(iid):
            self.tree.item(iid, values=(fname, ref_id, en_text, pt_text))
            self.tree.see(iid)
        engine_short = "DeepL" if self._is_deepl_selected() else "Google"
        self.lbl_tag_warn.config(text=f"Traduzindo via {engine_short}: {idx}/{total} ({ref_id})...")

    def _finish_batch(self, done, total, error=None):
        self.is_batch_translating = False
        self.btn_batch.config(state="normal")
        self.btn_batch_sel.config(state="normal")
        self.btn_stop.config(state="disabled")
        self.lbl_tag_warn.config(text="")
        saved_ok = self._save_config_and_memory(commit=False)
        self.refresh_strings_table()
        self.sync_csv_with_global_json(show_msg=False)
        if error:
            messagebox.showerror(
                "Erro na Tradução em Lote",
                f"O lote foi interrompido por um erro depois de traduzir {done} de {total} linhas.\n\n{error}\n\n"
                + ("As linhas já traduzidas foram salvas." if saved_ok else "ATENÇÃO: o banco JSON não pôde ser salvo.")
            )
        elif saved_ok:
            messagebox.showinfo("Concluído", f"Traduzidas {done} de {total} linhas e salvas no banco JSON!")
        else:
            messagebox.showerror(
                "Erro ao Salvar",
                f"Traduzidas {done} de {total} linhas, mas o banco JSON NÃO pôde ser gravado no disco:\n"
                f"{getattr(self, '_last_save_error', '')}\n\nAs traduções continuam na memória; tente salvar novamente."
            )
