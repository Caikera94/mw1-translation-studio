# -*- coding: utf-8 -*-
"""Ferramentas: glossário, sanity check, localizar/substituir, desfazer, backup e relatório."""
from studio_common import *  # noqa: F401,F403
from studio_meta import ORIGIN_FILTERS, OFFICIAL_ORIGINS


class ToolsMixin:
    def _has_tag_divergence(self, en_text, pt_text):
        if not pt_text.strip():
            return False
        tokens = re.findall(r'(\^\d|&&\d+|\[\{[^\}]+\}\]|%[sdiuf])', en_text)
        missing = [t for t in set(tokens) if t not in pt_text]
        return len(missing) > 0

    def _init_glossary_cache(self):
        self._glossary_cache = {}
        for k, v in EXACT_MILITARY_UTTERANCES.items():
            clean_k = k.strip(".!?").lower()
            # Só expressões de 2+ palavras: palavras soltas ("go", "move", "good") apareceriam como dica
            # em quase toda linha
            if " " in clean_k and clean_k not in self._glossary_cache:
                self._glossary_cache[clean_k] = v.strip(".!?")

        priority_terms = {
            # Personagens e Facções do CoD4
            "soap": "Soap",
            "price": "Price",
            "gaz": "Gaz",
            "griggs": "Griggs",
            "vasquez": "Vasquez",
            "jackson": "Jackson",
            "al-asad": "Al-Asad",
            "al-fulani": "Al-Fulani",
            "zakhaev": "Zakhaev",
            "kamarov": "Kamarov",
            "nikolai": "Nikolai",
            "macmillan": "MacMillan",
            "sas": "SAS",
            "force recon": "Force Recon",
            "ultranationalists": "Ultranacionalistas",
            "loyalists": "Legalistas",
            "opfor": "OpFor",
            "spetsnaz": "Spetsnaz",
            "marines": "Marines",
            
            # Táticas e Ordens Militares
            "lz": "Zona de pouso",
            "danger close": "Perigo Próximo",
            "weapons free": "Armas liberadas",
            "friendlies": "Aliados",
            "hostiles": "Inimigos",
            "last mag": "Último carregador",
            "fireteam": "Equipe de combate",
            "roger that": "Entendido",
            "solid copy": "Copiado",
            "going hot": "Entrando em combate",
            "go loud": "Abrir fogo",
            "breach": "Invadir",
            "breaching": "Invadindo",
            "tally target": "Alvo avistado",
            "clear": "Limpo",
            "contact": "Contato",
            "moving": "Em movimento",
            "check your fire": "Cuidado com o fogo",
            "hold your fire": "Não atirem",
            "thermal": "Visão térmica",
            "oscar mike": "Oscar Mike (Em movimento)",
            "stay frosty": "Fiquem atentos",
            "heads up": "Atenção",
            "cover me": "Cubra-me",
            "reloading": "Recarregando",
            "suppressive fire": "Fogo de supressão",
            "fast rope": "Descida rápida",
            "exfil": "Exfiltração",
            "infil": "Infiltração",
            
            # Armamentos e Equipamentos
            "claymore": "Claymore",
            "semtex": "Semtex",
            "flashbang": "Flashbang",
            "smoke grenade": "Granada de Fumaça",
            "frag grenade": "Granada de Fragmentação",
            "predator missile": "Míssil Predator",
            "ac-130": "AC-130",
            "chopper gunner": "Atirador de Helicóptero",
            "uav": "VANT",
            "counter-uav": "Anti-VANT",
            "emp": "PEMP",
            "stinger": "Stinger",
            "javelin": "Javelin",
            "rpg": "RPG",
            "heartbeat sensor": "Sensor de pulsação",
            "riot shield": "Escudo antimotim",
            "c4": "C4",
            "scramble": "Embaralhar radar",
        }
        for k, v in priority_terms.items():
            self._glossary_cache[k] = v

    def _update_glossary_hint(self, en_text, target_label):
        if not en_text or not hasattr(self, "_glossary_cache") or target_label is None:
            return
        found = []
        first_term = first_trans = None
        en_lower = en_text.lower()
        for term, trans in self._glossary_cache.items():
            if re.search(r'\b' + re.escape(term) + r'\b', en_lower):
                if first_term is None:
                    first_term, first_trans = term, trans
                found.append(f'"{term.title()}" ➔ "{trans}"')
                if len(found) >= 3:
                    break

        # O botão "Inserir Termo" pertence apenas ao editor da aba .str
        is_str_tab_label = target_label is getattr(self, "lbl_glossary_hint", None)
        if found:
            target_label.config(text=f"💡 Glossário: {' | '.join(found)}")
        else:
            target_label.config(text="")
        if is_str_tab_label:
            self._last_detected_glossary_term = first_term
            self._last_detected_glossary_trans = first_trans
            if getattr(self, "btn_insert_glossary", None):
                if first_trans:
                    self.btn_insert_glossary.config(state="normal", text=f"➕ Inserir '{first_trans}'")
                else:
                    self.btn_insert_glossary.config(state="disabled", text="➕ Inserir Termo")

    def _check_compilation_tag_errors(self, ff_names_list):
        crash_prone = []
        format_spec_re = re.compile(r'(%[0-9\.\-\$]*[sdiuf]|&&[0-9]+)')
        for ff_name in ff_names_list:
            ff_dir = os.path.join(self.extracted_str_dir, ff_name)
            if not os.path.isdir(ff_dir):
                continue
            for f in os.listdir(ff_dir):
                if not f.lower().endswith(".str"):
                    continue
                str_path = os.path.join(ff_dir, f)
                _, entries = self._parse_str_file_entries(str_path)
                for ref_id, info in entries.items():
                    en_text = info.get("en", "")
                    pt_text = self.global_translations.get(ref_id, info.get("pt", "")).strip()
                    if not pt_text:
                        continue
                    tokens = format_spec_re.findall(en_text)
                    # "&&1" não conta como presente só porque existe "&&12" na tradução
                    missing = [t for t in set(tokens) if not re.search(re.escape(t) + r"(?!\d)", pt_text)]
                    # Parâmetro que só existe na tradução (ex.: %s ou &&2 vindos do MWR): o jogo não tem valor
                    # para ele (um %s sem valor pode derrubar o jogo)
                    missing += [f"{t} sobrando" for t in sorted(set(format_spec_re.findall(pt_text)) - set(tokens))]
                    # Botão [{...}] aberto e não fechado também derruba o jogo (antes só era conferido no .FF aberto)
                    if pt_text.count("[{") != pt_text.count("}]"):
                        missing.append("[{ }] desbalanceado")
                    if missing:
                        crash_prone.append((f"{ff_name}/{ref_id}", missing))
        return crash_prone


    def _update_char_counter(self, pt_text, target_label):
        if target_label is None:
            return
        if not pt_text:
            target_label.config(text="📊 Total: 0 chars | 0 linha(s) | Maior linha: 0/75 chars", foreground="#555555")
            return
        flat_lines = []
        raw_lines = str(pt_text).replace("\r\n", "\n").split("\n")
        for rl in raw_lines:
            for sub in rl.split("\\n"):
                flat_lines.append(sub)
        total_chars = len(pt_text)
        num_lines = len(flat_lines)
        max_line_len = max([len(l) for l in flat_lines]) if flat_lines else 0
        if max_line_len <= 70:
            status_text = f"📊 Total: {total_chars} chars | {num_lines} linha(s) | Maior linha: {max_line_len}/75 chars"
            fg_color = "#1b5e20"
        elif max_line_len <= 80:
            status_text = f"📊 Total: {total_chars} chars | {num_lines} linha(s) | Maior linha: {max_line_len}/75 chars  (⚠️ Próximo do limite da tela)"
            fg_color = "#b78103"
        else:
            status_text = f"📊 Total: {total_chars} chars | {num_lines} linha(s) | Maior linha: {max_line_len}/75 chars  (🚨 Risco de cortar no HUD! Adicione \\n)"
            fg_color = "#c62828"
        target_label.config(text=status_text, foreground=fg_color)

    def _push_bulk_undo(self, action_name, changes_dict, is_csv=False, meta_snapshot=None):
        """Guarda o estado anterior de uma ação em lote. Os metadados (origem/revisão) das linhas
        envolvidas também são guardados, para o desfazer restaurar a origem correta."""
        if not changes_dict:
            return
        if meta_snapshot is None:
            refs = set()
            for k in changes_dict:
                if isinstance(k, str) and "||" in k:
                    refs.add(k.split("||", 1)[1])
                elif isinstance(k, int) and 0 <= k < len(self.csv_rows_data):
                    ref = self.csv_rows_data[k]["ref_id"]
                    if ref.startswith("VIDSUBTITLES_"):
                        refs.add(ref)
            meta_snapshot = {
                r: (dict(self.translation_meta[r]) if r in self.translation_meta else None) for r in refs
            }
        self._bulk_undo_stack.append({
            "action": action_name,
            "is_csv": is_csv,
            "changes": dict(changes_dict),
            "meta": dict(meta_snapshot),
        })
        if len(self._bulk_undo_stack) > 25:
            self._bulk_undo_stack.pop(0)

    def undo_last_bulk_action(self):
        if not getattr(self, "_bulk_undo_stack", None):
            messagebox.showinfo("Desfazer", "Nenhuma ação em lote recente para desfazer no momento.")
            return
        last = self._bulk_undo_stack.pop()
        action = last["action"]
        changes = last["changes"]
        count = len(changes)
        meta_restore = last.get("meta") or {}

        # As chaves podem ser mistas: int = linha do subtitles.csv | "arquivo.str||REF" = linha .str
        csv_changes = {k: v for k, v in changes.items() if isinstance(k, int)}
        str_changes = {k: v for k, v in changes.items() if isinstance(k, str) and "||" in k}

        if csv_changes:
            for idx, old_val in csv_changes.items():
                if 0 <= idx < len(self.csv_rows_data):
                    item = self.csv_rows_data[idx]
                    item["pt"] = old_val
                    self.csv_custom_pt_map[item["row_key"]] = old_val
                    if item["ref_id"].startswith("VIDSUBTITLES_"):
                        self.csv_custom_pt_map[item["ref_id"]] = old_val
                        if old_val.strip():
                            self.global_translations[item["ref_id"]] = old_val
                        else:
                            self.global_translations.pop(item["ref_id"], None)
                    if self.csv_tree.exists(str(idx)):
                        time_str = f"{item['start']} ➔ {item['end']}"
                        self.csv_tree.item(str(idx), values=(idx + 1, item["movie"], time_str, item["ref_id"], item["en"], old_val))
            if self.current_csv_index is not None and self.current_csv_index in csv_changes:
                self._loading_csv_row_text = True
                try:
                    self.txt_csv_pt.delete("1.0", "end")
                    self.txt_csv_pt.insert("1.0", self.csv_rows_data[self.current_csv_index].get("pt", ""))
                    self._apply_text_highlighting(self.txt_csv_pt)
                finally:
                    self._loading_csv_row_text = False
                self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")
                self._update_char_counter(self.csv_rows_data[self.current_csv_index].get("pt", ""), self.lbl_csv_char_count)

        if str_changes:
            restored_refs = set()
            for iid, old_val in str_changes.items():
                fname, ref_id = iid.split("||", 1)
                restored_refs.add(ref_id)
                if old_val.strip():
                    self.global_translations[ref_id] = old_val
                else:
                    self.global_translations.pop(ref_id, None)
            # Reflete no .FF aberto (a mesma REFERENCE pode ter vindo de outro .FF/arquivo .str)
            for fname, info in self.current_str_files.items():
                for ref_id in info["order"]:
                    if ref_id in restored_refs:
                        val = self.global_translations.get(ref_id, "")
                        info["entries"][ref_id]["pt"] = val
                        iid = f"{fname}||{ref_id}"
                        if self.tree.exists(iid):
                            vals = list(self.tree.item(iid, "values"))
                            if len(vals) >= 4:
                                vals[3] = val
                                self.tree.item(iid, values=vals)
            if self.current_selection and self.current_selection[1] in restored_refs:
                fname, ref_id = self.current_selection
                val = self.global_translations.get(ref_id, "")
                self._loading_row_text = True
                try:
                    self.txt_pt.delete("1.0", "end")
                    self.txt_pt.insert("1.0", val)
                    self._apply_text_highlighting(self.txt_pt)
                finally:
                    self._loading_row_text = False
                self._update_char_counter(val, self.lbl_char_count)
                self._str_editor_baseline = self.txt_pt.get("1.0", "end-1c")
            self._propagate_refs_to_csv(restored_refs)

        # Restaura a origem/revisão que as linhas tinham antes da ação
        for ref_id, old_meta in meta_restore.items():
            if old_meta is None or not self.global_translations.get(ref_id, "").strip():
                self.translation_meta.pop(ref_id, None)
            else:
                self.translation_meta[ref_id] = dict(old_meta)
            self._retag_all_rows_for_ref(ref_id)
        if self.current_selection:
            self._update_origin_info_label(*self.current_selection)

        self._mark_dirty(True)
        if str_changes:
            self.save_translations_to_json(silent=True)
        if csv_changes:
            self.save_csv_translations(show_msg=False)

        messagebox.showinfo(
            "Desfazer Concluído",
            f"↩️ Ação '{action}' desfeita com sucesso!\n"
            f"{count} linha(s) restaurada(s) para o estado anterior."
        )

    def insert_detected_glossary_term(self):
        trans = getattr(self, "_last_detected_glossary_trans", None)
        if not trans:
            return
        try:
            self.txt_pt.insert("insert", trans)
            self._apply_text_highlighting(self.txt_pt)
            self.on_pt_key_release()
        except Exception as e:
            print(f"Erro ao inserir termo do glossário: {e}")

    def open_glossary_dialog(self):
        gloss_win = tk.Toplevel(self.root)
        gloss_win.title("📖 Glossário Militar e Termos Oficiais CoD4 (2007)")
        gloss_win.geometry("820x540")
        gloss_win.minsize(680, 420)
        gloss_win.transient(self.root)

        top_bar = ttk.Frame(gloss_win, padding=8)
        top_bar.pack(fill="x")

        ttk.Label(top_bar, text="🔍 Buscar no Glossário:", font=("Segoe UI", 9, "bold")).pack(side="left", padx=(0, 6))
        search_gloss_var = tk.StringVar()
        search_entry = ttk.Entry(top_bar, textvariable=search_gloss_var, width=32)
        search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        search_entry.focus_set()

        table_frame = ttk.Frame(gloss_win, padding=(8, 0, 8, 8))
        table_frame.pack(fill="both", expand=True)

        g_cols = ("en", "pt", "category")
        tree_g = ttk.Treeview(table_frame, columns=g_cols, show="headings", selectmode="browse")
        tree_g.heading("en", text="Termo Original (Inglês)")
        tree_g.heading("pt", text="Tradução Recomendada (PT-BR)")
        tree_g.heading("category", text="Categoria / Contexto")
        tree_g.column("en", width=240, anchor="w")
        tree_g.column("pt", width=380, anchor="w")
        tree_g.column("category", width=160, anchor="center")

        scroll_g = ttk.Scrollbar(table_frame, orient="vertical", command=tree_g.yview)
        tree_g.configure(yscrollcommand=scroll_g.set)
        tree_g.pack(side="left", fill="both", expand=True)
        scroll_g.pack(side="right", fill="y")

        gloss_items = []
        for term, trans in sorted(getattr(self, "_glossary_cache", {}).items()):
            t_lower = term.lower()
            if any(p in t_lower for p in ["soap", "price", "gaz", "griggs", "vasquez", "jackson", "al-asad", "al-fulani", "zakhaev", "kamarov", "nikolai", "macmillan"]):
                cat = "Personagem / Herói"
            elif any(f in t_lower for f in ["sas", "force recon", "marines", "spetsnaz", "opfor", "ultranational", "loyalist"]):
                cat = "Facção / Equipe"
            elif any(w in t_lower for w in ["missile", "claymore", "semtex", "flashbang", "grenade", "ac-130", "chopper", "stinger", "javelin", "uav", "emp"]):
                cat = "Armamento / Suporte"
            else:
                cat = "Militar / Tático"
            gloss_items.append((term.title(), trans, cat))

        def fill_glossary_tree(q=""):
            tree_g.delete(*tree_g.get_children())
            q = q.lower().strip()
            for en, pt, cat in gloss_items:
                if not q or q in en.lower() or q in pt.lower() or q in cat.lower():
                    tree_g.insert("", "end", values=(en, pt, cat))

        fill_glossary_tree()
        search_gloss_var.trace_add("write", lambda *a: fill_glossary_tree(search_gloss_var.get()))

        bot_bar = ttk.Frame(gloss_win, padding=8)
        bot_bar.pack(fill="x")

        def copy_selected_gloss():
            sel = tree_g.selection()
            if sel:
                val = tree_g.item(sel[0], "values")[1]
                self.root.clipboard_clear()
                self.root.clipboard_append(val)
                messagebox.showinfo("Copiado", f"Tradução '{val}' copiada para a área de transferência!", parent=gloss_win)

        def insert_selected_gloss():
            sel = tree_g.selection()
            if sel:
                val = tree_g.item(sel[0], "values")[1]
                try:
                    tab_idx = self.notebook.index(self.notebook.select())
                    if tab_idx == 0:
                        self.txt_pt.insert("insert", val)
                        self.on_pt_key_release()
                    elif tab_idx == 1:
                        self.txt_csv_pt.insert("insert", val)
                        self.on_csv_pt_key_release()
                    gloss_win.destroy()
                except Exception:
                    pass

        ttk.Button(bot_bar, text="📋 Copiar Tradução", command=copy_selected_gloss).pack(side="left", padx=4)
        ttk.Button(bot_bar, text="➕ Inserir no Campo de Texto", command=insert_selected_gloss).pack(side="left", padx=4)
        ttk.Button(bot_bar, text="Fechar", command=gloss_win.destroy).pack(side="right", padx=4)

    def create_project_zip_backup(self):
        try:
            backup_dir = os.path.join(self.base_dir, "backups")
            os.makedirs(backup_dir, exist_ok=True)
            ts = time.strftime("%Y-%m-%d_%H-%M-%S")
            zip_filename = f"backup_cod4_projeto_{ts}.zip"
            zip_path = os.path.join(backup_dir, zip_filename)

            self._commit_current_row()
            self._commit_current_csv_row()
            saved_ok = self._save_config_and_memory()
            if saved_ok:
                self.save_csv_translations(show_msg=False)

            total_files = 0
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                trans_dir = os.path.join(self.base_dir, "translation")
                if os.path.isdir(trans_dir):
                    for root, dirs, files in os.walk(trans_dir):
                        for f in files:
                            full_path = os.path.join(root, f)
                            rel_path = os.path.relpath(full_path, self.base_dir)
                            zf.write(full_path, arcname=rel_path)
                            total_files += 1

                for extra in [
                    "cod4_dicionario.py",
                    os.path.basename(self.config_file),
                    os.path.basename(self.deepl_glossary_file),
                    MWR_PT_FILENAME,
                    MWR_EN_FILENAME,
                    "dicionario_manual.json",
                ]:
                    ef_path = os.path.join(self.base_dir, extra)
                    if os.path.isfile(ef_path):
                        zf.write(ef_path, arcname=extra)
                        total_files += 1

            size_mb = os.path.getsize(zip_path) / (1024 * 1024)
            if not saved_ok:
                messagebox.showwarning(
                    "Backup Incompleto",
                    f"O arquivo .ZIP foi gerado ({zip_filename}, {size_mb:.2f} MB), mas as alterações ainda não "
                    "salvas NÃO estão nele: o banco JSON não pôde ser gravado no disco.\n\n"
                    f"{getattr(self, '_last_save_error', '')}\n\n"
                    "O backup contém a última versão salva. Resolva o problema e faça o backup de novo."
                )
                return
            messagebox.showinfo(
                "Backup Realizado com Sucesso!",
                f"📦 Snapshot completo do projeto salvo com sucesso!\n\n"
                f"Arquivo: {zip_filename}\n"
                f"Local: {backup_dir}\n"
                f"Tamanho: {size_mb:.2f} MB\n"
                f"Total de arquivos arquivados: {total_files}\n\n"
                f"Todos os seus dados de tradução, JSONs e configurações estão 100% seguros!"
            )
        except Exception as e:
            messagebox.showerror("Erro no Backup", f"Falha ao gerar o arquivo .ZIP de backup:\n{e}")

    def _iter_project_str_entries(self):
        """(ff, fname, ref, en, pt) de TODOS os .FF extraídos, cada chave uma vez só (a mesma chave aparece em
        vários .FF, ex.: ac130/coup/simplecredits). O .FF aberto vem primeiro, com o texto do editor."""
        seen = set()
        if self.current_ff_name:
            for fname, info in self.current_str_files.items():
                for ref_id in info["order"]:
                    if ref_id in seen:
                        continue
                    seen.add(ref_id)
                    item = info["entries"][ref_id]
                    yield self.current_ff_name, fname, ref_id, item.get("en", ""), item.get("pt", "")
        if not os.path.isdir(self.extracted_str_dir):
            return
        for ff_name in sorted(os.listdir(self.extracted_str_dir)):
            ff_dir = os.path.join(self.extracted_str_dir, ff_name)
            if ff_name == self.current_ff_name or not os.path.isdir(ff_dir) or not is_singleplayer_ff(ff_name):
                continue
            for fname in sorted(os.listdir(ff_dir)):
                if not fname.lower().endswith(".str"):
                    continue
                order, entries = self._parse_str_file_entries(os.path.join(ff_dir, fname))
                for ref_id in order:
                    if ref_id in seen:
                        continue
                    seen.add(ref_id)
                    yield ff_name, fname, ref_id, entries[ref_id]["en"], entries[ref_id]["pt"]

    def _collect_sanity_issues(self):
        """Confere TODAS as linhas traduzidas do projeto (antes só o .FF aberto na Aba 1 era conferido, e a
        trava de "Compilar Todos" deixava passar erros dos outros .FF)."""
        issues = []
        format_spec_re = re.compile(r'(%[0-9\.\-\$]*[sdiuf]|&&[0-9]+)')

        for ff_name, fname, ref_id, en, pt in self._iter_project_str_entries():
            pt = (pt or "").strip()
            if not pt:
                continue
            shown_file = fname if ff_name == self.current_ff_name else f"{ff_name}.ff › {fname}"
            meta = {"type": "str", "fname": fname, "ref": ref_id, "ff": ff_name}
            en_specs = set(format_spec_re.findall(en))
            if en_specs:
                missing = [s for s in en_specs if not re.search(re.escape(s) + r"(?!\d)", pt)]
                if missing:
                    issues.append(("🚨 Crítico", shown_file, ref_id, f"Parâmetro ausente: {', '.join(missing)} (crash fatal)", pt, en, meta))
            extra = sorted(set(format_spec_re.findall(pt)) - en_specs)
            if extra:
                issues.append(("🚨 Crítico", shown_file, ref_id, f"Parâmetro que o inglês não tem: {', '.join(extra)} (pode travar o jogo)", pt, en, meta))

            origin_meta = self.translation_meta.get(ref_id, {})
            if origin_meta.get("origem") in OFFICIAL_ORIGINS and not origin_meta.get("revisado"):
                suspicious = mwr_text_mismatch(en, pt)
                if suspicious:
                    issues.append(("⚠️ Aviso", shown_file, ref_id,
                                   "Texto do MWR pode não ser o do CoD4: " + suspicious.split(": ", 1)[1], pt, en, meta))

            if "[{" in pt and "}]" not in pt:
                issues.append(("🚨 Crítico", shown_file, ref_id, "Tag de comando [{ não foi fechada com }]", pt, en, meta))
            elif pt.count("[{") != pt.count("}]"):
                issues.append(("🚨 Crítico", shown_file, ref_id, "Contagem desbalanceada de [{ e }]", pt, en, meta))

            corrupted_color = re.findall(r'\^[^\d\^]', pt)
            if corrupted_color or (pt.endswith("^") and not pt.endswith("^^")):
                issues.append(("⚠️ Aviso", shown_file, ref_id, "Tag de cor ^ malformada (não seguida de número)", pt, en, meta))

            bad_chars = cp1252_unsupported_chars(pt)
            if bad_chars:
                issues.append(("⚠️ Aviso", shown_file, ref_id, f"Caractere(s) que o jogo mostra como '?': {' '.join(bad_chars)}", pt, en, meta))

            extra_glyphs = [g for g in cr_button_glyphs(pt) if g not in en]
            if extra_glyphs:
                issues.append(("🚨 Crítico", shown_file, ref_id, f"Ícone de botão do MWR que o CoD4 não tem ({glyph_names(extra_glyphs)}): aparece como caractere inválido", visible_glyphs(pt), en, meta))

            lines = pt.replace("\r\n", "\n").replace("\\n", "\n").split("\n")
            long_lines = [l for l in lines if len(l) > 85] if self._pt_line_longer_than_en(pt, en, 85) else []
            if long_lines:
                max_len = max(len(l) for l in long_lines)
                issues.append(("⚠️ Aviso", shown_file, ref_id, f"Linha longa ({max_len} chars): risco de corte no HUD", pt, en, meta))

        for item in self.csv_rows_data:
            en = item.get("en", "")
            pt = item.get("pt", "").strip()
            if not pt:
                continue
            idx = item["idx"]

            en_specs = set(format_spec_re.findall(en))
            if en_specs:
                missing = [s for s in en_specs if s not in pt]
                if missing:
                    issues.append(("🚨 Crítico", "subtitles.csv", f"Linha #{idx+1} ({item['movie']})", f"Parâmetro ausente: {', '.join(missing)}", pt, en, {"type": "csv", "idx": idx}))

            if "[{" in pt and "}]" not in pt:
                issues.append(("🚨 Crítico", "subtitles.csv", f"Linha #{idx+1} ({item['movie']})", "Tag [{ não fechada", pt, en, {"type": "csv", "idx": idx}))

            bad_chars = cp1252_unsupported_chars(pt)
            if bad_chars:
                issues.append(("⚠️ Aviso", "subtitles.csv", f"Linha #{idx+1} ({item['movie']})", f"Caractere(s) que o jogo mostra como '?': {' '.join(bad_chars)}", pt, en, {"type": "csv", "idx": idx}))

            extra_glyphs = [g for g in cr_button_glyphs(pt) if g not in en]
            if extra_glyphs:
                issues.append(("🚨 Crítico", "subtitles.csv", f"Linha #{idx+1} ({item['movie']})", f"Ícone de botão do MWR que o CoD4 não tem ({glyph_names(extra_glyphs)})", visible_glyphs(pt), en, {"type": "csv", "idx": idx}))

            lines = pt.replace("\r\n", "\n").replace("\\n", "\n").split("\n")
            long_lines = [l for l in lines if len(l) > 90] if self._pt_line_longer_than_en(pt, en, 90) else []
            if long_lines:
                max_len = max(len(l) for l in long_lines)
                issues.append(("⚠️ Aviso", "subtitles.csv", f"Linha #{idx+1} ({item['movie']})", f"Legenda longa ({max_len} chars)", pt, en, {"type": "csv", "idx": idx}))

        return issues

    @staticmethod
    def _pt_line_longer_than_en(pt, en, limit):
        """A linha mais longa da tradução passa do limite E é mais longa que a do inglês. Com o projeto inteiro
        conferido, avisar de toda linha acima de 85 letras dava ~550 avisos, a maioria já longa no inglês do CoD4."""
        def longest(t):
            parts = (t or "").replace("\r\n", "\n").replace("\\n", "\n").split("\n")
            return max(len(x) for x in parts)
        p, e = longest(pt), longest(en)
        return p > limit and (e <= limit or p > e * 1.15)

    def _get_critical_sanity_issues(self):
        all_issues = self._collect_sanity_issues()
        return [iss for iss in all_issues if iss[0] == "🚨 Crítico"]

    def open_sanity_check_dialog(self):
        issues = self._collect_sanity_issues()
        crit_count = sum(1 for i in issues if i[0] == "🚨 Crítico")
        warn_count = sum(1 for i in issues if i[0] == "⚠️ Aviso")

        sc_win = tk.Toplevel(self.root)
        sc_win.title("🛡️ Sanity Check — Verificador de Integridade Pré-Compilação")
        sc_win.geometry("940x580")
        sc_win.minsize(750, 450)
        sc_win.transient(self.root)

        top_frame = ttk.Frame(sc_win, padding=10)
        top_frame.pack(fill="x")

        lbl_summary = ttk.Label(
            top_frame,
            text=f"Total de Ocorrências: {len(issues)}  |  🚨 Erros Críticos (Risco de Crash): {crit_count}  |  ⚠️ Avisos de HUD / Formatação: {warn_count}",
            font=("Segoe UI", 10, "bold"),
            foreground="#c62828" if crit_count > 0 else "#1b5e20"
        )
        lbl_summary.pack(side="left")

        filter_frame = ttk.Frame(sc_win, padding=(10, 0, 10, 6))
        filter_frame.pack(fill="x")

        show_crit_var = tk.BooleanVar(value=True)
        show_warn_var = tk.BooleanVar(value=True)

        tree_frame = ttk.Frame(sc_win, padding=(10, 0, 10, 8))
        tree_frame.pack(fill="both", expand=True)

        sc_cols = ("sev", "file", "ref", "issue", "pt")
        sc_tree = ttk.Treeview(tree_frame, columns=sc_cols, show="headings", selectmode="browse")
        sc_tree.heading("sev", text="Severidade")
        sc_tree.heading("file", text="Arquivo")
        sc_tree.heading("ref", text="Chave / Identificador")
        sc_tree.heading("issue", text="Inconsistência Detectada")
        sc_tree.heading("pt", text="Texto em Português (PT-BR)")

        sc_tree.column("sev", width=95, anchor="center")
        sc_tree.column("file", width=125, anchor="w")
        sc_tree.column("ref", width=200, anchor="w")
        sc_tree.column("issue", width=250, anchor="w")
        sc_tree.column("pt", width=260, anchor="w")

        sc_scroll = ttk.Scrollbar(tree_frame, orient="vertical", command=sc_tree.yview)
        sc_tree.configure(yscrollcommand=sc_scroll.set)
        sc_tree.pack(side="left", fill="both", expand=True)
        sc_scroll.pack(side="right", fill="y")

        def populate_sc_tree():
            sc_tree.delete(*sc_tree.get_children())
            show_c = show_crit_var.get()
            show_w = show_warn_var.get()
            for idx, item in enumerate(issues):
                sev, f_name, ref, desc, pt_text, en_text, meta = item
                if sev == "🚨 Crítico" and not show_c:
                    continue
                if sev == "⚠️ Aviso" and not show_w:
                    continue
                sc_tree.insert("", "end", iid=str(idx), values=(sev, f_name, ref, desc, pt_text))

        populate_sc_tree()
        ttk.Checkbutton(filter_frame, text="Exibir Erros Críticos (🚨)", variable=show_crit_var, command=populate_sc_tree).pack(side="left", padx=4)
        ttk.Checkbutton(filter_frame, text="Exibir Avisos de HUD (⚠️)", variable=show_warn_var, command=populate_sc_tree).pack(side="left", padx=4)
        ttk.Label(filter_frame, text="💡 Dica: Duplo-clique em qualquer linha para abrir direto no editor!", font=("Segoe UI", 9, "italic"), foreground="#004d99").pack(side="right")

        def goto_selected_issue(event=None):
            sel = sc_tree.selection()
            if not sel:
                return
            idx = int(sel[0])
            item = issues[idx]
            meta = item[6]
            if meta["type"] == "str":
                self.notebook.select(self.tab_str)
                ff = meta.get("ff")
                if ff and ff != self.current_ff_name:
                    # Linha de outro .FF: abre esse .FF na Aba 1 antes de procurar a linha
                    self._load_strs_into_table(ff, os.path.join(self.extracted_str_dir, ff))
                if meta["fname"] in self.current_str_files:
                    # Filtros ativos (busca, só não traduzidos...) escondiam a linha e o clique não fazia nada
                    self.str_filter_var.set(meta["fname"])
                    self.search_var.set("")
                    self.only_untrans_var.set(False)
                    self.only_tag_errors_var.set(False)
                    if self.origin_filter_var is not None:
                        self.origin_filter_var.set(ORIGIN_FILTERS[0])
                    self.refresh_strings_table()
                    self._ensure_all_tree_rows_loaded()
                    iid = f"{meta['fname']}||{meta['ref']}"
                    if self.tree.exists(iid):
                        self.tree.selection_set(iid)
                        self.tree.focus(iid)
                        self.tree.see(iid)
                        self.on_row_select(None)
            elif meta["type"] == "csv":
                self.notebook.select(self.tab_csv)
                idx_str = str(meta["idx"])
                if self.csv_tree.exists(idx_str):
                    self.csv_tree.selection_set(idx_str)
                    self.csv_tree.focus(idx_str)
                    self.csv_tree.see(idx_str)
                    self.on_csv_row_select(None)
            self.root.deiconify()
            self.root.lift()

        sc_tree.bind("<Double-1>", goto_selected_issue)

        bot_frame = ttk.Frame(sc_win, padding=10)
        bot_frame.pack(fill="x")
        ttk.Button(bot_frame, text="🔍 Ir para Linha Selecionada", command=goto_selected_issue).pack(side="left", padx=4)
        ttk.Button(bot_frame, text="🔄 Executar Nova Varredura", command=lambda: (sc_win.destroy(), self.open_sanity_check_dialog())).pack(side="left", padx=4)

        def copy_glyph_test():
            self.root.clipboard_clear()
            self.root.clipboard_append(PTBR_GLYPH_TEST_LINE)
            messagebox.showinfo(
                "Teste de Acentos no Jogo",
                "Linha de teste copiada para a área de transferência:\n\n"
                f"{PTBR_GLYPH_TEST_LINE}\n\n"
                "Como testar: cole-a temporariamente numa linha fácil de ver (ex.: um objetivo do primeiro nível), "
                "compile o .FF, abra o jogo e confira se todos os caracteres aparecem. "
                "Depois restaure a tradução original da linha (Ctrl+Z no editor ou copie de volta).",
                parent=sc_win
            )

        ttk.Button(bot_frame, text="🔤 Copiar Linha de Teste de Acentos", command=copy_glyph_test).pack(side="left", padx=4)
        ttk.Button(bot_frame, text="Fechar", command=sc_win.destroy).pack(side="right", padx=4)

    def open_find_and_replace_dialog(self):
        fr_win = tk.Toplevel(self.root)
        fr_win.title("🔍 Localizar e Substituir — MW1 Translation Studio")
        fr_win.geometry("620x400")
        fr_win.minsize(540, 340)
        fr_win.transient(self.root)

        form_frame = ttk.Frame(fr_win, padding=12)
        form_frame.pack(fill="both", expand=True)

        ttk.Label(form_frame, text="Localizar texto:", font=("Segoe UI", 9, "bold")).grid(row=0, column=0, sticky="w", pady=4)
        find_var = tk.StringVar()
        find_entry = ttk.Entry(form_frame, textvariable=find_var, width=42)
        find_entry.grid(row=0, column=1, sticky="ew", pady=4, padx=(8, 0))
        find_entry.focus_set()

        ttk.Label(form_frame, text="Substituir por:", font=("Segoe UI", 9, "bold")).grid(row=1, column=0, sticky="w", pady=4)
        replace_var = tk.StringVar()
        replace_entry = ttk.Entry(form_frame, textvariable=replace_var, width=42)
        replace_entry.grid(row=1, column=1, sticky="ew", pady=4, padx=(8, 0))

        ttk.Label(form_frame, text="Escopo da Busca:", font=("Segoe UI", 9, "bold")).grid(row=2, column=0, sticky="w", pady=8)
        scope_var = tk.StringVar(value="Arquivo .str / Vídeo Atual")
        scope_combo = ttk.Combobox(form_frame, textvariable=scope_var, state="readonly", width=38)
        scope_combo["values"] = [
            "Arquivo .str / Vídeo Atual",
            "Todos os .str do .FF Atual",
            "Todos os .str de Todos os .FFs",
            "Legendas de Vídeo (subtitles.csv)",
            "Global (Todos os .str + Legendas de Vídeo)"
        ]
        scope_combo.grid(row=2, column=1, sticky="ew", pady=8, padx=(8, 0))

        opts_frame = ttk.Frame(form_frame)
        opts_frame.grid(row=3, column=1, sticky="w", pady=4, padx=(8, 0))
        case_var = tk.BooleanVar(value=False)
        whole_word_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(opts_frame, text="Diferenciar maiúsculas/minúsculas", variable=case_var).pack(anchor="w")
        ttk.Checkbutton(opts_frame, text="Apenas palavras inteiras", variable=whole_word_var).pack(anchor="w")

        lbl_status = ttk.Label(form_frame, text="Insira o texto e escolha a ação desejada.", foreground="#555555")
        lbl_status.grid(row=4, column=0, columnspan=2, sticky="w", pady=(12, 4))

        form_frame.columnconfigure(1, weight=1)

        self._find_current_index = -1

        def _current_ff_entries(only_file=None):
            out = []
            for fname, info in self.current_str_files.items():
                if only_file and only_file != "Todos" and fname != only_file:
                    continue
                for ref_id in info["order"]:
                    out.append(("str", f"{fname}||{ref_id}", info["entries"][ref_id], "pt", self.current_ff_name))
            return out

        def _all_ff_entries():
            # Ordem estável (independe de qual .FF está aberto) para que o índice da busca continue válido
            out = []
            ff_names = []
            if os.path.isdir(self.extracted_str_dir):
                ff_names = sorted(
                    d for d in os.listdir(self.extracted_str_dir)
                    if os.path.isdir(os.path.join(self.extracted_str_dir, d)) and is_singleplayer_ff(d)
                )
            if self.current_ff_name and self.current_ff_name not in ff_names:
                ff_names.insert(0, self.current_ff_name)
            for ff in ff_names:
                if ff == self.current_ff_name:
                    out.extend(_current_ff_entries())
                    continue
                ff_dir = os.path.join(self.extracted_str_dir, ff)
                for fname in sorted(os.listdir(ff_dir)):
                    if not fname.lower().endswith(".str"):
                        continue
                    order, entries = self._parse_str_file_entries(os.path.join(ff_dir, fname))
                    for ref_id in order:
                        out.append(("str", f"{fname}||{ref_id}", entries[ref_id], "pt", ff))
            return out

        def _csv_entries():
            return [("csv", item["idx"], item, "pt", None) for item in self.csv_rows_data]

        def _get_target_entries():
            sc = scope_var.get()
            if sc == "Arquivo .str / Vídeo Atual":
                tab_idx = self.notebook.index(self.notebook.select())
                if tab_idx == 1:
                    return _csv_entries()
                return _current_ff_entries(self.str_filter_var.get())
            if sc == "Todos os .str do .FF Atual":
                return _current_ff_entries()
            if sc == "Todos os .str de Todos os .FFs":
                return _all_ff_entries()
            if sc == "Legendas de Vídeo (subtitles.csv)":
                return _csv_entries()
            if sc == "Global (Todos os .str + Legendas de Vídeo)":
                return _all_ff_entries() + _csv_entries()
            return []

        def _make_pattern(find_txt):
            esc = re.escape(find_txt)
            if whole_word_var.get():
                esc = r'\b' + esc + r'\b'
            flags = 0 if case_var.get() else re.IGNORECASE
            return re.compile(esc, flags)

        def _store_new_value(kind, uid, item, k, new_val):
            """Grava o novo texto no item, no banco global e na tabela visível. Retorna o REF alterado (ou None)."""
            item[k] = new_val
            if kind == "str":
                fname, ref_id = uid.split("||", 1)
                if new_val.strip():
                    self.global_translations[ref_id] = new_val
                else:
                    self.global_translations.pop(ref_id, None)
                return ref_id
            self.csv_custom_pt_map[item["row_key"]] = new_val
            if item["ref_id"].startswith("VIDSUBTITLES_"):
                self.csv_custom_pt_map[item["ref_id"]] = new_val
                if new_val.strip():
                    self.global_translations[item["ref_id"]] = new_val
                else:
                    self.global_translations.pop(item["ref_id"], None)
            if self.csv_tree.exists(str(uid)):
                time_str = f"{item['start']} ➔ {item['end']}"
                self.csv_tree.item(str(uid), values=(uid + 1, item["movie"], time_str, item["ref_id"], item["en"], new_val))
            return None

        def _resync_open_ff(changed_refs):
            """Atualiza o .FF aberto (e o editor) com os valores do banco global após substituições."""
            if not changed_refs:
                return
            for fname, info in self.current_str_files.items():
                for ref_id in info["order"]:
                    if ref_id in changed_refs:
                        val = self.global_translations.get(ref_id, "")
                        info["entries"][ref_id]["pt"] = val
                        iid = f"{fname}||{ref_id}"
                        if self.tree.exists(iid):
                            vals = list(self.tree.item(iid, "values"))
                            if len(vals) >= 4:
                                vals[3] = val
                                self.tree.item(iid, values=vals)
            if self.current_selection and self.current_selection[1] in changed_refs:
                fname, ref_id = self.current_selection
                val = self.current_str_files.get(fname, {}).get("entries", {}).get(ref_id, {}).get("pt", "")
                self._loading_row_text = True
                try:
                    self.txt_pt.delete("1.0", "end")
                    self.txt_pt.insert("1.0", val)
                    self._apply_text_highlighting(self.txt_pt)
                finally:
                    self._loading_row_text = False
                self._update_char_counter(val, self.lbl_char_count)
                self._str_editor_baseline = self.txt_pt.get("1.0", "end-1c")
            self._propagate_refs_to_csv(changed_refs)
            self._update_str_progress_label()

        def _refresh_csv_editor_if(idx_set):
            if self.current_csv_index is not None and self.current_csv_index in idx_set:
                val = self.csv_rows_data[self.current_csv_index].get("pt", "")
                self._loading_csv_row_text = True
                try:
                    self.txt_csv_pt.delete("1.0", "end")
                    self.txt_csv_pt.insert("1.0", val)
                    self._apply_text_highlighting(self.txt_csv_pt)
                finally:
                    self._loading_csv_row_text = False
                self._update_char_counter(val, self.lbl_csv_char_count)
                self._csv_editor_baseline = self.txt_csv_pt.get("1.0", "end-1c")

        def find_next():
            f_txt = find_var.get()
            if not f_txt:
                lbl_status.config(text="⚠️ Digite o termo a ser localizado!", foreground="#c62828")
                return
            pat = _make_pattern(f_txt)
            targets = _get_target_entries()
            if not targets:
                lbl_status.config(text="Nenhuma linha no escopo selecionado.", foreground="#555555")
                return

            start_idx = (self._find_current_index + 1) % len(targets)
            found = False
            for step in range(len(targets)):
                cur_i = (start_idx + step) % len(targets)
                kind, uid, item, k, ff = targets[cur_i]
                pt_text = item.get(k, "")
                if pat.search(pt_text):
                    self._find_current_index = cur_i
                    found = True
                    if kind == "str":
                        self.notebook.select(self.tab_str)
                        fname, ref_id = uid.split("||", 1)
                        if ff and ff != self.current_ff_name:
                            self._load_strs_into_table(ff, os.path.join(self.extracted_str_dir, ff))
                        if self.str_filter_var.get() not in ("Todos", fname) or self.search_var.get() \
                                or self.only_untrans_var.get() or self.only_tag_errors_var.get():
                            self.str_filter_var.set("Todos")
                            self.only_untrans_var.set(False)
                            self.only_tag_errors_var.set(False)
                            self.search_var.set("")
                            self.refresh_strings_table()
                        self._ensure_all_tree_rows_loaded()
                        if self.tree.exists(uid):
                            self.tree.selection_set(uid)
                            self.tree.see(uid)
                            self.on_row_select(None)
                    elif kind == "csv":
                        self.notebook.select(self.tab_csv)
                        idx_str = str(uid)
                        if self.csv_tree.exists(idx_str):
                            self.csv_tree.selection_set(idx_str)
                            self.csv_tree.see(idx_str)
                            self.on_csv_row_select(None)
                    where = f"{ff}.ff / {uid}" if (kind == "str" and ff) else str(uid)
                    lbl_status.config(text=f"Encontrado em: {where}", foreground="#1b5e20")
                    break
            if not found:
                lbl_status.config(text=f"'{f_txt}' não encontrado no escopo.", foreground="#c62828")

        def replace_current():
            f_txt = find_var.get()
            r_txt = replace_var.get()
            if not f_txt:
                return
            pat = _make_pattern(f_txt)
            targets = _get_target_entries()
            cur_i = self._find_current_index
            if 0 <= cur_i < len(targets):
                kind, uid, item, k, ff = targets[cur_i]
                curr_val = item.get(k, "")
                if pat.search(curr_val):
                    new_val = pat.sub(lambda _m: r_txt, curr_val)
                    self._push_bulk_undo(f"Substituir ('{f_txt}' ➔ '{r_txt}')", {uid: curr_val})
                    changed_ref = _store_new_value(kind, uid, item, k, new_val)
                    if changed_ref:
                        _resync_open_ff({changed_ref})
                    else:
                        _refresh_csv_editor_if({uid})
                        self._update_csv_status_label()
                    self._mark_dirty(True)
                    self._schedule_auto_save()
                    lbl_status.config(text="Substituição realizada nesta linha.", foreground="#1b5e20")
            find_next()

        def replace_all():
            f_txt = find_var.get()
            r_txt = replace_var.get()
            if not f_txt:
                messagebox.showwarning("Aviso", "Digite o texto a ser localizado!", parent=fr_win)
                return
            targets = _get_target_entries()
            if not targets:
                return
            pat = _make_pattern(f_txt)

            if not messagebox.askyesno(
                "Confirmar Substituição em Massa",
                f"Deseja substituir todas as ocorrências de '{f_txt}' por '{r_txt}' no escopo selecionado?",
                parent=fr_win
            ):
                return

            self._commit_current_row()
            self._commit_current_csv_row()

            snapshot = {}
            changed_refs = set()
            changed_csv = set()
            replaced_lines = 0
            total_occurrences = 0

            for kind, uid, item, k, ff in targets:
                curr_val = item.get(k, "")
                matches = pat.findall(curr_val)
                if not matches:
                    continue
                if kind == "str":
                    ref_id = uid.split("||", 1)[1]
                    if ref_id in changed_refs:
                        continue  # mesma chave já tratada (o banco global é indexado por REFERENCE)
                if uid not in snapshot:
                    snapshot[uid] = curr_val
                new_val = pat.sub(lambda _m: r_txt, curr_val)
                total_occurrences += len(matches)
                replaced_lines += 1
                changed_ref = _store_new_value(kind, uid, item, k, new_val)
                if changed_ref:
                    changed_refs.add(changed_ref)
                else:
                    changed_csv.add(uid)

            if snapshot:
                self._push_bulk_undo(f"Substituir Tudo ('{f_txt}' ➔ '{r_txt}')", snapshot)
                self._mark_dirty(True)
                _resync_open_ff(changed_refs)
                _refresh_csv_editor_if(changed_csv)
                self.save_translations_to_json(silent=True)
                if changed_csv:
                    self.save_csv_translations(show_msg=False)
                self.refresh_strings_table()
                self.refresh_csv_tree()

            lbl_status.config(
                text=f"✅ Concluído: {total_occurrences} ocorrência(s) em {replaced_lines} linha(s).",
                foreground="#1b5e20"
            )
            messagebox.showinfo(
                "Substituição em Massa Concluída",
                f"⚡ Substituição concluída com sucesso!\n\n"
                f"Ocorrências substituídas: {total_occurrences}\n"
                f"Linhas modificadas: {replaced_lines}\n\n"
                f"Dica: Se precisar reverter, utilize o botão '↩️ Desfazer Ação em Lote' (Ctrl+Shift+Z)!",
                parent=fr_win
            )

        btn_bar = ttk.Frame(fr_win, padding=10)
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="🔍 Localizar Próximo", command=find_next).pack(side="left", padx=4)
        ttk.Button(btn_bar, text="🔄 Substituir Atual", command=replace_current).pack(side="left", padx=4)
        ttk.Button(btn_bar, text="⚡ Substituir Todos", command=replace_all).pack(side="left", padx=4)
        ttk.Button(btn_bar, text="Fechar", command=fr_win.destroy).pack(side="right", padx=4)

    def show_campaign_report(self):
        game_path = self.game_dir.get().strip()
        zone_dir = game_zone_dir(game_path)

        report_win = tk.Toplevel(self.root)
        report_win.title("📊 Relatório de Progresso — Call of Duty 4: Modern Warfare (2007)")
        report_win.geometry("860x620")
        report_win.transient(self.root)

        txt_rep = tk.Text(report_win, font=("Consolas", 10), bg="#1e1e1e", fg="#e0e0e0", wrap="none")
        scroll_y = ttk.Scrollbar(report_win, orient="vertical", command=txt_rep.yview)
        scroll_x = ttk.Scrollbar(report_win, orient="horizontal", command=txt_rep.xview)
        txt_rep.configure(yscrollcommand=scroll_y.set, xscrollcommand=scroll_x.set)

        scroll_y.pack(side="right", fill="y")
        scroll_x.pack(side="bottom", fill="x")
        txt_rep.pack(fill="both", expand=True, padx=10, pady=10)

        btn_bar = ttk.Frame(report_win, padding=(10, 0, 10, 10))
        btn_bar.pack(fill="x")

        lines = []
        lines.append("=========================================================================================")
        lines.append("       RELATÓRIO GERAL DE LOCALIZAÇÃO — CALL OF DUTY 4: MODERN WARFARE (2007)")
        lines.append(f"       Gerado em: {time.strftime('%d/%m/%Y às %H:%M:%S')}   |   Autor: Caikera")
        lines.append("=========================================================================================\n")

        lines.append(f"{'ARQUIVO .FF':<28} | {'STATUS':<15} | {'STRINGS':<15} | {'PALAVRAS':<12} | {'PROGRESSO':<10}")
        lines.append("-" * 89)

        total_ff_strings = 0
        total_ff_translated = 0
        total_ff_words = 0
        extracted_count = 0
        origin_rows = []  # (ff_file, contagens por origem)
        origin_totals = {"cr": 0, "auto": 0, "manual": 0, "revisor": 0, "desconhecida": 0, "revisadas": 0}

        ff_candidates = []
        # Só a campanha: os .FF do multiplayer (mapas mp_*, *_load, localized_*_mp...) não entram no relatório
        if os.path.isdir(zone_dir):
            ff_candidates = sorted([f for f in os.listdir(zone_dir)
                                    if f.lower().endswith(".ff") and is_singleplayer_ff(f)])
        elif os.path.isdir(self.extracted_str_dir):
            ff_candidates = sorted([f"{d}.ff" for d in os.listdir(self.extracted_str_dir) if is_singleplayer_ff(d)])

        for ff_file in ff_candidates:
            ff_base = ff_file[:-3] if ff_file.lower().endswith(".ff") else ff_file
            str_dir = os.path.join(self.extracted_str_dir, ff_base)
            if os.path.isdir(str_dir):
                extracted_count += 1
                ff_total = 0
                ff_trans = 0
                ff_words = 0
                ff_orig = {"cr": 0, "auto": 0, "manual": 0, "revisor": 0, "desconhecida": 0, "revisadas": 0}
                for sf in os.listdir(str_dir):
                    if sf.lower().endswith(".str"):
                        _, data = self._parse_str_file_entries(os.path.join(str_dir, sf))
                        for rid, rinfo in data.items():
                            ff_total += 1
                            pt_val = self.global_translations.get(rid, rinfo.get("pt", "")).strip()
                            if pt_val:
                                ff_trans += 1
                                ff_words += len(pt_val.split())
                                grp = self._origin_group(rid)
                                if grp:
                                    ff_orig[grp] += 1
                                if self._is_reviewed(rid) or grp == "revisor":
                                    ff_orig["revisadas"] += 1
                for k, v in ff_orig.items():
                    origin_totals[k] += v
                origin_rows.append((ff_file, ff_total - ff_trans, ff_orig))
                total_ff_strings += ff_total
                total_ff_translated += ff_trans
                total_ff_words += ff_words
                pct = (ff_trans / ff_total * 100.0) if ff_total > 0 else 0.0
                status_str = "Extraído" if ff_trans < ff_total else "100% Concluído"
                lines.append(f"{ff_file:<28} | {status_str:<15} | {ff_trans:>5}/{ff_total:<9} | {ff_words:>8,}     | {pct:>6.1f}%")
            else:
                lines.append(f"{ff_file:<28} | {'Pendente':<15} | {'—':<15} | {'—':<12} | {'0.0%':<10}")

        if origin_rows:
            lines.append("\n" + "=" * 89)
            lines.append(" ORIGEM DAS TRADUÇÕES POR .FF  (MWR = oficial do Remastered | AUTO = DeepL/Google)")
            lines.append("-" * 89)
            lines.append(
                f"{'ARQUIVO .FF':<28} | {'MWR':>6} | {'AUTO':>6} | {'MANUAL':>6} | {'REVISOR':>7} | "
                f"{'DESC.':>6} | {'REVISADAS':>9} | {'FALTAM':>6}"
            )
            lines.append("-" * 89)
            total_missing = 0
            for ff_file, missing_cnt, o in origin_rows:
                total_missing += missing_cnt
                lines.append(
                    f"{ff_file:<28} | {o['cr']:>6} | {o['auto']:>6} | {o['manual']:>6} | {o['revisor']:>7} | "
                    f"{o['desconhecida']:>6} | {o['revisadas']:>9} | {missing_cnt:>6}"
                )
            o = origin_totals
            lines.append("-" * 89)
            lines.append(
                f"{'TOTAL':<28} | {o['cr']:>6} | {o['auto']:>6} | {o['manual']:>6} | {o['revisor']:>7} | "
                f"{o['desconhecida']:>6} | {o['revisadas']:>9} | {total_missing:>6}"
            )

        lines.append("\n" + "=" * 89)
        lines.append(" VÍDEOS & CINEMATICS (video/subtitles.csv)")
        lines.append("-" * 89)
        csv_total = len(self.csv_rows_data)
        csv_trans = sum(1 for item in self.csv_rows_data if item["pt"].strip())
        csv_words = sum(len(item["pt"].split()) for item in self.csv_rows_data if item["pt"].strip())
        csv_pct = (csv_trans / csv_total * 100.0) if csv_total > 0 else 0.0
        lines.append(f"{'video/subtitles.csv':<28} | {'Carregado':<15} | {csv_trans:>5}/{csv_total:<9} | {csv_words:>8,}     | {csv_pct:>6.1f}%\n")

        grand_total = total_ff_strings + csv_total
        grand_trans = total_ff_translated + csv_trans
        grand_words = total_ff_words + csv_words
        grand_pct = (grand_trans / grand_total * 100.0) if grand_total > 0 else 0.0

        lines.append("=" * 89)
        lines.append(" RESUMO EXECUTIVO")
        lines.append("-" * 89)
        lines.append(f" • FastFiles Detectados: {len(ff_candidates)} ({extracted_count} extraídos)")
        lines.append(f" • Total Geral de Falas / Strings: {grand_total:,}")
        lines.append(f" • Falas / Strings Traduzidas: {grand_trans:,} ({grand_pct:.1f}%)")
        lines.append(f" • Total de Palavras em Português: {grand_words:,}")
        lines.append("=========================================================================================\n")

        report_text = "\n".join(lines)
        txt_rep.insert("1.0", report_text)
        txt_rep.config(state="disabled")

        def copy_rep():
            self.root.clipboard_clear()
            self.root.clipboard_append(report_text)
            messagebox.showinfo("Copiado!", "Relatório copiado para a Área de Transferência!")

        def save_rep():
            dest = filedialog.asksaveasfilename(
                title="Salvar Relatório",
                defaultextension=".txt",
                filetypes=[("Arquivo de Texto", "*.txt"), ("Todos os Arquivos", "*.*")],
                initialfile="relatorio_traducao_cod4.txt"
            )
            if dest:
                with open(dest, "w", encoding="utf-8") as rf:
                    rf.write(report_text)
                messagebox.showinfo("Salvo!", f"Relatório salvo em:\n{dest}")

        ttk.Button(btn_bar, text="📋 Copiar Relatório", command=copy_rep).pack(side="left", padx=5)
        ttk.Button(btn_bar, text="💾 Salvar Relatório (.txt)", command=save_rep).pack(side="left", padx=5)
        ttk.Button(btn_bar, text="Fechar", command=report_win.destroy).pack(side="right", padx=5)

    def _setup_text_highlight_tags(self, widget):
        widget.tag_configure("cod_red", foreground="#d9534f", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_green", foreground="#2e7d32", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_yellow", foreground="#d4ac0d", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_blue", foreground="#1976d2", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_cyan", foreground="#0097a7", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_magenta", foreground="#c2185b", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_white", foreground="#616161", font=("Consolas", 10, "bold"))
        widget.tag_configure("cod_token", foreground="#b76e00", background="#fff3cd", font=("Consolas", 10, "bold"))

    def _apply_text_highlighting(self, widget):
        for tag in ("cod_red", "cod_green", "cod_yellow", "cod_blue", "cod_cyan", "cod_magenta", "cod_white", "cod_token"):
            widget.tag_remove(tag, "1.0", "end")

        content = widget.get("1.0", "end-1c")
        if not content:
            return

        color_map = {
            "1": "cod_red",
            "2": "cod_green",
            "3": "cod_yellow",
            "4": "cod_blue",
            "5": "cod_cyan",
            "6": "cod_magenta",
            "7": "cod_white"
        }

        for m in re.finditer(r'\^([0-9])', content):
            color_num = m.group(1)
            tag_name = color_map.get(color_num, "cod_white")
            start = f"1.0 + {m.start()} chars"
            end = f"1.0 + {m.end()} chars"
            widget.tag_add(tag_name, start, end)

        for m in re.finditer(r'(\[\{[^\}]+\}\]|&&\d+|%[sdiuf])', content):
            start = f"1.0 + {m.start()} chars"
            end = f"1.0 + {m.end()} chars"
            widget.tag_add("cod_token", start, end)
