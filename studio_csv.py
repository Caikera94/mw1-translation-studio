# -*- coding: utf-8 -*-
"""Aba 2: legendas de vídeo (video/subtitles.csv).

No CoD4 a tabela fica no code_post_gfx.ff (VIDEO_CSV_FF), e as falas têm chaves VIDSUBTITLES_* no
code_post_gfx.str: cada linha do CSV é ligada à sua chave pelo texto em inglês."""
from studio_common import *  # noqa: F401,F403


class CsvMixin:
    # =========================================================================
    # LÓGICA DA ABA 2: CARREGAMENTO, HIGIENIZAÇÃO E CONSTRUÇÃO DO CSV
    # =========================================================================
    @staticmethod
    def _normalize_en_key(text):
        cleaned = text.replace("\\n", " ").replace("\r", " ").replace("\n", " ").replace('\\"', '"')
        cleaned = cleaned.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
        return re.sub(r'\s+', ' ', cleaned).strip().lower()

    @staticmethod
    def _sanitize_csv_subtitle_text(raw_text):
        if not raw_text:
            return ""
        txt = normalize_dashes(raw_text)
        txt = (
            txt
            .replace("“", '"')
            .replace("”", '"')
            .replace("‘", "'")
            .replace("’", "'")
            .replace('\\"', '"')
        )
        txt = re.sub(r'\s*\|\s*\|\s*', r'\\n\\n', txt)
        txt = re.sub(r'\s{2,}\|\s{2,}', r'\\n\\n', txt)

        m = re.match(r'^(\^\d[^:\n]{1,35}:\s*\^\d\s*)"+(.*?)"+\s*$', txt, flags=re.DOTALL)
        if m:
            txt = f"{m.group(1)}{m.group(2).strip()}"
        else:
            if txt.endswith('"') and txt.count('"') == 1:
                txt = txt[:-1].rstrip()
            elif txt.endswith('""') and not txt.startswith('"'):
                txt = txt.rstrip('"').rstrip()

        return normalize_dashes(txt.strip())

    def _rebuild_vidsubtitles_lookup_from_common_str(self):
        self.vidsubtitles_en_to_ref.clear()
        self.vidsubtitles_ref_to_en.clear()

        ff = VIDEO_CSV_FF
        candidates_common_str = [
            os.path.join(self.extracted_str_dir, ff, f"{ff}.str"),
            os.path.join(self.base_dir, f"{ff}.str"),
        ]
        oat_path = self.oat_dir.get().strip()
        if oat_path:
            candidates_common_str.extend([
                os.path.join(oat_path, "zone_raw", ff, "english", "localizedstrings", f"{ff}.str"),
                os.path.join(oat_path, "zone_dump", OAT_GAME_DIRNAME, ff, "english", "localizedstrings", f"{ff}.str"),
                os.path.join(oat_path, "zone_dump", "zone_raw", ff, "english", "localizedstrings", f"{ff}.str"),
            ])

        for cand in candidates_common_str:
            if os.path.isfile(cand):
                order, entries = self._parse_str_file_entries(cand)
                for ref_id in order:
                    if ref_id.startswith("VIDSUBTITLES_"):
                        en_val = entries[ref_id]["en"]
                        self.vidsubtitles_ref_to_en[ref_id] = en_val
                        self.vidsubtitles_en_to_ref[self._normalize_en_key(en_val)] = ref_id
                if self.vidsubtitles_en_to_ref:
                    break

    def _find_original_subtitles_csv_path(self):
        """O subtitles.csv ORIGINAL (em inglês). A cópia de 'translation/exported/video' vem primeiro: ela é
        gravada na extração do .FF e nunca é traduzida. A de 'OAT/zone_raw/<ff>/video' fica por último porque o
        Studio grava ali o CSV TRADUZIDO ao salvar; antes ela vinha na frente e, ao reabrir o Studio, o português
        era carregado como se fosse o inglês (e as legendas perdiam a ligação com as chaves VIDSUBTITLES_)."""
        oat_path = self.oat_dir.get().strip()
        candidates = [os.path.join(self.extracted_video_dir, "subtitles.csv")]
        if oat_path:
            candidates.extend([
                os.path.join(oat_path, "zone_dump", OAT_GAME_DIRNAME, VIDEO_CSV_FF, "video", "subtitles.csv"),
                os.path.join(oat_path, "zone_dump", "zone_raw", VIDEO_CSV_FF, "video", "subtitles.csv"),
            ])
        candidates.append(os.path.join(self.base_dir, "subtitles.csv"))
        if oat_path:
            candidates.append(os.path.join(oat_path, "zone_raw", VIDEO_CSV_FF, "video", "subtitles.csv"))
        for p in candidates:
            if p and os.path.isfile(p) and os.path.getsize(p) > 200:
                return p
        return None

    def _init_video_subtitles_tab(self):
        self._rebuild_vidsubtitles_lookup_from_common_str()
        csv_path = self._find_original_subtitles_csv_path()
        if csv_path:
            self._load_csv_file_into_memory(csv_path)

    def _load_csv_file_into_memory(self, csv_path):
        self._rebuild_vidsubtitles_lookup_from_common_str()

        backup_orig_csv = os.path.join(self.extracted_video_dir, "subtitles.csv")
        if not os.path.isfile(backup_orig_csv):
            try:
                shutil.copy2(csv_path, backup_orig_csv)
            except Exception:
                pass

        raw_text = None
        # UTF-8 (estrito) primeiro: um arquivo windows-1252 com acentos falha aqui e cai no fallback,
        # enquanto o contrário (ler UTF-8 como 1252) "funciona" e gera texto embaralhado (AÃ§Ã£o).
        for enc in ("utf-8-sig", "windows-1252"):
            try:
                with open(csv_path, "r", encoding=enc) as f:
                    raw_text = f.read()
                break
            except UnicodeDecodeError:
                continue
        if raw_text is None:
            with open(csv_path, "r", encoding="windows-1252", errors="replace") as f:
                raw_text = f.read()

        reader = csv.reader(io.StringIO(raw_text))
        parsed_rows = list(reader)

        # A tabela será reconstruída: a linha que estava aberta no editor deixa de ser válida
        self.current_csv_index = None
        self._csv_editor_baseline = None
        self.csv_rows_data = []
        # Ações de "desfazer" dos vídeos guardam a POSIÇÃO das legendas; com a tabela nova elas
        # restaurariam textos nas linhas erradas, então saem do histórico
        self._bulk_undo_stack = [
            entry for entry in getattr(self, "_bulk_undo_stack", [])
            if not any(isinstance(k, int) for k in entry.get("changes", {}))
        ]
        movies_set = set()

        for idx, row in enumerate(parsed_rows):
            if len(row) < 4:
                continue
            movie_name, t_start, t_end, cell_text = row[0].strip(), row[1].strip(), row[2].strip(), row[3]
            if not movie_name:
                continue
            movies_set.add(movie_name)

            en_display = self._sanitize_csv_subtitle_text(cell_text.replace("\r\n", "\n").replace("\n", "\\n"))
            norm_key = self._normalize_en_key(en_display)
            ref_id = self.vidsubtitles_en_to_ref.get(norm_key, f"CSV_ROW_{idx+1:03d}")

            if ref_id in self.vidsubtitles_ref_to_en:
                orig_en = self._sanitize_csv_subtitle_text(self.vidsubtitles_ref_to_en[ref_id])
            else:
                orig_en = en_display

            row_key = f"{movie_name}|{t_start}|{t_end}"
            if ref_id.startswith("VIDSUBTITLES_") and self.global_translations.get(ref_id, "").strip():
                # O banco global é a fonte da verdade das falas VIDSUBTITLES_ (é ele que vai para o code_post_gfx.str);
                # o mapa por legenda podia ter um texto antigo e desfazer edições feitas na aba .str
                pt_val = self.global_translations[ref_id].strip()
            else:
                pt_val = (
                    self.csv_custom_pt_map.get(row_key, "")
                    or self.csv_custom_pt_map.get(ref_id, "")
                    or self.global_translations.get(ref_id, "")
                ).strip()

            # Legenda sem chave VIDSUBTITLES_ (no CoD4: as 13 do cod_intro) e sem tradução fica VAZIA. Antes recebia o
            # próprio inglês: a aba mostrava 100% traduzido e o filtro "só não traduzidas" escondia essas linhas.
            # Vazia, a compilação usa o inglês do mesmo jeito (_build_subtitles_csv_bytes).
            if pt_val:
                pt_val = self._sanitize_csv_subtitle_text(pt_val)
                if ref_id.startswith("VIDSUBTITLES_"):
                    self.global_translations[ref_id] = pt_val

            self.csv_rows_data.append({
                "idx": len(self.csv_rows_data),
                "row_key": row_key,
                "movie": movie_name,
                "start": t_start,
                "end": t_end,
                "ref_id": ref_id,
                "en": orig_en,
                "pt": pt_val
            })

        self.csv_movie_combo["values"] = ["Todos"] + sorted(movies_set)
        self.csv_movie_filter_var.set("Todos")
        self.refresh_csv_tree()

    def _update_csv_status_label(self):
        total = len(self.csv_rows_data)
        translated = sum(1 for item in self.csv_rows_data if item["pt"].strip())
        pct = (translated / total * 100.0) if total > 0 else 0.0
        csv_words = sum(len(item["pt"].split()) for item in self.csv_rows_data if item["pt"].strip())
        self.lbl_csv_status.config(
            text=f"Vídeos Traduzidos: {translated} / {total} ({pct:.1f}%)  |  Palavras: {csv_words:,}"
        )

    def refresh_csv_tree(self):
        self.csv_tree.delete(*self.csv_tree.get_children())
        movie_filter = self.csv_movie_filter_var.get()
        query = self.csv_search_var.get().lower().strip()
        only_untrans = self.csv_only_untrans_var.get()
        only_tag_errors = getattr(self, "csv_only_tag_errors_var", None) and self.csv_only_tag_errors_var.get()

        for item in self.csv_rows_data:
            if movie_filter != "Todos" and item["movie"] != movie_filter:
                continue
            if only_untrans and item["pt"].strip():
                continue
            if only_tag_errors and not self._has_tag_divergence(item["en"], item["pt"]):
                continue
            if query and (
                query not in item["movie"].lower()
                and query not in item["ref_id"].lower()
                and query not in item["en"].lower()
                and query not in item["pt"].lower()
            ):
                continue

            time_str = f"{item['start']} ➔ {item['end']}"
            self.csv_tree.insert(
                "",
                "end",
                iid=str(item["idx"]),
                values=(item["idx"] + 1, item["movie"], time_str, item["ref_id"], item["en"], item["pt"])
            )

        self._update_csv_status_label()

    def on_csv_row_select(self, event=None):
        sel = self.csv_tree.selection()
        if not sel:
            return
        idx = int(sel[0])
        if idx < 0 or idx >= len(self.csv_rows_data):
            return

        self.current_csv_index = idx
        item = self.csv_rows_data[idx]

        self.lbl_csv_row_info.config(
            text=f"Linha #{idx+1}  |  Vídeo: {item['movie']} ({item['start']}s - {item['end']}s)  |  Chave: {item['ref_id']}"
        )

        self.txt_csv_en.config(state="normal")
        self.txt_csv_en.delete("1.0", "end")
        self.txt_csv_en.insert("1.0", item["en"])
        self._apply_text_highlighting(self.txt_csv_en)
        self.txt_csv_en.config(state="disabled")

        self._loading_csv_row_text = True
        try:
            self.txt_csv_pt.delete("1.0", "end")
            self.txt_csv_pt.insert("1.0", item["pt"])
            self._apply_text_highlighting(self.txt_csv_pt)
        finally:
            self._loading_csv_row_text = False
        self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")

        self.validate_csv_tags(item["en"], item["pt"])
        self._update_glossary_hint(item["en"], self.lbl_csv_glossary_hint)
        self._update_char_counter(item.get("pt", ""), self.lbl_csv_char_count)

    def validate_csv_tags(self, en_text, pt_text):
        tokens = re.findall(r'(\^\d|&&\d+|\[\{[^\}]+\}\]|%[sdiuf])', en_text)
        missing = [t for t in set(tokens) if t not in pt_text]
        warnings = []
        if pt_text.strip() and missing:
            warnings.append(f"Códigos ausentes: {', '.join(missing)}")
        if self.current_csv_index is not None and self.current_csv_index < len(self.csv_rows_data):
            row = self.csv_rows_data[self.current_csv_index]
            try:
                t_start = float(row.get("start", 0))
                t_end = float(row.get("end", 0))
                if t_end <= t_start:
                    warnings.append(f"Tempo inválido: Término ({t_end}s) <= Início ({t_start}s)")
            except Exception:
                pass
        bad_chars = cp1252_unsupported_chars(pt_text)
        if bad_chars:
            warnings.append(f"Caracteres que o jogo mostra como '?': {' '.join(bad_chars)}")
        extra_glyphs = [g for g in cr_button_glyphs(pt_text) if g not in en_text]
        if extra_glyphs:
            warnings.append(f"Ícone de botão do MWR inválido no CoD4 ({glyph_names(extra_glyphs)})")
        if warnings:
            self.lbl_csv_tag_warn.config(text=f"Atenção! {' | '.join(warnings)}")
        else:
            self.lbl_csv_tag_warn.config(text="")

    def on_csv_pt_key_release(self, event=None):
        if self._loading_csv_row_text or self.current_csv_index is None:
            return
        self._apply_text_highlighting(self.txt_csv_pt)
        item = self.csv_rows_data[self.current_csv_index]
        curr_csv_pt = self.txt_csv_pt.get("1.0", "end-1c")
        self.validate_csv_tags(item["en"], curr_csv_pt)
        self._update_char_counter(curr_csv_pt, self.lbl_csv_char_count)
        self._commit_current_csv_row()
        self._mark_dirty(True)
        self._schedule_auto_save()

    def copy_csv_en_to_pt(self):
        if self.current_csv_index is None:
            return
        item = self.csv_rows_data[self.current_csv_index]
        self._loading_csv_row_text = True
        try:
            self.txt_csv_pt.delete("1.0", "end")
            self.txt_csv_pt.insert("1.0", item["en"])
            self._apply_text_highlighting(self.txt_csv_pt)
        finally:
            self._loading_csv_row_text = False
        self._commit_current_csv_row()
        self._mark_dirty(True)

    def convert_csv_pt_to_uppercase(self):
        sel_tree = self.csv_tree.selection()
        if len(sel_tree) > 1:
            snapshot = {}
            for iid in sel_tree:
                idx = int(iid)
                if 0 <= idx < len(self.csv_rows_data):
                    snapshot[idx] = self.csv_rows_data[idx].get("pt", "")
            if snapshot:
                self._push_bulk_undo("MAIÚSCULAS em Lote (Vídeo)", snapshot, is_csv=True)

            for iid in sel_tree:
                idx = int(iid)
                if 0 <= idx < len(self.csv_rows_data):
                    item = self.csv_rows_data[idx]
                    curr = item.get("pt", "")
                    if curr:
                        new_val = self._to_upper_smart(curr)
                        self._store_csv_item_pt(item, new_val)
            if self.current_csv_index is not None and 0 <= self.current_csv_index < len(self.csv_rows_data):
                item = self.csv_rows_data[self.current_csv_index]
                self._loading_csv_row_text = True
                try:
                    self.txt_csv_pt.delete("1.0", "end")
                    self.txt_csv_pt.insert("1.0", item.get("pt", ""))
                    self._apply_text_highlighting(self.txt_csv_pt)
                finally:
                    self._loading_csv_row_text = False
                self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")
                self._update_char_counter(item.get("pt", ""), self.lbl_csv_char_count)
            self._mark_dirty(True)
            self._schedule_auto_save()
            return

        if self.current_csv_index is None:
            return
        item = self.csv_rows_data[self.current_csv_index]
        try:
            sel_ranges = self.txt_csv_pt.tag_ranges("sel")
            if sel_ranges:
                sel_text = self.txt_csv_pt.get("sel.first", "sel.last")
                new_text = self._to_upper_smart(sel_text)
                self.txt_csv_pt.replace("sel.first", "sel.last", new_text)
            else:
                curr_text = self.txt_csv_pt.get("1.0", "end-1c")
                if not curr_text.strip():
                    return
                new_text = self._to_upper_smart(curr_text)
                self._loading_csv_row_text = True
                try:
                    self.txt_csv_pt.delete("1.0", "end")
                    self.txt_csv_pt.insert("1.0", new_text)
                finally:
                    self._loading_csv_row_text = False
            self._apply_text_highlighting(self.txt_csv_pt)
            self.validate_csv_tags(item["en"], self.txt_csv_pt.get("1.0", "end-1c"))
            self._commit_current_csv_row()
            self._mark_dirty(True)
        except Exception as e:
            print(f"Erro ao converter CSV para maiúsculas: {e}")

    def convert_csv_pt_to_titlecase(self):
        sel_tree = self.csv_tree.selection()
        if len(sel_tree) > 1:
            snapshot = {}
            for iid in sel_tree:
                idx = int(iid)
                if 0 <= idx < len(self.csv_rows_data):
                    snapshot[idx] = self.csv_rows_data[idx].get("pt", "")
            if snapshot:
                self._push_bulk_undo("Primeira Maiúscula em Lote (Vídeo)", snapshot, is_csv=True)

            for iid in sel_tree:
                idx = int(iid)
                if 0 <= idx < len(self.csv_rows_data):
                    item = self.csv_rows_data[idx]
                    curr = item.get("pt", "")
                    if curr:
                        new_val = self._to_title_smart(curr)
                        self._store_csv_item_pt(item, new_val)
            if self.current_csv_index is not None and 0 <= self.current_csv_index < len(self.csv_rows_data):
                item = self.csv_rows_data[self.current_csv_index]
                self._loading_csv_row_text = True
                try:
                    self.txt_csv_pt.delete("1.0", "end")
                    self.txt_csv_pt.insert("1.0", item.get("pt", ""))
                    self._apply_text_highlighting(self.txt_csv_pt)
                finally:
                    self._loading_csv_row_text = False
                self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")
                self._update_char_counter(item.get("pt", ""), self.lbl_csv_char_count)
            self._mark_dirty(True)
            self._schedule_auto_save()
            return

        if self.current_csv_index is None:
            return
        item = self.csv_rows_data[self.current_csv_index]
        try:
            sel_ranges = self.txt_csv_pt.tag_ranges("sel")
            if sel_ranges:
                sel_text = self.txt_csv_pt.get("sel.first", "sel.last")
                new_text = self._to_title_smart(sel_text)
                self.txt_csv_pt.replace("sel.first", "sel.last", new_text)
            else:
                curr_text = self.txt_csv_pt.get("1.0", "end-1c")
                if not curr_text.strip():
                    return
                new_text = self._to_title_smart(curr_text)
                self._loading_csv_row_text = True
                try:
                    self.txt_csv_pt.delete("1.0", "end")
                    self.txt_csv_pt.insert("1.0", new_text)
                finally:
                    self._loading_csv_row_text = False
            self._apply_text_highlighting(self.txt_csv_pt)
            self.validate_csv_tags(item["en"], self.txt_csv_pt.get("1.0", "end-1c"))
            self._commit_current_csv_row()
            self._mark_dirty(True)
        except Exception as e:
            print(f"Erro ao converter CSV para primeira letra maiúscula: {e}")

    def _commit_current_csv_row(self):
        if self._loading_csv_row_text:
            return
        if self.current_csv_index is None or self.current_csv_index >= len(self.csv_rows_data):
            return
        if len(self.csv_tree.selection()) > 1:
            return

        item = self.csv_rows_data[self.current_csv_index]
        editor_raw = self.txt_csv_pt.get("1.0", "end-1c")
        # Só grava se o usuário realmente alterou o texto (evita que um editor desatualizado reverta dados novos)
        if editor_raw == getattr(self, "_csv_editor_baseline", None):
            return
        self._csv_editor_baseline = editor_raw
        raw_pt = editor_raw.replace("\r\n", "\\n").replace("\n", "\\n").strip()
        clean_pt = self._sanitize_csv_subtitle_text(raw_pt)

        item["pt"] = clean_pt
        self.csv_custom_pt_map[item["row_key"]] = clean_pt
        if item["ref_id"].startswith("VIDSUBTITLES_"):
            if clean_pt:
                self.global_translations[item["ref_id"]] = clean_pt
            else:
                # Apagar a legenda também remove do banco global (senão ela "ressuscita" ao recarregar)
                self.global_translations.pop(item["ref_id"], None)
            self._set_origin(item["ref_id"], "manual")
            self.csv_custom_pt_map[item["ref_id"]] = clean_pt
            # Mantém a linha .str correspondente (code_post_gfx.str) em sincronia se estiver aberta
            for fname, info in self.current_str_files.items():
                if item["ref_id"] in info["entries"]:
                    info["entries"][item["ref_id"]]["pt"] = clean_pt
                    s_iid = f"{fname}||{item['ref_id']}"
                    if self.tree.exists(s_iid):
                        vals = list(self.tree.item(s_iid, "values"))
                        if len(vals) >= 4:
                            vals[3] = clean_pt
                            self.tree.item(s_iid, values=vals)
                    if self.current_selection == (fname, item["ref_id"]):
                        self._refresh_str_editor_from_data()

        iid = str(item["idx"])
        if self.csv_tree.exists(iid):
            time_str = f"{item['start']} ➔ {item['end']}"
            self.csv_tree.item(
                iid,
                values=(item["idx"] + 1, item["movie"], time_str, item["ref_id"], item["en"], clean_pt)
            )
        self._update_csv_status_label()
        self.validate_csv_tags(item["en"], clean_pt)

    def save_csv_row_and_next(self, event=None):
        if self.current_csv_index is None:
            return "break"
        self._commit_current_csv_row()
        self.save_csv_translations(show_msg=False)

        curr_iid = str(self.current_csv_index)
        children = self.csv_tree.get_children()
        next_iid = None
        if curr_iid in children:
            pos = children.index(curr_iid)
            if pos + 1 < len(children):
                next_iid = children[pos + 1]

        if next_iid and self.csv_tree.exists(next_iid):
            self.csv_tree.selection_set(next_iid)
            self.csv_tree.focus(next_iid)
            self.csv_tree.see(next_iid)
            self.on_csv_row_select()
        return "break"

    def _csv_context_lines(self, indices, radius=3, limit=24):
        """Legendas vizinhas (inglês) do mesmo vídeo — contexto da cena para o DeepL."""
        picked = set()
        for i in indices:
            if not (0 <= i < len(self.csv_rows_data)):
                continue
            movie = self.csv_rows_data[i]["movie"]
            for j in range(max(0, i - radius), min(len(self.csv_rows_data), i + radius + 1)):
                if self.csv_rows_data[j]["movie"] == movie:
                    picked.add(j)
        return [self.csv_rows_data[j]["en"] for j in sorted(picked)][:limit]

    def auto_translate_current_csv_row(self):
        if self.current_csv_index is None or getattr(self, "_translating_csv_row", False):
            return
        idx = self.current_csv_index
        item = self.csv_rows_data[idx]
        en_text = item["en"]
        if not en_text.strip():
            return

        self._translating_csv_row = True
        engine_name = "DeepL" if self._is_deepl_selected() else "Google"
        origin = self._engine_origin()
        ctx_lines = self._csv_context_lines([idx])
        self.lbl_csv_tag_warn.config(text=f"⏳ Traduzindo via {engine_name}...")
        self.root.config(cursor="watch")

        identity = (item["row_key"], item["en"])

        def _worker():
            try:
                raw_pt = self.translate_preserving_cod_tokens(en_text, context_lines=ctx_lines, kind="dialogue")
                if not raw_pt or not raw_pt.strip():
                    raise RuntimeError("O tradutor devolveu um texto vazio; a legenda não foi alterada.")
                clean_pt = self._sanitize_csv_subtitle_text(raw_pt)
                def _apply():
                    # A mesma legenda (vídeo|início|fim + inglês), mesmo que o CSV tenha sido recarregado
                    live = next((it for it in self.csv_rows_data if (it["row_key"], it["en"]) == identity), None)
                    if live is None:
                        self.lbl_csv_tag_warn.config(text="⚠️ A legenda não existe mais na tabela; tradução descartada.")
                        return
                    if self.current_csv_index == live["idx"]:
                        self._loading_csv_row_text = True
                        try:
                            self.txt_csv_pt.delete("1.0", "end")
                            self.txt_csv_pt.insert("1.0", clean_pt)
                            self._apply_text_highlighting(self.txt_csv_pt)
                        finally:
                            self._loading_csv_row_text = False
                        self._store_csv_item_pt(live, clean_pt)
                        self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")
                        self._update_csv_status_label()
                        self._update_char_counter(clean_pt, self.lbl_csv_char_count)
                        self.validate_csv_tags(en_text, clean_pt)
                    else:
                        # O usuário já foi para outra legenda: grava direto nos dados (antes era descartada)
                        self._store_csv_item_pt(live, clean_pt)
                        self._update_csv_status_label()
                    if live["ref_id"].startswith("VIDSUBTITLES_"):
                        self._set_origin(live["ref_id"], origin)
                    self._mark_dirty(True)
                    self.lbl_csv_tag_warn.config(text=f"✅ Traduzido com sucesso via {engine_name}!")
                    self.root.after(2500, lambda: self.lbl_csv_tag_warn.config(text=""))
                    self._schedule_auto_save()
                self.root.after(0, _apply)
            except Exception as e:
                err_msg = str(e)
                def _err():
                    self.lbl_csv_tag_warn.config(text=f"❌ Erro: {err_msg[:60]}")
                    messagebox.showerror("Erro na Tradução", f"Falha ao traduzir via {engine_name}:\n{err_msg}")
                self.root.after(0, _err)
            finally:
                self._translating_csv_row = False
                self.root.after(0, lambda: self.root.config(cursor=""))

        threading.Thread(target=_worker, daemon=True).start()

    def _refresh_csv_editor_from_data(self):
        """Recarrega a caixa PT-BR da aba de vídeos com o valor atual da linha selecionada."""
        if self.current_csv_index is None or self.current_csv_index >= len(self.csv_rows_data):
            return
        val = self.csv_rows_data[self.current_csv_index].get("pt", "")
        self._loading_csv_row_text = True
        try:
            self.txt_csv_pt.delete("1.0", "end")
            self.txt_csv_pt.insert("1.0", val)
            self._apply_text_highlighting(self.txt_csv_pt)
        finally:
            self._loading_csv_row_text = False
        self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")
        self._update_char_counter(val, self.lbl_csv_char_count)

    def _store_csv_item_pt(self, item, new_val):
        """Grava o texto de uma legenda alterada em lote na aba de vídeos. Nas falas VIDSUBTITLES_ atualiza
        também o banco global e a linha do code_post_gfx.str (antes só o mapa por legenda mudava, e o .str
        compilado ficava com o texto antigo)."""
        item["pt"] = new_val
        self.csv_custom_pt_map[item["row_key"]] = new_val
        iid = str(item["idx"])
        if self.csv_tree.exists(iid):
            time_str = f"{item['start']} ➔ {item['end']}"
            self.csv_tree.item(iid, values=(item["idx"] + 1, item["movie"], time_str, item["ref_id"], item["en"], new_val))
        ref_id = item["ref_id"]
        if not ref_id.startswith("VIDSUBTITLES_"):
            return
        self.csv_custom_pt_map[ref_id] = new_val
        if new_val.strip():
            self.global_translations[ref_id] = new_val
        else:
            self.global_translations.pop(ref_id, None)
        for fname, info in self.current_str_files.items():
            if ref_id in info["entries"]:
                info["entries"][ref_id]["pt"] = new_val
                s_iid = f"{fname}||{ref_id}"
                if self.tree.exists(s_iid):
                    vals = list(self.tree.item(s_iid, "values"))
                    if len(vals) >= 4:
                        vals[3] = new_val
                        self.tree.item(s_iid, values=vals)
                if self.current_selection == (fname, ref_id):
                    self._refresh_str_editor_from_data()

    def _propagate_refs_to_csv(self, refs):
        """Leva para a aba de vídeos as linhas VIDSUBTITLES_ alteradas fora dela (Desfazer, Localizar &
        Substituir, MAIÚSCULAS/Primeira Maiúscula em várias linhas, Reparo...). Sem isto o subtitles.csv
        compilado ficava com o texto antigo, e o mapa por legenda (vídeo|início|fim) desfazia a alteração
        ao recarregar o CSV. Também propaga linhas apagadas."""
        refs = {r for r in refs if isinstance(r, str) and r.startswith("VIDSUBTITLES_")}
        if not refs:
            return
        touched = False
        for ref_id in refs:
            clean = self._sanitize_csv_subtitle_text(self.global_translations.get(ref_id, ""))
            self.csv_custom_pt_map[ref_id] = clean
            for item in self.csv_rows_data:
                if item["ref_id"] == ref_id:
                    item["pt"] = clean
                    self.csv_custom_pt_map[item["row_key"]] = clean
                    touched = True
                    iid = str(item["idx"])
                    if self.csv_tree.exists(iid):
                        time_str = f"{item['start']} ➔ {item['end']}"
                        self.csv_tree.item(iid, values=(item["idx"] + 1, item["movie"], time_str,
                                                        item["ref_id"], item["en"], clean))
                    if self.current_csv_index == item["idx"]:
                        self._refresh_csv_editor_from_data()
        if touched:
            self._update_csv_status_label()
        self._mark_dirty(True)

    def _ensure_csv_loaded_silently(self):
        """Carrega o subtitles.csv do disco (sem Unlinker e sem pop-ups) se ainda não estiver na memória."""
        if self.csv_rows_data:
            return True
        csv_path = self._find_original_subtitles_csv_path()
        if csv_path:
            self._load_csv_file_into_memory(csv_path)
        return bool(self.csv_rows_data)

    def sync_csv_with_global_json(self, show_msg=True):
        if not self.csv_rows_data:
            if show_msg:
                # Ação explícita do usuário: pode extrair do code_post_gfx.ff do jogo
                self.extract_and_reload_csv_from_common()
                return
            if not self._ensure_csv_loaded_silently():
                return

        # Grava primeiro o que está no editor, para não reverter os valores sincronizados depois
        self._commit_current_csv_row()
        self._rebuild_vidsubtitles_lookup_from_common_str()
        synced_count = 0
        for item in self.csv_rows_data:
            ref_id = item["ref_id"]
            if not ref_id.startswith("VIDSUBTITLES_"):
                norm_k = self._normalize_en_key(item["en"])
                ref_id = self.vidsubtitles_en_to_ref.get(norm_k, ref_id)
                item["ref_id"] = ref_id

            pt_json = self.global_translations.get(ref_id, "").strip()
            if pt_json:
                clean_pt = self._sanitize_csv_subtitle_text(pt_json)
                item["pt"] = clean_pt
                self.csv_custom_pt_map[item["row_key"]] = clean_pt
                self.csv_custom_pt_map[ref_id] = clean_pt
                synced_count += 1

        self._refresh_csv_editor_from_data()
        self.save_csv_translations(show_msg=False, commit=False)
        self.refresh_csv_tree()
        if show_msg:
            messagebox.showinfo(
                "Sincronização Concluída",
                f"Sincronizadas {synced_count} de {len(self.csv_rows_data)} linhas do 'video/subtitles.csv' "
                f"com o seu banco 'all_strings_ptbr.json'!"
            )

    def translate_csv_rows_batch(self):
        if self.is_busy or self.is_batch_translating:
            return
        if not self.csv_rows_data:
            messagebox.showwarning("Tabela Vazia", "Extraia ou carregue o 'subtitles.csv' primeiro!")
            return

        sel = self.csv_tree.selection()
        if sel:
            target_indices = [int(iid) for iid in sel]
            prompt_msg = f"Traduzir as {len(target_indices)} linha(s) selecionadas da tabela de vídeos?"
        else:
            target_indices = [item["idx"] for item in self.csv_rows_data if not item["pt"].strip()]
            if not target_indices:
                if not messagebox.askyesno(
                    "Tudo Traduzido",
                    f"Todas as {len(self.csv_rows_data)} linhas de vídeo já possuem tradução!\nDeseja retraduzir todas com a IA?"
                ):
                    return
                target_indices = [item["idx"] for item in self.csv_rows_data]
            else:
                prompt_msg = f"Traduzir automaticamente as {len(target_indices)} linha(s) em branco da tabela de vídeos?"

        if sel and not messagebox.askyesno("Traduzir Vídeos", prompt_msg):
            return

        # Grava a edição em andamento antes de iniciar; depois disso o lote não relê o editor
        self._commit_current_csv_row()
        target_indices = [i for i in target_indices if 0 <= i < len(self.csv_rows_data)]

        protected = [
            i for i in target_indices
            if self.csv_rows_data[i]["pt"].strip() and self._is_protected(self.csv_rows_data[i]["ref_id"])
        ]
        if protected:
            resp = messagebox.askyesnocancel(
                "Legendas Protegidas",
                f"{len(protected)} legenda(s) são traduções oficiais do MWR, manuais ou revisadas.\n\n"
                "• SIM: retraduzir também essas legendas\n• NÃO: pular as protegidas"
            )
            if resp is None:
                return
            if not resp:
                prot = set(protected)
                target_indices = [i for i in target_indices if i not in prot]
        if not target_indices:
            return

        en_snapshot = {i: self.csv_rows_data[i]["en"] for i in target_indices}
        self._push_bulk_undo(
            "Auto-Tradução de Vídeos", {i: self.csv_rows_data[i]["pt"] for i in target_indices}, is_csv=True
        )
        use_deepl = self._is_deepl_selected()
        origin = self._engine_origin()
        # Contexto de cena (legendas vizinhas do mesmo vídeo) calculado aqui, na thread principal
        _chunk = 15 if use_deepl else 10
        ctx_by_chunk = {
            s: self._csv_context_lines(target_indices[s:s + _chunk], radius=2)
            for s in range(0, len(target_indices), _chunk)
        }

        # Identidade de cada legenda (vídeo|início|fim + inglês): se o CSV for recarregado durante o lote,
        # a tradução só é gravada na MESMA legenda, nunca na linha que ocupar a posição antiga
        identity = {i: (self.csv_rows_data[i]["row_key"], self.csv_rows_data[i]["en"]) for i in target_indices}
        skipped = {"n": 0}

        def _apply_chunk(sub_idx, pt_chunk):
            # Executa na thread principal do Tk
            by_identity = {(it["row_key"], it["en"]): it for it in self.csv_rows_data}
            for offset, row_i in enumerate(sub_idx):
                clean_pt = self._sanitize_csv_subtitle_text(pt_chunk[offset])
                item = by_identity.get(identity[row_i])
                if item is None:
                    skipped["n"] += 1  # a legenda não existe mais na tabela atual
                    continue
                row_i = item["idx"]
                item["pt"] = clean_pt
                self.csv_custom_pt_map[item["row_key"]] = clean_pt
                if item["ref_id"].startswith("VIDSUBTITLES_"):
                    self.global_translations[item["ref_id"]] = clean_pt
                    self.csv_custom_pt_map[item["ref_id"]] = clean_pt
                    self._set_origin(item["ref_id"], origin)
                if self.current_csv_index == row_i:
                    self._refresh_csv_editor_from_data()
            self.save_csv_translations(show_msg=False, commit=False)
            self.refresh_csv_tree()

        def _finish(done, err=None):
            self.is_batch_translating = False
            done = max(0, done - skipped["n"])
            note = (f"\n\n{skipped['n']} tradução(ões) descartada(s): o subtitles.csv foi recarregado durante o lote "
                    "e essas legendas não existem mais na tabela.") if skipped["n"] else ""
            if err:
                messagebox.showerror("Erro na Tradução", f"Traduzidas {done} linha(s) antes do erro:\n{err}{note}")
            else:
                messagebox.showinfo("Concluído", f"Traduzidas {done} linhas do 'video/subtitles.csv'!{note}")

        def _translate_chunk(en_chunk, ctx):
            # Oscilação de rede/servidor ocupado não derruba mais o lote inteiro: até 2 novas tentativas
            for attempt in range(3):
                try:
                    return self.translate_batch_chunk_preserving_tokens(en_chunk, context_lines=ctx, kind="dialogue")
                except Exception as err:
                    msg = str(err)
                    if attempt == 2 or "403" in msg or "456" in msg or "vazia" in msg or self.stop_batch_flag:
                        raise
                    time.sleep(2.0)

        def worker():
            chunk_size = 15 if use_deepl else 10
            total = len(target_indices)
            done = 0
            try:
                for start in range(0, total, chunk_size):
                    if self.stop_batch_flag:
                        break  # "⏹ Parar" / fechamento do Studio
                    sub_idx = target_indices[start:start + chunk_size]
                    en_chunk = [en_snapshot[i] for i in sub_idx]
                    pt_chunk = _translate_chunk(en_chunk, ctx_by_chunk.get(start, []))
                    if len(pt_chunk) != len(sub_idx):
                        raise RuntimeError("O motor de tradução devolveu uma quantidade de linhas diferente da enviada.")
                    self.root.after(0, _apply_chunk, sub_idx, pt_chunk)
                    done += len(sub_idx)
                    time.sleep(0.25 if use_deepl else 0.7)
                self.root.after(0, _finish, done)
            except Exception as e:
                self.root.after(0, _finish, done, str(e))

        self.is_batch_translating = True
        self.stop_batch_flag = False
        threading.Thread(target=worker, daemon=True).start()

    def _build_subtitles_csv_bytes(self, use_pt=True):
        if not self.csv_rows_data:
            csv_path = self._find_original_subtitles_csv_path()
            if csv_path:
                self._load_csv_file_into_memory(csv_path)

        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n", quoting=csv.QUOTE_MINIMAL)

        for item in self.csv_rows_data:
            if use_pt and item["pt"].strip():
                chosen = self._sanitize_csv_subtitle_text(item["pt"])
            else:
                chosen = self._sanitize_csv_subtitle_text(item["en"])

            cell_text = chosen.replace('\\"', '"').replace("\\n", "\n")
            writer.writerow([item["movie"], item["start"], item["end"], cell_text])

        return buf.getvalue().encode("windows-1252", errors="replace")

    def save_csv_translations(self, show_msg=True, commit=True):
        if commit:
            self._commit_current_csv_row()
        if not self._save_config_and_memory(commit=commit):
            if show_msg:
                messagebox.showerror(
                    "Erro ao Salvar",
                    f"Não foi possível gravar o banco JSON:\n{getattr(self, '_last_save_error', '')}"
                )
            return False  # antes mostrava o erro e, logo depois, "Tabela Salva"

        try:
            with open(self.video_csv_json_file, "w", encoding="utf-8") as vf:
                json.dump(self.csv_custom_pt_map, vf, ensure_ascii=False, indent=2)

            if self.csv_rows_data:
                pt_csv_bytes = self._build_subtitles_csv_bytes(use_pt=True)
                out_csv_path = os.path.join(self.translated_video_dir, "subtitles.csv")
                with open(out_csv_path, "wb") as f:
                    f.write(pt_csv_bytes)

                oat_path = self.oat_dir.get().strip()
                if oat_path and os.path.isdir(os.path.join(oat_path, "zone_raw", VIDEO_CSV_FF)):
                    zraw_vid = os.path.join(oat_path, "zone_raw", VIDEO_CSV_FF, "video")
                    os.makedirs(zraw_vid, exist_ok=True)
                    with open(os.path.join(zraw_vid, "subtitles.csv"), "wb") as fz:
                        fz.write(pt_csv_bytes)

            if show_msg:
                messagebox.showinfo(
                    "Tabela Salva",
                    f"O arquivo 'video/subtitles.csv' traduzido ({len(self.csv_rows_data)} linhas) foi salvo com sucesso!"
                )
            return True
        except Exception as e:
            logging.error(f"Erro ao salvar o subtitles.csv: {e}")
            if show_msg:
                messagebox.showerror("Erro ao Salvar CSV", str(e))
            return False

    def extract_and_reload_csv_from_common(self):
        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()
        unlinker = os.path.join(oat_path, "Unlinker.exe")

        if os.path.isdir(game_path) and os.path.isfile(unlinker):
            ok, msg, _ = self._unlink_ff_to_zone_raw_and_cache(VIDEO_CSV_FF, game_path, oat_path, overwrite_str=True)
            if not ok:
                messagebox.showerror("Erro", msg)
                return

        csv_path = self._find_original_subtitles_csv_path()
        if csv_path and os.path.isfile(csv_path):
            self._load_csv_file_into_memory(csv_path)
            messagebox.showinfo(
                "Carregado com Sucesso",
                f"Carregadas {len(self.csv_rows_data)} linhas de legenda de vídeo a partir de:\n{csv_path}"
            )
        else:
            messagebox.showwarning(
                "Arquivo Não Encontrado",
                "Não foi possível localizar o 'subtitles.csv' automaticamente.\n"
                "Clique em '📂 Importar subtitles.csv do Disco...' e selecione o seu arquivo subtitles.csv."
            )

    def browse_and_load_external_csv(self):
        fn = filedialog.askopenfilename(
            title=f"Selecione o arquivo subtitles.csv original do {VIDEO_CSV_FF}.ff",
            initialdir=self.base_dir,
            filetypes=[("Tabela de Legendas (subtitles.csv)", "*.csv"), ("Todos os arquivos", "*.*")]
        )
        if fn and os.path.isfile(fn):
            try:
                shutil.copy2(fn, os.path.join(self.extracted_video_dir, "subtitles.csv"))
            except Exception:
                pass
            self._load_csv_file_into_memory(fn)
            self.save_csv_translations(show_msg=False)
            messagebox.showinfo(
                "Importado com Sucesso",
                f"Importadas {len(self.csv_rows_data)} linhas de vídeo e sincronizadas com o seu banco JSON!"
            )

    def save_csv_and_compile_common_ff(self):
        if self.is_busy:
            return
        self.save_csv_translations(show_msg=False)
        self._run_compilation_dialog([VIDEO_CSV_FF], title=f"Compilando {VIDEO_CSV_FF}.ff (.STR + video/subtitles.csv)")

    def _nav_csv_row(self, direction=1, event=None):
        children = self.csv_tree.get_children()
        if not children:
            return "break"
        if self.current_csv_index is None:
            target_iid = children[0]
        else:
            curr_iid = str(self.current_csv_index)
            if curr_iid in children:
                pos = children.index(curr_iid)
                new_pos = max(0, min(len(children) - 1, pos + direction))
                target_iid = children[new_pos]
            else:
                target_iid = children[0]
        if self.csv_tree.exists(target_iid):
            self.csv_tree.selection_set(target_iid)
            self.csv_tree.focus(target_iid)
            self.csv_tree.see(target_iid)
            self.on_csv_row_select(None)
        return "break"
