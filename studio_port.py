# -*- coding: utf-8 -*-
"""Porte da tradução oficial do Call of Duty: Modern Warfare Remastered (MWR, 2016) para o CoD4 (2007).

Fluxo:
  1. O usuário escolhe a pasta com os .ff de idioma do MWR (por_*.ff; os eng_*.ff são opcionais) ou um
     arquivo StringEd (.txt/.str) já extraído. Os .ff são lidos direto (mwr_fastfile.py), sem o OAT, e
     viram 'legendas_MWR_PTBR.txt' (e 'legendas_MWR_INGLES.txt' se houver eng_*.ff) na pasta do Studio.
  2. A análise cruza cada linha do CoD4 com o MWR por:
       • mesma chave (REFERENCE);
       • mesmo texto em inglês (ponte inglês do MWR → inglês do CoD4), para chaves renomeadas;
       • mesma chave com outro número no fim (SUBTITLE_..._GUNREADY1810 ↔ SUBTITLE_..._GUNREADY189);
       • texto em inglês parecido (sugestão);
       • nome de chave parecido (sugestão).
     Os códigos do jogo ([{botões}], ^cores, &&1, %s) são ajustados para os do CoD4 quando possível.
  3. Uma tela de revisão mostra Antes ➔ Depois por categoria; só as linhas marcadas são aplicadas.
"""
import difflib
from collections import defaultdict

from studio_common import *  # noqa: F401,F403
from studio_meta import AUTO_ORIGINS, OFFICIAL_ORIGINS, MWR_IMPORTED_FIELD, mwr_import_fingerprint
from mwr_fastfile import export_mwr_folder_to_stringed, escape_str_value as escape_for_str

# Inglês do MWR (gerado dos eng_*.ff, mesmo formato do arquivo PT)
CR_ENGLISH_DEFAULT_FILENAME = MWR_EN_FILENAME

# --- categorias exibidas na revisão --------------------------------------------------------
METHOD_LABELS = {
    "chave": "Mesma chave",
    "texto": "Mesmo texto (inglês)",
    "chave_numero": "Mesma chave, outro número",
    "texto_similar": "Sugestão: texto parecido",
    "chave_similar": "Sugestão: chave parecida",
    "chave_extra": "Chave inexistente no CoD4",
}
METHOD_ORIGIN = {
    "chave": "mwr",
    "texto": "mwr_texto",
    "chave_numero": "mwr_similar",
    "texto_similar": "mwr_similar",
    "chave_similar": "mwr_similar",
    "chave_extra": "mwr",
}
SITUATION_LABELS = {
    "nova": "Nova",
    "substitui_auto": "Substitui automática",
    "atualiza_cr": "Atualiza oficial MWR",
    "conflito_protegida": "Conflito: manual/revisada",
    "conflito_desconhecida": "Conflito: origem desconhecida",
}
REVIEW_FILTERS = [
    "Todas",
    "Marcadas",
    "Não marcadas",
    "Mesma chave",
    "Mesmo texto (inglês)",
    "Mesma chave, outro número",
    "Sugestões (parecidas)",
    "Conflitos",
    "Para verificar (MWR pode ter outro texto)",
    "Com observação",
    "Ocultadas por você",
]
# Linhas que o usuário mandou "Não mostrar mais" na revisão: {REF: impressão digital do texto do MWR recusado}
MWR_HIDDEN_FILENAME = "mwr_nao_mostrar.json"
_TRAILING_NUMBER_RE = re.compile(r"\d+$")


def _norm_en(text):
    """Normaliza inglês para comparação: sem códigos do jogo, sem pontuação extra, minúsculo."""
    t = (text or "").replace("\\n", " ").replace('\\"', '"')
    t = COD_TOKEN_RE.sub(" ", t)
    t = t.replace("“", '"').replace("”", '"').replace("‘", "'").replace("’", "'")
    t = re.sub(r"[^\w' ]+", " ", t.lower())
    return re.sub(r"\s+", " ", t).strip()


def _clean_cr_pt(text):
    return normalize_dashes((text or "").replace("\r\n", "\\n").replace("\n", "\\n").strip())


def _names_and_numbers(en_text):
    """Nomes próprios conhecidos e números do inglês, usados para conferir sugestões."""
    words = re.findall(r"[A-Za-z][A-Za-z'\-]+|\d+", COD_TOKEN_RE.sub(" ", en_text or ""))
    glossary = {g.lower() for g in PROTECTED_GLOSSARY}
    return {w for w in words if w.isdigit() or w.lower() in glossary}


def analyze_mwr_port(refs_game, cr_pt, cr_en, current, meta, options, progress=None):
    """Cruza o CoD4 com o MWR. Função pura (sem Tk), roda em thread.

    refs_game: {ref: {"en": str, "ffs": set}} (linhas do CoD4) | cr_pt: {ref: pt} | cr_en: {ref: en}
    (cr_* = textos do MWR; os nomes vieram do Studio do MW2, onde a fonte era o MW2 Campaign Remastered)
    current:   {ref: pt atual} | meta: {ref: {...}} | options: dict
    Devolve {"candidates": [...], "stats": {...}, "coverage": {ff: {...}}}.

    options["hide_imported"] (padrão: sim): não lista o que já foi importado do MWR antes, mesmo que a linha
    tenha sido editada depois. Ver already_imported().
    options["hidden"]: {ref: impressão digital} das linhas que o usuário mandou "Não mostrar mais";
    options["hide_hidden"] (padrão: sim) as deixa de fora. Se o MWR propuser outro texto, a linha volta."""
    use_text_sim = options.get("text_similarity", True) and bool(cr_en)
    use_key_sim = options.get("key_similarity", True)
    include_extra = options.get("include_extra_keys", False)
    use_key_number = options.get("key_number", True)
    hide_imported = options.get("hide_imported", True)
    hidden = options.get("hidden") or {}
    hide_hidden = options.get("hide_hidden", True)

    def hidden_by_user(ref, proposed):
        return bool(hidden) and ref in hidden and hidden[ref] == mwr_import_fingerprint(proposed)

    def already_imported(ref, cur, proposed):
        """A linha já recebeu ESTE texto do MWR numa importação anterior:
           • o metadado registra a impressão digital do texto importado (gravada ao aplicar o porte); ou
           • o texto atual só difere do MWR em maiúsculas, aspas ou pontuação (importado e retocado à mão;
             numa linha ainda "Oficial MWR" o texto atual é o próprio texto importado).
        Se o MWR agora propõe OUTRO texto (ex.: .ff de outra versão), a linha volta a aparecer."""
        if not hide_imported or not cur:
            return False
        fp = mwr_import_fingerprint(proposed)
        return meta.get(ref, {}).get(MWR_IMPORTED_FIELD) == fp or fp == mwr_import_fingerprint(cur)

    # Índices do inglês do MWR
    en_exact = defaultdict(list)       # inglês normalizado -> [refs do MWR com PT]
    cr_en_norm = {}
    for ref, en in cr_en.items():
        if ref in cr_pt and en:
            n = _norm_en(en)
            if n:
                en_exact[n].append(ref)
                cr_en_norm[ref] = n
    word_index = defaultdict(set)
    if use_text_sim:
        for ref, n in cr_en_norm.items():
            for w in set(n.split()):
                if len(w) >= 4:
                    word_index[w].add(ref)

    # Chaves do MWR que não existem no CoD4 (candidatas a "renomeadas"), agrupadas por prefixo
    renamed_pool = defaultdict(list)
    for ref in cr_pt:
        if ref not in refs_game:
            renamed_pool[ref.split("_")[0]].append(ref)

    # Mesma chave sem o número do fim (as falas SUBTITLE_* do CoD4 e do MWR têm números diferentes).
    # Só vale quando todas as chaves do MWR com essa base têm o MESMO texto (senão não dá para saber qual é).
    by_base = defaultdict(set)
    first_ref_by_base = {}
    for ref, pt in cr_pt.items():
        base = _TRAILING_NUMBER_RE.sub("", ref)
        if base != ref and len(base) >= 8:
            by_base[base].add(_clean_cr_pt(pt))
            first_ref_by_base.setdefault(base, ref)

    def best_text_match(en09_norm):
        words = [w for w in set(en09_norm.split()) if len(w) >= 4 and w in word_index]
        # Textos curtos (nomes nos créditos, rótulos) com 1 letra de diferença costumam ser OUTRA coisa
        # (ex.: "Michael Hill" x "Michael Hall"); só frases com 4+ palavras recebem sugestão por semelhança.
        if len(en09_norm) < 12 or len(en09_norm.split()) < 4 or not words:
            return None, 0.0
        words.sort(key=lambda w: len(word_index[w]))
        cand = set()
        for w in words[:3]:
            cand |= word_index[w]
            if len(cand) > 400:
                break
        best, best_ratio = None, 0.0
        for ref in cand:
            sm = difflib.SequenceMatcher(None, en09_norm, cr_en_norm[ref], autojunk=False)
            if sm.real_quick_ratio() < 0.88 or sm.quick_ratio() < 0.88:
                continue
            r = sm.ratio()
            if r > best_ratio:
                best, best_ratio = ref, r
        return (best, best_ratio) if best_ratio >= 0.88 else (None, 0.0)

    def protected(ref):
        m = meta.get(ref, {})
        return bool(m.get("revisado")) or m.get("origem") in ("manual", "revisor")

    candidates = []
    stats = defaultdict(int)
    coverage = {}
    total = len(refs_game)

    for n_done, (ref, info) in enumerate(sorted(refs_game.items()), start=1):
        if progress and n_done % 400 == 0:
            progress(n_done, total)
        en09 = info["en"]
        cur = (current.get(ref) or "").strip()
        method, source_ref, proposed, notes = None, None, None, []

        if ref in cr_pt:
            method, source_ref, proposed = "chave", ref, _clean_cr_pt(cr_pt[ref])
            if ref in cr_en:
                a, b = _norm_en(cr_en[ref]), _norm_en(en09)
                if a != b:
                    ratio = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()
                    if ratio < 0.75:
                        notes.append(f"inglês do MWR diferente ({ratio:.0%})")
        else:
            n09 = _norm_en(en09)
            hits = en_exact.get(n09) if n09 else None
            if hits:
                method, source_ref, proposed = "texto", hits[0], _clean_cr_pt(cr_pt[hits[0]])
            if method is None and use_key_number:
                base = _TRAILING_NUMBER_RE.sub("", ref)
                texts = by_base.get(base) if base != ref else None
                if texts and len(texts) == 1:
                    method, source_ref, proposed = "chave_numero", first_ref_by_base[base], next(iter(texts))
                    if cr_en.get(source_ref) and _norm_en(cr_en[source_ref]) != n09:
                        notes.append("inglês do MWR diferente")
            if method is None and use_text_sim:
                best, ratio = best_text_match(n09)
                if best:
                    method, source_ref, proposed = "texto_similar", best, _clean_cr_pt(cr_pt[best])
                    notes.append(f"inglês {ratio:.0%} parecido")
            if method is None and use_key_sim:
                pool = renamed_pool.get(ref.split("_")[0], [])
                close = difflib.get_close_matches(ref, pool, n=1, cutoff=0.85)
                if close:
                    method, source_ref, proposed = "chave_similar", close[0], _clean_cr_pt(cr_pt[close[0]])

        if method is None or not proposed:
            stats["sem_correspondencia"] += 1
            _cov_add(coverage, info["ffs"], "faltam" if not cur else "ja_traduzidas")
            continue

        # Códigos do jogo: adapta ao inglês do CoD4
        fixed, tokens_ok, tok_note = auto_fix_tokens(en09, proposed)
        proposed = fixed
        if tok_note:
            notes.append(tok_note)

        # Ícones de botão exclusivos do MWR (no CoD4 aparecem como caractere inválido)
        extra_glyphs = [g for g in cr_button_glyphs(proposed) if g not in en09]
        if extra_glyphs:
            tokens_ok = False
            notes.append(f"ícone de botão do MWR que o CoD4 não tem ({glyph_names(extra_glyphs)})")

        # Caixa alta: o CoD4 usa MAIÚSCULAS em vários textos (ex.: créditos) onde o MWR usa caixa normal
        src_en = cr_en.get(source_ref, "")
        if (re.search(r"[A-Za-z]", en09) and en09 == en09.upper()
                and src_en and src_en != src_en.upper() and proposed != proposed.upper()):
            proposed = upper_preserving_tokens(proposed)
            notes.append("maiúsculas como no CoD4")

        if method in ("texto_similar", "chave_similar", "chave_numero"):
            names = _names_and_numbers(en09)
            if names:
                hit = sum(1 for nm in names if nm.lower() in proposed.lower())
                notes.append(f"nomes/números conferem {hit}/{len(names)}")

        # Mesma chave, outro conteúdo: o MWR herdou textos do Advanced Warfare ou mudou o texto da chave
        suspicious = mwr_text_mismatch(en09, proposed)
        if suspicious:
            notes.append(suspicious)

        if cur == proposed:
            stats["iguais"] += 1
            _cov_add(coverage, info["ffs"], "ja_traduzidas")
            continue
        if already_imported(ref, cur, proposed):
            stats["ja_importadas"] += 1
            _cov_add(coverage, info["ffs"], "ja_traduzidas")
            continue
        is_hidden = hidden_by_user(ref, proposed)
        if is_hidden:
            stats["ocultas_por_voce"] += 1
            if hide_hidden:
                _cov_add(coverage, info["ffs"], "faltam" if not cur else "ja_traduzidas")
                continue
            notes.append("você marcou para não mostrar mais")

        origin = meta.get(ref, {}).get("origem", "desconhecida")
        if not cur:
            situation = "nova"
        elif protected(ref):
            situation = "conflito_protegida"
        elif origin in AUTO_ORIGINS:
            situation = "substitui_auto"
        elif origin in OFFICIAL_ORIGINS:
            situation = "atualiza_cr"
        else:
            situation = "conflito_desconhecida"

        checked = (
            method in ("chave", "texto", "chave_numero")
            and tokens_ok
            and not any(n.startswith(("inglês do MWR diferente", "verifique:")) for n in notes)
            and situation in ("nova", "substitui_auto", "atualiza_cr")
            and not is_hidden
        )
        candidates.append({
            "ref": ref, "method": method, "source_ref": source_ref, "situation": situation,
            "en": en09, "current": cur, "proposed": proposed, "notes": "; ".join(notes),
            "checked": checked, "ffs": sorted(info["ffs"]), "hidden": is_hidden,
        })
        stats[f"metodo_{method}"] += 1
        stats[f"situacao_{situation}"] += 1
        _cov_add(coverage, info["ffs"], f"cand_{method}" if not cur else "ja_traduzidas")

    if include_extra:
        for ref, pt in sorted(cr_pt.items()):
            if ref in refs_game or not pt:
                continue
            proposed = _clean_cr_pt(pt)
            cur = (current.get(ref) or "").strip()
            if cur == proposed:
                continue
            if already_imported(ref, cur, proposed):
                stats["ja_importadas"] += 1
                continue
            is_hidden = hidden_by_user(ref, proposed)
            if is_hidden:
                stats["ocultas_por_voce"] += 1
                if hide_hidden:
                    continue
            note = "chave não encontrada nos .str extraídos do CoD4"
            candidates.append({
                "ref": ref, "method": "chave_extra", "source_ref": ref,
                "situation": "nova" if not cur else ("conflito_protegida" if protected(ref) else "atualiza_cr"),
                "en": "", "current": cur, "proposed": proposed,
                "notes": note + ("; você marcou para não mostrar mais" if is_hidden else ""),
                "checked": False, "ffs": [], "hidden": is_hidden,
            })
            stats["metodo_chave_extra"] += 1

    stats["linhas_2009"] = total
    stats["chaves_cr"] = len(cr_pt)
    stats["chaves_cr_sem_2009"] = sum(1 for r in cr_pt if r not in refs_game)
    stats["cr_tem_ingles"] = bool(cr_en)
    if progress:
        progress(total, total)
    return {"candidates": candidates, "stats": dict(stats), "coverage": coverage}


def _cov_add(coverage, ffs, key):
    for ff in ffs:
        row = coverage.setdefault(ff, defaultdict(int))
        row["total"] += 1
        row[key] += 1


class PortMixin:
    # =========================================================================
    # BOTÃO 7: IMPORTAR / PORTAR TRADUÇÃO DO MW REMASTERED
    # =========================================================================
    def _default_mwr_source(self):
        """Pasta do projeto com os .ff do MWR; senão, o .txt já gerado; senão, vazio."""
        for name in MWR_FF_DIRNAMES:
            d = os.path.join(self.base_dir, name)
            if os.path.isdir(d) and any(fn.lower().endswith(".ff") for fn in os.listdir(d)):
                return d
        txt = os.path.join(self.base_dir, MWR_PT_FILENAME)
        return txt if os.path.isfile(txt) else ""

    def _read_mwr_source(self, source, status=None):
        """Lê a fonte do MWR: pasta de .ff (gera os .txt StringEd na pasta do Studio) ou um arquivo .txt/.str.

        Devolve (cr_pt, cr_en, descrição). Roda em thread (sem Tk)."""
        cr_pt, cr_en = {}, {}
        if os.path.isdir(source):
            def prog(n, total, fn):
                if status:
                    status(f"Lendo os .ff do MWR... {n}/{total}  ({fn})")
            cache = os.path.join(self.translation_dir, "mwr_cache", "mwr_ff_strings.json")
            result, written = export_mwr_folder_to_stringed(source, self.base_dir, cache_path=cache, progress=prog)
            pt = result["langs"].get("PORTUGUESE", {})
            en = result["langs"].get("ENGLISH", {})
            cr_pt = {r: escape_for_str(t) for r, t in pt.items() if t}
            cr_en = {r: escape_for_str(t) for r, t in en.items() if t}
            errors = [f["file"] for f in result["files"] if f.get("error")]
            desc = (f"{len(result['files'])} .ff do MWR lidos ({len(cr_pt):,} textos em português"
                    + (f", {len(cr_en):,} em inglês" if cr_en else ", sem eng_*.ff") + ")"
                    + (f"; {len(errors)} com erro: {', '.join(errors[:4])}" if errors else ""))
            return cr_pt, cr_en, desc
        if status:
            status("Lendo o arquivo do MWR...")
        cr_raw = parse_multilang_str_file(source)
        cr_pt = {r: pick_portuguese(l) for r, l in cr_raw.items()}
        cr_pt = {r: t for r, t in cr_pt.items() if t}
        cr_en = {r: pick_english(l) for r, l in cr_raw.items() if pick_english(l)}
        return cr_pt, cr_en, f"arquivo {os.path.basename(source)} ({len(cr_pt):,} textos em português)"

    # ------------------------------------------------------------- "Não mostrar mais"
    def _mwr_hidden_path(self):
        return os.path.join(self.translated_json_dir, MWR_HIDDEN_FILENAME)

    def _load_mwr_hidden(self):
        """{REF: impressão digital do texto do MWR} das linhas que o usuário mandou não mostrar mais."""
        path = self._mwr_hidden_path()
        if not os.path.isfile(path):
            return {}
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                data = json.load(f)
            return {str(k): str(v) for k, v in data.items()} if isinstance(data, dict) else {}
        except (OSError, ValueError) as e:
            logging.error(f"Falha ao ler '{path}': {e}")
            return {}

    def _save_mwr_hidden(self, data):
        try:
            os.makedirs(os.path.dirname(self._mwr_hidden_path()), exist_ok=True)
            self._atomic_write_json(self._mwr_hidden_path(), dict(sorted(data.items())), ensure_ascii=False, indent=1)
            return True
        except Exception as e:
            logging.error(f"Falha ao gravar a lista de linhas ocultas do MWR: {e}")
            messagebox.showerror("Erro ao Salvar", f"Não foi possível gravar a lista de linhas ocultas:\n{e}")
            return False

    def import_mwr_translations(self):
        """Abre o assistente de porte do MWR (análise + revisão antes de aplicar)."""
        if self.is_busy:
            return
        self._commit_current_row()
        self._commit_current_csv_row()

        win = tk.Toplevel(self.root)
        win.title("📥 Portar Tradução do Modern Warfare Remastered (MWR) → CoD4 (2007)")
        win.geometry("880x560")
        win.transient(self.root)
        frm = ttk.Frame(win, padding=12)
        frm.pack(fill="both", expand=True)
        frm.columnconfigure(1, weight=1)

        ttk.Label(
            frm, text="1. PORTUGUÊS do MWR: a pasta com os .ff de idioma (por_*.ff) ou um arquivo StringEd (.txt / .str):",
            font=("Segoe UI", 9, "bold"), wraplength=840, justify="left").grid(row=0, column=0, columnspan=3, sticky="w")
        pt_var = tk.StringVar(value=self._default_mwr_source())
        ttk.Entry(frm, textvariable=pt_var).grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 2))
        src_btns = ttk.Frame(frm)
        src_btns.grid(row=1, column=2, padx=(6, 0), pady=(2, 2))

        def browse_pt_dir():
            d = filedialog.askdirectory(parent=win, title="Pasta com os .ff do MWR (por_*.ff)", initialdir=self.base_dir)
            if d:
                pt_var.set(d)

        def browse_pt_file():
            p = filedialog.askopenfilename(
                parent=win, title="Arquivo PT-BR do MWR (StringEd)", initialdir=self.base_dir,
                filetypes=[("Strings MWR", "*.txt *.str"), ("Todos os arquivos", "*.*")])
            if p:
                pt_var.set(p)
        ttk.Button(src_btns, text="Pasta...", command=browse_pt_dir).pack(side="left")
        ttk.Button(src_btns, text="Arquivo...", command=browse_pt_file).pack(side="left", padx=(4, 0))
        ttk.Label(
            frm, foreground="#555555", wraplength=840, justify="left",
            text="Na pasta, os .ff são lidos direto (sem o OAT), incluindo os por_patch_*.ff. Se a pasta tiver também "
                 "os eng_*.ff do MWR, o inglês deles é usado para achar falas cuja chave mudou."
        ).grid(row=2, column=0, columnspan=3, sticky="w", pady=(0, 8))

        ttk.Label(
            frm,
            text="2. (Opcional) Arquivos .str/.txt com o INGLÊS do MWR, além dos eng_*.ff da pasta:",
            font=("Segoe UI", 9, "bold"), wraplength=840, justify="left"
        ).grid(row=3, column=0, columnspan=3, sticky="w")
        en_list = tk.Listbox(frm, height=5)
        en_list.grid(row=4, column=0, columnspan=2, sticky="nsew", pady=2)
        default_en = os.path.join(self.base_dir, CR_ENGLISH_DEFAULT_FILENAME)
        if os.path.isfile(default_en) and not os.path.isdir(pt_var.get()):
            en_list.insert("end", default_en)
        frm.rowconfigure(4, weight=1)
        en_btns = ttk.Frame(frm)
        en_btns.grid(row=4, column=2, sticky="n", padx=(6, 0))

        def add_en_files():
            for p in filedialog.askopenfilenames(
                    parent=win, title="Arquivos em INGLÊS do MWR", initialdir=self.base_dir,
                    filetypes=[("Strings", "*.str *.txt"), ("Todos os arquivos", "*.*")]):
                if p not in en_list.get(0, "end"):
                    en_list.insert("end", p)

        def add_en_folder():
            d = filedialog.askdirectory(parent=win, title="Pasta com os .str em INGLÊS do MWR", initialdir=self.base_dir)
            if d:
                for root_dir, _dirs, files in os.walk(d):
                    for fn in sorted(files):
                        if fn.lower().endswith((".str", ".txt")):
                            p = os.path.join(root_dir, fn)
                            if p not in en_list.get(0, "end"):
                                en_list.insert("end", p)

        ttk.Button(en_btns, text="Adicionar arquivo(s)...", command=add_en_files).pack(fill="x", pady=1)
        ttk.Button(en_btns, text="Adicionar pasta...", command=add_en_folder).pack(fill="x", pady=1)
        ttk.Button(en_btns, text="Limpar lista", command=lambda: en_list.delete(0, "end")).pack(fill="x", pady=1)

        opt_text_sim = tk.BooleanVar(value=True)
        opt_key_num = tk.BooleanVar(value=True)
        opt_key_sim = tk.BooleanVar(value=True)
        opt_extra = tk.BooleanVar(value=False)
        opt_hide = tk.BooleanVar(value=True)
        opt_hide_user = tk.BooleanVar(value=True)
        opts = ttk.LabelFrame(frm, text="3. Opções da análise", padding=8)
        opts.grid(row=5, column=0, columnspan=3, sticky="ew", pady=(8, 4))
        ttk.Checkbutton(opts, text="Não mostrar as linhas que já importei do MWR (mesmo as que editei depois)",
                        variable=opt_hide).pack(anchor="w")
        ttk.Checkbutton(opts, text="Não mostrar as linhas que marquei como \"Não mostrar mais\" na revisão",
                        variable=opt_hide_user).pack(anchor="w")
        ttk.Checkbutton(opts, text="Usar a mesma chave com outro número no fim (falas SUBTITLE_..._GUNREADY1810 ↔ ..._GUNREADY189)",
                        variable=opt_key_num).pack(anchor="w")
        ttk.Checkbutton(opts, text="Sugerir falas com texto em inglês parecido (precisa do inglês do MWR)",
                        variable=opt_text_sim).pack(anchor="w")
        ttk.Checkbutton(opts, text="Sugerir chaves com nome parecido",
                        variable=opt_key_sim).pack(anchor="w")
        ttk.Checkbutton(opts, text="Listar também chaves do MWR que não existem nos .str extraídos do CoD4 (desmarcadas)",
                        variable=opt_extra).pack(anchor="w")

        lbl_prog = ttk.Label(frm, text="", foreground="#004d99")
        lbl_prog.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))
        btn_run = ttk.Button(frm, text="🔍 Analisar e Revisar...")
        btn_run.grid(row=6, column=2, sticky="e", pady=(6, 0))

        def run():
            source = pt_var.get().strip()
            if not (os.path.isfile(source) or os.path.isdir(source)):
                messagebox.showwarning(
                    "Fonte Ausente", "Escolha a pasta com os .ff do MWR ou o arquivo com o português do MWR.", parent=win)
                return
            en_paths = list(en_list.get(0, "end"))
            options = {
                "text_similarity": opt_text_sim.get(),
                "key_number": opt_key_num.get(),
                "key_similarity": opt_key_sim.get(),
                "include_extra_keys": opt_extra.get(),
                "hide_imported": opt_hide.get(),
                "hidden": self._load_mwr_hidden(),
                "hide_hidden": opt_hide_user.get(),
            }
            current = dict(self.global_translations)
            meta = {k: dict(v) for k, v in self.translation_meta.items()}
            btn_run.config(state="disabled")
            self.is_busy = True

            def status(text):
                self.root.after(0, lambda t=text: lbl_prog.config(text=t))

            def progress(done, total):
                status(f"Analisando... {done:,}/{total:,} linhas do CoD4")

            def worker():
                try:
                    cr_pt, cr_en, source_desc = self._read_mwr_source(source, status)
                    status("Lendo os .str do CoD4...")
                    refs_game = self._collect_game_refs()
                    for p in en_paths:
                        for r, l in parse_multilang_str_file(p).items():
                            en_txt = pick_english(l) or (next(iter(l.values()), None) if len(l) == 1 else None)
                            if en_txt:
                                cr_en.setdefault(r, en_txt)
                    if not cr_pt:
                        raise ValueError("Nenhuma linha em português foi encontrada no MWR.")
                    if not refs_game:
                        raise ValueError("Nenhum .str do CoD4 foi extraído ainda (translation/exported/str).\n\n"
                                         "Marque os .FF na lista da esquerda e use '2. Extrair Textos dos .FF Marcados'.")
                    result = analyze_mwr_port(refs_game, cr_pt, cr_en, current, meta, options, progress)
                    result["pt_path"] = source
                    result["source_desc"] = source_desc
                    result["en_count"] = len(cr_en)
                    self.root.after(0, lambda: (win.destroy(), self._open_mwr_review(result)))
                except Exception as e:
                    logging.error("Falha na análise do MWR:\n" + traceback.format_exc())
                    err = str(e)
                    self.root.after(0, lambda: (
                        btn_run.config(state="normal"), lbl_prog.config(text=""),
                        messagebox.showerror("Erro na Análise", err, parent=win)))
                finally:
                    self.is_busy = False

            threading.Thread(target=worker, daemon=True).start()

        btn_run.config(command=run)

    def _collect_game_refs(self):
        """{ref: {"en": inglês do CoD4, "ffs": {ffs onde aparece}}} a partir dos .str extraídos."""
        refs = {}
        if not os.path.isdir(self.extracted_str_dir):
            return refs
        for ff in sorted(os.listdir(self.extracted_str_dir)):
            ff_dir = os.path.join(self.extracted_str_dir, ff)
            if not os.path.isdir(ff_dir) or not is_singleplayer_ff(ff):
                continue  # o multiplayer não é traduzido
            for fn in sorted(os.listdir(ff_dir)):
                if not fn.lower().endswith(".str"):
                    continue
                order, en_map = self._parse_str_file_raw(os.path.join(ff_dir, fn))
                for ref in order:
                    entry = refs.setdefault(ref, {"en": en_map[ref], "ffs": set()})
                    entry["ffs"].add(ff)
        return refs

    # ------------------------------------------------------------------ revisão
    def _open_mwr_review(self, result):
        cands = result["candidates"]
        stats = result["stats"]
        win = tk.Toplevel(self.root)
        win.title("📥 Revisão do Porte MWR → CoD4 (Antes ➔ Depois)")
        win.geometry("1320x760")
        win.transient(self.root)

        top = ttk.Frame(win, padding=(10, 8))
        top.pack(fill="x")
        summary = (
            f"Linhas do CoD4: {stats.get('linhas_2009', 0):,}  |  Chaves no MWR: {stats.get('chaves_cr', 0):,} "
            f"({stats.get('chaves_cr_sem_2009', 0):,} não existem no CoD4)  |  Inglês do MWR: "
            f"{'sim (' + format(result.get('en_count', 0), ',') + ' linhas)' if stats.get('cr_tem_ingles') else 'não informado'}\n"
            f"Propostas: {len(cands):,}  —  mesma chave {stats.get('metodo_chave', 0):,} | mesmo texto "
            f"{stats.get('metodo_texto', 0):,} | outro número {stats.get('metodo_chave_numero', 0):,} | "
            f"texto parecido {stats.get('metodo_texto_similar', 0):,} | chave parecida "
            f"{stats.get('metodo_chave_similar', 0):,}  ||  já iguais {stats.get('iguais', 0):,} | já importadas "
            f"(ocultas) {stats.get('ja_importadas', 0):,} | ocultadas por você {stats.get('ocultas_por_voce', 0):,} | "
            f"sem correspondência {stats.get('sem_correspondencia', 0):,}"
        )
        if result.get("source_desc"):
            summary = f"Fonte: {result['source_desc']}\n" + summary
        ttk.Label(top, text=summary, font=("Segoe UI", 9, "bold"), foreground="#004d99", justify="left").pack(anchor="w")

        bar = ttk.Frame(win, padding=(10, 0))
        bar.pack(fill="x")
        ttk.Label(bar, text="Mostrar:").pack(side="left")
        filt_var = tk.StringVar(value="Todas")
        filt = ttk.Combobox(bar, textvariable=filt_var, values=REVIEW_FILTERS, state="readonly", width=24)
        filt.pack(side="left", padx=(4, 10))
        ttk.Label(bar, text="Buscar:").pack(side="left")
        q_var = tk.StringVar()
        ttk.Entry(bar, textvariable=q_var, width=26).pack(side="left", padx=4)
        lbl_count = ttk.Label(bar, text="", font=("Segoe UI", 9, "bold"))
        lbl_count.pack(side="right")

        mid = ttk.Frame(win, padding=(10, 6))
        mid.pack(fill="both", expand=True)
        cols = ("chk", "metodo", "situacao", "ref", "en", "atual", "proposto", "obs")
        tree = ttk.Treeview(mid, columns=cols, show="headings", selectmode="extended")
        heads = {"chk": "☑", "metodo": "Correspondência", "situacao": "Situação", "ref": "Chave (CoD4)",
                 "en": "Inglês (CoD4)", "atual": "Tradução atual", "proposto": "Proposta do MWR", "obs": "Observação"}
        widths = {"chk": 32, "metodo": 150, "situacao": 165, "ref": 200, "en": 230, "atual": 200, "proposto": 230, "obs": 200}
        for c in cols:
            tree.heading(c, text=heads[c])
            tree.column(c, width=widths[c], anchor="center" if c == "chk" else "w", stretch=c in ("en", "atual", "proposto"))
        tree.tag_configure("conflito", foreground="#b30000")
        tree.tag_configure("sugestao", foreground="#b45f06")
        tree.tag_configure("oculta", foreground="#8a8a8a")
        sc = ttk.Scrollbar(mid, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=sc.set)
        tree.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")

        detail = tk.Text(win, height=6, wrap="word", font=("Consolas", 9), bg="#f7f7f7")
        detail.pack(fill="x", padx=10)
        detail.config(state="disabled")

        def visible(c):
            if c.get("hidden_now"):
                return False
            f = filt_var.get()
            if f == "Ocultadas por você" and not c.get("hidden"):
                return False
            if f == "Marcadas" and not c["checked"]:
                return False
            if f == "Não marcadas" and c["checked"]:
                return False
            if f == "Mesma chave" and c["method"] != "chave":
                return False
            if f == "Mesmo texto (inglês)" and c["method"] != "texto":
                return False
            if f == "Mesma chave, outro número" and c["method"] != "chave_numero":
                return False
            if f == "Sugestões (parecidas)" and c["method"] not in ("texto_similar", "chave_similar"):
                return False
            if f == "Conflitos" and not c["situation"].startswith("conflito"):
                return False
            if f.startswith("Para verificar") and "verifique:" not in c["notes"]:
                return False
            if f == "Com observação" and not c["notes"]:
                return False
            q = q_var.get().strip().lower()
            if q and not any(q in str(c[k]).lower() for k in ("ref", "en", "current", "proposed", "source_ref")):
                return False
            return True

        def row_values(i, c):
            ref_txt = c["ref"] if c["source_ref"] == c["ref"] else f"{c['ref']}  ⇐ {c['source_ref']}"
            return ("☑" if c["checked"] else "☐", METHOD_LABELS[c["method"]], SITUATION_LABELS[c["situation"]],
                    ref_txt, visible_glyphs(c["en"]), visible_glyphs(c["current"]), visible_glyphs(c["proposed"]),
                    c["notes"])

        def row_tags(c):
            if c.get("hidden"):
                return ("oculta",)
            if c["situation"].startswith("conflito"):
                return ("conflito",)
            if c["method"] in ("texto_similar", "chave_similar"):
                return ("sugestao",)
            return ()

        def refresh():
            tree.delete(*tree.get_children())
            for i, c in enumerate(cands):
                if visible(c):
                    tree.insert("", "end", iid=str(i), values=row_values(i, c), tags=row_tags(c))
            update_count()

        def update_count():
            n = sum(1 for c in cands if c["checked"])
            lbl_count.config(text=f"{len(tree.get_children()):,} exibidas  |  {n:,} marcadas para aplicar")
            btn_apply.config(text=f"✅ Aplicar {n:,} Marcada(s)")

        def set_checked(iids, value):
            for iid in iids:
                c = cands[int(iid)]
                c["checked"] = value
                tree.item(iid, values=row_values(int(iid), c))
            update_count()

        def on_click(event):
            if tree.identify("region", event.x, event.y) != "cell" or tree.identify_column(event.x) != "#1":
                return
            iid = tree.identify_row(event.y)
            if iid:
                set_checked([iid], not cands[int(iid)]["checked"])
                return "break"

        def on_select(_e=None):
            sel = tree.selection()
            detail.config(state="normal")
            detail.delete("1.0", "end")
            if sel:
                c = cands[int(sel[0])]
                detail.insert("end", f"Chave CoD4: {c['ref']}   |   Origem no MWR: {c['source_ref']}   |   .FF: {', '.join(c['ffs'])}\n")
                detail.insert("end", f"EN CoD4 : {visible_glyphs(c['en'])}\nATUAL   : {visible_glyphs(c['current'])}\n"
                                     f"PROPOSTA: {visible_glyphs(c['proposed'])}\n")
                if c["notes"]:
                    detail.insert("end", f"OBS     : {c['notes']}\n")
            detail.config(state="disabled")

        tree.bind("<Button-1>", on_click)
        tree.bind("<<TreeviewSelect>>", on_select)
        filt.bind("<<ComboboxSelected>>", lambda e: refresh())
        q_var.trace_add("write", lambda *a: refresh())

        bot = ttk.Frame(win, padding=10)
        bot.pack(fill="x")
        ttk.Button(bot, text="☑ Marcar Exibidas", command=lambda: set_checked(tree.get_children(), True)).pack(side="left", padx=2)
        ttk.Button(bot, text="☐ Desmarcar Exibidas", command=lambda: set_checked(tree.get_children(), False)).pack(side="left", padx=2)
        ttk.Button(bot, text="☑ Marcar Selecionadas", command=lambda: set_checked(tree.selection(), True)).pack(side="left", padx=2)
        ttk.Button(bot, text="🙈 Não Mostrar Mais", command=lambda: hide_selected()).pack(side="left", padx=(12, 2))
        ttk.Button(bot, text="👁 Voltar a Mostrar", command=lambda: unhide_selected()).pack(side="left", padx=2)
        ttk.Button(bot, text="📊 Cobertura por .FF", command=lambda: self._show_port_coverage(result)).pack(side="left", padx=12)
        ttk.Button(bot, text="Fechar", command=win.destroy).pack(side="right", padx=2)
        btn_apply = ttk.Button(bot, text="✅ Aplicar", command=lambda: self._apply_mwr_candidates(cands, win))
        btn_apply.pack(side="right", padx=8)

        def hide_selected():
            sel = [cands[int(i)] for i in tree.selection()]
            if not sel:
                messagebox.showinfo("Nada Selecionado",
                                    "Selecione na lista as linhas que não quer ver nas próximas importações.", parent=win)
                return
            if not messagebox.askyesno(
                    "Não Mostrar Mais",
                    f"Ocultar {len(sel):,} linha(s) nesta e nas próximas importações do MWR?\n\n"
                    "Nada é alterado na tradução. Elas voltam a aparecer se o MWR propuser outro texto, ou se você "
                    "desmarcar a opção \"Não mostrar as linhas que marquei como 'Não mostrar mais'\" ao analisar "
                    "e usar \"Voltar a Mostrar\".", parent=win):
                return
            store = self._load_mwr_hidden()
            for c in sel:
                store[c["ref"]] = mwr_import_fingerprint(c["proposed"])
            if not self._save_mwr_hidden(store):
                return
            for c in sel:
                c["hidden"] = True
                c["hidden_now"] = True
                c["checked"] = False
            refresh()

        def unhide_selected():
            sel = [cands[int(i)] for i in tree.selection() if cands[int(i)].get("hidden")]
            if not sel:
                messagebox.showinfo(
                    "Nenhuma Linha Oculta Selecionada",
                    "Para ver as linhas ocultadas, analise de novo com a opção \"Não mostrar as linhas que marquei como "
                    "'Não mostrar mais'\" desmarcada; elas aparecem em cinza (filtro \"Ocultadas por você\").",
                    parent=win)
                return
            store = self._load_mwr_hidden()
            for c in sel:
                store.pop(c["ref"], None)
            if not self._save_mwr_hidden(store):
                return
            for c in sel:
                c["hidden"] = False
                c["notes"] = "; ".join(n for n in c["notes"].split("; ") if n and n != "você marcou para não mostrar mais")
            refresh()

        refresh()

    def _show_port_coverage(self, result):
        cov = result["coverage"]
        cands = result["candidates"]
        checked_by_ff = defaultdict(int)
        for c in cands:
            if c["checked"]:
                for ff in c["ffs"]:
                    checked_by_ff[ff] += 1
        lines = [
            "COBERTURA DO PORTE MWR → CoD4 (por .FF)",
            "Mesma chave / mesmo texto / parecidas = linhas ainda SEM tradução que o MWR pode preencher.",
            "",
            f"{'ARQUIVO .FF':<28} | {'TOTAL':>6} | {'JÁ TRAD.':>8} | {'CHAVE':>6} | {'TEXTO':>6} | {'PARECIDAS':>9} | "
            f"{'MARCADAS':>8} | {'SEM MWR':>7}",
            "-" * 104,
        ]
        tot = defaultdict(int)
        for ff in sorted(cov):
            r = cov[ff]
            similar = r.get("cand_texto_similar", 0) + r.get("cand_chave_similar", 0) + r.get("cand_chave_numero", 0)
            row = {
                "total": r.get("total", 0), "ja": r.get("ja_traduzidas", 0), "chave": r.get("cand_chave", 0),
                "texto": r.get("cand_texto", 0), "similar": similar, "marc": checked_by_ff.get(ff, 0),
                "faltam": r.get("faltam", 0),
            }
            for k, v in row.items():
                tot[k] += v
            lines.append(
                f"{ff + '.ff':<28} | {row['total']:>6} | {row['ja']:>8} | {row['chave']:>6} | {row['texto']:>6} | "
                f"{row['similar']:>9} | {row['marc']:>8} | {row['faltam']:>7}"
            )
        lines.append("-" * 104)
        lines.append(
            f"{'TOTAL':<28} | {tot['total']:>6} | {tot['ja']:>8} | {tot['chave']:>6} | {tot['texto']:>6} | "
            f"{tot['similar']:>9} | {tot['marc']:>8} | {tot['faltam']:>7}"
        )
        lines.append("")
        lines.append("PARECIDAS inclui 'mesma chave, outro número'. SEM MWR = linhas sem tradução e sem correspondência "
                     "no MWR: precisam de tradução automática/manual.")
        text = "\n".join(lines)

        w = tk.Toplevel(self.root)
        w.title("📊 Cobertura do Porte por .FF")
        w.geometry("900x600")
        t = tk.Text(w, font=("Consolas", 9), wrap="none")
        t.pack(fill="both", expand=True, padx=8, pady=8)
        t.insert("1.0", text)
        t.config(state="disabled")
        ttk.Button(w, text="📋 Copiar", command=lambda: (self.root.clipboard_clear(), self.root.clipboard_append(text))).pack(pady=(0, 8))

    def _apply_mwr_candidates(self, cands, review_win):
        chosen = [c for c in cands if c["checked"]]
        if not chosen:
            messagebox.showinfo("Nada Marcado", "Marque as linhas que deseja aplicar (coluna ☑).", parent=review_win)
            return
        conflicts = sum(1 for c in chosen if c["situation"].startswith("conflito"))
        msg = f"Aplicar {len(chosen):,} tradução(ões) do MWR no banco global?"
        if conflicts:
            msg += f"\n\n⚠️ {conflicts} delas substituem traduções manuais/revisadas ou de origem desconhecida."
        msg += "\n\nUm backup automático será criado antes, e a ação pode ser desfeita (Ctrl+Shift+Z)."
        if not messagebox.askyesno("Confirmar Porte do MWR", msg, parent=review_win):
            return

        self._commit_current_row()
        self._commit_current_csv_row()
        # Linhas editadas DEPOIS da análise: aplicar o MWR apagaria essa edição mais nova sem aviso
        edited_after = [c for c in chosen
                        if self.global_translations.get(c["ref"], "").strip() != (c.get("current") or "").strip()]
        if edited_after:
            resp = messagebox.askyesnocancel(
                "Linhas Alteradas Depois da Análise",
                f"{len(edited_after)} linha(s) marcadas foram editadas depois da análise "
                f"(ex.: {edited_after[0]['ref']}).\n\n"
                "• SIM: aplicar o MWR também nelas (substitui a sua edição)\n"
                "• NÃO: manter a sua edição e pular essas linhas",
                parent=review_win
            )
            if resp is None:
                return
            if not resp:
                skip = {id(c) for c in edited_after}
                chosen = [c for c in chosen if id(c) not in skip]
                if not chosen:
                    return
        self._create_rotating_backup()

        snapshot = {f"mwr||{c['ref']}": self.global_translations.get(c["ref"], "") for c in chosen}
        meta_snapshot = {c["ref"]: dict(self.translation_meta[c["ref"]]) if c["ref"] in self.translation_meta else None
                         for c in chosen}
        self._push_bulk_undo("Porte MWR", snapshot, is_csv=False, meta_snapshot=meta_snapshot)

        changed_refs = set()
        for c in chosen:
            self.global_translations[c["ref"]] = c["proposed"]
            self._set_origin(c["ref"], METHOD_ORIGIN[c["method"]], reviewed=False)
            # Registra a importação: a próxima análise não mostra de novo esta linha, mesmo se ela for editada
            self.translation_meta[c["ref"]][MWR_IMPORTED_FIELD] = mwr_import_fingerprint(c["proposed"])
            changed_refs.add(c["ref"])

        # Linha ocultada e aplicada mesmo assim: sai da lista "Não mostrar mais" (agora conta como importada)
        hidden_store = self._load_mwr_hidden()
        if any(r in hidden_store for r in changed_refs):
            for r in changed_refs:
                hidden_store.pop(r, None)
            self._save_mwr_hidden(hidden_store)

        for fname, info in self.current_str_files.items():
            for ref_id in info["order"]:
                if ref_id in changed_refs:
                    info["entries"][ref_id]["pt"] = self.global_translations[ref_id]
        self._refresh_str_editor_from_data()
        if any(r.startswith("VIDSUBTITLES_") for r in changed_refs):
            self.sync_csv_with_global_json(show_msg=False)

        saved = self._save_config_and_memory(commit=False)
        self.refresh_strings_table()
        self._update_str_progress_label()

        for c in chosen:
            c["checked"] = False
        review_win.destroy()
        if saved:
            messagebox.showinfo(
                "Porte Concluído",
                f"{len(chosen):,} linha(s) do MWR aplicadas e salvas no banco JSON.\n\n"
                "Use o filtro de origem 'Oficial MWR' na Aba 1 para conferir. Ctrl+Shift+Z desfaz."
            )
        else:
            messagebox.showerror(
                "Erro ao Salvar",
                f"As linhas foram aplicadas na memória, mas o banco não pôde ser gravado:\n{self._last_save_error}"
            )
