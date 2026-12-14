# -*- coding: utf-8 -*-
"""Persistência: config, bancos JSON, backups rotativos, pastas e auto-detecção."""
from studio_common import *  # noqa: F401,F403


class PersistenceMixin:
    def _mark_dirty(self, is_dirty=True):
        self.unsaved_changes = is_dirty
        if is_dirty:
            self.root.title(f"*{self.base_window_title} — [Alterações não salvas*]")
        else:
            self.root.title(self.base_window_title)

    def _schedule_auto_save(self):
        if self._auto_save_after_id is not None:
            try:
                self.root.after_cancel(self._auto_save_after_id)
            except Exception:
                pass
        self._auto_save_after_id = self.root.after(1500, self._debounced_auto_save)

    def _debounced_auto_save(self):
        self._auto_save_after_id = None
        if self.unsaved_changes:
            self._save_config_and_memory()

    def _on_closing(self):
        for timer_attr in ("_auto_save_after_id", "_search_timer", "_csv_search_timer"):
            tid = getattr(self, timer_attr, None)
            if tid is not None:
                try:
                    self.root.after_cancel(tid)
                except Exception:
                    pass
                setattr(self, timer_attr, None)
        save_ok = True
        try:
            self._commit_current_row()
            self._commit_current_csv_row()
            if self.unsaved_changes:
                save_ok = self._save_config_and_memory()
        except Exception as e:
            logging.error(f"Erro ao salvar no fechamento: {e}")
            self._last_save_error = str(e)
            save_ok = False
        if not save_ok:
            if not messagebox.askyesno(
                "Erro ao Salvar",
                "Não foi possível salvar as alterações no banco JSON:\n"
                f"{getattr(self, '_last_save_error', '')}\n\n"
                "Deseja fechar mesmo assim? (as alterações não salvas serão PERDIDAS)",
                icon="warning"
            ):
                return
        self.stop_batch_flag = True  # lotes em andamento (Aba 1 e vídeos) param no próximo bloco
        self.root.destroy()

    def _global_save_shortcut(self, event=None):
        try:
            curr_tab = self.notebook.select()
            if curr_tab == str(self.tab_csv):
                self.save_csv_translations()
            else:
                self.save_translations_to_json()
        except Exception:
            self.save_translations_to_json()
        return "break"

    def browse_game_dir(self):
        folder = filedialog.askdirectory(
            title="Selecione a pasta raiz do Call of Duty 4 (ou uma pasta com os .ff em inglês do CoD4)")
        if folder:
            self.game_dir.set(folder)
            self._save_config_and_memory()
            self.refresh_ff_list()

    # Pasta do projeto com os .ff em inglês do CoD4 (permite trabalhar sem o jogo instalado)
    LOCAL_COD4_FF_DIRNAMES = ("arquivos em ingles do cod4 de 2007", "cod4_ingles", "zone_english")

    def auto_detect_game_dir(self, silent=False):
        found = None
        if os.name == "nt":
            import winreg
            reg_paths = [
                (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Steam App {STEAM_APP_ID}", "InstallLocation"),
                (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\Steam App {STEAM_APP_ID}", "InstallLocation"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Activision\Call of Duty 4", "InstallPath"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Activision\Call of Duty 4", "InstallPath"),
            ]
            for hkey, subkey, val_name in reg_paths:
                try:
                    with winreg.OpenKey(hkey, subkey) as k:
                        val, _ = winreg.QueryValueEx(k, val_name)
                        if val and os.path.isdir(os.path.join(val, "zone", "english")):
                            found = val
                            break
                except Exception:
                    pass

            if not found:
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
                        steam_p, _ = winreg.QueryValueEx(k, "SteamPath")
                        if steam_p:
                            for folder_name in STEAM_FOLDER_NAMES:
                                cand = os.path.join(steam_p, "steamapps", "common", folder_name)
                                if os.path.isdir(os.path.join(cand, "zone", "english")):
                                    found = cand
                                    break
                except Exception:
                    pass

        if not found:
            typical_paths = []
            for lib in (r"C:\Program Files (x86)\Steam", r"D:\SteamLibrary", r"E:\SteamLibrary", r"F:\SteamLibrary"):
                for folder_name in STEAM_FOLDER_NAMES:
                    typical_paths.append(os.path.join(lib, "steamapps", "common", folder_name))
            typical_paths += [r"C:\Program Files (x86)\Activision\Call of Duty 4 - Modern Warfare",
                              r"C:\Program Files\Activision\Call of Duty 4 - Modern Warfare"]
            for p in typical_paths:
                if os.path.isdir(os.path.join(p, "zone", "english")):
                    found = p
                    break

        if not found:
            # Sem o jogo instalado: a pasta do projeto com os .ff em inglês do CoD4
            for name in self.LOCAL_COD4_FF_DIRNAMES:
                p = os.path.join(self.base_dir, name)
                if os.path.isdir(p) and os.path.isfile(os.path.join(p, f"{VIDEO_CSV_FF}.ff")):
                    found = p
                    break

        if found:
            self.game_dir.set(os.path.abspath(found))
            self._save_config_and_memory()
            self.refresh_ff_list()
            if not silent:
                messagebox.showinfo("CoD4 Encontrado!", f"{GAME_TITLE} detectado com sucesso em:\n{found}")
            return True
        else:
            if not silent:
                messagebox.showwarning(
                    "Não Encontrado",
                    "Não foi possível detectar a pasta do CoD4 automaticamente.\n"
                    "Use o botão 'Procurar...' para selecionar a pasta do jogo (ou uma pasta com os .ff em inglês).")
            return False

    def auto_detect_oat_dir(self, silent=False):
        """O OAT é sempre o da pasta OAT ao lado do Studio (cada Studio tem o seu). Confere se ele foi copiado."""
        self.oat_dir.set(self.local_oat_dir)
        ok = oat_is_installed(self.local_oat_dir)
        self._update_oat_status_label()
        if not silent:
            if ok:
                messagebox.showinfo("OAT Pronto", f"O OpenAssetTools deste Studio está em:\n{self.local_oat_dir}")
            else:
                messagebox.showwarning(
                    "OAT Não Encontrado",
                    "Copie TODO o conteúdo do OpenAssetTools (Linker.exe, Unlinker.exe, ImageConverter.exe, as .dll "
                    f"e a pasta raw) para a pasta do OAT deste Studio:\n\n{self.local_oat_dir}\n\n"
                    "Cada Studio usa o seu próprio OAT, para um não mexer nos arquivos de trabalho do outro.")
        return ok

    def _update_oat_status_label(self):
        lbl = getattr(self, "lbl_oat_status", None)
        if lbl is None:
            return
        if oat_is_installed(self.oat_dir.get().strip()):
            lbl.config(text="✅ OAT pronto", foreground="#1b7e1b")
        else:
            lbl.config(text="⚠️ Copie o OAT para esta pasta", foreground="#c62828")

    def open_oat_folder(self):
        ensure_local_oat_folder(self.base_dir)
        if os.name == "nt":
            os.startfile(self.local_oat_dir)
        else:
            messagebox.showinfo("Pasta do OAT", self.local_oat_dir)

    def _auto_detect_all(self):
        det_g = self.auto_detect_game_dir(silent=True)
        det_o = self.auto_detect_oat_dir(silent=True)
        msgs = []
        msgs.append(f"• CoD4 (Jogo): {self.game_dir.get() if det_g else 'Não encontrado'}")
        msgs.append(f"• OAT (Compilador): {self.oat_dir.get() if det_o else 'Não encontrado'}")
        messagebox.showinfo("Detecção Automática do Ambiente", "\n\n".join(msgs))

    def open_recompiled_folder(self):
        os.makedirs(self.recompiled_dir, exist_ok=True)
        if os.name == "nt":
            os.startfile(self.recompiled_dir)

    # =========================================================================
    # PERSISTÊNCIA EM JSON COM AUTO-BACKUP ROTATIVO (MANTÉM OS ÚLTIMOS 10)
    # =========================================================================
    def _create_rotating_backup(self, keep=10):
        """Copia os bancos JSON atuais do disco para 'translation/backups', mantendo os últimos `keep` de cada."""
        try:
            os.makedirs(self.backups_dir, exist_ok=True)
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            targets = (
                (self.global_json_file, "all_strings_ptbr_backup_"),
                (self.video_csv_json_file, "video_subtitles_ptbr_backup_"),
                (self.meta_json_file, "all_strings_meta_backup_"),
            )
            for src_path, prefix in targets:
                if not (os.path.isfile(src_path) and os.path.getsize(src_path) >= 10):
                    continue
                # Banco ilegível NÃO vira backup: com um arquivo corrompido no disco, cada abertura do Studio
                # empurrava um backup bom para fora da rotação até sobrarem só cópias inválidas
                try:
                    self._read_json_dict(src_path)
                except Exception:
                    logging.error(f"Backup rotativo pulado: '{src_path}' não é um JSON válido.")
                    continue
                shutil.copy2(src_path, os.path.join(self.backups_dir, f"{prefix}{timestamp}.json"))
                bkps = sorted(
                    os.path.join(self.backups_dir, f)
                    for f in os.listdir(self.backups_dir)
                    if f.startswith(prefix) and f.endswith(".json")
                )
                while len(bkps) > keep:
                    oldest = bkps.pop(0)
                    try:
                        os.remove(oldest)
                    except Exception as e:
                        logging.error(f"Não foi possível remover backup antigo '{oldest}': {e}")
        except Exception as e:
            logging.error(f"Erro ao criar backup rotativo: {e}")

    @staticmethod
    def _atomic_write_json(path, data, **dump_kwargs):
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, **dump_kwargs)
        os.replace(tmp, path)

    def _save_config_and_memory(self, commit=True):
        """Salva config + bancos JSON. Retorna True se tudo foi gravado com sucesso.

        commit=False evita reler as caixas de texto do editor (usado após traduções em lote,
        quando o editor ainda pode exibir o texto antigo da linha selecionada)."""
        try:
            if commit:
                self._commit_current_row()
                self._commit_current_csv_row()

            self._atomic_write_json(self.config_file, {
                    "game_dir": self.game_dir.get(),
                    "oat_dir": self.oat_dir.get(),
                    "api_provider": self.api_provider_var.get(),
                    "deepl_api_key": self.deepl_key_var.get().strip(),
                    "inst_exe_name": self.inst_exe_name_var.get().strip(),
                    "inst_win_title": self.inst_win_title_var.get().strip(),
                    "inst_header": self.inst_header_var.get().strip(),
                    "inst_version": self.inst_version_var.get().strip(),
                    "inst_author": self.inst_author_var.get().strip(),
                    "inst_discord_lbl": self.inst_discord_lbl_var.get().strip(),
                    "inst_discord_url": self.inst_discord_url_var.get().strip(),
                    "inst_payload_path": self.inst_payload_path_var.get().strip(),
                    "inst_sidebar_img": self.inst_sidebar_img_var.get().strip(),
                    "inst_ico_path": self.inst_ico_path_var.get().strip(),
                    "use_deepl_glossary": bool(self.use_deepl_glossary_var.get()),
                    "deepl_glossary_cache": self.deepl_glossary_cache,
                }, indent=2)

            self._atomic_write_json(self.global_json_file, self.global_translations, ensure_ascii=False, indent=2)
            self._atomic_write_json(self.video_csv_json_file, self.csv_custom_pt_map, ensure_ascii=False, indent=2)

            # Metadados: descarta entradas de linhas que não têm mais tradução
            for ref_id in [r for r in self.translation_meta if not self.global_translations.get(r, "").strip()]:
                self.translation_meta.pop(ref_id, None)
            self._atomic_write_json(self.meta_json_file, self.translation_meta, ensure_ascii=False, indent=1)

            self._mark_dirty(False)
            self._last_save_error = None
            return True
        except Exception as e:
            logging.error(f"Erro ao salvar configurações/JSON: {e}")
            self._last_save_error = str(e)
            return False

    @staticmethod
    def _read_json_dict(path):
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("o conteúdo não é um objeto JSON { chave: valor }")
        return data

    def _load_json_db_safely(self, path, legacy_path, backup_prefix, label):
        """Carrega um banco JSON sem nunca permitir que um arquivo corrompido seja sobrescrito por um banco vazio.

        • Arquivo ausente  -> tenta o banco legado da raiz (migração).
        • Arquivo inválido -> preserva o arquivo como '.corrompido_<data>.json', tenta o backup rotativo
                              mais recente e avisa o usuário."""
        if not os.path.isfile(path):
            if legacy_path and os.path.isfile(legacy_path):
                try:
                    data = self._read_json_dict(legacy_path)
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)
                    return data
                except Exception as e:
                    logging.error(f"Falha ao migrar banco legado '{legacy_path}': {e}")
            return {}

        try:
            return self._read_json_dict(path)
        except Exception as load_err:
            logging.error(f"Banco '{path}' inválido: {load_err}")

        ts = time.strftime("%Y%m%d_%H%M%S")
        corrupted_copy = os.path.splitext(path)[0] + f".corrompido_{ts}.json"
        try:
            shutil.copy2(path, corrupted_copy)
        except Exception as e:
            corrupted_copy = f"(não foi possível copiar: {e})"

        recovered, recovered_from = {}, None
        if os.path.isdir(self.backups_dir):
            cands = sorted(
                (f for f in os.listdir(self.backups_dir) if f.startswith(backup_prefix) and f.endswith(".json")),
                reverse=True
            )
            for fn in cands:
                try:
                    recovered = self._read_json_dict(os.path.join(self.backups_dir, fn))
                    recovered_from = fn
                    break
                except Exception:
                    continue

        # O que foi recuperado precisa ser gravado no lugar do arquivo corrompido (antes ficava só na memória
        # e, sem nenhuma edição, o arquivo ruim continuava no disco)
        if recovered_from:
            self._recovered_db_on_load = True
            detail = (
                f"Foi carregado o backup automático mais recente:\n{recovered_from} ({len(recovered):,} linhas).\n"
                "Alterações feitas depois desse backup podem estar só na cópia corrompida."
            )
        else:
            detail = "Nenhum backup válido foi encontrado; o Studio vai iniciar com este banco vazio."
        messagebox.showerror(
            "Banco JSON Corrompido",
            f"O arquivo '{label}' não pôde ser lido (JSON inválido).\n\n"
            f"O arquivo original foi preservado em:\n{corrupted_copy}\n\n{detail}"
        )
        return recovered

    @staticmethod
    def _only_text_values(data, label):
        """Descarta entradas que não são texto (ex.: um pacote do LQA mesclado por engano numa versão antiga):
        com elas o Studio quebrava ao contar palavras, filtrar e compilar."""
        bad = [k for k, v in data.items() if not isinstance(v, str)]
        if not bad:
            return data
        logging.error(f"'{label}': {len(bad)} entrada(s) que não são texto foram ignoradas: {bad[:10]}")
        return {k: v for k, v in data.items() if isinstance(v, str)}

    def _preserve_corrupted_config(self, err):
        """Config ilegível: guarda uma cópia antes que o próximo salvamento o sobrescreva com valores padrão
        (a chave do DeepL e os dados do instalador sumiam sem aviso)."""
        ts = time.strftime("%Y%m%d_%H%M%S")
        copy_path = os.path.splitext(self.config_file)[0] + f".corrompido_{ts}.json"
        try:
            shutil.copy2(self.config_file, copy_path)
        except Exception as e:
            copy_path = f"(não foi possível copiar: {e})"
        messagebox.showwarning(
            "Configuração Corrompida",
            f"O arquivo de configuração '{os.path.basename(self.config_file)}' não pôde ser lido:\n{err}\n\n"
            f"Uma cópia foi guardada em:\n{copy_path}\n\n"
            "O Studio vai abrir com as configurações padrão. A sua chave do DeepL e os dados do instalador "
            "continuam na cópia: abra-a no Bloco de Notas para recuperá-los."
        )

    def _load_config_and_memory(self):
        self._recovered_db_on_load = False
        if os.path.isfile(self.config_file):
            try:
                # utf-8-sig: config editado no Bloco de Notas (com BOM) era ignorado inteiro e, no próximo
                # salvamento, a chave do DeepL e as pastas eram gravadas vazias por cima
                with open(self.config_file, "r", encoding="utf-8-sig") as cf:
                    cfg = json.load(cf)
                if not isinstance(cfg, dict):
                    raise ValueError("o conteúdo não é um objeto JSON")
                self.game_dir.set(cfg.get("game_dir") or cfg.get("cod4_dir", ""))
                # O OAT não vem mais do config: é sempre a pasta OAT ao lado do Studio (ver auto_detect_oat_dir)
                p_prov = cfg.get("api_provider") or cfg.get("provider")
                if p_prov:
                    self.api_provider_var.set(p_prov)
                d_key = cfg.get("deepl_api_key") or cfg.get("deepl_key")
                if d_key:
                    self.deepl_key_var.set(d_key)
                e_name = cfg.get("inst_exe_name") or cfg.get("exe_name")
                if e_name:
                    self.inst_exe_name_var.set(e_name)
                w_title = cfg.get("inst_win_title") or cfg.get("win_title")
                if w_title:
                    self.inst_win_title_var.set(w_title)
                w_hdr = cfg.get("inst_header") or cfg.get("welcome_hdr")
                if w_hdr:
                    self.inst_header_var.set(w_hdr)
                if cfg.get("inst_version") or cfg.get("version"):
                    self.inst_version_var.set(cfg.get("inst_version") or cfg.get("version"))
                if cfg.get("inst_author") or cfg.get("author"):
                    self.inst_author_var.set(cfg.get("inst_author") or cfg.get("author"))
                if cfg.get("inst_discord_lbl") or cfg.get("discord_label"):
                    self.inst_discord_lbl_var.set(cfg.get("inst_discord_lbl") or cfg.get("discord_label"))
                if cfg.get("inst_discord_url") or cfg.get("discord_url"):
                    self.inst_discord_url_var.set(cfg.get("inst_discord_url") or cfg.get("discord_url"))
                p_load = cfg.get("inst_payload_path") or cfg.get("dat_path")
                if p_load:
                    self.inst_payload_path_var.set(p_load)
                s_img = cfg.get("inst_sidebar_img") or cfg.get("side_img_path")
                if s_img:
                    self.inst_sidebar_img_var.set(s_img)
                i_ico = cfg.get("inst_ico_path") or cfg.get("icon_path")
                if i_ico:
                    self.inst_ico_path_var.set(i_ico)
                self.use_deepl_glossary_var.set(bool(cfg.get("use_deepl_glossary", True)))
                g_cache = cfg.get("deepl_glossary_cache")
                if isinstance(g_cache, dict):
                    self.deepl_glossary_cache = g_cache
            except Exception as e:
                logging.error(f"Falha ao ler '{self.config_file}': {e}")
                self._preserve_corrupted_config(e)

        # 1. Banco global all_strings_ptbr.json (translation\translated\json)
        self.global_translations = self._load_json_db_safely(
            self.global_json_file,
            legacy_path=os.path.join(self.base_dir, "cod4_traducoes_db.json"),
            backup_prefix="all_strings_ptbr_backup_",
            label="all_strings_ptbr.json"
        )
        self.global_translations = self._only_text_values(self.global_translations, "all_strings_ptbr.json")

        # 2. Mapa das legendas de vídeo video_subtitles_ptbr.json
        self.csv_custom_pt_map = self._load_json_db_safely(
            self.video_csv_json_file,
            legacy_path=os.path.join(self.base_dir, "cod4_video_subtitles_db.json"),
            backup_prefix="video_subtitles_ptbr_backup_",
            label="video_subtitles_ptbr.json"
        )
        self.csv_custom_pt_map = self._only_text_values(self.csv_custom_pt_map, "video_subtitles_ptbr.json")

        # 3. Metadados por linha (origem / revisão)
        meta_existed = os.path.isfile(self.meta_json_file)
        self.translation_meta = self._load_json_db_safely(
            self.meta_json_file,
            legacy_path=None,
            backup_prefix="all_strings_meta_backup_",
            label="all_strings_meta.json"
        )
        if not meta_existed and self.global_translations:
            # Primeira execução com metadados: identifica o que já é tradução oficial do MWR
            marked = self._infer_initial_meta_from_mwr()
            if marked:
                self._atomic_write_json(self.meta_json_file, self.translation_meta, ensure_ascii=False, indent=1)
        self._backfill_mwr_import_marks()

        if not self.game_dir.get().strip():
            self.auto_detect_game_dir(silent=True)
        elif self.game_dir.get().strip():
            self.refresh_ff_list()

        self.oat_dir.set(self.local_oat_dir)
        self._update_oat_status_label()

        self.refresh_strings_table()
        self._mark_dirty(False)
        if getattr(self, "_recovered_db_on_load", False):
            # Grava já o banco recuperado do backup no lugar do arquivo corrompido (o original ficou preservado
            # como '.corrompido_<data>.json')
            self._save_config_and_memory(commit=False)

    def save_translations_to_json(self, silent=False):
        self._commit_current_row()
        self._commit_current_csv_row()
        self._create_rotating_backup()
        saved_ok = self._save_config_and_memory()
        self._update_str_progress_label()
        self._update_csv_status_label()
        if not saved_ok:
            messagebox.showerror(
                "Erro ao Salvar",
                "Não foi possível gravar o banco JSON no disco!\n\n"
                f"{getattr(self, '_last_save_error', '')}\n\n"
                "As traduções continuam na memória. Verifique se o arquivo não está aberto/bloqueado e tente novamente."
            )
            return False
        if not silent:
            messagebox.showinfo(
                "Salvo com Sucesso",
                f"Traduções salvas no banco JSON (com backup rotativo automático)!\n"
                f"Total acumulado: {len(self.global_translations)} linhas."
            )
