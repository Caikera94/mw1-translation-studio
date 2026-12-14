# -*- coding: utf-8 -*-
"""Extração (Unlinker), geração de .str/.zone, compilação (Linker) e pacote .DAT."""
from studio_common import *  # noqa: F401,F403


class BuildMixin:
    # =========================================================================
    # PASSO 1: DESCOMPACTAR .FF, SALVAR .STR E LIMPAR LIXO DO OAT NA HORA
    # =========================================================================
    def _clean_zone_content(self, raw_zone_text, required_str_files=None, is_common=False):
        """Limpa o .zone do OAT. is_common = este é o .FF do video/subtitles.csv (no CoD4, o code_post_gfx)."""
        lines = raw_zone_text.splitlines(keepends=True)
        clean = []
        for ln in lines:
            stripped = ln.strip()
            if re.match(r'^\s*localize\s*,\s*patch\d+\s*$', stripped, flags=re.IGNORECASE):
                continue
            if re.match(r'^\s*rawfile\s*,\s*video/subtitles\.csv\s*$', stripped, flags=re.IGNORECASE):
                continue
            if not is_common and re.match(r'^\s*stringtable\s*,\s*video/subtitles\.csv\s*$', stripped, flags=re.IGNORECASE):
                continue
            clean.append(ln)

        joined = "".join(clean)

        if required_str_files:
            for sf in required_str_files:
                s_base = os.path.splitext(sf)[0]
                if not re.search(rf'^\s*localize\s*,\s*{re.escape(s_base)}\s*$', joined, flags=re.MULTILINE | re.IGNORECASE):
                    if not joined.endswith("\n"):
                        joined += "\n"
                    joined += f"localize,{s_base}\n"

        if is_common:
            if not re.search(r'^\s*stringtable\s*,\s*video/subtitles\.csv\s*$', joined, flags=re.MULTILINE | re.IGNORECASE):
                if not joined.endswith("\n"):
                    joined += "\n"
                joined += "stringtable,video/subtitles.csv\n"

        return joined

    def _translated_game_ff_reason(self, ff_name, game_path):
        """Motivo pelo qual o .FF do jogo NÃO é o original em inglês (ou None se parece original).

        Extrair um .FF já traduzido grava o português como se fosse o inglês (LANG_ENGLISH) nos .str de
        'translation/exported/str'. Isso estragaria o inglês usado na restauração do instalador (str_en),
        no porte do MWR e na tradução automática."""
        zone_dir = game_zone_dir(game_path)
        if os.path.isfile(os.path.join(zone_dir, STATUS_FILENAME)):
            return f"a tradução está instalada no seu jogo (arquivo {STATUS_FILENAME} em zone\\english)"
        game_ff = os.path.join(zone_dir, f"{ff_name}.ff")
        recompiled = os.path.join(self.recompiled_dir, f"{ff_name}.ff")
        try:
            if (os.path.isfile(game_ff) and os.path.isfile(recompiled)
                    and os.path.getsize(game_ff) == os.path.getsize(recompiled)
                    and self._sha1_of_file(game_ff) == self._sha1_of_file(recompiled)):
                return f"o '{ff_name}.ff' do jogo é a versão traduzida copiada de 'FF_Recompilados'"
        except OSError:
            pass
        return None

    def _unlink_ff_to_zone_raw_and_cache(self, ff_name, game_path, oat_path, overwrite_str=False):
        unlinker = os.path.join(oat_path, "Unlinker.exe")
        game_ff = os.path.join(game_zone_dir(game_path), f"{ff_name}.ff")
        zone_dump_dir = os.path.join(oat_path, "zone_dump")
        if os.path.isdir(zone_dump_dir):
            shutil.rmtree(zone_dump_dir, ignore_errors=True)

        main_search_path = game_main_dir(game_path)
        # Só os textos (localize) e as tabelas (stringtable: video/subtitles.csv). O .zone sai completo do mesmo
        # jeito (lista todos os assets), e a extração fica muito mais rápida: sem despejar imagens/modelos/sons
        cmd = [unlinker, game_ff, "--search-path", main_search_path, "--include-assets", "localize,stringtable"]
        try:
            subprocess.run(
                cmd, cwd=oat_path, capture_output=True, text=True, errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                timeout=300
            )
        except subprocess.TimeoutExpired:
            return False, f"Tempo limite de 5 minutos excedido durante a extração de '{ff_name}.ff'.", 0

        if not os.path.isdir(zone_dump_dir):
            return False, f"Unlinker não gerou zone_dump para '{ff_name}.ff'.", 0

        candidates = [
            os.path.join(zone_dump_dir, OAT_GAME_DIRNAME, ff_name),
            os.path.join(zone_dump_dir, "zone_raw", ff_name),
            os.path.join(zone_dump_dir, ff_name),
        ]
        extracted_ff_dir = next((c for c in candidates if os.path.isdir(c)), None)
        if not extracted_ff_dir:
            shutil.rmtree(zone_dump_dir, ignore_errors=True)
            return False, f"O arquivo '{ff_name}.ff' é um FastFile vazio (39B) e não possui textos.", 0

        loc_dir = os.path.join(extracted_ff_dir, "english", "localizedstrings")
        if not os.path.isdir(loc_dir):
            loc_dir = os.path.join(extracted_ff_dir, "localizedstrings")

        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
        os.makedirs(cache_ff_str_dir, exist_ok=True)
        str_count = 0
        extracted_str_names = []
        if os.path.isdir(loc_dir):
            for fname in sorted(os.listdir(loc_dir)):
                if fname.lower().endswith(".str"):
                    str_count += 1
                    extracted_str_names.append(fname)
                    dst_str = os.path.join(cache_ff_str_dir, fname)
                    if overwrite_str or not os.path.isfile(dst_str):
                        shutil.copy2(os.path.join(loc_dir, fname), dst_str)

        if is_video_csv_ff(ff_name):
            extracted_csv = os.path.join(extracted_ff_dir, "video", "subtitles.csv")
            if os.path.isfile(extracted_csv):
                dst_orig_csv = os.path.join(self.extracted_video_dir, "subtitles.csv")
                shutil.copy2(extracted_csv, dst_orig_csv)

        target_zraw = os.path.join(oat_path, "zone_raw", ff_name)
        if os.path.isdir(target_zraw):
            shutil.rmtree(target_zraw, ignore_errors=True)
        os.makedirs(os.path.join(oat_path, "zone_raw"), exist_ok=True)
        shutil.move(extracted_ff_dir, target_zraw)

        dump_zsrc = os.path.join(zone_dump_dir, "zone_source", f"{ff_name}.zone")
        target_zone_file = os.path.join(target_zraw, "zone_source", f"{ff_name}.zone")
        if os.path.isfile(dump_zsrc):
            os.makedirs(os.path.join(target_zraw, "zone_source"), exist_ok=True)
            shutil.move(dump_zsrc, target_zone_file)

        if os.path.isfile(target_zone_file):
            with open(target_zone_file, "r", encoding="utf-8", errors="replace") as zf:
                cleaned_z = self._clean_zone_content(
                    zf.read(),
                    required_str_files=extracted_str_names,
                    is_common=is_video_csv_ff(ff_name)
                )
            with open(target_zone_file, "w", encoding="utf-8") as zf:
                zf.write(cleaned_z)
            cached_zone_path = os.path.join(self.extracted_zone_dir, f"{ff_name}.zone")
            with open(cached_zone_path, "w", encoding="utf-8") as czf:
                czf.write(cleaned_z)

        # --- LIMPEZA INTELIGENTE AUTOMÁTICA DA PASTA DO OAT ---
        keep_dirs = {"english", "zone_source", "video"} if is_video_csv_ff(ff_name) else {"english", "zone_source"}
        if os.path.isdir(target_zraw):
            for item_name in os.listdir(target_zraw):
                if item_name.lower() not in keep_dirs:
                    item_p = os.path.join(target_zraw, item_name)
                    if os.path.isdir(item_p):
                        shutil.rmtree(item_p, ignore_errors=True)
                    else:
                        try:
                            os.remove(item_p)
                        except Exception:
                            pass

        shutil.rmtree(zone_dump_dir, ignore_errors=True)
        return True, "OK", str_count

    def extract_or_open_selected_ff(self):
        if self.is_busy:
            return
        sel = self.ff_tree.selection()
        if not sel:
            messagebox.showwarning("Aviso", "Selecione um arquivo .FF na lista da esquerda primeiro!")
            return

        ff_name = sel[0]
        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()
        unlinker = os.path.join(oat_path, "Unlinker.exe")

        if not os.path.isdir(game_path) or not os.path.isfile(unlinker):
            messagebox.showerror("Erro", "Verifique se a pasta do CoD4 está correta e se o OAT (Unlinker.exe e Linker.exe) foi copiado para a pasta OAT deste Studio:\n\n" + self.local_oat_dir)
            return

        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
        if os.path.isdir(cache_ff_str_dir) and any(f.endswith(".str") for f in os.listdir(cache_ff_str_dir)):
            resp = messagebox.askyesnocancel(
                "Textos já extraídos",
                f"Os arquivos de texto (.str) de '{ff_name}.ff' já foram extraídos.\n\n"
                f"• Clique em NÃO para abrir os textos imediatamente.\n"
                f"• Clique em SIM para descompactar o '{ff_name}.ff' novamente com o Unlinker."
            )
            if resp is None:
                return
            if not resp:
                self._load_strs_into_table(ff_name, cache_ff_str_dir)
                return

        game_ff = os.path.join(game_zone_dir(game_path), f"{ff_name}.ff")
        if not os.path.isfile(game_ff):
            messagebox.showerror("Erro", f"Arquivo '{game_ff}' não encontrado.")
            return

        reason = self._translated_game_ff_reason(ff_name, game_path)
        if reason:
            messagebox.showerror(
                "O .FF do Jogo Está Traduzido",
                f"Não é seguro descompactar '{ff_name}.ff' agora: {reason}.\n\n"
                "Os textos extraídos seriam o PORTUGUÊS no lugar do inglês original, e isso estragaria a "
                "restauração do instalador e a tradução automática.\n\n"
                "Restaure o inglês original no jogo (pelo instalador ou pelo backup da Steam) e tente de novo."
            )
            return

        self.lbl_active_ff.config(text=f"Descompactando {ff_name}.ff e puxando textos...")

        def _restore_label():
            if self.current_ff_name:
                self.lbl_active_ff.config(text=f".FF Aberto: {self.current_ff_name}.ff")
            else:
                self.lbl_active_ff.config(text="Nenhum .FF aberto")

        def worker():
            self.is_busy = True
            try:
                ok, msg, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path, overwrite_str=True)
                if not ok:
                    self.root.after(0, _restore_label)
                    self.root.after(0, lambda m=msg: messagebox.showinfo("Aviso", m))
                    return
                self.root.after(0, self.refresh_ff_list)
                self.root.after(0, self._load_strs_into_table, ff_name, cache_ff_str_dir)
            except Exception as e:
                # Antes a thread morria em silêncio e o aviso "Descompactando..." ficava na tela para sempre
                logging.error(f"Falha ao descompactar '{ff_name}.ff':\n" + traceback.format_exc())
                self.root.after(0, _restore_label)
                self.root.after(0, lambda err=str(e): messagebox.showerror(
                    "Erro ao Descompactar",
                    f"Não foi possível descompactar '{ff_name}.ff':\n\n{err}\n\n"
                    "Verifique se o jogo, o OAT ou outra janela não estão usando os arquivos e tente novamente."
                ))
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    def extract_checked_ffs_batch(self):
        if self.is_busy:
            return

        target_ffs = sorted(self.checked_ffs)
        if not target_ffs:
            sel = self.ff_tree.selection()
            if sel:
                if messagebox.askyesno(
                    "Usar Arquivos Destacados?",
                    f"Nenhuma caixinha ☑ foi marcada, mas você destacou {len(sel)} arquivo(s) na lista.\n\n"
                    f"Deseja extrair os textos desses {len(sel)} arquivo(s) destacados?"
                ):
                    target_ffs = list(sel)
            if not target_ffs:
                messagebox.showwarning(
                    "Nenhum .FF Marcado",
                    "Marque as caixinhas ☑ nos arquivos .FF que deseja extrair (ou selecione com Shift e clique em '☑ Marcar Shift')."
                )
                return

        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()
        unlinker = os.path.join(oat_path, "Unlinker.exe")

        if not os.path.isdir(game_path) or not os.path.isfile(unlinker):
            messagebox.showerror("Erro", "Verifique se a pasta do CoD4 está correta e se o OAT (Unlinker.exe e Linker.exe) foi copiado para a pasta OAT deste Studio:\n\n" + self.local_oat_dir)
            return

        log_win = tk.Toplevel(self.root)
        log_win.title(f"Extraindo Textos em Lote ({len(target_ffs)} arquivos .FF)")
        log_win.geometry("880x540")
        log_win.transient(self.root)

        txt_log = tk.Text(log_win, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", wrap="word")
        txt_log.pack(fill="both", expand=True, padx=10, pady=(10, 5))

        pbar_var = tk.DoubleVar(value=0.0)
        pbar = ttk.Progressbar(log_win, variable=pbar_var, maximum=len(target_ffs))
        pbar.pack(fill="x", padx=10, pady=(0, 10))

        def safe_log(msg):
            try:
                self.root.after(0, self._append_log, txt_log, msg)
            except Exception:
                pass

        def worker():
            self.is_busy = True
            try:
                safe_log("=====================================================================")
                safe_log(f"INICIANDO EXTRAÇÃO EM LOTE DE {len(target_ffs)} ARQUIVO(S) .FF")
                safe_log("=====================================================================\n")

                extracted_with_str = 0
                empty_or_no_str = 0
                last_valid_ff = None

                for idx, ff_name in enumerate(target_ffs, start=1):
                    reason = self._translated_game_ff_reason(ff_name, game_path)
                    if reason:
                        empty_or_no_str += 1
                        safe_log(f"[{idx}/{len(target_ffs)}] ⛔ '{ff_name}.ff' NÃO extraído: {reason}. "
                                 "Restaure o inglês original no jogo antes de extrair.")
                        self.root.after(0, pbar_var.set, idx)
                        continue
                    safe_log(f"[{idx}/{len(target_ffs)}] Descompactando '{ff_name}.ff' com Unlinker.exe...")
                    ok, msg, str_cnt = self._unlink_ff_to_zone_raw_and_cache(
                        ff_name, game_path, oat_path, overwrite_str=True
                    )
                    if ok and str_cnt > 0:
                        extracted_with_str += 1
                        last_valid_ff = ff_name
                        safe_log(f"    ✅ Extraído e limpo: {str_cnt} arquivo(s) .str salvos.")
                    elif ok and str_cnt == 0:
                        empty_or_no_str += 1
                        safe_log(f"    ⚪ '{ff_name}.ff' descompactado, mas não contém arquivos .str de legenda.")
                    else:
                        empty_or_no_str += 1
                        safe_log(f"    ⚪ {msg}")

                    self.root.after(0, pbar_var.set, idx)
                    self.root.after(0, self.refresh_ff_list)

                safe_log("\n=====================================================================")
                safe_log("🎉 EXTRAÇÃO EM LOTE FINALIZADA (PASTA DO OAT LIMPA AUTOMATICAMENTE)!")
                safe_log(f"   • Arquivos .FF com textos (.str) extraídos: {extracted_with_str}")
                safe_log(f"   • Arquivos .FF sem legendas / vazios: {empty_or_no_str}")
                safe_log("=====================================================================")

                if last_valid_ff:
                    cache_dir = os.path.join(self.extracted_str_dir, last_valid_ff)
                    self.root.after(0, self._load_strs_into_table, last_valid_ff, cache_dir)

            except Exception:
                safe_log("\n[ERRO NA EXTRAÇÃO EM LOTE]:\n" + traceback.format_exc())
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    def _format_safe_str_value(self, raw_str):
        normalized = (
            self._normalize_dashes(raw_str)
            .replace("“", '"')
            .replace("”", '"')
            .replace("‘", "'")
            .replace("’", "'")
        )
        # Desfaz os escapes do .str (\" \n \\) num passo só, da esquerda para a direita: antes o "\\" ficava
        # como estava e o json.dumps o dobrava ("&&1 \\ &&2" virava "&&1 \\\\ &&2" no jogo)
        unescaped = re.sub(r'\\(["n\\])', lambda m: {"n": "\n"}.get(m.group(1), m.group(1)), normalized)
        return json.dumps(unescaped, ensure_ascii=False)[1:-1]

    @staticmethod
    def _with_source_edge_spaces(en_val, pt_val):
        """A tradução vai para o jogo com os mesmos espaços nas pontas do original ("Capture Limit:  " ->
        "Limite de captura:  "). O jogo junta esses textos a valores e a outros textos; sem o espaço, saía
        "Limite de captura:Ativado". O banco guarda a tradução sem os espaços (o editor os remove)."""
        core = pt_val.strip()
        if not core:
            return pt_val
        lead = en_val[:len(en_val) - len(en_val.lstrip(" \t"))]
        trail = en_val[len(en_val.rstrip(" \t")):]
        return lead + core + trail

    def _build_str_file_bytes(self, ff_name, order, entries, use_pt=True):
        out_lines = [
            f'// Dumped from fastfile "{ff_name}".\n',
            'VERSION             "1"\n',
            'CONFIG              "C:/trees/cod3/cod3/bin/StringEd.cfg"\n',
            'FILENOTES           ""\n\n'
        ]
        translated_count = 0
        for r_id in order:
            en_val = entries[r_id]["en"]
            if use_pt:
                pt_val = self.global_translations.get(r_id, "").strip()
                if pt_val:
                    translated_count += 1
                    chosen_txt = self._with_source_edge_spaces(en_val, pt_val)
                else:
                    chosen_txt = en_val
            else:
                chosen_txt = en_val

            safe_txt = self._format_safe_str_value(chosen_txt)
            out_lines.append(f'REFERENCE           {r_id}\n')
            out_lines.append(f'LANG_ENGLISH        "{safe_txt}"\n\n')
        out_lines.append("ENDMARKER\n")
        return "".join(out_lines).encode("windows-1252", errors="replace"), translated_count

    # =========================================================================
    # PASSO 3: COMPILAÇÃO 1:1 NOS .FF DE ORIGEM (.STR GERAL | .STR+.CSV NO CODE_POST_GFX.FF)
    # =========================================================================
    def _prepare_ff_for_link(self, ff_name, game_path, oat_path, safe_log):
        """Gera os .str traduzidos (e o CSV no code_post_gfx) em OAT/zone_raw/<ff>. Deve rodar em sequência,
        pois o Unlinker usa pastas compartilhadas do OAT. Devolve o 'job' para o Linker ou None."""
        is_common = is_video_csv_ff(ff_name)
        linker = os.path.join(oat_path, "Linker.exe")
        orig_ff_path = os.path.join(game_zone_dir(game_path), f"{ff_name}.ff")
        if not os.path.isfile(orig_ff_path):
            safe_log(f" [!] Arquivo original não encontrado: {orig_ff_path}")
            return False

        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
        zraw_ff_dir = os.path.join(oat_path, "zone_raw", ff_name)
        zone_file = os.path.join(zraw_ff_dir, "zone_source", f"{ff_name}.zone")

        # A pasta OAT\zone_raw é compartilhada com os Studios do MW2/MW3. Um .zone de outro jogo com o mesmo nome
        # de .ff (ex.: o code_post_gfx.zone do MW2, ">game,IW4") não pode ser reaproveitado: o Linker falhava com
        # 'Missing asset ... of type "vertexshader"'. Nesse caso o .ff do CoD4 é descompactado de novo.
        foreign_game = zone_file_game(zone_file) if os.path.isfile(zone_file) else None
        if foreign_game and foreign_game != OAT_ZONE_GAME_TAG:
            safe_log(f" -> O '{ff_name}.zone' em OAT\\zone_raw é de outro jogo ({foreign_game}, deixado por outro "
                     f"Studio). Descompactando o '{ff_name}.ff' do CoD4 de novo...")
            zone_file_ok = False
        else:
            zone_file_ok = os.path.isfile(zone_file)

        if not zone_file_ok or not os.path.isdir(cache_ff_str_dir):
            reason = self._translated_game_ff_reason(ff_name, game_path) if not os.path.isdir(cache_ff_str_dir) else None
            if reason:
                safe_log(f" [!] Ignorando '{ff_name}.ff': os textos ainda não foram extraídos e {reason}.")
                return False
            safe_log(f" -> Descompactando '{ff_name}.ff' com Unlinker.exe...")
            ok, msg, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path)
            if not ok:
                safe_log(f" [!] Ignorando '{ff_name}.ff': {msg}")
                return False

        if not os.path.isdir(cache_ff_str_dir):
            return False

        str_files = [f for f in sorted(os.listdir(cache_ff_str_dir)) if f.lower().endswith(".str")]
        if not str_files and not is_common:
            safe_log(f" -> '{ff_name}.ff' não possui arquivos .str. Pulando.")
            return False

        ui_dir = os.path.join(zraw_ff_dir, "ui")
        if os.path.isdir(ui_dir):
            shutil.rmtree(ui_dir, ignore_errors=True)

        if not is_common:
            accidental_vid_dir = os.path.join(zraw_ff_dir, "video")
            if os.path.isdir(accidental_vid_dir):
                shutil.rmtree(accidental_vid_dir, ignore_errors=True)

        if os.path.isfile(zone_file):
            with open(zone_file, "r", encoding="utf-8", errors="replace") as zf:
                cleaned_z = self._clean_zone_content(zf.read(), required_str_files=str_files, is_common=is_common)
            with open(zone_file, "w", encoding="utf-8") as zf:
                zf.write(cleaned_z)
            with open(os.path.join(self.extracted_zone_dir, f"{ff_name}.zone"), "w", encoding="utf-8") as czf:
                czf.write(cleaned_z)

        target_loc_dir = os.path.join(zraw_ff_dir, "english", "localizedstrings")
        if os.path.isdir(target_loc_dir):
            shutil.rmtree(target_loc_dir, ignore_errors=True)
        os.makedirs(target_loc_dir, exist_ok=True)

        translated_count_in_ff = 0
        total_count_in_ff = 0

        if is_common:
            if not self.csv_rows_data:
                # Sem a tabela carregada o .FF sairia com um subtitles.csv VAZIO: todos os vídeos do jogo
                # ficariam sem legenda (inclusive em inglês)
                safe_log(f" [!] Ignorando '{ff_name}.ff': o 'video/subtitles.csv' não está carregado. Abra a Aba 2 e use "
                         "'Extrair' ou 'Importar subtitles.csv' antes de compilar.")
                return False
            csv_bytes = self._build_subtitles_csv_bytes(use_pt=True)
            target_vid_dir = os.path.join(zraw_ff_dir, "video")
            os.makedirs(target_vid_dir, exist_ok=True)
            with open(os.path.join(target_vid_dir, "subtitles.csv"), "wb") as fc:
                fc.write(csv_bytes)
            with open(os.path.join(self.translated_video_dir, "subtitles.csv"), "wb") as f_out:
                f_out.write(csv_bytes)
            safe_log(f"    🎬 [EXCLUSIVO {ff_name}.ff] StringTable 'video/subtitles.csv' ({len(self.csv_rows_data)} linhas) injetada!")

        for sfname in str_files:
            src_str_path = os.path.join(cache_ff_str_dir, sfname)
            order, entries = self._parse_str_file_entries(src_str_path)
            total_count_in_ff += len(order)

            str_bytes, t_cnt = self._build_str_file_bytes(ff_name, order, entries, use_pt=True)
            translated_count_in_ff += t_cnt

            dst_str_path = os.path.join(target_loc_dir, sfname)
            with open(dst_str_path, "wb") as f:
                f.write(str_bytes)

        if translated_count_in_ff == 0 and not is_common:
            safe_log(f" -> '{ff_name}.ff' tem 0 linhas traduzidas no JSON. Pulando.")
            return None

        # Higienização prévia preventiva para clonagem binária 1:1 rápida via Linker.exe (--load)
        keep_dirs = {"english", "zone_source", "video"} if is_common else {"english", "zone_source"}
        if os.path.isdir(zraw_ff_dir):
            for item_name in os.listdir(zraw_ff_dir):
                if item_name.lower() not in keep_dirs:
                    item_p = os.path.join(zraw_ff_dir, item_name)
                    if os.path.isdir(item_p):
                        shutil.rmtree(item_p, ignore_errors=True)
                    else:
                        try:
                            os.remove(item_p)
                        except Exception:
                            pass

        return {
            "ff_name": ff_name,
            "orig_ff_path": orig_ff_path,
            "zraw_ff_dir": zraw_ff_dir,
            "linker": linker,
            "oat_path": oat_path,
            "mode_desc": ".STR + video/subtitles.csv" if is_common else "Somente .STR",
            "translated": translated_count_in_ff,
            "total": total_count_in_ff,
        }

    def _link_prepared_ff(self, job, safe_log):
        """Executa o Linker.exe numa pasta temporária PRÓPRIA do .FF (permite compilar vários em paralelo)."""
        ff_name = job["ff_name"]
        work_dir = tempfile.mkdtemp(prefix=f"CoD4_link_{ff_name}_")
        try:
            shutil.copytree(job["zraw_ff_dir"], os.path.join(work_dir, "zone_raw", ff_name))
            out_dir = os.path.join(work_dir, "zone_out")
            os.makedirs(out_dir, exist_ok=True)
            built_ff = os.path.join(out_dir, f"{ff_name}.ff")
            cmd = [
                job["linker"], "-v",
                "--load", job["orig_ff_path"],
                "--base-folder", work_dir,
                "--output-folder", out_dir,
                ff_name,
            ]
            safe_log(f" -> [{ff_name}] Compilando [{job['mode_desc']}] ({job['translated']}/{job['total']} linhas .str)...")
            try:
                res = subprocess.run(
                    cmd, cwd=job["oat_path"], capture_output=True, text=True, errors="replace",
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                    timeout=300
                )
            except subprocess.TimeoutExpired:
                safe_log(f"    ❌ [{ff_name}] TIMEOUT: o Linker.exe excedeu 5 minutos.")
                return False

            if os.path.isfile(built_ff) and res.returncode == 0:
                dest_ff = os.path.join(self.recompiled_dir, f"{ff_name}.ff")
                tmp_dest = dest_ff + ".tmp"
                shutil.copy2(built_ff, tmp_dest)
                os.replace(tmp_dest, dest_ff)
                safe_log(f"    ✅ [{ff_name}] gerado com sucesso ({os.path.getsize(dest_ff)/1024.0:,.1f} KB)!")
                return True
            err_txt = ((res.stdout or "") + "\n" + (res.stderr or "")).strip()
            safe_log(f"    ❌ [{ff_name}] Falha ao compilar:\n{err_txt}")
            return False
        finally:
            shutil.rmtree(work_dir, ignore_errors=True)

    def _compile_single_ff_worker(self, ff_name, game_path, oat_path, safe_log):
        """Prepara e compila um único .FF (sequencial)."""
        job = self._prepare_ff_for_link(ff_name, game_path, oat_path, safe_log)
        return bool(job) and self._link_prepared_ff(job, safe_log)

    def compile_selected_ff_only(self):
        if self.is_busy:
            return
        sel = self.ff_tree.selection()
        if not sel:
            if self.current_ff_name:
                sel = [self.current_ff_name]
            else:
                messagebox.showwarning("Aviso", "Selecione um arquivo .FF na lista da esquerda primeiro!")
                return

        self._run_compilation_dialog(list(sel), title=f"Compilando {len(sel)} arquivo(s) .FF")

    def _get_extracted_ff_list(self):
        game_path = self.game_dir.get().strip()
        zone_dir = game_zone_dir(game_path)
        extracted_ffs = []
        if os.path.isdir(self.extracted_str_dir):
            for dname in sorted(os.listdir(self.extracted_str_dir)):
                dpath = os.path.join(self.extracted_str_dir, dname)
                # Só a campanha: textos do multiplayer extraídos antes (localized_*_mp) não são compilados nem
                # vão para o pacote do instalador
                if not is_singleplayer_ff(dname):
                    continue
                if os.path.isdir(dpath) and any(f.lower().endswith(".str") for f in os.listdir(dpath)):
                    if not os.path.isdir(zone_dir) or os.path.isfile(os.path.join(zone_dir, f"{dname}.ff")):
                        extracted_ffs.append(dname)
        return extracted_ffs

    def compile_all_translated_ffs(self):
        if self.is_busy:
            return
        self._commit_current_row()
        self._commit_current_csv_row()
        self._save_config_and_memory()

        if not self.global_translations:
            messagebox.showwarning("Aviso", "O banco JSON ainda não possui traduções salvas!")
            return

        extracted_ffs = self._get_extracted_ff_list()
        if not extracted_ffs:
            messagebox.showwarning("Aviso", "Nenhum arquivo .FF foi extraído ainda na pasta 'translation/exported/str'.")
            return

        crit_issues = self._get_critical_sanity_issues()
        if crit_issues:
            msg_warn = (
                f"Foram detectadas {len(crit_issues)} inconsistência(s) crítica(s) de sintaxe (como tags %s ausentes ou [{{ não fechadas) que podem crashar o jogo!\n\n"
                f"Deseja abrir o Sanity Check para revisar e corrigir antes de compilar?\n\n"
                f"(Clique em 'Sim' para abrir o Sanity Check ou 'Não' para continuar a compilação mesmo assim)"
            )
            ans = messagebox.askyesno("🚨 Alerta de Integridade Pré-Compilação", msg_warn)
            if ans:
                self.open_sanity_check_dialog()
                return

        self._run_compilation_dialog(
            extracted_ffs,
            title=f"Compilando Todos os .FF Traduzidos ({VIDEO_CSV_FF}.ff = .STR+.CSV | Demais = Somente .STR)"
        )

    def _run_compilation_dialog(self, ff_names_list, title="Compilando .FF"):
        self._commit_current_row()
        self._commit_current_csv_row()
        # Carrega o CSV aqui (thread principal): a thread de compilação não deve mexer em widgets do Tk
        self._ensure_csv_loaded_silently()
        self.save_csv_translations(show_msg=False)

        # Validação Anti-Crash de parâmetros de formatação
        crash_prone = self._check_compilation_tag_errors(ff_names_list)
        if crash_prone:
            sample_keys = [f"• {k} ({', '.join(missing)})" for k, missing in crash_prone[:5]]
            sample_str = "\n".join(sample_keys)
            more = f"\n... e mais {len(crash_prone) - 5} linha(s)" if len(crash_prone) > 5 else ""
            msg = (
                f"Atenção! Foram detectadas {len(crash_prone)} string(s) com códigos de formatação "
                f"(%s, %d, &&) ausentes ou sobrando na tradução:\n\n{sample_str}{more}\n\n"
                f"No Call of Duty, parâmetros faltando ou sobrando podem causar erro fatal (crash) do jogo.\n\n"
                f"Deseja continuar com a compilação mesmo assim?"
            )
            if not messagebox.askyesno("Validação Anti-Crash de FastFiles", msg):
                return

        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()
        zone_dir = game_zone_dir(game_path)

        log_win = tk.Toplevel(self.root)
        log_win.title(title)
        log_win.geometry("920x580")
        log_win.transient(self.root)

        txt_log = tk.Text(log_win, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", wrap="word")
        txt_log.pack(fill="both", expand=True, padx=10, pady=10)

        btn_bar = ttk.Frame(log_win, padding=(10, 0, 10, 10))
        btn_bar.pack(fill="x")
        ttk.Button(btn_bar, text="📂 Abrir Pasta 'FF_Recompilados'", command=self.open_recompiled_folder).pack(side="left", padx=5)
        ttk.Button(
            btn_bar, text="📂 Abrir Pasta do Jogo (zone\\english)",
            command=lambda: os.startfile(zone_dir) if os.name == "nt" else None
        ).pack(side="left", padx=5)

        def safe_log(msg):
            try:
                self.root.after(0, self._append_log, txt_log, msg)
            except Exception:
                pass

        def worker():
            self.is_busy = True
            try:
                safe_log("=====================================================================")
                safe_log(f"INICIANDO COMPILAÇÃO ({len(ff_names_list)} arquivo(s))")
                safe_log(f" • Regra: {VIDEO_CSV_FF}.ff compila .STR + video/subtitles.csv (StringTable)")
                safe_log(" • Regra: Todos os demais .ff compilam SOMENTE .STR")
                safe_log("=====================================================================\n")

                t0 = time.time()
                # Fase 1 (sequencial): Unlinker + geração dos .str/.csv nas pastas do OAT
                jobs = []
                for ff_name in ff_names_list:
                    job = self._prepare_ff_for_link(ff_name, game_path, oat_path, safe_log)
                    if job:
                        jobs.append(job)

                # Fase 2 (paralela): cada Linker.exe roda numa pasta temporária própria
                workers = max(1, min(6, int((os.cpu_count() or 2) * 0.75), len(jobs) or 1))
                if len(jobs) > 1:
                    safe_log(f"\n🚀 Compilando {len(jobs)} .FF em paralelo ({workers} ao mesmo tempo)...\n")
                compiled_ok = []
                with ThreadPoolExecutor(max_workers=workers) as ex:
                    futures = {ex.submit(self._link_prepared_ff, job, safe_log): job["ff_name"] for job in jobs}
                    for fut in futures:
                        ff_name = futures[fut]
                        try:
                            if fut.result():
                                compiled_ok.append(f"{ff_name}.ff")
                        except Exception:
                            safe_log(f"    ❌ [{ff_name}] Erro inesperado:\n{traceback.format_exc()}")
                compiled_ok.sort()
                safe_log(f"\n⏱️ Tempo total: {time.time() - t0:,.1f} s")

                safe_log("\n=====================================================================")
                safe_log(f"🎉 PROCESSO CONCLUÍDO! {len(compiled_ok)} arquivo(s) compilado(s) em 'FF_Recompilados':")
                if compiled_ok:
                    safe_log(f"   {', '.join(compiled_ok)}")
                    safe_log("\n👉 Copie os arquivos da pasta 'FF_Recompilados' para 'zone\\english' do jogo!")
                safe_log("=====================================================================")

                self.root.after(0, self.refresh_ff_list)
            except Exception:
                safe_log("\n[ERRO]:\n" + traceback.format_exc())
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    # =========================================================================
    # PASSO 4: EXPORTADOR DE PACOTE PARA O INSTALADOR (.DAT)
    # =========================================================================
    def export_installer_payload(self):
        if self.is_busy:
            return
        self._commit_current_row()
        self._commit_current_csv_row()
        # Carrega o CSV aqui (thread principal): a thread de exportação não deve mexer em widgets do Tk
        self._ensure_csv_loaded_silently()
        self.save_csv_translations(show_msg=False)

        if not self.global_translations:
            messagebox.showwarning("Aviso", "Ainda não há traduções salvas no banco JSON para exportar!")
            return

        extracted_ffs = self._get_extracted_ff_list()
        if not extracted_ffs:
            messagebox.showwarning("Aviso", "Extraia os arquivos .FF da campanha primeiro antes de gerar o pacote.")
            return

        game_path = self.game_dir.get().strip()
        oat_path = self.oat_dir.get().strip()

        log_win = tk.Toplevel(self.root)
        log_win.title(f"Exportando Pacote para o Instalador ({PAYLOAD_FILENAME})")
        log_win.geometry("920x580")
        log_win.transient(self.root)

        txt_log = tk.Text(log_win, font=("Consolas", 9), bg="#1e1e1e", fg="#d4d4d4", wrap="word")
        txt_log.pack(fill="both", expand=True, padx=10, pady=10)

        btn_bar = ttk.Frame(log_win, padding=(10, 0, 10, 10))
        btn_bar.pack(fill="x")
        ttk.Button(
            btn_bar, text="📂 Abrir Pasta 'Pacote_Instalador'", command=self.open_installer_pkg_folder
        ).pack(side="left", padx=5)
        ttk.Button(
            btn_bar, text="🔨 Ir para Aba 3 (Gerar .EXE)", command=lambda: (log_win.destroy(), self.notebook.select(self.tab_exe))
        ).pack(side="right", padx=5)

        def safe_log(msg):
            try:
                self.root.after(0, self._append_log, txt_log, msg)
            except Exception:
                pass

        def worker():
            self.is_busy = True
            try:
                os.makedirs(self.installer_pkg_dir, exist_ok=True)
                payload_path = os.path.join(self.installer_pkg_dir, PAYLOAD_FILENAME)

                safe_log("=====================================================================")
                safe_log("GERANDO PACOTE DE DISTRIBUIÇÃO PARA O INSTALADOR (PT-BR + BACKUP EN)")
                safe_log("=====================================================================\n")

                manifest = {
                    "project": f"{GAME_TITLE} ({GAME_YEAR}) - Tradução PT-BR",
                    "game": GAME_SHORT,
                    "author": self.inst_author_var.get().strip() or "Caikera",
                    "discord": self.inst_discord_lbl_var.get().strip() or "Discord - caikera_",
                    "format_version": "11.0",
                    "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "total_global_translated": len(self.global_translations),
                    "fastfiles": []
                }

                compression_mode = getattr(zipfile, "ZIP_LZMA", zipfile.ZIP_DEFLATED)

                zone_dir = game_zone_dir(game_path)
                record_signatures = os.path.isdir(zone_dir)
                if record_signatures and os.path.isfile(os.path.join(zone_dir, STATUS_FILENAME)):
                    # O jogo do desenvolvedor já está com a tradução instalada: os .FF não são os originais
                    record_signatures = False
                    safe_log("⚠️ A tradução está instalada no seu jogo: a verificação de versão dos .FF NÃO será "
                             "gravada no pacote (restaure o Inglês antes de exportar para habilitá-la).\n")
                elif record_signatures:
                    safe_log("• Registrando tamanho/hash dos .FF originais para o instalador verificar a versão do jogo...\n")

                with zipfile.ZipFile(payload_path, "w", compression=compression_mode) as payload_zip:
                    for ff_name in extracted_ffs:
                        is_common = is_video_csv_ff(ff_name)
                        cache_ff_str_dir = os.path.join(self.extracted_str_dir, ff_name)
                        if not os.path.isdir(cache_ff_str_dir):
                            continue

                        str_files = [f for f in sorted(os.listdir(cache_ff_str_dir)) if f.lower().endswith(".str")]
                        if not str_files:
                            continue

                        cached_zone_file = os.path.join(self.extracted_zone_dir, f"{ff_name}.zone")
                        oat_zone_file = os.path.join(oat_path, "zone_raw", ff_name, "zone_source", f"{ff_name}.zone")

                        zone_content = None
                        # .zone de outro jogo (deixado em OAT\zone_raw por outro Studio) não serve: o instalador
                        # compilaria o .ff do jogador com os assets errados
                        if os.path.isfile(cached_zone_file) and not zone_file_is_for_this_game(cached_zone_file):
                            cached_zone_file_ok = False
                        else:
                            cached_zone_file_ok = os.path.isfile(cached_zone_file)
                        if os.path.isfile(oat_zone_file) and not zone_file_is_for_this_game(oat_zone_file):
                            oat_zone_file = ""
                        if cached_zone_file_ok:
                            with open(cached_zone_file, "r", encoding="utf-8", errors="replace") as zone_fp:
                                zone_content = self._clean_zone_content(zone_fp.read(), required_str_files=str_files, is_common=is_common)
                            with open(cached_zone_file, "w", encoding="utf-8") as czf:
                                czf.write(zone_content)
                        elif os.path.isfile(oat_zone_file):
                            with open(oat_zone_file, "r", encoding="utf-8", errors="replace") as zone_fp:
                                zone_content = self._clean_zone_content(zone_fp.read(), required_str_files=str_files, is_common=is_common)
                            with open(cached_zone_file, "w", encoding="utf-8") as czf:
                                czf.write(zone_content)
                        elif os.path.isdir(game_path) and os.path.isfile(os.path.join(oat_path, "Unlinker.exe")):
                            safe_log(f" -> Extraindo '{ff_name}.zone' ausente com Unlinker.exe...")
                            ok, _, _ = self._unlink_ff_to_zone_raw_and_cache(ff_name, game_path, oat_path)
                            if ok and os.path.isfile(cached_zone_file):
                                with open(cached_zone_file, "r", encoding="utf-8", errors="replace") as zone_fp:
                                    zone_content = self._clean_zone_content(zone_fp.read(), required_str_files=str_files, is_common=is_common)

                        if not zone_content:
                            z_lines = ["// Call Of Duty 4: Modern Warfare\n", ">game,IW3\n\n"]
                            for sf in str_files:
                                s_base = os.path.splitext(sf)[0]
                                z_lines.append(f"localize,{s_base}\n")
                            if is_common:
                                z_lines.append("stringtable,video/subtitles.csv\n")
                            zone_content = "".join(z_lines)

                        if is_common and not self.csv_rows_data:
                            safe_log(f" ⛔ '{ff_name}.ff' NÃO incluído: o 'video/subtitles.csv' não está carregado "
                                     "(o instalador gravaria uma tabela de legendas vazia). Carregue-o na Aba 2.")
                            continue
                        if is_common:
                            csv_pt_bytes = self._build_subtitles_csv_bytes(use_pt=True)
                            csv_en_bytes = self._build_subtitles_csv_bytes(use_pt=False)
                            payload_zip.writestr(f"{ff_name}/video_pt/subtitles.csv", csv_pt_bytes)
                            payload_zip.writestr(f"{ff_name}/video_en/subtitles.csv", csv_en_bytes)
                            safe_log(f"    🎬 Embutido 'video/subtitles.csv' ({len(self.csv_rows_data)} linhas) exclusivamente em {ff_name}.ff!")

                        ff_translated_count = 0
                        ff_total_count = 0
                        str_payloads = []

                        for sfname in str_files:
                            src_str_path = os.path.join(cache_ff_str_dir, sfname)
                            order, entries = self._parse_str_file_entries(src_str_path)
                            ff_total_count += len(order)

                            pt_bytes, t_cnt = self._build_str_file_bytes(ff_name, order, entries, use_pt=True)
                            en_bytes, _ = self._build_str_file_bytes(ff_name, order, entries, use_pt=False)
                            ff_translated_count += t_cnt
                            str_payloads.append((sfname, pt_bytes, en_bytes))

                        if ff_translated_count == 0 and not is_common:
                            safe_log(f" [Pulando] '{ff_name}.ff' (0 strings traduzidas).")
                            continue

                        payload_zip.writestr(f"{ff_name}/zone_source/{ff_name}.zone", zone_content.encode("utf-8"))

                        for sfname, pt_bytes, en_bytes in str_payloads:
                            payload_zip.writestr(f"{ff_name}/str_pt/{sfname}", pt_bytes)
                            payload_zip.writestr(f"{ff_name}/str_en/{sfname}", en_bytes)

                        ff_entry = {
                            "ff_name": ff_name,
                            "str_files": str_files,
                            "has_video_csv": is_common,
                            "translated_strings": ff_translated_count,
                            "total_strings": ff_total_count
                        }
                        # Assinatura do .FF original (o instalador avisa se o jogo do usuário for de outra versão)
                        if record_signatures:
                            orig_ff = os.path.join(zone_dir, f"{ff_name}.ff")
                            if os.path.isfile(orig_ff):
                                ff_entry["orig_size"] = os.path.getsize(orig_ff)
                                ff_entry["orig_sha1"] = self._sha1_of_file(orig_ff)
                        manifest["fastfiles"].append(ff_entry)

                        extra_tag = " + [video/subtitles.csv]" if is_common else ""
                        safe_log(
                            f" ✅ Embutido '{ff_name}.ff': {len(str_files)} arquivo(s) .str "
                            f"({ff_translated_count}/{ff_total_count} aplicadas){extra_tag}"
                        )

                    payload_zip.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))

                root_copy = os.path.join(self.base_dir, PAYLOAD_FILENAME)
                if not self._is_same_file(payload_path, root_copy):
                    try:
                        shutil.copy2(payload_path, root_copy)
                    except Exception as e:
                        safe_log(f"⚠️ Aviso ao sincronizar payload na raiz: {e}")
                self.root.after(0, lambda p=payload_path: self.inst_payload_path_var.set(p))

                size_kb = os.path.getsize(payload_path) / 1024.0
                safe_log("\n=====================================================================")
                safe_log("🎉 PACOTE DO INSTALADOR GERADO COM SUCESSO!")
                safe_log(f"   Arquivo: {payload_path}")
                safe_log(f"   Cópia sincronizada na raiz: {root_copy}")
                safe_log(f"   Tamanho Total Comprimido: {size_kb:,.1f} KB ({len(manifest['fastfiles'])} arquivos .FF incluídos)")
                safe_log(f"   Contém: Arquivos .zone limpos + Textos .STR + StringTable video/subtitles.csv no {VIDEO_CSV_FF}.ff!")
                safe_log("=====================================================================")

            except Exception:
                safe_log("\n[ERRO AO EXPORTAR PACOTE]:\n" + traceback.format_exc())
            finally:
                self.is_busy = False

        # Trava ligada ANTES de a thread começar (um clique duplo rápido não inicia duas operações)
        self.is_busy = True
        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _sha1_of_file(path, chunk=4 * 1024 * 1024):
        h = hashlib.sha1()
        with open(path, "rb") as f:
            while True:
                block = f.read(chunk)
                if not block:
                    break
                h.update(block)
        return h.hexdigest()

    def _append_log(self, widget, text):
        if widget.winfo_exists():
            widget.insert("end", text + "\n")
            widget.see("end")
