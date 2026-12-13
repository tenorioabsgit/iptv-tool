"""Export SepulTV: gera `sepultv/br.json` e `sepultv/intl.json` a partir do texto do M3U.

Sao os arquivos compactos que os apps SepulTV (web e Roku) leem; o `playlist.m3u`
continua sendo o plano B deles. Por isso os JSONs sao montados a partir do MESMO
texto gravado em `playlist.m3u`: converter a playlist publicada da os mesmos bytes.

Porta de `tools/sepultv_data.py` + `tools/m3u_to_json.py` do repositorio dos apps
(implementacao de referencia). O algoritmo do id estavel, a divisao em secoes e o
formato do JSON sao um contrato com os apps: para `tests/fixtures/sample.m3u` a saida
tem de ser exatamente `tests/fixtures/expected.json`. Nao mude sem mudar os apps.
So usa a stdlib.
"""
import json
import os
import re
import tempfile
from datetime import datetime, timezone

BR_FILE = "br.json"
INTL_FILE = "intl.json"

HOME_ORDER = ["BR TV Aberta", "BR Noticias", "BR FAST", "PT"]
INTL_ORDER = ["US", "UK", "CA", "Musica"]

# Tabela explícita (sem NFD/Unicode): assim as três linguagens dão o mesmo resultado.
# Só mudam A-Z e as letras abaixo; qualquer outro caractere passa como está.
_FOLD_GROUPS = {
    "a": "áàâãäåÁÀÂÃÄÅ",
    "e": "éèêëÉÈÊË",
    "i": "íìîïÍÌÎÏ",
    "o": "óòôõöÓÒÔÕÖ",
    "u": "úùûüÚÙÛÜ",
    "c": "çÇ",
    "n": "ñÑ",
}
_FOLD_TABLE = {ord(c): c.lower() for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"}
for _plain, _accented in _FOLD_GROUPS.items():
    for _c in _accented:
        _FOLD_TABLE[ord(_c)] = _plain

_QUALITY_TOKENS = {"hd", "fhd", "uhd", "sd", "4k", "720p", "1080p"}
_BRACKETS_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_NOT_ALNUM_RE = re.compile(r"[^a-z0-9]")
_LINE_BREAK_RE = re.compile(r"\r\n|\n|\r")
_ATTR_RE = re.compile(r'([A-Za-z0-9_-]+)="([^"]*)"')
_NEXT_IS_ATTR_RE = re.compile(r'\s*[A-Za-z0-9_-]+="')
_UPDATED_RE = re.compile(r"#\s*Atualizado:\s*(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2}:\d{2})")
_EXTINF = "#EXTINF:"


def fold(s: str) -> str:
    """Minúsculas (A-Z) e sem acento, pela tabela explícita."""
    return s.translate(_FOLD_TABLE)


def channel_key(name: str, group: str, tvg_id: str) -> str:
    """Chave estável do canal: pelo tvg-id quando existe, senão por nome limpo + grupo."""
    tvg = tvg_id.strip()
    if tvg != "":
        return "t:" + fold(tvg)
    n = _BRACKETS_RE.sub("", fold(name))
    n = _NOT_ALNUM_RE.sub(" ", n)
    tokens = [t for t in n.split(" ") if t != "" and t not in _QUALITY_TOKENS]
    return "n:" + " ".join(tokens) + "|" + fold(group)


def section_of(group: str) -> str:
    """`home` para grupo que começa com "BR " ou é igual a "PT"; `intl` para o resto."""
    return "home" if group.startswith("BR ") or group == "PT" else "intl"


def assign_ids(channels: list[dict]) -> list[str]:
    """Um id por canal, na ordem da lista.

    Canais de mesma chave são numerados pela ordem de code point da URL (empate: ordem
    da lista), e não pela posição na lista, que muda a cada geração: a menor URL fica
    com a chave pura, a seguinte com "~2", e assim por diante.
    """
    keys = [channel_key(c["name"], c["group"], c["tvg_id"]) for c in channels]
    siblings: dict[str, list[int]] = {}
    for i, key in enumerate(keys):
        siblings.setdefault(key, []).append(i)
    ids = list(keys)
    for key, idxs in siblings.items():
        if len(idxs) < 2:
            continue
        for rank, i in enumerate(sorted(idxs, key=lambda j: channels[j]["url"]), start=1):
            if rank > 1:
                ids[i] = key + "~" + str(rank)
    return ids


def _split_extinf(line: str) -> tuple[str, str]:
    """Separa `#EXTINF:` em (atributos, nome).

    O nome começa na primeira vírgula fora de aspas que não seja seguida de outro
    atributo (`chave="`): há linhas reais com vírgula dentro de atributo, no nome e
    entre atributos.
    """
    body = line[len(_EXTINF):]
    in_quotes = False
    for i, c in enumerate(body):
        if c == '"':
            in_quotes = not in_quotes
        elif c == "," and not in_quotes:
            if _NEXT_IS_ATTR_RE.match(body, i + 1):
                continue
            return body[:i], body[i + 1:]
    return body, ""


def parse_m3u(text: str) -> list[dict]:
    """Lê o M3U e devolve os canais na ordem da lista.

    Cada canal tem `name`, `url`, `group`, `logo` e `tvg_id` (string vazia quando falta).
    Aceita BOM, CRLF/LF/CR, linhas em branco e linhas `#...` entre o `#EXTINF` e a URL.
    Um `#EXTINF` sem URL é descartado; uma URL sem `#EXTINF` é ignorada.
    """
    if text.startswith("﻿"):
        text = text[1:]
    channels = []
    pending = None
    for raw in _LINE_BREAK_RE.split(text):
        line = raw.strip()
        if line == "":
            continue
        if line.startswith(_EXTINF):
            header, name = _split_extinf(line)
            attrs: dict[str, str] = {}
            for key, value in _ATTR_RE.findall(header):
                attrs.setdefault(key, value.strip())
            pending = {
                "name": name.strip(),
                "url": "",
                "group": attrs.get("group-title", ""),
                "logo": attrs.get("tvg-logo", ""),
                "tvg_id": attrs.get("tvg-id", ""),
            }
        elif line.startswith("#"):
            continue
        elif pending is not None:
            pending["url"] = line
            channels.append(pending)
            pending = None
    return channels


def parse_updated(text: str) -> str:
    """`# Atualizado: 2026-12-12 22:01:19 UTC` -> `2026-12-12T22:01:19Z`; "" se não houver."""
    if text.startswith("﻿"):
        text = text[1:]
    for raw in _LINE_BREAK_RE.split(text):
        m = _UPDATED_RE.match(raw.strip())
        if m:
            return m.group(1) + "T" + m.group(2) + "Z"
    return ""


def _ordered_groups(groups: dict[str, list[dict]], known: list[str]) -> list[dict]:
    names = [n for n in known if n in groups] + sorted(n for n in groups if n not in known)
    return [{"name": n, "channels": groups[n]} for n in names]


def build_catalogs(channels: list[dict], updated: str) -> tuple[dict, dict]:
    """Monta (br, intl) no formato de `br.json` e `intl.json`.

    Os ids são atribuídos sobre a lista inteira, antes de separar as seções e antes de
    descartar URL repetida dentro de um grupo (fica a primeira). Por isso um canal
    descartado ainda consome o seu "~k".
    """
    ids = assign_ids(channels)
    sections: dict[str, dict[str, list[dict]]] = {"home": {}, "intl": {}}
    seen_urls: dict[str, set[str]] = {}
    for c, channel_id in zip(channels, ids):
        group = c["group"]
        urls = seen_urls.setdefault(group, set())
        if c["url"] in urls:
            continue
        urls.add(c["url"])
        item = {"id": channel_id, "n": c["name"], "u": c["url"]}
        if c["logo"] != "":
            item["l"] = c["logo"]
        sections[section_of(group)].setdefault(group, []).append(item)
    br = {"updated": updated, "groups": _ordered_groups(sections["home"], HOME_ORDER)}
    intl = {"updated": updated, "groups": _ordered_groups(sections["intl"], INTL_ORDER)}
    return br, intl


def write_json_files(out_dir: str, files: dict[str, dict]) -> None:
    """Grava todos em temporarios na propria pasta e so entao troca os definitivos.

    UTF-8, compacto, sem quebra de linha. Quem le nunca ve um JSON pela metade, e se
    algum falhar ao ser gerado nenhum dos definitivos e trocado.
    """
    os.makedirs(out_dir, exist_ok=True)
    temps = []
    try:
        for name, obj in files.items():
            fd, tmp = tempfile.mkstemp(dir=out_dir, prefix=name + ".", suffix=".tmp")
            temps.append((tmp, os.path.join(out_dir, name)))
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
        for tmp, final in temps:
            os.replace(tmp, final)
    finally:
        for tmp, _ in temps:
            if os.path.exists(tmp):
                os.remove(tmp)


def catalogs_from_m3u(text: str) -> tuple[dict, dict]:
    """(br, intl) a partir do texto do M3U. ValueError se a lista nao tiver canal.

    `updated` vem da linha `# Atualizado:`; sem ela, usa a hora da conversao.
    """
    channels = parse_m3u(text)
    if not channels:
        raise ValueError("nenhum canal no M3U; nada foi gravado")
    updated = parse_updated(text) or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return build_catalogs(channels, updated)


def export_from_m3u(text: str, out_dir: str) -> tuple[dict, dict]:
    """Converte o texto do M3U e grava `br.json` e `intl.json` em `out_dir`.

    Devolve (br, intl). Com a lista vazia levanta ValueError e nao grava nada, para
    nao trocar um catalogo bom por um vazio.
    """
    br, intl = catalogs_from_m3u(text)
    write_json_files(out_dir, {BR_FILE: br, INTL_FILE: intl})
    return br, intl
