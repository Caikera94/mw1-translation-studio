# -*- coding: utf-8 -*-
"""
MW1 Translation Studio — Call of Duty 4: Modern Warfare (2007)
Porte da tradução oficial PT-BR do Modern Warfare Remastered (2016) para o CoD4 original.
(All-in-One: .STR + .CSV + Builder .EXE + Auto-Clean OAT) — por Caikera

Ponto de entrada. A lógica fica nos módulos studio_*.py (um por área do programa):
  studio_common.py       imports, caminhos, log de erros, dicionário e utilitários
  studio_ui.py           construção da interface
  studio_strings.py      Aba 1 (.FF / .str / editor / tradução em lote)
  studio_csv.py          Aba 2 (video/subtitles.csv)
  studio_installer.py    Aba 3 (gerador do instalador .EXE) + installer_template.py
  studio_port.py         porte da tradução do MW Remastered (MWR) para o CoD4
  mwr_fastfile.py        leitura direta dos .ff de idioma do MWR (por_*.ff), sem o OAT
  studio_build.py        Unlinker / Linker / pacote .DAT
  studio_translate.py    motores DeepL / Google
  studio_tools.py        glossário, sanity check, localizar/substituir, desfazer, relatórios
  studio_persistence.py  config, bancos JSON e backups
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)))

from studio_common import *  # noqa: F401,F403
from studio_persistence import PersistenceMixin
from studio_ui import UiMixin
from studio_installer import InstallerBuilderMixin
from studio_csv import CsvMixin
from studio_strings import StrEditorMixin
from studio_build import BuildMixin
from studio_translate import TranslationEngineMixin
from studio_tools import ToolsMixin
from studio_port import PortMixin
from studio_meta import MetaMixin


class CoD4TranslationStudio(
    MetaMixin,
    PersistenceMixin,
    UiMixin,
    InstallerBuilderMixin,
    CsvMixin,
    StrEditorMixin,
    BuildMixin,
    TranslationEngineMixin,
    ToolsMixin,
    PortMixin,
):
    def __init__(self, root):
        self.root = root
        self.base_window_title = (
            "MW1 Translation Studio — Call of Duty 4: Modern Warfare (2007) | Porte PT-BR do MW Remastered "
            "(All-in-One: .STR + .CSV + Builder .EXE) — por Caikera"
        )
        self.root.title(self.base_window_title)
        self.root.geometry("1480x890")
        self.root.minsize(1240, 740)

        self.base_dir = APP_DIR
        self.recompiled_dir = os.path.join(self.base_dir, "FF_Recompilados")
        self.installer_pkg_dir = os.path.join(self.base_dir, "Pacote_Instalador")
        self.dist_dir = os.path.join(self.base_dir, "dist")
        self.translation_dir = os.path.join(self.base_dir, "translation")
        self.extracted_str_dir = os.path.join(self.translation_dir, "exported", "str")
        self.extracted_zone_dir = os.path.join(self.translation_dir, "exported", "zone")
        self.extracted_video_dir = os.path.join(self.translation_dir, "exported", "video")
        self._sync_pre_extracted_ff_folders()
        self.translated_json_dir = os.path.join(self.translation_dir, "translated", "json")
        # OAT próprio deste Studio: pasta "OAT" ao lado do executável (criada na primeira execução)
        self.local_oat_dir = ensure_local_oat_folder(self.base_dir)
        self.translated_video_dir = os.path.join(self.translation_dir, "translated", "video")
        self.backups_dir = os.path.join(self.translation_dir, "backups")

        for d in (
            self.recompiled_dir,
            self.installer_pkg_dir,
            self.dist_dir,
            self.extracted_str_dir,
            self.extracted_zone_dir,
            self.extracted_video_dir,
            self.translated_json_dir,
            self.translated_video_dir,
            self.backups_dir,
        ):
            os.makedirs(d, exist_ok=True)

        self.config_file = os.path.join(self.base_dir, "cod4_studio_config.json")
        self.global_json_file = os.path.join(self.translated_json_dir, "all_strings_ptbr.json")
        self.video_csv_json_file = os.path.join(self.translated_json_dir, "video_subtitles_ptbr.json")
        self.meta_json_file = os.path.join(self.translated_json_dir, "all_strings_meta.json")
        self.deepl_glossary_file = os.path.join(self.base_dir, "glossario_deepl.tsv")
        self.translation_meta = {}

        self.game_dir = tk.StringVar()
        self.oat_dir = tk.StringVar()
        self.api_provider_var = tk.StringVar(value="DeepL API (PT-BR)")
        self.deepl_key_var = tk.StringVar()
        self.use_deepl_glossary_var = tk.BooleanVar(value=True)
        self.deepl_glossary_cache = {}  # {"hash": ..., "id": ..., "base_url": ...}
        self._deepl_glossary_warned = False
        self._deepl_glossary_lock = threading.Lock()
        self._deepl_glossary_failed_sig = None
        self._batch_origin = None
        self.origin_filter_var = None  # criado na interface (Aba 1)
        self.show_key = False
        self.unsaved_changes = False

        self.checked_ffs = set()
        self.current_ff_name = None
        self.current_str_files = {}
        self.global_translations = {}
        self.current_selection = None
        self._loading_row_text = False

        self.vidsubtitles_en_to_ref = {}
        self.vidsubtitles_ref_to_en = {}
        self.csv_rows_data = []
        self.csv_custom_pt_map = {}
        self.current_csv_index = None
        self._loading_csv_row_text = False

        self.inst_exe_name_var = tk.StringVar(value="Instalador_Traducao_CoD4_PTBR")
        self.inst_win_title_var = tk.StringVar(value="Call of Duty 4 Modern Warfare Tradução BR v1.0")
        self.inst_header_var = tk.StringVar(value="Assistente de Instalação de Call of Duty 4 Modern Warfare Tradução BR v1.0")
        self.inst_version_var = tk.StringVar(value="1.0")
        self.inst_author_var = tk.StringVar(value="Caikera")
        self.inst_discord_lbl_var = tk.StringVar(value="Discord - caikera_")
        self.inst_discord_url_var = tk.StringVar(value="https://discord.com/users/707772507662581820")
        self.inst_payload_path_var = tk.StringVar()
        self.inst_sidebar_img_var = tk.StringVar()
        self.inst_ico_path_var = tk.StringVar()
        self.inst_preview_photo = None

        self.is_busy = False
        self.is_batch_translating = False
        self.stop_batch_flag = False

        self._bulk_undo_stack = []
        self._last_detected_glossary_term = None
        self._last_detected_glossary_trans = None
        self._tree_load_job = None
        self._find_current_index = 0
        self._deepl_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self._translating_single_row = False
        self._translating_csv_row = False
        self._last_save_error = None
        self._str_editor_baseline = None
        self._csv_editor_baseline = None
        self._tree_pending_items = []
        self._tree_inserted_upto = 0
        self._str_parse_cache = {}
        self._str_parse_cache_lock = threading.Lock()

        self.sorted_glossary = sorted(PROTECTED_GLOSSARY, key=len, reverse=True)
        self._init_glossary_cache()

        self._setup_ui()
        self._load_config_and_memory()
        self._init_video_subtitles_tab()
        self._init_installer_builder_tab()

        self._auto_save_after_id = None
        self._search_timer = None
        self._csv_search_timer = None
        self.root.protocol("WM_DELETE_WINDOW", self._on_closing)

    def _sync_pre_extracted_ff_folders(self):
        """Sincroniza automaticamente os arquivos já descompactados em 'FF_Descompactados' para a estrutura do Studio."""
        legacy_dir = os.path.join(self.base_dir, "FF_Descompactados")
        if not os.path.isdir(legacy_dir):
            return
        try:
            for ff_name in os.listdir(legacy_dir):
                ff_path = os.path.join(legacy_dir, ff_name)
                if not os.path.isdir(ff_path):
                    continue
                # Localized strings
                loc_cand = os.path.join(ff_path, "english", "localizedstrings")
                if not os.path.isdir(loc_cand):
                    loc_cand = os.path.join(ff_path, "localizedstrings")
                if os.path.isdir(loc_cand):
                    for sf in os.listdir(loc_cand):
                        if sf.lower().endswith(".str"):
                            target_d = os.path.join(self.extracted_str_dir, ff_name)
                            os.makedirs(target_d, exist_ok=True)
                            dst_f = os.path.join(target_d, sf)
                            if not os.path.isfile(dst_f):
                                shutil.copy2(os.path.join(loc_cand, sf), dst_f)
                # Zone source
                zsrc_cand = os.path.join(ff_path, "zone_source", f"{ff_name}.zone")
                if os.path.isfile(zsrc_cand):
                    os.makedirs(self.extracted_zone_dir, exist_ok=True)
                    dst_z = os.path.join(self.extracted_zone_dir, f"{ff_name}.zone")
                    if not os.path.isfile(dst_z):
                        shutil.copy2(zsrc_cand, dst_z)
                # Video subtitles CSV (no CoD4, em code_post_gfx)
                if is_video_csv_ff(ff_name):
                    v_csv = os.path.join(ff_path, "video", "subtitles.csv")
                    if os.path.isfile(v_csv):
                        os.makedirs(self.extracted_video_dir, exist_ok=True)
                        dst_v = os.path.join(self.extracted_video_dir, "subtitles.csv")
                        if not os.path.isfile(dst_v):
                            shutil.copy2(v_csv, dst_v)
        except Exception as e:
            logging.error(f"Erro ao sincronizar FF_Descompactados: {e}")

    @staticmethod
    def _is_game_process_running(proc_name=GAME_SP_EXE):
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

    def _on_search_str_changed(self, *args):
        if self._search_timer is not None:
            try:
                self.root.after_cancel(self._search_timer)
            except Exception:
                pass
        self._search_timer = self.root.after(200, self.refresh_strings_table)

    def _on_search_csv_changed(self, *args):
        if self._csv_search_timer is not None:
            try:
                self.root.after_cancel(self._csv_search_timer)
            except Exception:
                pass
        self._csv_search_timer = self.root.after(200, self.refresh_csv_tree)


if __name__ == "__main__":
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            try:
                ctypes.windll.user32.SetProcessDPIAware()
            except Exception:
                pass
    root = tk.Tk()
    app = CoD4TranslationStudio(root)
    root.mainloop()        