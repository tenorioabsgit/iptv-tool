"""Testes do gerador de playlist. Nenhum teste usa a rede.

Rodar:  python -m unittest discover -s tests -v
"""

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

import requests

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import generate_playlist as gp  # noqa: E402


MASTER = (
    b'#EXTM3U\n#EXT-X-VERSION:3\n'
    b'#EXT-X-STREAM-INF:BANDWIDTH=800000,RESOLUTION=640x360\n'
    b'low/index.m3u8\n'
    b'#EXT-X-STREAM-INF:BANDWIDTH=2400000,RESOLUTION=1280x720\n'
    b'https://cdn.example/high/index.m3u8\n'
)
MEDIA = (
    b'#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:6\n#EXT-X-MEDIA-SEQUENCE:100\n'
    b'#EXTINF:6.0,\nseg100.ts\n#EXTINF:6.0,\nseg101.ts\n'
)
HTML_PAGE = b'<!DOCTYPE html><html><head><title>Not found</title></head><body>x</body></html>'


class FakeResponse:
    def __init__(self, status=200, body=b'', content_type='', final_url=None):
        self.status_code = status
        self.body = body
        self.headers = {'Content-Type': content_type} if content_type else {}
        self.url = final_url
        self.closed = False

    def iter_content(self, chunk_size=1024):
        for i in range(0, len(self.body), chunk_size):
            yield self.body[i:i + chunk_size]

    def close(self):
        self.closed = True


class FakeSession:
    """Substitui a sessao HTTP: responde de acordo com um mapa url -> resposta/excecao."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def get(self, url, timeout=None, stream=False):
        self.calls.append(url)
        answer = self.routes[url]  # KeyError = o codigo buscou uma URL inesperada
        if isinstance(answer, Exception):
            raise answer
        if answer.url is None:
            answer.url = url
        return answer


def run_test_channel(url, routes):
    session = FakeSession(routes)
    with mock.patch.object(gp, 'get_session', return_value=session):
        result = gp.test_channel({'name': 'Canal', 'url': url})
    return result['status'], session


def quiet(func, *args, **kwargs):
    with redirect_stdout(io.StringIO()):
        return func(*args, **kwargs)


class ExtinfParsingTest(unittest.TestCase):
    def test_name_with_commas(self):
        line = '#EXTINF:-1 tvg-id="x" group-title="Series",Murder, She Wrote'
        self.assertEqual(gp.extract_name_from_extinf(line), 'Murder, She Wrote')

    def test_comma_inside_quoted_attribute(self):
        line = '#EXTINF:-1 tvg-name="News, Live" tvg-logo="http://l/a,b.png",CNN Brasil'
        self.assertEqual(gp.extract_name_from_extinf(line), 'CNN Brasil')

    def test_comma_in_attribute_and_in_name(self):
        line = '#EXTINF:-1 tvg-name="Sister, Sister" group-title="A, B",Sister, Sister'
        self.assertEqual(gp.extract_name_from_extinf(line), 'Sister, Sister')

    def test_no_attributes(self):
        self.assertEqual(gp.extract_name_from_extinf('#EXTINF:-1,$100,000 Pyramid'), '$100,000 Pyramid')

    def test_attributes_after_the_comma(self):
        # Formato da fonte HP: atributos separados por virgula depois da duracao
        line = '#EXTINF:-1,tvg-id="USA Today News",tvg-logo="https://x/logo.png",USA Today News'
        self.assertEqual(gp.extract_name_from_extinf(line), 'USA Today News')

    def test_without_comma(self):
        self.assertEqual(gp.extract_name_from_extinf('#EXTINF:-1 tvg-id="x"'), 'Unknown')

    def test_unbalanced_quotes_fall_back_to_last_comma(self):
        line = '#EXTINF:-1 tvg-name="Foo group-title="A",Nome'
        self.assertEqual(gp.extract_name_from_extinf(line), 'Nome')

    def test_update_name_keeps_attributes(self):
        line = '#EXTINF:-1 tvg-name="A, B" group-title="G",123 - Murder, She Wrote (720p)'
        self.assertEqual(
            gp.update_extinf_name(line, 'Murder, She Wrote'),
            '#EXTINF:-1 tvg-name="A, B" group-title="G",Murder, She Wrote',
        )

    def test_parse_m3u_to_channels(self):
        content = (
            '#EXTM3U\n'
            '#EXTINF:-1 tvg-logo="http://l/1.png" group-title="Filmes, Series",378 Murder, She Wrote\n'
            '#EXTVLCOPT:http-user-agent=X\n'
            'https://host/a.m3u8\n'
            '#EXTINF:-1,Sem URL\n'
            '#EXTINF:-1,Outro\r\n'
            'https://host/b.m3u8\r\n'
        )
        channels = gp.parse_m3u_to_channels(content, 'Fonte', 'US')
        self.assertEqual([c['name'] for c in channels], ['Murder, She Wrote', 'Outro'])
        first = channels[0]
        self.assertEqual(first['url'], 'https://host/a.m3u8')
        self.assertEqual(first['logo'], 'http://l/1.png')
        self.assertEqual(first['original_group'], 'Filmes, Series')
        self.assertEqual(first['source'], 'Fonte')
        self.assertEqual(first['region'], 'US')
        self.assertEqual(
            first['extinf'],
            '#EXTINF:-1 tvg-logo="http://l/1.png" group-title="Filmes, Series",Murder, She Wrote',
        )


class ExtinfAttributesTest(unittest.TestCase):
    def test_group_replaced(self):
        line = '#EXTINF:-1 tvg-logo="http://l" group-title="Antigo",Canal'
        self.assertEqual(
            gp.update_extinf_group(line, 'BR FAST'),
            '#EXTINF:-1 tvg-logo="http://l" group-title="BR FAST",Canal',
        )

    def test_group_added_without_attributes(self):
        self.assertEqual(gp.update_extinf_group('#EXTINF:-1,Canal', 'US'),
                         '#EXTINF:-1 group-title="US",Canal')

    def test_group_added_with_other_attributes(self):
        self.assertEqual(gp.update_extinf_group('#EXTINF:-1 tvg-id="a",Canal', 'US'),
                         '#EXTINF:-1 group-title="US" tvg-id="a",Canal')

    def test_group_added_with_other_durations(self):
        self.assertEqual(gp.update_extinf_group('#EXTINF:0 tvg-id="a",Canal', 'PT'),
                         '#EXTINF:0 group-title="PT" tvg-id="a",Canal')
        # Soul TV publica "#EXTINF:None,..." - antes saia sem grupo
        self.assertEqual(gp.update_extinf_group('#EXTINF:None,Record News', 'BR Noticias'),
                         '#EXTINF:-1 group-title="BR Noticias",Record News')

    def test_logo_added_and_replaced(self):
        self.assertEqual(gp.update_extinf_logo('#EXTINF:-1,Canal', 'http://l/x.png'),
                         '#EXTINF:-1 tvg-logo="http://l/x.png",Canal')
        self.assertEqual(gp.update_extinf_logo('#EXTINF:-1 tvg-logo="",Canal', 'http://l/x.png'),
                         '#EXTINF:-1 tvg-logo="http://l/x.png",Canal')

    def test_logo_url_is_not_a_regex_template(self):
        self.assertEqual(gp.update_extinf_logo('#EXTINF:-1 tvg-logo="",Canal', r'http://l/a\1\g<0>.png'),
                         r'#EXTINF:-1 tvg-logo="http://l/a\1\g<0>.png",Canal')


class CleanChannelNameTest(unittest.TestCase):
    def test_examples(self):
        cases = {
            '123 Canal Um': 'Canal Um',
            '45. Canal Dois': 'Canal Dois',
            '#7 - Canal Tres': 'Canal Tres',
            'CNN Brasil - Pluto TV': 'CNN Brasil',
            'Filmes | Samsung TV Plus': 'Filmes',
            'Canal (Roku)': 'Canal',
            'Canal [Plex]': 'Canal',
            'TV Cultura (720p)': 'TV Cultura',
            'Rede X (1080p) [Geo-blocked]': 'Rede X',
            'Canal Y [Not 24/7]': 'Canal Y',
            'Record News (BR)': 'Record News (BR)',
            'Murder, She Wrote': 'Murder, She Wrote',
            '2024': '2024',
            '': '',
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(gp.clean_channel_name(raw), expected)

    def test_none(self):
        self.assertIsNone(gp.clean_channel_name(None))


class FinalGroupTest(unittest.TestCase):
    def test_br_news(self):
        self.assertEqual(gp.get_final_group('', 'BR', 'CNN Brasil', 'Samsung TV Plus Brasil'), 'BR Noticias')
        self.assertEqual(gp.get_final_group('', 'BR', 'BandNews TV', 'Band'), 'BR Noticias')
        self.assertEqual(gp.get_final_group('', 'br', 'Jovem Pan News', 'IPTV-Org Brasil'), 'BR Noticias')

    def test_br_open_tv(self):
        self.assertEqual(gp.get_final_group('', 'BR', 'TV Cultura', 'IPTV-Org Brasil'), 'BR TV Aberta')
        self.assertEqual(gp.get_final_group('', 'BR', 'TV Local', 'Olhos na TV Brasil'), 'BR TV Aberta')

    def test_br_fast(self):
        self.assertEqual(gp.get_final_group('', 'BR', 'Filmes de Acao', 'Samsung TV Plus Brasil'), 'BR FAST')
        self.assertEqual(gp.get_final_group('', 'BR', 'Pluto TV Cine', 'Pluto TV Brasil'), 'BR FAST')

    def test_countries(self):
        self.assertEqual(gp.get_final_group('News', 'US', 'CNN Brasil', 'Pluto TV US'), 'US')
        self.assertEqual(gp.get_final_group('', 'CA', 'CBC', 'IPTV-Org CA'), 'CA')
        self.assertEqual(gp.get_final_group('', 'GB', 'BBC', 'IPTV-Org UK'), 'UK')

    def test_portuguese_speaking_countries(self):
        for region in ('PT', 'AO', 'MZ', 'CV'):
            with self.subTest(region=region):
                self.assertEqual(gp.get_final_group('', region, 'Canal', 'IPTV-Org'), 'PT')

    def test_extras_from_other_countries_are_music(self):
        self.assertEqual(gp.get_final_group('', 'IT', 'VH1 Italia', 'iptv-org'), 'Musica')
        self.assertEqual(gp.get_final_group('', 'INT', 'Stingray Classic Rock INT', 'Stingray/Samsung'), 'Musica')
        self.assertEqual(gp.get_final_group('', 'DE', 'MTV Music', 'Pluto TV DE'), 'Musica')

    def test_every_extra_channel_gets_a_known_group(self):
        groups = {gp.get_final_group('', ch['region'], ch['name'], ch['source']) for ch in gp.EXTRA_CHANNELS}
        self.assertEqual(groups, {'US', 'Musica', 'BR Noticias'})


class RegionFromNameTest(unittest.TestCase):
    def test_tcl_filter(self):
        tags = gp.SOURCES['tcl_global']['region_from_name']
        names = ['Action.US', 'Hockey.CA', 'Novelas.BR', 'Quiz.UK', 'Drama.GB', 'Fado.PT',
                 'Kino.DE', 'Stars.USA', 'Sem Tag', 'Cine.MX']
        channels = [{'name': n, 'region': 'US'} for n in names]
        kept = gp.filter_by_region_tags(channels, tags)
        self.assertEqual(
            [(c['name'], c['region']) for c in kept],
            [('Action.US', 'US'), ('Hockey.CA', 'CA'), ('Novelas.BR', 'BR'),
             ('Quiz.UK', 'GB'), ('Drama.GB', 'GB'), ('Fado.PT', 'PT')],
        )

    def test_name_with_comma(self):
        kept = gp.filter_by_region_tags([{'name': 'Cops.US, Reloaded', 'region': 'US'}], {'.US': 'US'})
        self.assertEqual(len(kept), 1)


class DeduplicateTest(unittest.TestCase):
    def test_first_occurrence_wins_ignoring_query_and_trailing_slash(self):
        channels = [
            {'name': 'A', 'url': 'https://h/x.m3u8?a=1'},
            {'name': 'B', 'url': 'https://h/x.m3u8?a=2'},
            {'name': 'C', 'url': 'https://h/x.m3u8/'},
            {'name': 'D', 'url': 'https://h/y.m3u8'},
        ]
        unique = quiet(gp.deduplicate_channels, channels)
        self.assertEqual([c['name'] for c in unique], ['A', 'D'])


class GeneratePlaylistTest(unittest.TestCase):
    def test_header_groups_and_news_order(self):
        def ch(name, region, source):
            return {'name': name, 'url': f'https://h/{name}.m3u8', 'region': region, 'source': source,
                    'original_group': '', 'logo': '', 'extinf': f'#EXTINF:-1 tvg-logo="",{name}'}

        channels = [
            ch('Filmes', 'US', 'Pluto TV US'),
            ch('Norte News', 'BR', 'IPTV-Org Brasil'),
            ch('Jovem Pan News', 'BR', 'IPTV-Org Brasil'),
            ch('TV Cultura', 'BR', 'IPTV-Org Brasil'),
            ch('CNN Brasil', 'BR', 'Samsung TV Plus Brasil'),
        ]
        lines = gp.generate_m3u_content(channels).split('\n')
        self.assertEqual(lines[0], '#EXTM3U')
        self.assertRegex(lines[1], r'^# Atualizado: \d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2} UTC$')
        self.assertEqual(lines[2], '# Canais: 5')
        self.assertEqual(lines[3], '')
        self.assertEqual(lines[4::2], [
            '#EXTINF:-1 group-title="BR Noticias" tvg-logo="",CNN Brasil',
            '#EXTINF:-1 group-title="BR Noticias" tvg-logo="",Jovem Pan News',
            '#EXTINF:-1 group-title="BR Noticias" tvg-logo="",Norte News',
            '#EXTINF:-1 group-title="US" tvg-logo="",Filmes',
            '#EXTINF:-1 group-title="BR TV Aberta" tvg-logo="",TV Cultura',
        ])
        self.assertEqual(lines[5], 'https://h/CNN Brasil.m3u8')


class SanityGuardTest(unittest.TestCase):
    def test_decision(self):
        self.assertIsNone(gp.check_sanity(10000, 12000))
        self.assertIsNone(gp.check_sanity(7200, 12000))       # exatamente 60%: passa
        self.assertIsNotNone(gp.check_sanity(7199, 12000))    # abaixo de 60%: bloqueia
        self.assertIsNotNone(gp.check_sanity(0, 12000))
        self.assertIsNotNone(gp.check_sanity(0, None))        # zero canais nunca publica
        self.assertIsNone(gp.check_sanity(50, None))          # sem playlist anterior
        self.assertIsNone(gp.check_sanity(50, 0))
        self.assertIsNone(gp.check_sanity(20000, 12000))

    def test_threshold_is_a_constant(self):
        self.assertEqual(gp.MIN_CHANNEL_RATIO, 0.6)
        self.assertIsNotNone(gp.check_sanity(89, 100, min_ratio=0.9))
        self.assertIsNone(gp.check_sanity(90, 100, min_ratio=0.9))

    def test_previous_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'playlist.m3u')
            self.assertIsNone(gp.read_previous_channel_count(path))

            with open(path, 'w', encoding='utf-8') as f:
                f.write('#EXTM3U\n# Atualizado: 2026-12-12 22:01:19 UTC\n# Canais: 12415\n\n'
                        '#EXTINF:-1,A\nhttps://h/a\n')
            self.assertEqual(gp.read_previous_channel_count(path), 12415)

            with open(path, 'w', encoding='utf-8') as f:
                f.write('#EXTM3U\n#EXTINF:-1,A\nhttps://h/a\n#EXTINF:-1,B\nhttps://h/b\n')
            self.assertEqual(gp.read_previous_channel_count(path), 2)


class MainGuardTest(unittest.TestCase):
    """main() de ponta a ponta com coleta e teste de canais simulados."""

    def run_main(self, collected, ok_count, previous_content, env=None, failed_sources=()):
        channels = [
            {'name': f'Canal {i}', 'url': f'https://h/{i}.m3u8', 'region': 'US', 'source': 'Fonte',
             'original_group': '', 'logo': '', 'extinf': f'#EXTINF:-1,Canal {i}'}
            for i in range(collected)
        ]
        results = [{**c, 'status': 'OK' if i < ok_count else 'HTTP_404'} for i, c in enumerate(channels)]
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, 'playlist.m3u')
            if previous_content is not None:
                with open(output, 'w', encoding='utf-8') as f:
                    f.write(previous_content)
            environ = {k: v for k, v in os.environ.items()
                       if k not in (gp.FORCE_ENV_VAR, 'GITHUB_STEP_SUMMARY')}
            environ.update(env or {})
            log = io.StringIO()
            with mock.patch.object(gp, 'OUTPUT_FILE', output), \
                    mock.patch.object(gp, 'SEPULTV_DIR', os.path.join(tmp, 'sepultv')), \
                    mock.patch.object(gp, 'collect_all_channels',
                                      return_value=(channels, list(failed_sources))), \
                    mock.patch.object(gp, 'test_channels_parallel', return_value=(results, ok_count)), \
                    mock.patch.dict(os.environ, environ, clear=True), \
                    redirect_stdout(log):
                code = gp.main()
            content = None
            if os.path.exists(output):
                with open(output, encoding='utf-8') as f:
                    content = f.read()
            return code, content, log.getvalue(), os.listdir(tmp)

    PREVIOUS = '#EXTM3U\n# Atualizado: x\n# Canais: 100\n\n#EXTINF:-1,Velho\nhttps://h/velho\n'

    def test_publishes_when_count_is_healthy(self):
        code, content, _, files = self.run_main(100, 80, self.PREVIOUS)
        self.assertEqual(code, 0)
        self.assertIn('# Canais: 80', content)
        self.assertEqual(content.count('#EXTINF'), 80)
        self.assertEqual(sorted(files), ['playlist.m3u', 'sepultv'])  # sem arquivo temporario sobrando

    def test_keeps_old_playlist_when_count_drops(self):
        code, content, log, _ = self.run_main(100, 59, self.PREVIOUS,
                                              failed_sources=[('Fonte X', 'HTTP 503')])
        self.assertEqual(code, 1)
        self.assertEqual(content, self.PREVIOUS)
        self.assertIn('NAO atualizada', log)
        self.assertIn('Fonte X: HTTP 503', log)

    def test_force_overrides_the_guard(self):
        code, content, _, _ = self.run_main(100, 59, self.PREVIOUS, env={gp.FORCE_ENV_VAR: '1'})
        self.assertEqual(code, 0)
        self.assertIn('# Canais: 59', content)

    def test_zero_working_channels_fails_even_when_forced(self):
        code, content, _, _ = self.run_main(100, 0, self.PREVIOUS, env={gp.FORCE_ENV_VAR: '1'})
        self.assertEqual(code, 1)
        self.assertEqual(content, self.PREVIOUS)

    def test_nothing_collected_fails(self):
        code, content, _, _ = self.run_main(0, 0, self.PREVIOUS)
        self.assertEqual(code, 1)
        self.assertEqual(content, self.PREVIOUS)

    def test_first_run_without_previous_playlist(self):
        code, content, _, _ = self.run_main(10, 3, None)
        self.assertEqual(code, 0)
        self.assertIn('# Canais: 3', content)

    def test_failed_sources_go_to_the_job_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = os.path.join(tmp, 'summary.md')
            code, _, _, _ = self.run_main(100, 80, self.PREVIOUS, env={'GITHUB_STEP_SUMMARY': summary},
                                          failed_sources=[('Fonte X', 'HTTP 503')])
            self.assertEqual(code, 0)
            with open(summary, encoding='utf-8') as f:
                text = f.read()
        self.assertIn('Fontes com falha: 1 de', text)
        self.assertIn('Fonte X: HTTP 503', text)


class ChannelTestClassificationTest(unittest.TestCase):
    def test_html_page_rejected(self):
        status, _ = run_test_channel('https://site.example/live', {
            'https://site.example/live': FakeResponse(200, HTML_PAGE, 'text/html; charset=utf-8'),
        })
        self.assertEqual(status, 'HTML')

    def test_html_page_rejected_even_without_content_type(self):
        status, _ = run_test_channel('https://site.example/stream.ts', {
            'https://site.example/stream.ts': FakeResponse(200, b'\n  ' + HTML_PAGE),
        })
        self.assertEqual(status, 'HTML')

    def test_html_error_page_on_m3u8_url_rejected(self):
        status, _ = run_test_channel('https://h/live/playlist.m3u8', {
            'https://h/live/playlist.m3u8': FakeResponse(200, HTML_PAGE, 'text/html'),
        })
        self.assertEqual(status, 'HTML')

    def test_m3u8_url_with_error_text_rejected(self):
        status, _ = run_test_channel('https://h/live/playlist.m3u8?token=1', {
            'https://h/live/playlist.m3u8?token=1': FakeResponse(
                200, b'error in getting playlist for the new user\n', 'application/vnd.apple.mpegurl'),
        })
        self.assertEqual(status, 'NOT_HLS')

    def test_master_then_media_playlist_accepted(self):
        url = 'https://h/live/master.m3u8'
        status, session = run_test_channel(url, {
            url: FakeResponse(200, MASTER, 'application/vnd.apple.mpegurl'),
            'https://h/live/low/index.m3u8': FakeResponse(200, MEDIA, 'application/vnd.apple.mpegurl'),
        })
        self.assertEqual(status, 'OK')
        # so a master e a primeira variante: nenhum segmento e baixado
        self.assertEqual(session.calls, [url, 'https://h/live/low/index.m3u8'])

    def test_master_with_404_variants_rejected(self):
        url = 'https://h/live/master.m3u8'
        status, session = run_test_channel(url, {
            url: FakeResponse(200, MASTER),
            'https://h/live/low/index.m3u8': FakeResponse(404, b'not found'),
            'https://cdn.example/high/index.m3u8': FakeResponse(404, b'not found'),
        })
        self.assertEqual(status, 'VARIANT_HTTP_404')
        self.assertEqual(len(session.calls), 3)

    def test_second_variant_is_tried_when_first_fails(self):
        url = 'https://h/live/master.m3u8'
        status, _ = run_test_channel(url, {
            url: FakeResponse(200, MASTER),
            'https://h/live/low/index.m3u8': requests.ConnectionError('boom'),
            'https://cdn.example/high/index.m3u8': FakeResponse(200, MEDIA),
        })
        self.assertEqual(status, 'OK')

    def test_variant_that_is_html_rejected(self):
        url = 'https://h/live/master.m3u8'
        status, _ = run_test_channel(url, {
            url: FakeResponse(200, MASTER),
            'https://h/live/low/index.m3u8': FakeResponse(200, HTML_PAGE, 'text/html'),
            'https://cdn.example/high/index.m3u8': FakeResponse(200, HTML_PAGE, 'text/html'),
        })
        self.assertEqual(status, 'VARIANT_INVALID')

    def test_relative_variant_resolved_against_redirected_url(self):
        url = 'https://short.example/abc'
        status, session = run_test_channel(url, {
            url: FakeResponse(200, MASTER, final_url='https://cdn.example/ch1/master.m3u8?sid=9'),
            'https://cdn.example/ch1/low/index.m3u8': FakeResponse(200, MEDIA),
        })
        self.assertEqual(status, 'OK')
        self.assertEqual(session.calls[1], 'https://cdn.example/ch1/low/index.m3u8')

    def test_media_playlist_accepted_directly(self):
        url = 'https://h/live/index.m3u8'
        status, session = run_test_channel(url, {url: FakeResponse(200, MEDIA)})
        self.assertEqual(status, 'OK')
        self.assertEqual(session.calls, [url])

    def test_hls_detected_by_content_not_extension(self):
        url = 'https://h/stream?id=5'
        status, _ = run_test_channel(url, {
            url: FakeResponse(200, b'\xef\xbb\xbf' + MASTER, 'text/plain'),
            'https://h/low/index.m3u8': FakeResponse(404),
            'https://cdn.example/high/index.m3u8': FakeResponse(403),
        })
        self.assertEqual(status, 'VARIANT_HTTP_403')

    def test_empty_hls_playlist_rejected(self):
        url = 'https://h/live/playlist.m3u8'
        status, _ = run_test_channel(url, {url: FakeResponse(200, b'#EXTM3U\n#EXT-X-VERSION:3\n')})
        self.assertEqual(status, 'HLS_INVALID')

    def test_ts_bytes_accepted(self):
        url = 'http://h:8080/live/stream.ts'
        response = FakeResponse(200, b'\x47\x40\x00\x10' + b'\x00' * 50000, 'video/mp2t')
        status, session = run_test_channel(url, {url: response})
        self.assertEqual(status, 'OK')
        self.assertTrue(response.closed)

    def test_other_non_hls_streams_accepted(self):
        mpd = b'<?xml version="1.0" encoding="UTF-8"?>\n<MPD xmlns="urn:mpeg:dash:schema:mpd:2011"></MPD>'
        for url, body, ctype in [
            ('https://h/video.mp4', b'\x00\x00\x00\x18ftypmp42', 'video/mp4'),
            ('https://h/manifest.mpd', mpd, 'application/dash+xml'),
            ('https://h/radio', b'\xff\xfb\x90\x00' * 100, ''),
        ]:
            with self.subTest(url=url):
                status, _ = run_test_channel(url, {url: FakeResponse(200, body, ctype)})
                self.assertEqual(status, 'OK')

    def test_http_errors_and_empty_body(self):
        url = 'https://h/a.m3u8'
        self.assertEqual(run_test_channel(url, {url: FakeResponse(404, HTML_PAGE, 'text/html')})[0], 'HTTP_404')
        self.assertEqual(run_test_channel(url, {url: FakeResponse(403)})[0], 'HTTP_403')
        self.assertEqual(run_test_channel(url, {url: FakeResponse(200, b'')})[0], 'EMPTY')

    def test_network_errors(self):
        url = 'https://h/a.m3u8'
        self.assertEqual(run_test_channel(url, {url: requests.ConnectTimeout('t')})[0], 'TIMEOUT')
        self.assertEqual(run_test_channel(url, {url: requests.ReadTimeout('t')})[0], 'TIMEOUT')
        self.assertEqual(run_test_channel(url, {url: requests.ConnectionError('c')})[0], 'ERROR')
        self.assertEqual(run_test_channel(url, {url: requests.TooManyRedirects('r')})[0], 'ERROR')
        self.assertEqual(run_test_channel(url, {url: UnicodeError('idna')})[0], 'ERROR')

    def test_budget_exhausted_before_variant(self):
        url = 'https://h/live/master.m3u8'
        session = FakeSession({url: FakeResponse(200, MASTER)})
        clock = iter([0.0, 0.0, 11.0, 12.0, 13.0, 14.0])  # o tempo "passa" depois da master
        with mock.patch.object(gp, 'get_session', return_value=session), \
                mock.patch.object(gp.time, 'monotonic', side_effect=lambda: next(clock)):
            result = gp.test_channel({'name': 'Canal', 'url': url}, timeout=10)
        self.assertEqual(result['status'], 'VARIANT_TIMEOUT')
        self.assertEqual(session.calls, [url])

    def test_result_keeps_channel_fields(self):
        url = 'https://h/x.ts'
        session = FakeSession({url: FakeResponse(200, b'\x47' * 100)})
        with mock.patch.object(gp, 'get_session', return_value=session):
            result = gp.test_channel({'name': 'N', 'url': url, 'extinf': '#EXTINF:-1,N'})
        self.assertEqual(result, {'name': 'N', 'url': url, 'extinf': '#EXTINF:-1,N', 'status': 'OK'})


class ParallelTestingTest(unittest.TestCase):
    def test_order_is_preserved_and_transient_failures_retried(self):
        channels = [{'name': str(i), 'url': f'https://h{i % 7}/c{i}'} for i in range(60)]
        attempts = {}

        def fake_test(channel):
            n = attempts[channel['name']] = attempts.get(channel['name'], 0) + 1
            i = int(channel['name'])
            if i % 10 == 0:
                status = 'HTTP_404'
            elif i % 10 == 1:
                status = 'HTTP_429' if n == 1 else 'OK'      # recupera no reteste
            elif i % 10 == 2:
                status = 'VARIANT_HTTP_503'                   # continua falhando
            elif i == 13:
                raise RuntimeError('bug inesperado')
            else:
                status = 'OK'
            return {**channel, 'status': status}

        with mock.patch.object(gp, 'test_channel', side_effect=fake_test), \
                mock.patch.object(gp.time, 'sleep') as sleep:
            results, working = quiet(gp.test_channels_parallel, channels)

        self.assertEqual([r['name'] for r in results], [c['name'] for c in channels])
        expected = {0: 'HTTP_404', 1: 'OK', 2: 'VARIANT_HTTP_503', 3: 'OK'}
        for i, r in enumerate(results):
            want = 'ERROR' if i == 13 else expected.get(i % 10, 'OK')
            self.assertEqual(r['status'], want, i)
        self.assertEqual(working, sum(1 for r in results if r['status'] == 'OK'))
        self.assertEqual(attempts['0'], 1)    # 404 nao e retestado
        self.assertEqual(attempts['11'], 2)
        self.assertEqual(attempts['12'], 2)   # so um reteste
        sleep.assert_called_once_with(gp.TEST_RETRY_PAUSE)

    def test_pool_is_sized_for_io(self):
        self.assertGreaterEqual(gp.TEST_WORKERS, 32)
        self.assertLessEqual(gp.TEST_WORKERS, 48)


class DownloadTest(unittest.TestCase):
    M3U = '#EXTM3U\n#EXTINF:-1,Notícias\nhttps://h/a.m3u8\n'

    @staticmethod
    def response(status, text='', encoding='utf-8'):
        r = mock.Mock()
        r.status_code = status
        r.content = text.encode(encoding)
        r.text = text
        return r

    def download(self, answers):
        with mock.patch.object(gp.requests, 'get', side_effect=answers) as get, \
                mock.patch.object(gp.time, 'sleep'):
            content, count, error = quiet(gp.download_m3u, 'https://src/x.m3u', 'Fonte')
        return content, count, error, get.call_count

    def test_success(self):
        content, count, error, calls = self.download([self.response(200, self.M3U)])
        self.assertEqual((content, count, error, calls), (self.M3U, 1, None, 1))

    def test_retry_once_on_5xx(self):
        content, count, error, calls = self.download([self.response(503), self.response(200, self.M3U)])
        self.assertEqual((count, error, calls), (1, None, 2))

    def test_retry_once_on_timeout_then_give_up(self):
        content, count, error, calls = self.download([requests.Timeout('t'), requests.Timeout('t')])
        self.assertIsNone(content)
        self.assertEqual((count, calls), (0, 2))
        self.assertIn('Timeout', error)

    def test_no_retry_on_404(self):
        content, count, error, calls = self.download([self.response(404)])
        self.assertIsNone(content)
        self.assertEqual((error, calls), ('HTTP 404', 1))

    def test_response_without_channels_is_a_failure(self):
        content, count, error, calls = self.download([self.response(200, '<html>manutencao</html>')])
        self.assertIsNone(content)
        self.assertIsNotNone(error)

    def test_non_utf8_source_falls_back_to_requests_decoding(self):
        text = '#EXTM3U\n#EXTINF:-1,TV Diário\nhttps://h/a.m3u8\n'
        content, count, error, _ = self.download([self.response(200, text, encoding='latin-1')])
        self.assertEqual((content, count, error), (text, 1, None))


class CollectTest(unittest.TestCase):
    def test_failed_sources_are_reported_and_order_follows_sources(self):
        keys = list(gp.SOURCES)
        failing = {gp.SOURCES[keys[1]]['url']: 'HTTP 503', gp.SOURCES[keys[5]]['url']: 'Timeout: t'}

        def fake_download(url, name):
            if url in failing:
                return None, 0, failing[url]
            # mesma URL de stream em todas as fontes: a primeira fonte de SOURCES tem que vencer
            return f'#EXTM3U\n#EXTINF:-1,Canal.US de {name}\nhttps://h/same.m3u8\n', 1, None

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(gp, 'download_m3u', side_effect=fake_download), \
                mock.patch.object(gp, 'EXTRA_CHANNELS', []), \
                mock.patch.object(gp, 'LOGO_FALLBACKS_FILE', os.path.join(tmp, 'logos.json')):
            channels, failed = quiet(gp.collect_all_channels)

        self.assertEqual(failed, [(gp.SOURCES[keys[1]]['name'], 'HTTP 503'),
                                  (gp.SOURCES[keys[5]]['name'], 'Timeout: t')])
        self.assertEqual(len(channels), 1)
        self.assertEqual(channels[0]['source'], gp.SOURCES[keys[0]]['name'])


class LogoFallbackTest(unittest.TestCase):
    def test_valid_logo_url(self):
        self.assertTrue(gp.is_valid_logo_url('https://cdn.example/logo.png'))
        self.assertTrue(gp.is_valid_logo_url('HTTP://cdn.example/logo.png?w=1&h=2'))
        for junk in ['', '   ', 'data:image/png;base64,AAAA', '/logos/a.png', 'ftp://h/a.png',
                     'logo.png', 'https://h/a b.png', 'https://h/a".png',
                     'https://h/' + 'a' * 600, None, 123, {'url': 'https://h/a.png'}]:
            with self.subTest(junk=junk):
                self.assertFalse(gp.is_valid_logo_url(junk))

    def run_apply(self, channels, initial):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, 'logo_fallbacks.json')
            if initial is not None:
                with open(path, 'w', encoding='utf-8') as f:
                    f.write(initial if isinstance(initial, str) else json.dumps(initial))
            with mock.patch.object(gp, 'LOGO_FALLBACKS_FILE', path):
                quiet(gp.apply_logo_fallbacks, channels)
            with open(path, encoding='utf-8') as f:
                return f.read()

    @staticmethod
    def channel(name, logo=''):
        return {'name': name, 'logo': logo, 'extinf': f'#EXTINF:-1 tvg-logo="{logo}",{name}'}

    def test_applies_fallback_and_learns_only_valid_urls(self):
        channels = [
            self.channel('SBT'),                                        # usa o fallback curado
            self.channel('Canal Novo', 'https://cdn.example/novo.png'),  # aprendido
            self.channel('Canal Lixo', 'data:image/png;base64,AAAA'),    # ignorado
            self.channel('Canal Relativo', '/img/a.png'),                # ignorado
            self.channel('x' * 150, 'https://cdn.example/x.png'),        # chave longa demais
            self.channel('Canal Novo (BR)'),                             # logo do canal acima (runtime)
        ]
        saved = json.loads(self.run_apply(channels, {'_comment': 'c', 'sbt': 'https://cdn.example/sbt.png'}))
        self.assertEqual(channels[0]['logo'], 'https://cdn.example/sbt.png')
        self.assertEqual(channels[0]['extinf'], '#EXTINF:-1 tvg-logo="https://cdn.example/sbt.png",SBT')
        self.assertEqual(channels[5]['logo'], 'https://cdn.example/novo.png')
        self.assertEqual({k: v for k, v in saved.items() if not k.startswith('_')}, {
            'sbt': 'https://cdn.example/sbt.png',
            'canal novo': 'https://cdn.example/novo.png',
        })

    def test_default_logo_for_channels_without_usable_logo(self):
        channels = [
            self.channel('Canal Sem Logo Nenhum'),
            self.channel('Canal Relativo', '/img/a.png'),
            self.channel('Canal Data', 'data:image/png;base64,AAAA'),
            self.channel('Canal Ok', 'https://cdn.example/ok.png'),
        ]
        saved = json.loads(self.run_apply(channels, {'_comment': 'c'}))
        self.assertEqual(channels[0]['logo'], gp.DEFAULT_LOGO_URL)
        self.assertIn(f'tvg-logo="{gp.DEFAULT_LOGO_URL}"', channels[0]['extinf'])
        self.assertEqual(channels[1]['logo'], gp.DEFAULT_LOGO_URL)
        self.assertEqual(channels[2]['logo'], 'data:image/png;base64,AAAA')
        self.assertEqual(channels[3]['logo'], 'https://cdn.example/ok.png')
        self.assertNotIn(gp.DEFAULT_LOGO_URL, saved.values())

    def test_file_size_is_capped(self):
        channels = [self.channel(f'Canal {i}', f'https://cdn.example/{i}.png') for i in range(10)]
        with mock.patch.object(gp, 'MAX_LOGO_FALLBACKS', 4):
            saved = json.loads(self.run_apply(channels, {'sbt': 'https://cdn.example/sbt.png'}))
        self.assertEqual(len([k for k in saved if not k.startswith('_')]), 4)
        self.assertIn('sbt', saved)

    def test_unreadable_file_is_not_overwritten(self):
        channels = [self.channel('Canal Novo', 'https://cdn.example/novo.png'), self.channel('Outro')]
        self.assertEqual(self.run_apply(channels, '{ json quebrado'), '{ json quebrado')

    def test_repository_fallback_file_is_valid(self):
        path = os.path.join(os.path.dirname(os.path.abspath(gp.__file__)), 'logo_fallbacks.json')
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        entries = {k: v for k, v in data.items() if not k.startswith('_')}
        self.assertGreater(len(entries), 100)
        self.assertEqual([k for k, v in entries.items() if not gp.is_valid_logo_url(v)], [])
        self.assertLessEqual(len(entries), gp.MAX_LOGO_FALLBACKS)


class SourcesIntegrityTest(unittest.TestCase):
    """Protege os detalhes acumulados: fontes, extras e ordem de relevancia."""

    def test_sources(self):
        self.assertEqual(len(gp.SOURCES), 57)
        for key, src in gp.SOURCES.items():
            with self.subTest(source=key):
                self.assertTrue(src['url'].startswith('https://'))
                self.assertIn(src['region'], gp.TARGET_REGIONS)
                self.assertTrue(src['name'])
        self.assertEqual(len({s['url'] for s in gp.SOURCES.values()}), len(gp.SOURCES))

    def test_extra_channels(self):
        self.assertEqual(len(gp.EXTRA_CHANNELS), 28)

    def test_news_relevance_order(self):
        self.assertEqual(gp.NEWS_RELEVANCE[:5], ['cnn brasil', 'record news', 'bandnews', 'jovem pan', 'sbt news'])
        self.assertLess(gp.get_news_relevance('CNN Brasil'), gp.get_news_relevance('Record News'))
        self.assertEqual(gp.get_news_relevance('Canal Qualquer'), 999)


if __name__ == '__main__':
    unittest.main()
