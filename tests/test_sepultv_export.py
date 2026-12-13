"""Testes do export SepulTV (sepultv/br.json e sepultv/intl.json). Nenhum teste usa a rede.

A parte de dados e a mesma suite da implementacao de referencia (tools/sepultv_data.py
do repositorio dos apps): o fixture `fixtures/sample.m3u` tem de dar exatamente
`fixtures/expected.json`, que e o contrato que os apps (web e Roku) tambem seguem.

Rodar:  python -m unittest discover -s tests -v
"""
import json
import os
import io
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.dirname(TESTS_DIR)
FIXTURES = os.path.join(TESTS_DIR, "fixtures")
SAMPLE = os.path.join(FIXTURES, "sample.m3u")
EXPECTED = os.path.join(FIXTURES, "expected.json")
sys.path.insert(0, ROOT_DIR)

import generate_playlist as gp  # noqa: E402
from sepultv_export import (  # noqa: E402
    assign_ids,
    build_catalogs,
    export_from_m3u,
    channel_key,
    fold,
    parse_m3u,
    parse_updated,
    section_of,
    write_json_files,
)

UPDATED = "2026-12-13T06:00:00Z"


def read_sample() -> str:
    with open(SAMPLE, "rb") as f:
        return f.read().decode("utf-8")


def read_expected() -> dict:
    with open(EXPECTED, encoding="utf-8") as f:
        return json.load(f)


def ch(name, url, group="", logo="", tvg_id=""):
    return {"name": name, "url": url, "group": group, "logo": logo, "tvg_id": tvg_id}


def group_names(catalog):
    return [g["name"] for g in catalog["groups"]]


class FoldTest(unittest.TestCase):
    def test_fold(self):
        self.assertEqual(fold("Notícias ÇÃO"), "noticias cao")

    def test_fold_full_table(self):
        self.assertEqual(fold("áàâãäå éèêë íìîï óòôõö úùûü ç ñ"), "aaaaaa eeee iiii ooooo uuuu c n")
        self.assertEqual(fold("ÁÀÂÃÄÅ ÉÈÊË ÍÌÎÏ ÓÒÔÕÖ ÚÙÛÜ Ç Ñ"), "aaaaaa eeee iiii ooooo uuuu c n")

    def test_fold_only_ascii_and_table_change(self):
        # Fora de A-Z e da tabela nada muda: é o que mantém as três linguagens iguais.
        self.assertEqual(fold("ØRSTED ß Ⓖ İ"), "Ørsted ß Ⓖ İ")


class ChannelKeyTest(unittest.TestCase):
    def test_key_tvg(self):
        self.assertEqual(channel_key("X", "BR FAST", " Globo.br "), "t:globo.br")

    def test_key_name(self):
        self.assertEqual(channel_key("CNN Brasil (BR) HD", "BR Noticias", ""), "n:cnn brasil|br noticias")

    def test_key_blank_tvg_falls_back_to_name(self):
        self.assertEqual(channel_key("Globo", "BR TV Aberta", "   "), "n:globo|br tv aberta")

    def test_key_tvg_is_folded(self):
        self.assertEqual(channel_key("X", "US", "Euronews Español"), "t:euronews espanol")

    def test_key_removes_brackets_and_quality_tokens(self):
        self.assertEqual(channel_key("Canal [Geo] (alt) FHD 1080p", "US", ""), "n:canal|us")
        for token in ("HD", "FHD", "UHD", "SD", "4K", "720p", "1080p"):
            self.assertEqual(channel_key("Canal %s Um" % token, "US", ""), "n:canal um|us", token)

    def test_key_quality_token_only_as_whole_word(self):
        self.assertEqual(channel_key("HDTV Sdx", "US", ""), "n:hdtv sdx|us")

    def test_key_punctuation_becomes_single_space(self):
        self.assertEqual(channel_key("Olá, Mundo", "BR FAST", ""), "n:ola mundo|br fast")
        self.assertEqual(channel_key("Sony One | Action HITS", "UK", ""), "n:sony one action hits|uk")
        self.assertEqual(channel_key("VH1+ Rock!", "Musica", ""), "n:vh1 rock|musica")

    def test_key_unclosed_bracket_is_plain_punctuation(self):
        self.assertEqual(channel_key("Canal (ao vivo", "US", ""), "n:canal ao vivo|us")

    def test_key_without_group(self):
        self.assertEqual(channel_key("Best Action TV", "", ""), "n:best action tv|")


class SectionTest(unittest.TestCase):
    def test_section(self):
        self.assertEqual(section_of("BR FAST"), "home")
        self.assertEqual(section_of("PT"), "home")
        self.assertEqual(section_of("PTX"), "intl")
        self.assertEqual(section_of(""), "intl")
        self.assertEqual(section_of("Musica"), "intl")

    def test_section_edges(self):
        self.assertEqual(section_of("BR TV Aberta"), "home")
        self.assertEqual(section_of("BR Noticias"), "home")
        self.assertEqual(section_of("BR"), "intl")  # sem o espaço não é prefixo "BR "
        self.assertEqual(section_of("BRASIL"), "intl")
        self.assertEqual(section_of("br fast"), "intl")  # a regra diferencia maiúsculas
        self.assertEqual(section_of("Others"), "intl")


class AssignIdsTest(unittest.TestCase):
    def test_ids_dedupe(self):
        channels = [
            ch("Globo", "http://a/1", "BR TV Aberta", tvg_id="Globo.br"),
            ch("Globo HD", "http://a/2", "BR TV Aberta", tvg_id="globo.BR"),
            ch("Globo", "http://a/3", "BR TV Aberta"),
            ch("Globo (BR) HD", "http://a/4", "BR TV Aberta"),
            ch("Globo", "http://a/5", "BR TV Aberta"),
            ch("Globo", "http://a/6", "US"),
        ]
        self.assertEqual(
            assign_ids(channels),
            [
                "t:globo.br",
                "t:globo.br~2",
                "n:globo|br tv aberta",
                "n:globo|br tv aberta~2",
                "n:globo|br tv aberta~3",
                "n:globo|us",
            ],
        )

    def test_ids_are_unique_in_fixture(self):
        ids = assign_ids(parse_m3u(read_sample()))
        self.assertEqual(len(ids), 35)
        self.assertEqual(len(set(ids)), 35)

    def test_siblings_numbered_by_url_not_list_order(self):
        channels = [
            ch("Canal", "http://s/c", "PT"),
            ch("Canal", "http://s/a", "PT"),
            ch("Canal HD", "http://s/b", "PT"),
            ch("Outro", "http://s/0", "PT"),
        ]
        self.assertEqual(assign_ids(channels), ["n:canal|pt~3", "n:canal|pt", "n:canal|pt~2", "n:outro|pt"])

    def test_url_order_is_code_point_and_case_sensitive(self):
        channels = [ch("X", "http://s/b", "PT"), ch("X", "http://s/B", "PT"), ch("X", "http://s/\u00e1", "PT")]
        self.assertEqual(assign_ids(channels), ["n:x|pt~2", "n:x|pt", "n:x|pt~3"])

    def test_shuffling_siblings_keeps_ids(self):
        # a mesma lista em outra ordem dá o mesmo id para cada URL (URL repetida: o par se mantém)
        import random

        channels = parse_m3u(read_sample())
        pairs = sorted(zip((c["url"] for c in channels), assign_ids(channels)))
        rng = random.Random(7)
        for _ in range(20):
            shuffled = channels[:]
            rng.shuffle(shuffled)
            self.assertEqual(sorted(zip((c["url"] for c in shuffled), assign_ids(shuffled))), pairs)


class ParseTest(unittest.TestCase):
    def test_parse_basic_fields(self):
        text = '#EXTM3U\n#EXTINF:-1 tvg-id="Globo.br" tvg-logo="http://l/g.png" group-title="BR TV Aberta",Globo\nhttp://s/g.m3u8\n'
        self.assertEqual(
            parse_m3u(text),
            [ch("Globo", "http://s/g.m3u8", "BR TV Aberta", "http://l/g.png", "Globo.br")],
        )

    def test_parse_missing_attributes_are_empty_strings(self):
        self.assertEqual(parse_m3u("#EXTINF:-1,Canal Solto\nhttp://s/x\n"), [ch("Canal Solto", "http://s/x")])

    def test_parse_bom_and_crlf(self):
        text = '﻿#EXTM3U\r\n#EXTINF:-1 group-title="PT",RTP 1\r\nhttp://s/rtp1\r\n'
        self.assertEqual(parse_m3u(text), [ch("RTP 1", "http://s/rtp1", "PT")])

    def test_parse_lone_cr_line_endings(self):
        text = '#EXTM3U\r#EXTINF:-1 group-title="PT",RTP 1\rhttp://s/rtp1\r'
        self.assertEqual(parse_m3u(text), [ch("RTP 1", "http://s/rtp1", "PT")])

    def test_parse_comma_inside_attribute(self):
        text = '#EXTINF:-1 tvg-id="Nick.br" http-user-agent="Mozilla/5.0 (KHTML, like Gecko) Safari" group-title="BR TV Aberta",Nickelodeon\nhttp://s/n\n'
        self.assertEqual(parse_m3u(text), [ch("Nickelodeon", "http://s/n", "BR TV Aberta", "", "Nick.br")])

    def test_parse_comma_inside_name(self):
        text = '#EXTINF:-1 group-title="BR FAST",Olá, Mundo\nhttp://s/o\n'
        self.assertEqual(parse_m3u(text), [ch("Olá, Mundo", "http://s/o", "BR FAST")])

    def test_parse_attributes_separated_by_comma(self):
        text = '#EXTINF:-1 group-title="US",tvg-id="Euronews Español",tvg-logo="http://l/e.png",Euronews Español\nhttp://s/e\n'
        self.assertEqual(
            parse_m3u(text),
            [ch("Euronews Español", "http://s/e", "US", "http://l/e.png", "Euronews Español")],
        )

    def test_parse_channel_id_is_not_tvg_id(self):
        text = '#EXTINF:-1 channel-id="abc" group-title="UK",Canal\nhttp://s/c\n'
        self.assertEqual(parse_m3u(text), [ch("Canal", "http://s/c", "UK")])

    def test_parse_skips_blank_and_comment_lines_before_url(self):
        text = '#EXTINF:-1 group-title="US",Canal\n\n#EXTVLCOPT:http-user-agent=X\n  http://s/c  \n'
        self.assertEqual(parse_m3u(text), [ch("Canal", "http://s/c", "US")])

    def test_parse_drops_entry_without_url(self):
        text = '#EXTINF:-1 group-title="US",Sem URL\n#EXTINF:-1 group-title="US",Com URL\nhttp://s/c\n#EXTINF:-1,No Fim\n'
        self.assertEqual(parse_m3u(text), [ch("Com URL", "http://s/c", "US")])

    def test_parse_ignores_url_without_extinf(self):
        text = '#EXTM3U\nhttp://s/orfa\n#EXTINF:-1,Canal\nhttp://s/c\nhttp://s/outra\n'
        self.assertEqual(parse_m3u(text), [ch("Canal", "http://s/c")])

    def test_parse_trims_values(self):
        text = '#EXTINF:-1 tvg-id=" Globo.br " tvg-logo=" http://l/g.png " group-title=" BR FAST ",  Globo  \nhttp://s/g\n'
        self.assertEqual(parse_m3u(text), [ch("Globo", "http://s/g", "BR FAST", "http://l/g.png", "Globo.br")])

    def test_parse_empty_text(self):
        self.assertEqual(parse_m3u(""), [])
        self.assertEqual(parse_m3u("#EXTM3U\n"), [])


class UpdatedTest(unittest.TestCase):
    def test_parse_updated(self):
        self.assertEqual(parse_updated("#EXTM3U\n# Atualizado: 2026-12-12 22:01:19 UTC\n"), "2026-12-12T22:01:19Z")

    def test_parse_updated_fixture(self):
        self.assertEqual(parse_updated(read_sample()), UPDATED)

    def test_parse_updated_missing(self):
        self.assertEqual(parse_updated("#EXTM3U\n#EXTINF:-1,Canal\nhttp://s/c\n"), "")


class BuildCatalogsTest(unittest.TestCase):
    def test_fixture_matches_expected(self):
        expected = read_expected()
        br, intl = build_catalogs(parse_m3u(read_sample()), UPDATED)
        self.assertEqual(br, expected["br"])
        self.assertEqual(intl, expected["intl"])

    def test_fixture_same_result_with_lf_and_crlf(self):
        # O git pode trocar o fim de linha do fixture no checkout; o resultado não pode depender disso.
        expected = read_expected()
        lf = read_sample().replace("\r\n", "\n")
        for text in (lf, lf.replace("\n", "\r\n")):
            br, intl = build_catalogs(parse_m3u(text), UPDATED)
            self.assertEqual({"br": br, "intl": intl}, expected)

    def test_fixture_has_bom(self):
        with open(SAMPLE, "rb") as f:
            self.assertEqual(f.read(3), b"\xef\xbb\xbf")

    def test_group_order(self):
        groups = ["Zeta", "Musica", "CA", "PT", "BR Zebra", "UK", "", "BR FAST", "US", "BR Noticias", "Alfa", "BR Agro", "BR TV Aberta"]
        channels = [ch("Canal %d" % i, "http://s/%d" % i, g) for i, g in enumerate(groups)]
        br, intl = build_catalogs(channels, UPDATED)
        self.assertEqual(group_names(br), ["BR TV Aberta", "BR Noticias", "BR FAST", "PT", "BR Agro", "BR Zebra"])
        self.assertEqual(group_names(intl), ["US", "UK", "CA", "Musica", "", "Alfa", "Zeta"])

    def test_group_order_fixture(self):
        br, intl = build_catalogs(parse_m3u(read_sample()), UPDATED)
        self.assertEqual(group_names(br), ["BR TV Aberta", "BR Noticias", "BR FAST", "PT"])
        self.assertEqual(group_names(intl), ["US", "UK", "CA", "Musica", "", "Others"])

    def test_missing_known_group_is_omitted(self):
        br, intl = build_catalogs([ch("RTP 1", "http://s/rtp1", "PT")], UPDATED)
        self.assertEqual(br, {"updated": UPDATED, "groups": [{"name": "PT", "channels": [{"id": "n:rtp 1|pt", "n": "RTP 1", "u": "http://s/rtp1"}]}]})
        self.assertEqual(intl, {"updated": UPDATED, "groups": []})

    def test_logo_key_only_when_present_and_key_order(self):
        br, _ = build_catalogs(
            [ch("A", "http://s/a", "PT", "http://l/a.png"), ch("B", "http://s/b", "PT")], UPDATED
        )
        a, b = br["groups"][0]["channels"]
        self.assertEqual(list(a.keys()), ["id", "n", "u", "l"])
        self.assertEqual(list(b.keys()), ["id", "n", "u"])
        self.assertEqual(list(br.keys()), ["updated", "groups"])
        self.assertEqual(list(br["groups"][0].keys()), ["name", "channels"])

    def test_repeated_url_in_group_keeps_first_and_ids_come_from_whole_list(self):
        channels = [
            ch("Record News", "http://s/1", "BR Noticias"),
            ch("Record News", "http://s/1", "BR Noticias"),  # descartado, mas já gastou o ~2
            ch("Record News", "http://s/2", "BR Noticias"),
        ]
        br, _ = build_catalogs(channels, UPDATED)
        self.assertEqual(
            [(c["id"], c["u"]) for c in br["groups"][0]["channels"]],
            [("n:record news|br noticias", "http://s/1"), ("n:record news|br noticias~3", "http://s/2")],
        )

    def test_same_url_in_different_groups_is_kept(self):
        br, intl = build_catalogs([ch("A", "http://s/x", "PT"), ch("B", "http://s/x", "US")], UPDATED)
        self.assertEqual(len(br["groups"][0]["channels"]), 1)
        self.assertEqual(len(intl["groups"][0]["channels"]), 1)

    def test_ids_do_not_depend_on_section_split(self):
        # mesmo tvg-id em seções diferentes: a numeração corre sobre a lista inteira
        br, intl = build_catalogs(
            [ch("A", "http://s/1", "US", tvg_id="x"), ch("A", "http://s/2", "PT", tvg_id="x")], UPDATED
        )
        self.assertEqual(intl["groups"][0]["channels"][0]["id"], "t:x")
        self.assertEqual(br["groups"][0]["channels"][0]["id"], "t:x~2")


def compact_bytes(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def read_bytes(path) -> bytes:
    with open(path, "rb") as f:
        return f.read()


class ExportTest(unittest.TestCase):
    def test_export_writes_exact_bytes(self):
        expected = read_expected()
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "sepultv")  # a pasta ainda nao existe
            br, intl = export_from_m3u(read_sample(), out)
            self.assertEqual(sorted(os.listdir(out)), ["br.json", "intl.json"])
            # bytes exatos: UTF-8, ensure_ascii=False, separadores compactos, sem quebra de linha
            self.assertEqual(read_bytes(os.path.join(out, "br.json")), compact_bytes(expected["br"]))
            self.assertEqual(read_bytes(os.path.join(out, "intl.json")), compact_bytes(expected["intl"]))
            self.assertEqual(br, expected["br"])
            self.assertEqual(intl, expected["intl"])
            with open(os.path.join(out, "br.json"), encoding="utf-8") as f:
                self.assertTrue(f.read().startswith('{"updated":"2026-12-13T06:00:00Z","groups":[{"name":"BR TV Aberta","channels":[{"id":"n:tv aracati|br tv aberta","n":"Tv Aracati HD","u":"https://'))

    def test_export_without_updated_header_uses_conversion_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            export_from_m3u('#EXTM3U\n#EXTINF:-1 group-title="PT",RTP 1\nhttp://s/rtp1\n', tmp)
            with open(os.path.join(tmp, "br.json"), encoding="utf-8") as f:
                updated = json.load(f)["updated"]
            self.assertRegex(updated, r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")

    def test_export_empty_list_raises_and_keeps_existing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            kept = os.path.join(tmp, "br.json")
            with open(kept, "w", encoding="utf-8") as f:
                f.write("ANTIGO")
            with self.assertRaises(ValueError):
                export_from_m3u("#EXTM3U\n", tmp)
            with open(kept, encoding="utf-8") as f:
                self.assertEqual(f.read(), "ANTIGO")
            self.assertEqual(os.listdir(tmp), ["br.json"])

    def test_write_replaces_old_files_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("br.json", "intl.json"):
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                    f.write("ANTIGO")
            write_json_files(tmp, {"br.json": {"a": "é"}, "intl.json": {"b": 1}})
            self.assertEqual(sorted(os.listdir(tmp)), ["br.json", "intl.json"])
            self.assertEqual(read_bytes(os.path.join(tmp, "br.json")), '{"a":"é"}'.encode("utf-8"))
            self.assertEqual(read_bytes(os.path.join(tmp, "intl.json")), b'{"b":1}')

    def test_write_failure_keeps_old_files_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("br.json", "intl.json"):
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                    f.write("ANTIGO")
            # o segundo objeto nao e serializavel: nenhum dos dois definitivos pode mudar
            with self.assertRaises(TypeError):
                write_json_files(tmp, {"br.json": {"a": 1}, "intl.json": {"b": object()}})
            self.assertEqual(sorted(os.listdir(tmp)), ["br.json", "intl.json"])
            for name in ("br.json", "intl.json"):
                self.assertEqual(read_bytes(os.path.join(tmp, name)), b"ANTIGO")


class GeneratorIntegrationTest(unittest.TestCase):
    """main() do gerador: os JSONs saem da mesma lista publicada, e so quando ela e publicada."""

    PREVIOUS = '#EXTM3U\n# Atualizado: x\n# Canais: 10\n\n#EXTINF:-1,Velho\nhttps://h/velho\n'
    SPECS = [
        # (nome, regiao, grupo original, tvg-id, logo)
        ("Globo HD", "BR", "General", "Globo.br", "https://l/globo.png"),
        ("CNN Brasil", "BR", "News", "", "https://l/cnn.png"),
        ("RTP 1", "PT", "General", "RTP1.pt", ""),
        ("ABC News", "US", "News", "", "https://l/abc.png"),
        ("BBC One", "GB", "General", "BBCOne.uk", ""),
        ("CBC", "CA", "General", "", ""),
        ("Globo HD", "BR", "General", "Globo.br", "https://l/globo2.png"),  # chave repetida -> ~2
        ("Notícias, Agora", "BR", "News", "", ""),  # virgula e acento no nome
    ]

    def make_channels(self):
        channels = []
        for i, (name, region, group, tvg_id, logo) in enumerate(self.SPECS):
            attrs = ""
            if tvg_id:
                attrs += f' tvg-id="{tvg_id}"'
            if logo:
                attrs += f' tvg-logo="{logo}"'
            if group:
                attrs += f' group-title="{group}"'
            channels.append({
                "name": name, "url": f"https://h/{i}.m3u8", "region": region, "source": "Fonte",
                "original_group": group, "logo": logo, "extinf": f"#EXTINF:-1{attrs},{name}",
            })
        return channels

    def run_main(self, ok_count, previous=PREVIOUS, old_json=None, env=None):
        channels = self.make_channels()
        results = [{**c, "status": "OK" if i < ok_count else "HTTP_404"} for i, c in enumerate(channels)]
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "playlist.m3u")
            out_dir = os.path.join(tmp, "sepultv")
            if previous is not None:
                with open(output, "w", encoding="utf-8", newline="\n") as f:
                    f.write(previous)
            if old_json is not None:
                os.makedirs(out_dir)
                for name in ("br.json", "intl.json"):
                    with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
                        f.write(old_json)
            environ = {k: v for k, v in os.environ.items()
                       if k not in (gp.FORCE_ENV_VAR, "GITHUB_STEP_SUMMARY")}
            environ.update(env or {})
            log = io.StringIO()
            with mock.patch.object(gp, "OUTPUT_FILE", output), \
                    mock.patch.object(gp, "SEPULTV_DIR", out_dir), \
                    mock.patch.object(gp, "collect_all_channels", return_value=(channels, [])), \
                    mock.patch.object(gp, "test_channels_parallel", return_value=(results, ok_count)), \
                    mock.patch.dict(os.environ, environ, clear=True), \
                    redirect_stdout(log):
                code = gp.main()
            files = {}
            for folder, _, names in os.walk(tmp):
                for name in names:
                    rel = os.path.relpath(os.path.join(folder, name), tmp).replace(os.sep, "/")
                    files[rel] = read_bytes(os.path.join(folder, name))
            return code, files, log.getvalue()

    def test_publishes_json_next_to_the_playlist(self):
        code, files, log = self.run_main(len(self.SPECS))
        self.assertEqual(code, 0)
        self.assertEqual(sorted(files), ["playlist.m3u", "sepultv/br.json", "sepultv/intl.json"])
        self.assertIn("br.json", log)
        self.assertIn("intl.json", log)

    def test_json_is_exactly_the_conversion_of_the_published_playlist(self):
        # paridade com o plano B dos apps: converter o playlist.m3u publicado da os mesmos bytes
        code, files, _ = self.run_main(len(self.SPECS))
        self.assertEqual(code, 0)
        text = files["playlist.m3u"].decode("utf-8")
        br, intl = build_catalogs(parse_m3u(text), parse_updated(text))
        self.assertEqual(files["sepultv/br.json"], compact_bytes(br))
        self.assertEqual(files["sepultv/intl.json"], compact_bytes(intl))

    def test_json_content_follows_the_playlist(self):
        code, files, _ = self.run_main(len(self.SPECS))
        self.assertEqual(code, 0)
        text = files["playlist.m3u"].decode("utf-8")
        br = json.loads(files["sepultv/br.json"])
        intl = json.loads(files["sepultv/intl.json"])
        # `updated` e o mesmo instante do cabecalho "# Atualizado:" da playlist
        self.assertRegex(br["updated"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        self.assertIn("# Atualizado: " + br["updated"].replace("T", " ").replace("Z", " UTC"), text)
        self.assertEqual(intl["updated"], br["updated"])
        # todo canal da playlist esta em exatamente um dos dois arquivos, no grupo da playlist
        in_json = {(g["name"], c["u"]) for cat in (br, intl) for g in cat["groups"] for c in g["channels"]}
        in_m3u = {(c["group"], c["url"]) for c in parse_m3u(text)}
        self.assertEqual(in_json, in_m3u)
        self.assertEqual(len(in_m3u), len(self.SPECS))
        for g in br["groups"]:
            self.assertTrue(g["name"].startswith("BR ") or g["name"] == "PT", g["name"])
        for g in intl["groups"]:
            self.assertFalse(g["name"].startswith("BR ") or g["name"] == "PT", g["name"])
        ids = [c["id"] for cat in (br, intl) for g in cat["groups"] for c in g["channels"]]
        self.assertIn("t:globo.br", ids)
        self.assertIn("t:globo.br~2", ids)
        self.assertEqual(len(ids), len(set(ids)))
        names = [c["n"] for g in br["groups"] for c in g["channels"]]
        self.assertIn("Notícias, Agora", names)

    def test_blocked_list_publishes_no_json(self):
        # 5 de 10 anteriores: abaixo de MIN_CHANNEL_RATIO -> nada e publicado
        code, files, _ = self.run_main(5)
        self.assertEqual(code, 1)
        self.assertEqual(sorted(files), ["playlist.m3u"])
        self.assertEqual(files["playlist.m3u"].decode("utf-8"), self.PREVIOUS)

    def test_blocked_list_keeps_old_json(self):
        code, files, _ = self.run_main(5, old_json="ANTIGO")
        self.assertEqual(code, 1)
        self.assertEqual(files["sepultv/br.json"], b"ANTIGO")
        self.assertEqual(files["sepultv/intl.json"], b"ANTIGO")

    def test_zero_working_channels_publishes_no_json_even_when_forced(self):
        code, files, _ = self.run_main(0, old_json="ANTIGO", env={gp.FORCE_ENV_VAR: "1"})
        self.assertEqual(code, 1)
        self.assertEqual(files["sepultv/br.json"], b"ANTIGO")

    def test_forced_list_publishes_json(self):
        code, files, _ = self.run_main(5, old_json="ANTIGO", env={gp.FORCE_ENV_VAR: "1"})
        self.assertEqual(code, 0)
        total = sum(len(g["channels"]) for name in ("sepultv/br.json", "sepultv/intl.json")
                    for g in json.loads(files[name])["groups"])
        self.assertEqual(total, 5)

    def test_json_failure_publishes_nothing(self):
        # se a conversao falhar, a playlist tambem nao e trocada (os tres arquivos andam juntos)
        with mock.patch.object(gp.sepultv_export, "build_catalogs", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                self.run_main(len(self.SPECS), old_json="ANTIGO")


if __name__ == "__main__":
    unittest.main()
