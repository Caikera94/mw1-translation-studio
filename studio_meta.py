# -*- coding: utf-8 -*-
"""Metadados por linha traduzida: origem (MWR oficial, DeepL, Google, manual, revisor) e status de revisão.

Ficam em 'translation/translated/json/all_strings_meta.json', separados do banco de traduções:
    { "REFERENCE": {"origem": "mwr", "revisado": false, "atualizado": "2026-11-10 18:00:00"} }
"""
from studio_common import *  # noqa: F401,F403

ORIGIN_LABELS = {
    "mwr": "Oficial MWR (mesma chave)",
    "mwr_texto": "Oficial MWR (mesmo texto)",
    "mwr_similar": "Oficial MWR (similar)",
    "deepl": "Automática (DeepL)",
    "google": "Automática (Google)",
    "manual": "Manual",
    "revisor": "Revisor (LQA)",
    "desconhecida": "Desconhecida",
}
OFFICIAL_ORIGINS = {"mwr", "mwr_texto", "mwr_similar"}
AUTO_ORIGINS = {"deepl", "google"}
# Linhas que nem o lote nem a importação devem sobrescrever sem perguntar
PROTECTED_ORIGINS = OFFICIAL_ORIGINS | {"manual", "revisor"}

ORIGIN_FILTERS = [
    "Todas as origens",
    "Oficial MWR",
    "Automática (DeepL/Google)",
    "Manual",
    "Revisada",
    "Não revisada",
    "Origem desconhecida",
]

# Campo do metadado que registra que a linha já foi importada do MWR (impressão digital do texto importado).
# Sobrevive às edições seguintes (a origem vira "manual", mas este campo fica), para a próxima importação
# não mostrar de novo o que já foi importado.
MWR_IMPORTED_FIELD = "mwr_importado"


def mwr_import_fingerprint(text):
    """Impressão digital do texto, sem diferenças cosméticas: maiúsculas, aspas, pontuação, cores e espaços.
    Ex.: '\\"Morte de cima\\"' e "'Morte de Cima'" dão a mesma impressão digital."""
    t = (text or "").replace("\\n", " ").replace('\\"', '"')
    t = re.sub(r"\^\d", "", t).casefold()
    t = re.sub(r"[\"'“”‘’«».,!?¡¿:;()\[\]\-–—…]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:12] if t else ""


ORIGIN_TAG_STYLES = {
    "orig_cr": {"foreground": "#1b5e20"},
    "orig_auto": {"foreground": "#b45f06"},
    "orig_manual": {"foreground": "#1f3a93"},
    "orig_revisado": {"foreground": "#6a1b9a", "font": ("Segoe UI", 9, "bold")},
    "orig_vazio": {"foreground": "#8a8a8a"},
}


class MetaMixin:
    # ------------------------------------------------------------------ leitura
    def _meta_get(self, ref_id):
        return self.translation_meta.get(ref_id, {})

    def _origin_of(self, ref_id):
        return self.translation_meta.get(ref_id, {}).get("origem", "desconhecida")

    def _is_reviewed(self, ref_id):
        return bool(self.translation_meta.get(ref_id, {}).get("revisado"))

    def _is_protected(self, ref_id):
        """Linha oficial do MWR, editada à mão, vinda do revisor ou marcada como revisada."""
        if not self.global_translations.get(ref_id, "").strip():
            return False
        return self._is_reviewed(ref_id) or self._origin_of(ref_id) in PROTECTED_ORIGINS

    def _origin_label(self, ref_id):
        if not self.global_translations.get(ref_id, "").strip():
            return "Sem tradução"
        label = ORIGIN_LABELS.get(self._origin_of(ref_id), "Desconhecida")
        return f"{label} ✔ Revisada" if self._is_reviewed(ref_id) else label

    def _origin_matches_filter(self, ref_id, filt):
        if not filt or filt == ORIGIN_FILTERS[0]:
            return True
        has_pt = bool(self.global_translations.get(ref_id, "").strip())
        origin = self._origin_of(ref_id)
        if filt == "Oficial MWR":
            return has_pt and origin in OFFICIAL_ORIGINS
        if filt == "Automática (DeepL/Google)":
            return has_pt and origin in AUTO_ORIGINS
        if filt == "Manual":
            return has_pt and origin == "manual"
        if filt == "Revisada":
            return has_pt and (self._is_reviewed(ref_id) or origin == "revisor")
        if filt == "Não revisada":
            return has_pt and not (self._is_reviewed(ref_id) or origin == "revisor")
        if filt == "Origem desconhecida":
            return has_pt and origin == "desconhecida"
        return True

    def _origin_group(self, ref_id):
        """Grupo usado nos relatórios: 'cr' (oficial do MWR), 'auto', 'manual', 'revisor', 'desconhecida' ou None (sem tradução)."""
        if not self.global_translations.get(ref_id, "").strip():
            return None
        origin = self._origin_of(ref_id)
        if origin in OFFICIAL_ORIGINS:
            return "cr"
        if origin in AUTO_ORIGINS:
            return "auto"
        if origin in ("manual", "revisor"):
            return origin
        return "desconhecida"

    # ---------------------------------------------------------------- gravação
    def _set_origin(self, ref_id, origin, reviewed=None):
        """Registra a origem da tradução atual de ref_id.

        reviewed=None: traduções automáticas zeram o status de revisão; as demais mantêm o status atual."""
        if not ref_id:
            return
        if not self.global_translations.get(ref_id, "").strip():
            self.translation_meta.pop(ref_id, None)
            return
        meta = dict(self.translation_meta.get(ref_id, {}))
        meta["origem"] = origin
        if reviewed is not None:
            meta["revisado"] = bool(reviewed)
        elif origin in AUTO_ORIGINS:
            meta["revisado"] = False
        else:
            meta.setdefault("revisado", False)
        meta["atualizado"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.translation_meta[ref_id] = meta

    def _clear_origin_if_empty(self, ref_id):
        if not self.global_translations.get(ref_id, "").strip():
            self.translation_meta.pop(ref_id, None)

    def _engine_origin(self):
        return "deepl" if self._is_deepl_selected() else "google"

    # ------------------------------------------------------- aparência na tabela
    def _configure_origin_tags(self, tree):
        for tag, style in ORIGIN_TAG_STYLES.items():
            tree.tag_configure(tag, **style)

    def _origin_tag_for(self, ref_id, pt_text=None):
        pt = self.global_translations.get(ref_id, "") if pt_text is None else pt_text
        if not str(pt).strip():
            return "orig_vazio"
        if self._is_reviewed(ref_id) or self._origin_of(ref_id) == "revisor":
            return "orig_revisado"
        origin = self._origin_of(ref_id)
        if origin in OFFICIAL_ORIGINS:
            return "orig_cr"
        if origin in AUTO_ORIGINS:
            return "orig_auto"
        if origin == "manual":
            return "orig_manual"
        return ""

    def _row_tags(self, ref_id, pt_text=None):
        tag = self._origin_tag_for(ref_id, pt_text)
        return (tag,) if tag else ()

    def _retag_str_row(self, iid, ref_id):
        if hasattr(self, "tree") and self.tree.exists(iid):
            tag = self._origin_tag_for(ref_id)
            self.tree.item(iid, tags=(tag,) if tag else ())

    def _retag_all_rows_for_ref(self, ref_id):
        for fname, info in self.current_str_files.items():
            if ref_id in info["entries"]:
                self._retag_str_row(f"{fname}||{ref_id}", ref_id)

    # ------------------------------------------------------------------ ações
    def mark_selected_rows_reviewed(self, reviewed=True):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Revisão", "Selecione uma ou mais linhas na tabela primeiro.")
            return
        self._commit_current_row()
        changed = 0
        skipped_empty = 0
        for iid in sel:
            _fname, ref_id = iid.split("||", 1)
            if not self.global_translations.get(ref_id, "").strip():
                skipped_empty += 1
                continue
            meta = dict(self.translation_meta.get(ref_id, {"origem": "desconhecida"}))
            meta["revisado"] = bool(reviewed)
            meta["atualizado"] = time.strftime("%Y-%m-%d %H:%M:%S")
            self.translation_meta[ref_id] = meta
            self._retag_all_rows_for_ref(ref_id)
            changed += 1
        if changed:
            self._mark_dirty(True)
            self._schedule_auto_save()
        if self.current_selection:
            self._update_origin_info_label(*self.current_selection)
        status = "revisada(s)" if reviewed else "não revisada(s)"
        extra = f" ({skipped_empty} sem tradução ignorada(s))" if skipped_empty else ""
        self.lbl_tag_warn.config(text=f"✔ {changed} linha(s) marcada(s) como {status}{extra}")
        self.root.after(3000, lambda: self.lbl_tag_warn.config(text=""))

    def _update_origin_info_label(self, fname, ref_id):
        if hasattr(self, "lbl_origin_info"):
            self.lbl_origin_info.config(text=f"Origem: {self._origin_label(ref_id)}")

    # --------------------------------------------- inferência inicial (1ª execução)
    def _infer_initial_meta_from_mwr(self):
        """Na primeira execução (sem arquivo de metadados), marca como 'Oficial MWR' as linhas cujo texto
        é idêntico ao arquivo StringEd gerado dos .ff do MWR; as demais ficam com origem desconhecida."""
        cr_file = os.path.join(self.base_dir, MWR_PT_FILENAME)
        if not os.path.isfile(cr_file) or not self.global_translations:
            return 0
        try:
            cr_entries = parse_multilang_str_file(cr_file)
        except Exception as e:
            logging.error(f"Falha ao ler {cr_file} para inferir origens: {e}")
            return 0
        marked = 0
        for ref_id, langs in cr_entries.items():
            pt_cr = pick_portuguese(langs)
            if not pt_cr:
                continue
            clean_cr = normalize_dashes(pt_cr.replace("\r\n", "\\n").replace("\n", "\\n").strip())
            if self.global_translations.get(ref_id, "").strip() == clean_cr:
                self.translation_meta[ref_id] = {"origem": "mwr", "revisado": False,
                                                 "atualizado": time.strftime("%Y-%m-%d %H:%M:%S")}
                marked += 1
        return marked

    def _backfill_mwr_import_marks(self):
        """Linhas importadas antes de existir o registro de importação: enquanto a origem ainda é "Oficial MWR",
        o texto atual é o texto importado, então o registro é criado a partir dele. Assim, se a linha for
        reescrita depois, a próxima importação do MWR continua sabendo que ela já foi importada.
        Devolve quantas linhas ganharam o registro (ficam gravadas no próximo salvamento)."""
        added = 0
        for ref_id, meta in self.translation_meta.items():
            if meta.get("origem") in OFFICIAL_ORIGINS and not meta.get(MWR_IMPORTED_FIELD):
                text = self.global_translations.get(ref_id, "").strip()
                if text:
                    meta[MWR_IMPORTED_FIELD] = mwr_import_fingerprint(text)
                    added += 1
        return added
