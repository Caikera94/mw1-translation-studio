# -*- coding: utf-8 -*-
"""Leitura dos FastFiles do Call of Duty: Modern Warfare Remastered (MWR, 2016).

Os .ff do MWR (cabeçalho 'S1ffu100', motor H1) guardam a zona em blocos LZ4. Este módulo descompacta os
blocos e tira de cada zona as entradas de texto localizado (chave + texto), sem precisar do OAT.

Os arquivos de idioma do MWR têm prefixo de idioma no nome: por_killhouse.ff (português),
eng_killhouse.ff (inglês) etc. Os 'por_patch_*.ff' trazem as correções do patch e valem por cima dos demais.

Uso no Studio (porte MWR -> CoD4): read_mwr_folder() lê uma pasta inteira e gera um arquivo StringEd
(.txt) por idioma, que o assistente de porte usa do mesmo jeito que usava o arquivo do MW2CR.

Funções puras (sem Tk): podem rodar em thread e são testadas em tests/test_mwr_fastfile.py.
"""
import json
import os
import re
import struct
from collections import OrderedDict

MWR_MAGICS = (b"S1ffu100", b"S1ff0100")
HEADER_SIZE = 64

# Prefixo do nome do arquivo -> idioma no formato do StringEd (LANG_<IDIOMA>)
LANG_PREFIXES = {
    "por": "PORTUGUESE",
    "eng": "ENGLISH",
    "fre": "FRENCH",
    "ger": "GERMAN",
    "ita": "ITALIAN",
    "spa": "SPANISH",
    "rus": "RUSSIAN",
    "pol": "POLISH",
    "jap": "JAPANESE",
    "kor": "KOREAN",
    "tra": "TRADITIONAL_CHINESE",
    "sim": "SIMPLIFIED_CHINESE",
    "ara": "ARABIC",
    "cze": "CZECH",
    "spl": "SPANISHNA",
}

# Duas referências "-1" de 64 bits seguidas: o LocalizeEntry do H1 com texto e chave em linha logo depois
_ENTRY_MARKER = b"\xff\xff\xff\xff\xff\xfd\xfd\xfd" * 2
_KEY_RE = re.compile(r"^[A-Z0-9_]{2,}$")
_MAX_VALUE_LEN = 8192
_MAX_KEY_LEN = 256


class MwrFastFileError(ValueError):
    """O arquivo não é um FastFile do MWR ou está corrompido."""


def lz4_block_decompress(data, uncompressed_size):
    """Descompressor LZ4 (formato de bloco), em Python puro, sem dependências externas."""
    src = data
    src_len = len(src)
    dst = bytearray()
    pos = 0
    while pos < src_len:
        token = src[pos]
        pos += 1
        lit_len = token >> 4
        if lit_len == 15:
            while pos < src_len:
                s = src[pos]
                pos += 1
                lit_len += s
                if s != 255:
                    break
        if lit_len:
            dst += src[pos:pos + lit_len]
            pos += lit_len
        if pos >= src_len:
            break
        if pos + 1 >= src_len:
            # Bloco cortado no meio (arquivo truncado/corrompido): antes estourava IndexError, que não era
            # tratado e derrubava a leitura da pasta inteira em vez de só marcar este .ff com erro
            raise MwrFastFileError("Bloco LZ4 truncado.")
        offset = src[pos] | (src[pos + 1] << 8)
        pos += 2
        if offset == 0 or offset > len(dst):
            raise MwrFastFileError("Bloco LZ4 inválido (deslocamento fora do bloco).")
        match_len = (token & 0x0F) + 4
        if match_len == 19:
            while pos < src_len:
                s = src[pos]
                pos += 1
                match_len += s
                if s != 255:
                    break
        start = len(dst) - offset
        if match_len <= offset:
            dst += dst[start:start + match_len]
        else:
            # Cópia sobreposta (padrão repetido): repete o trecho até completar
            chunk = bytes(dst[start:])
            reps, rest = divmod(match_len, offset)
            dst += chunk * reps + chunk[:rest]
        if len(dst) > uncompressed_size:
            raise MwrFastFileError("Bloco LZ4 maior que o tamanho declarado.")
    return bytes(dst)


def is_mwr_fastfile(path):
    try:
        with open(path, "rb") as f:
            return f.read(8) in MWR_MAGICS
    except OSError:
        return False


def decompress_mwr_fastfile(path):
    """Devolve a zona descompactada de um .ff do MWR."""
    with open(path, "rb") as f:
        header = f.read(HEADER_SIZE)
        if len(header) < HEADER_SIZE:
            raise MwrFastFileError(f"Arquivo curto demais para ser um FastFile: {os.path.basename(path)}")
        if header[:8] not in MWR_MAGICS:
            raise MwrFastFileError(
                f"'{os.path.basename(path)}' não é um FastFile do MWR (cabeçalho {header[:8]!r}, esperado 'S1ffu100')."
            )
        total_size = struct.unpack_from("<I", header, 0x2C)[0]
        comp_size, decomp_size = struct.unpack_from("<II", header, 0x38)

        out = bytearray()
        while comp_size:
            block = f.read(comp_size)
            if len(block) < comp_size:
                break
            out += lz4_block_decompress(block, decomp_size)
            if comp_size % 4:
                f.read(4 - comp_size % 4)  # os blocos comprimidos são alinhados em 4 bytes
            if len(out) >= total_size:
                break
            nxt = f.read(8)
            if len(nxt) < 8:
                break
            comp_size, decomp_size = struct.unpack("<II", nxt)
        return bytes(out)


def extract_localize_entries(zone):
    """{CHAVE: texto} das entradas de texto localizado da zona (na ordem em que aparecem)."""
    entries = OrderedDict()
    pos = 0
    while True:
        idx = zone.find(_ENTRY_MARKER, pos)
        if idx == -1:
            break
        start = idx + len(_ENTRY_MARKER)
        pos = start
        end_val = zone.find(b"\x00", start)
        if end_val == -1 or end_val - start > _MAX_VALUE_LEN:
            continue
        end_key = zone.find(b"\x00", end_val + 1)
        if end_key == -1 or end_key - (end_val + 1) > _MAX_KEY_LEN:
            continue
        try:
            key = zone[end_val + 1:end_key].decode("ascii")
            value = zone[start:end_val].decode("utf-8")
        except UnicodeDecodeError:
            continue
        if _KEY_RE.match(key):
            entries[key] = value
    return entries


def split_language_prefix(filename):
    """'por_patch_killhouse.ff' -> ('PORTUGUESE', 'killhouse', True). Sem prefixo conhecido: (None, nome, False)."""
    base = os.path.splitext(os.path.basename(filename))[0]
    prefix, _, rest = base.partition("_")
    lang = LANG_PREFIXES.get(prefix.lower()) if rest else None
    if not lang:
        return None, base, False
    is_patch = rest.lower().startswith("patch_")
    if is_patch:
        rest = rest[len("patch_"):]
    return lang, rest, is_patch


def escape_str_value(text):
    """Texto puro -> texto no formato do .str (\\\\, \\" e \\n)."""
    return (text.replace("\\", "\\\\").replace('"', '\\"')
            .replace("\r\n", "\\n").replace("\n", "\\n").replace("\r", "\\n"))


def build_stringed_text(entries, lang, source_note=""):
    """Gera um arquivo StringEd com um idioma: REFERENCE / LANG_<IDIOMA> "texto"."""
    lines = [f"// {source_note}" if source_note else "// Textos extraídos dos FastFiles do Modern Warfare Remastered",
             'VERSION             "1"',
             'CONFIG              "C:/trees/cod3/cod3/bin/StringEd.cfg"',
             'FILENOTES           ""',
             ""]
    tag = f"LANG_{lang}"
    for key, val in entries.items():
        lines.append(f"REFERENCE           {key}")
        lines.append(f'{tag:<20}"{escape_str_value(val)}"')
        lines.append("")
    lines.append("ENDMARKER")
    lines.append("")
    return "\n".join(lines)


def _file_signature(path):
    st = os.stat(path)
    return [st.st_size, int(st.st_mtime)]


def read_mwr_folder(folder, cache_path=None, progress=None):
    """Lê todos os .ff do MWR de uma pasta.

    Devolve {"langs": {IDIOMA: {CHAVE: texto}}, "files": [{"file", "lang", "zone", "patch", "count"|"error"}]}.
    Os 'patch' valem por cima dos demais (são as correções mais novas). Com cache_path, guarda o resultado
    de cada arquivo e só descompacta de novo o que mudou (tamanho/data)."""
    if not os.path.isdir(folder):
        raise FileNotFoundError(f"Pasta não encontrada: {folder}")
    names = sorted(fn for fn in os.listdir(folder) if fn.lower().endswith(".ff"))

    cache = {}
    if cache_path and os.path.isfile(cache_path):
        try:
            with open(cache_path, "r", encoding="utf-8") as f:
                cache = json.load(f).get("files", {})
        except (OSError, ValueError):
            cache = {}

    base_layer, patch_layer = {}, {}
    report = []
    new_cache = {}
    for n, fn in enumerate(names, start=1):
        if progress:
            progress(n, len(names), fn)
        path = os.path.join(folder, fn)
        lang, zone_name, is_patch = split_language_prefix(fn)
        item = {"file": fn, "lang": lang, "zone": zone_name, "patch": is_patch}
        if not lang:
            item["error"] = "sem prefixo de idioma (por_, eng_...)"
            report.append(item)
            continue
        sig = _file_signature(path)
        cached = cache.get(fn)
        if cached and cached.get("sig") == sig:
            entries = cached.get("entries", {})
        else:
            try:
                entries = extract_localize_entries(decompress_mwr_fastfile(path))
            except (OSError, MwrFastFileError, struct.error, MemoryError) as e:
                item["error"] = str(e)
                report.append(item)
                continue
        new_cache[fn] = {"sig": sig, "entries": entries}
        item["count"] = len(entries)
        report.append(item)
        layer = (patch_layer if is_patch else base_layer).setdefault(lang, {})
        for k, v in entries.items():
            layer.setdefault(k, v)

    langs = {}
    for lang in set(base_layer) | set(patch_layer):
        merged = dict(base_layer.get(lang, {}))
        merged.update(patch_layer.get(lang, {}))
        langs[lang] = OrderedDict(sorted(merged.items()))

    if cache_path:
        try:
            os.makedirs(os.path.dirname(cache_path) or ".", exist_ok=True)
            tmp = cache_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"files": new_cache}, f, ensure_ascii=False)
            os.replace(tmp, cache_path)
        except OSError:
            pass
    return {"langs": langs, "files": report}


def export_mwr_folder_to_stringed(folder, out_dir, cache_path=None, progress=None, file_prefix="legendas_MWR"):
    """Lê a pasta do MWR e grava um .txt StringEd por idioma em out_dir.

    Devolve (resultado de read_mwr_folder, {IDIOMA: caminho do .txt gravado})."""
    result = read_mwr_folder(folder, cache_path=cache_path, progress=progress)
    written = {}
    suffix = {"PORTUGUESE": "PTBR", "ENGLISH": "INGLES"}
    for lang, entries in result["langs"].items():
        if not entries:
            continue
        path = os.path.join(out_dir, f"{file_prefix}_{suffix.get(lang, lang)}.txt")
        text = build_stringed_text(entries, lang, f"Extraído de {len(entries)} textos dos .ff do MWR em '{folder}'")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)
        os.replace(tmp, path)
        written[lang] = path
    return result, written
