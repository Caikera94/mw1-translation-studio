# -*- coding: utf-8 -*-
"""
Módulo comum do MW1 Translation Studio: imports, caminhos, log de erros, dicionário e utilitários.

MW1 Translation Studio — Call of Duty 4: Modern Warfare (2007), porte da tradução do MW Remastered
(All-in-One: .STR + .CSV + Builder .EXE + Auto-Clean OAT) — por Caikera
"""
import os
import re
import io
import csv
import sys
import html
import json
import hashlib
import time
import random
import shutil
import zipfile
import logging
import tempfile
import traceback
import threading
import subprocess
import urllib.request
import urllib.parse
import urllib.error
import ssl
from concurrent.futures import ThreadPoolExecutor
import tkinter as tk
from tkinter import ttk, filedialog, messagebox


def get_app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


APP_DIR = get_app_dir()
try:
    os.chdir(APP_DIR)
except Exception:
    pass

CRASH_LOG_PATH = os.path.join(APP_DIR, "studio_crash_report.log")
logging.basicConfig(
    filename=CRASH_LOG_PATH,
    level=logging.ERROR,
    format="%(asctime)s [%(levelname)s] %(message)s",
    encoding="utf-8"
)


def log_unhandled_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    logging.error("Exceção não tratada no Studio:", exc_info=(exc_type, exc_value, exc_traceback))


sys.excepthook = log_unhandled_exception


def log_unhandled_thread_exception(args):
    """Erros não tratados em threads (lotes, extração, compilação...) também vão para o log de falhas.
    Antes eles sumiam: o sys.excepthook só vale para a thread principal."""
    if args.exc_type is SystemExit:
        return
    logging.error(
        f"Exceção não tratada na thread '{getattr(args.thread, 'name', '?')}':",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback)
    )


threading.excepthook = log_unhandled_thread_exception

try:
    from PIL import Image, ImageTk, ImageOps
    HAS_PIL = True
except ImportError:
    HAS_PIL = False

try:
    from deep_translator import GoogleTranslator
    HAS_DEEP_TRANSLATOR = True
except ImportError:
    HAS_DEEP_TRANSLATOR = False

try:
    from cod4_dicionario import (
        PROTECTED_GLOSSARY,
        COMBO_TOKEN_RE,
        EXACT_MILITARY_UTTERANCES,
        PRE_TRANSLATION_SUBS,
        POST_REPAIR_EXACT_VALUES,
        POST_REPAIR_REGEXES,
        DEEP_KEY_OVERRIDES,
        USER_AGENTS,
        NAME_KEY_PREFIXES,
        GAME_NAME_TRANSLATIONS,
        GAME_REVIEWED_KEY_TRANSLATIONS,
    )
except ImportError as e:
    logging.error(f"Falha ao importar cod4_dicionario.py: {e}")
    raise RuntimeError(
        "O arquivo 'cod4_dicionario.py' não foi encontrado na pasta do projeto!\n"
        "Certifique-se de que 'cod4_dicionario.py' está na mesma pasta antes de executar."
    ) from e

# =============================================================================
# O JOGO DE DESTINO: CALL OF DUTY 4: MODERN WARFARE (2007, motor IW3)
# =============================================================================
GAME_TITLE = "Call of Duty 4: Modern Warfare"
GAME_SHORT = "CoD4"
GAME_YEAR = "2007"
SOURCE_GAME_SHORT = "MWR"           # de onde vem a tradução oficial: Modern Warfare Remastered (2016)
SOURCE_GAME_TITLE = "Call of Duty: Modern Warfare Remastered"
GAME_EXES = ("iw3sp.exe", "iw3mp.exe")
GAME_SP_EXE = GAME_EXES[0]
OAT_GAME_DIRNAME = "iw3"            # subpasta que o Unlinker do OAT usa para o CoD4
OAT_ZONE_GAME_TAG = "IW3"           # linha ">game,IW3" do .zone gerado pelo Unlinker para o CoD4


# Cada Studio (MW1, MW2, MW3) usa o SEU OAT, numa pasta "OAT" ao lado do executável. Com um OAT só para os três,
# a pasta OAT\zone_raw era compartilhada e um Studio pegava o .zone de outro jogo com o mesmo nome de .ff.
OAT_DIRNAME = "OAT"
OAT_README_TEXT = """PASTA DO OAT (OpenAssetTools) DESTE STUDIO
==========================================

Copie para esta pasta TODO o conteúdo do OpenAssetTools:
  Linker.exe, Unlinker.exe, ImageConverter.exe, as .dll (se houver) e a pasta raw\\

O Studio usa sempre o OAT desta pasta. Cada Studio (MW1, MW2, MW3) tem a sua própria
pasta OAT: assim um não mexe nos arquivos de trabalho do outro (zone_raw, zone_dump),
que o Studio cria aqui dentro.

Depois de copiar, clique em "Verificar" ao lado de "Pasta do OAT" no Studio.
"""


def local_oat_dir(base_dir):
    return os.path.join(base_dir, OAT_DIRNAME)


def ensure_local_oat_folder(base_dir):
    """Cria a pasta OAT ao lado do Studio (com o LEIA-ME) se ainda não existir. Devolve o caminho."""
    root = local_oat_dir(base_dir)
    try:
        os.makedirs(root, exist_ok=True)
        readme = os.path.join(root, "LEIA-ME.txt")
        if not os.path.isfile(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write(OAT_README_TEXT)
    except OSError as e:
        logging.error(f"Não foi possível criar a pasta '{root}': {e}")
    return root


def oat_is_installed(oat_path):
    return bool(oat_path) and all(os.path.isfile(os.path.join(oat_path, exe)) for exe in ("Linker.exe", "Unlinker.exe"))


def zone_file_game(path):
    """Jogo declarado no .zone (linha '>game,IW3'), em maiúsculas, ou None se não houver."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for _ in range(40):
                line = f.readline()
                if not line:
                    break
                m = re.match(r"\s*>\s*game\s*,\s*(\w+)", line, flags=re.IGNORECASE)
                if m:
                    return m.group(1).upper()
    except OSError:
        pass
    return None


def zone_file_is_for_this_game(path):
    """O .zone é do CoD4. A pasta OAT\\zone_raw é compartilhada com os Studios do MW2/MW3, e os jogos têm .ff com o
    mesmo nome (code_post_gfx, common, ui): um .zone deixado lá por outro Studio derrubava a compilação."""
    return zone_file_game(path) == OAT_ZONE_GAME_TAG
STEAM_APP_ID = "7940"
STEAM_FOLDER_NAMES = ("Call of Duty 4", "Call of Duty 4 Modern Warfare")
# No CoD4 o video/subtitles.csv (legendas das cinemáticas de carregamento) fica no code_post_gfx.ff,
# junto com as chaves VIDSUBTITLES_* do code_post_gfx.str (no MW2 era o common.ff)
VIDEO_CSV_FF = "code_post_gfx"
# Tradução oficial do MWR: a pasta com os .ff de idioma (por_*.ff; eng_*.ff opcionais) e os arquivos StringEd
# que o Studio gera a partir deles para o assistente de porte
MWR_FF_DIRNAMES = ("arquivos em portugues do cod modern warfare remastered", "mwr_ff", "MWR")
MWR_PT_FILENAME = "legendas_MWR_PTBR.txt"
MWR_EN_FILENAME = "legendas_MWR_INGLES.txt"
STATUS_FILENAME = "cod4_traducao_status.json"
BACKUP_DIRNAME = "_backup_original_cod4_ptbr"


def is_singleplayer_ff(ff_name):
    """.FF da campanha (o que o Studio traduz). Fica de fora todo o multiplayer: os mapas (mp_*.ff, *_load.ff),
    os *_mp.ff e os textos do MP (localized_common_mp.ff, localized_code_post_gfx_mp.ff). Aceita 'nome' ou 'nome.ff'."""
    base = os.path.basename(ff_name or "").lower()
    if base.endswith(".ff"):
        base = base[:-3]
    if not base or base.startswith(("mp_", "localized_")) or base.endswith(("_mp", "_load")):
        return False
    return not re.match(r"^patch\d*$", base)


def is_video_csv_ff(ff_name):
    return (ff_name or "").lower() == VIDEO_CSV_FF


def game_zone_dir(game_path):
    """Pasta com os .ff em inglês do CoD4.

    Normalmente <jogo>\\zone\\english. Aceita também uma pasta solta só com os .ff (ex.: a pasta
    'arquivos em ingles do cod4 de 2007' do projeto), para trabalhar sem o jogo instalado."""
    if not game_path:
        return ""
    std = os.path.join(game_path, "zone", "english")
    if os.path.isdir(std):
        return std
    try:
        if os.path.isdir(game_path) and any(fn.lower().endswith(".ff") for fn in os.listdir(game_path)):
            return game_path
    except OSError:
        pass
    return std


def game_main_dir(game_path):
    """Pasta 'main' do jogo (busca de arquivos do Unlinker). Com a pasta solta de .ff, usa a própria pasta."""
    main = os.path.join(game_path or "", "main")
    return main if os.path.isdir(main) else (game_path or "")


PAYLOAD_FILENAME = "cod4_ptbr_payload.dat"

INSTALLER_TEMPLATE_FILENAME = "installer_template.py"


def load_installer_template():
    """Lê o código-fonte do instalador standalone (installer_template.py) como texto.

    O arquivo é Python válido (pode ser verificado por linters); os marcadores __NOME__ são
    substituídos pelo Studio antes de gerar o instalador."""
    candidates = [
        os.path.join(getattr(sys, "_MEIPASS", ""), INSTALLER_TEMPLATE_FILENAME),
        os.path.join(APP_DIR, INSTALLER_TEMPLATE_FILENAME),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), INSTALLER_TEMPLATE_FILENAME),
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
    raise FileNotFoundError(
        f"O modelo do instalador '{INSTALLER_TEMPLATE_FILENAME}' não foi encontrado na pasta do Studio."
    )


def normalize_dashes(text):
    """Converte travessões Unicode em hífen ASCII (a fonte do jogo não tem travessão)."""
    if not text:
        return text
    t = text
    t = re.sub(r'^[—–―‒−]\s*', '- ', t)
    t = re.sub(r'(?<=\\n)[—–―‒−]\s*', '- ', t)
    t = re.sub(r'(?<=\n)[—–―‒−]\s*', '- ', t)
    t = re.sub(r'(\^[0-9])\s*[—–―‒−]\s*', r'\1- ', t)
    t = re.sub(r'(?<=\S)\s*[—–―‒−]\s+(?=\S)', ' - ', t)
    t = re.sub(r'(?<=\S)\s+[—–―‒−]\s*(?=\S)', ' - ', t)
    t = re.sub(r'([A-Za-zÀ-ÿ])[—–―‒−]([A-Za-zÀ-ÿ])', r'\1 - \2', t)
    t = t.replace("—", "-").replace("–", "-").replace("―", "-").replace("‒", "-").replace("−", "-")
    return t


# =============================================================================
# LEITURA DE ARQUIVOS .STR COM VÁRIOS IDIOMAS (MWR / StringEd)
# =============================================================================
_STR_BLOCK_RE = re.compile(
    r'REFERENCE[ \t]+([^\r\n]+)((?:\r?\n[ \t]*LANG_[A-Z_]+[ \t]+"(?:[^"\\]|\\.)*")+)'
)
_STR_LANG_RE = re.compile(r'LANG_([A-Z_]+)[ \t]+"((?:[^"\\]|\\.)*)"')
PORTUGUESE_LANG_KEYS = ("PORTUGUESE", "BRAZILIAN_PORTUGUESE", "BRAZILIAN", "PORTUGUESE_BR", "PTBR")


def read_text_any_encoding(path):
    """Lê texto tentando UTF-8 (estrito) e depois windows-1252."""
    for enc in ("utf-8-sig", "windows-1252"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read()
        except UnicodeDecodeError:
            continue
    with open(path, "r", encoding="windows-1252", errors="replace") as f:
        return f.read()


def parse_multilang_str_file(path):
    """Lê um .str/.txt no formato StringEd e devolve {REFERENCE: {"ENGLISH": "...", "PORTUGUESE": "..."}}.

    Aceita blocos com um ou vários idiomas (LANG_ENGLISH, LANG_PORTUGUESE...). A primeira ocorrência vence."""
    content = read_text_any_encoding(path)
    out = {}
    for ref_raw, langs_blob in _STR_BLOCK_RE.findall(content):
        ref_id = ref_raw.strip()
        if not ref_id or ref_id in out:
            continue
        langs = {}
        for lang, text in _STR_LANG_RE.findall(langs_blob):
            langs.setdefault(lang.upper(), text)
        out[ref_id] = langs
    return out


def pick_portuguese(langs):
    """Texto em português de um bloco multi-idioma. Nunca devolve o inglês por engano."""
    for k in PORTUGUESE_LANG_KEYS:
        if langs.get(k):
            return langs[k]
    others = [v for k, v in langs.items() if k != "ENGLISH" and v]
    return others[0] if len(others) == 1 else None


def pick_english(langs):
    return langs.get("ENGLISH")


# =============================================================================
# TOKENS DO CALL OF DUTY E VALIDAÇÕES DE TEXTO
# =============================================================================
COD_TOKEN_RE = re.compile(r'\[\{[^\}]+\}\]|&&\d+|%[0-9.\-$]*[sdiuf]|\^\d')


def cod_tokens(text):
    return COD_TOKEN_RE.findall(text or "")


def token_kind(tok):
    if tok.startswith("[{"):
        return "botao"
    if tok.startswith("&&"):
        return "param"
    if tok.startswith("%"):
        return "formato"
    return "cor"


def auto_fix_tokens(en_text, pt_text):
    """Ajusta os códigos do texto em PT para os códigos do inglês do CoD4 (2007).

    Quando o MWR usa outros códigos (ex.: outro nome de botão), troca na mesma ordem desde que a
    quantidade por tipo (botão, parâmetro, formato, cor) seja igual.
    Devolve (texto_ajustado, ok, observacao)."""
    en_toks = cod_tokens(en_text)
    pt_toks = cod_tokens(pt_text)
    if sorted(en_toks) == sorted(pt_toks):
        return pt_text, True, ""

    fixed = pt_text
    changed = []
    for kind in ("botao", "param", "formato", "cor"):
        en_k = [t for t in en_toks if token_kind(t) == kind]
        pt_k = [t for t in pt_toks if token_kind(t) == kind]
        if sorted(en_k) == sorted(pt_k) or len(en_k) != len(pt_k) or not en_k:
            continue
        # substitui cada ocorrência na ordem em que aparece no texto PT
        it = iter(en_k)
        pattern = re.compile("|".join(re.escape(t) for t in sorted(set(pt_k), key=len, reverse=True)))
        fixed = pattern.sub(lambda m: next(it, m.group(0)), fixed)
        changed.append(kind)

    ok = sorted(cod_tokens(fixed)) == sorted(en_toks)
    missing = [t for t in set(en_toks) if t not in fixed]
    if ok:
        note = "códigos ajustados para o CoD4 (" + ", ".join(changed) + ")" if changed else ""
    else:
        note = "códigos divergentes" + (f": faltam {', '.join(sorted(missing))}" if missing else "")
    return fixed, ok, note


# Códigos de ícone de botão do MW Remastered (caracteres de controle 0x01-0x1F, ex.: 0x11 = analógico
# direito). O CoD4 de 2007 não tem esses ícones: no jogo eles aparecem como caractere inválido.
CR_BUTTON_GLYPH_RE = re.compile(r'[\x01-\x08\x0b\x0c\x0e-\x1f]')


def cr_button_glyphs(text):
    return sorted(set(CR_BUTTON_GLYPH_RE.findall(text or "")))


def glyph_names(glyphs):
    return ", ".join(f"U+{ord(g):04X}" for g in glyphs)


def visible_glyphs(text):
    """Mostra os códigos de ícone do MWR de forma legível (ex.: '⟦U+0011⟧')."""
    return CR_BUTTON_GLYPH_RE.sub(lambda m: f"⟦U+{ord(m.group(0)):04X}⟧", text or "")


_UPPER_PROTECT_RE = re.compile(COD_TOKEN_RE.pattern + r'|\\n|\\"')


def upper_preserving_tokens(text):
    """MAIÚSCULAS sem alterar códigos do jogo ([{+activate}], ^7, &&1, %s, \\n)."""
    out, last = [], 0
    for m in _UPPER_PROTECT_RE.finditer(text or ""):
        out.append(text[last:m.start()].upper())
        out.append(m.group(0))
        last = m.end()
    out.append((text or "")[last:].upper())
    return "".join(out)


def cp1252_unsupported_chars(text):
    """Caracteres que não existem no windows-1252 (o jogo os mostraria como '?')."""
    bad = set()
    for ch in text or "":
        try:
            ch.encode("windows-1252")
        except UnicodeEncodeError:
            bad.add(ch)
    return sorted(bad)


# =============================================================================
# TEXTO DO MWR QUE PODE NÃO SER O DO COD4 (MESMA CHAVE, OUTRO CONTEÚDO)
# =============================================================================
# O MWR roda no motor do Advanced Warfare e herdou textos dele em várias chaves que também existem no CoD4
# (ex.: GAME_CUSTOM_GAMEMODE = "...de Call of Duty: Advanced Warfare", MENU_INTEL = "TRAPAÇAS DE INFORMAÇÕES"),
# ou mudou o texto (MENU_SELECT_ARCADEMODE virou a descrição do modo). Sem o inglês do MWR não dá para comparar,
# então estes sinais marcam a linha para revisão em vez de aplicá-la direto.
OTHER_GAME_NAME_RE = re.compile(r"Advanced Warfare|Infinite Warfare|Black Ops|\bGhosts\b|Remaster", re.IGNORECASE)
_SPEAKER_PREFIX_RE = re.compile(r"^\s*(?:\^\d)?[^\^:\n]{1,40}:\s*\^\d\s*")


def _text_body(text):
    """Texto sem o nome de quem fala ("^2Gaz: ^7"), sem códigos do jogo e com espaços normalizados."""
    t = _SPEAKER_PREFIX_RE.sub("", text or "")
    t = COD_TOKEN_RE.sub("", t).replace("\\n", " ").replace("\n", " ")
    return re.sub(r"\s+", " ", t).strip()


def mwr_text_mismatch(en_text, pt_text):
    """Motivo para desconfiar que a tradução do MWR não corresponde ao inglês do CoD4, ou None.

    O texto sempre começa com 'verifique:' (o porte usa isso para deixar a linha desmarcada)."""
    if not en_text or not pt_text:
        return None
    m = OTHER_GAME_NAME_RE.search(pt_text)
    if m and not OTHER_GAME_NAME_RE.search(en_text):
        return f"verifique: cita outro jogo ({m.group(0)})"
    a, b = len(_text_body(en_text)), len(_text_body(pt_text))
    if a and ((b > 2.0 * a and b - a > 15) or (b < 0.5 * a and a - b > 15)):
        return f"verifique: tamanho muito diferente do inglês do CoD4 ({a} → {b} letras)"
    return None


# Linha para testar no jogo se a fonte do CoD4 exibe todos os acentos do PT-BR
PTBR_GLYPH_TEST_LINE = "Ação ÇÃÕ ç ã õ â ê ô à á é í ó ú ü Á É Í Ó Ú Â Ê Ô À Ü ª º « » ¿ ¡ … ° ²"
