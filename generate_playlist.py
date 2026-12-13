"""
IPTV Playlist Generator
Executa automaticamente via GitHub Actions

URL fixa: https://raw.githubusercontent.com/tenorioabsgit/iptv-tool/main/playlist.m3u
"""

import re
import json
import os
import sys
import random
import threading
import time
import requests
from collections import Counter
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urljoin, urlsplit

import sepultv_export

# ============================================================
# CONFIGURACAO
# ============================================================

SOURCES = {
    # ============================================================
    # BRASIL
    # ============================================================

    # TV aberta, publica e local primeiro: na deduplicacao, um canal que
    # tambem aparece em plataforma FAST fica no grupo BR TV Aberta.
    'iptv_org_br': {
        'name': 'IPTV-Org Brasil',
        'url': 'https://iptv-org.github.io/iptv/countries/br.m3u',
        'region': 'BR',
    },
    'freetv_br': {
        'name': 'Free-TV Brasil',
        'url': 'https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_brazil.m3u8',
        'region': 'BR',
    },
    'fta_br': {
        'name': 'FTA-IPTV Brasil',
        'url': 'https://raw.githubusercontent.com/joaoguidugli/FTA-IPTV-Brasil/master/playlist.m3u8',
        'region': 'BR',
    },
    'redeitv_br': {
        'name': 'Rede iTV Brasil',
        'url': 'https://www.apsattv.com/redeitv.m3u',
        'region': 'BR',
    },
    'olhosnatv_br': {
        'name': 'Olhos na TV Brasil',
        'url': 'https://www.apsattv.com/olhosnatv.m3u',
        'region': 'BR',
    },
    'nexonic_br': {
        'name': 'Nexonic Brasil',
        'url': 'https://raw.githubusercontent.com/nexonic-technologies/nexonic-iptv/main/playlists/countries/br.m3u',
        'region': 'BR',
    },

    # Plataformas FAST (apsattv.com)
    'samsung_br': {
        'name': 'Samsung TV Plus Brasil',
        'url': 'https://www.apsattv.com/ssungbra.m3u',
        'region': 'BR',
    },
    'lg_br': {
        'name': 'LG Channels Brasil',
        'url': 'https://www.apsattv.com/brlg.m3u',
        'region': 'BR',
    },
    'tcl_br': {
        'name': 'TCL Brasil',
        'url': 'https://www.apsattv.com/tclbr.m3u',
        'region': 'BR',
    },
    'soultv_br': {
        'name': 'Soul TV Brasil',
        'url': 'https://www.apsattv.com/soultv.m3u',
        'region': 'BR',
    },
    'movieark_br': {
        'name': 'Movieark Brasil',
        'url': 'https://www.apsattv.com/moviearkbr.m3u',
        'region': 'BR',
    },
    'vidaa_br': {
        'name': 'Vidaa TV',
        'url': 'https://www.apsattv.com/vidaa.m3u',
        'region': 'BR',
    },


    # Brasil (BuddyChewChew)
    'plutotv_br': {
        'name': 'Pluto TV Brasil',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plutotv_br.m3u',
        'region': 'BR',
    },


    # ============================================================
    # EUA
    # ============================================================

    # EUA (apsattv.com)
    'localnow_us': {
        'name': 'Local Now',
        'url': 'https://www.apsattv.com/localnow.m3u',
        'region': 'US',
    },
    'distrotv': {
        'name': 'DistroTV',
        'url': 'https://www.apsattv.com/distro.m3u',
        'region': 'US',
    },
    'vizio_us': {
        'name': 'Vizio TV',
        'url': 'https://www.apsattv.com/vizio.m3u',
        'region': 'US',
    },
    'firetv_us': {
        'name': 'Amazon Fire TV',
        'url': 'https://www.apsattv.com/firetv.m3u',
        'region': 'US',
    },
    'lg_us': {
        'name': 'LG Channels US',
        'url': 'https://www.apsattv.com/uslg.m3u',
        'region': 'US',
    },
    'metax_us': {
        'name': 'Metax',
        'url': 'https://www.apsattv.com/metax.m3u',
        'region': 'US',
    },
    'hp_us': {
        'name': 'HP Fast Channels',
        'url': 'https://www.apsattv.com/hp.m3u',
        'region': 'US',
    },
    'tablo_us': {
        'name': 'Tablo',
        'url': 'https://www.apsattv.com/tablo.m3u',
        'region': 'US',
    },

    # EUA (BuddyChewChew)
    'samsung_us': {
        'name': 'Samsung TV Plus US',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/samsungtvplus_us.m3u',
        'region': 'US',
    },
    'roku_us': {
        'name': 'Roku Channel',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/roku_all.m3u',
        'region': 'US',
    },
    'plex_us': {
        'name': 'Plex TV US',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plex_us.m3u',
        'region': 'US',
    },
    'tubi_us': {
        'name': 'Tubi TV',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/tubi_all.m3u',
        'region': 'US',
    },
    'plutotv_us': {
        'name': 'Pluto TV US',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plutotv_us.m3u',
        'region': 'US',
    },

    # EUA (GitHub agregadores)
    'iptv_org_us': {
        'name': 'IPTV-Org US',
        'url': 'https://iptv-org.github.io/iptv/countries/us.m3u',
        'region': 'US',
    },
    'xumo_us': {
        'name': 'Xumo Play',
        'url': 'https://www.apsattv.com/xumo.m3u',
        'region': 'US',
    },
    'orka_us': {
        'name': 'Orka TV',
        'url': 'https://www.apsattv.com/orka.m3u',
        'region': 'US',
    },
    'sportstv_us': {
        'name': 'Sports TV',
        'url': 'https://www.apsattv.com/sportstv.m3u',
        'region': 'US',
    },
    'sofast_us': {
        'name': 'SO FAST',
        'url': 'https://raw.githubusercontent.com/abusaeeidx/IPTV-Scraper-Zilla/main/SOFAST.m3u',
        'region': 'US',
    },
    'freetv_us': {
        'name': 'Free-TV USA',
        'url': 'https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_usa.m3u8',
        'region': 'US',
    },

    # ============================================================
    # CANADA
    # ============================================================

    'lg_ca': {
        'name': 'LG Channels CA',
        'url': 'https://www.apsattv.com/calg.m3u',
        'region': 'CA',
    },
    'samsung_ca': {
        'name': 'Samsung TV Plus CA',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/samsungtvplus_ca.m3u',
        'region': 'CA',
    },
    'plex_ca': {
        'name': 'Plex TV CA',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plex_ca.m3u',
        'region': 'CA',
    },
    'plutotv_ca': {
        'name': 'Pluto TV CA',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plutotv_ca.m3u',
        'region': 'CA',
    },
    'iptv_org_ca': {
        'name': 'IPTV-Org CA',
        'url': 'https://iptv-org.github.io/iptv/countries/ca.m3u',
        'region': 'CA',
    },
    'freetv_ca': {
        'name': 'Free-TV Canada',
        'url': 'https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_canada.m3u8',
        'region': 'CA',
    },

    # ============================================================
    # UK
    # ============================================================

    'lg_gb': {
        'name': 'LG Channels UK',
        'url': 'https://www.apsattv.com/gblg.m3u',
        'region': 'GB',
    },
    'samsung_gb': {
        'name': 'Samsung TV Plus UK',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/samsungtvplus_gb.m3u',
        'region': 'GB',
    },
    'plex_gb': {
        'name': 'Plex TV UK',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plex_gb.m3u',
        'region': 'GB',
    },
    'plutotv_gb': {
        'name': 'Pluto TV UK',
        'url': 'https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/refs/heads/main/playlists/plutotv_gb.m3u',
        'region': 'GB',
    },
    'iptv_org_gb': {
        'name': 'IPTV-Org UK',
        'url': 'https://iptv-org.github.io/iptv/countries/uk.m3u',
        'region': 'GB',
    },
    'rakuten_gb': {
        'name': 'Rakuten TV UK',
        'url': 'https://www.apsattv.com/rakuten_uk.m3u',
        'region': 'GB',
    },
    'freetv_gb': {
        'name': 'Free-TV UK',
        'url': 'https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_uk.m3u8',
        'region': 'GB',
    },

    # ============================================================
    # PORTUGAL
    # ============================================================

    'samsung_pt': {
        'name': 'Samsung TV Plus PT',
        'url': 'https://www.apsattv.com/ssungpor.m3u',
        'region': 'PT',
    },
    'lg_pt': {
        'name': 'LG Channels PT',
        'url': 'https://www.apsattv.com/ptlg.m3u',
        'region': 'PT',
    },
    'm3upt': {
        'name': 'M3UPT Portugal',
        'url': 'https://raw.githubusercontent.com/LITUATUI/M3UPT/main/M3U/M3UPT.m3u',
        'region': 'PT',
    },
    'iptv_org_pt': {
        'name': 'IPTV-Org PT',
        'url': 'https://iptv-org.github.io/iptv/countries/pt.m3u',
        'region': 'PT',
    },
    'rakuten_pt': {
        'name': 'Rakuten TV Portugal',
        'url': 'https://www.apsattv.com/rakuten_pt.m3u',
        'region': 'PT',
    },
    'freetv_pt': {
        'name': 'Free-TV Portugal',
        'url': 'https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_portugal.m3u8',
        'region': 'PT',
    },

    # Lingua Portuguesa - todos os paises (GitHub). Fica depois das fontes
    # de Portugal para que, na deduplicacao, os canais PT fiquem no grupo PT.
    'iptv_org_por': {
        'name': 'IPTV-Org Português',
        'url': 'https://iptv-org.github.io/iptv/languages/por.m3u',
        'region': 'BR',
    },

    # ============================================================
    # LUSOFONIA AFRICANA
    # ============================================================

    'iptv_org_ao': {
        'name': 'IPTV-Org Angola',
        'url': 'https://iptv-org.github.io/iptv/countries/ao.m3u',
        'region': 'AO',
    },
    'iptv_org_mz': {
        'name': 'IPTV-Org Moçambique',
        'url': 'https://iptv-org.github.io/iptv/countries/mz.m3u',
        'region': 'MZ',
    },
    'iptv_org_cv': {
        'name': 'IPTV-Org Cabo Verde',
        'url': 'https://iptv-org.github.io/iptv/countries/cv.m3u',
        'region': 'CV',
    },

    # ============================================================
    # MULTI-REGIAO / GLOBAL
    # ============================================================

    'freelivesports': {
        'name': 'Free Live Sports',
        'url': 'https://www.apsattv.com/freelivesports.m3u',
        'region': 'US',
    },
    # TCL global: so entram canais marcados com .US/.CA/.BR/.UK no nome
    'tcl_global': {
        'name': 'TCL Channels',
        'url': 'https://www.apsattv.com/tcl.m3u',
        'region': 'US',
        'region_from_name': {'.US': 'US', '.CA': 'CA', '.BR': 'BR', '.UK': 'GB', '.GB': 'GB', '.PT': 'PT'},
    },
}

TARGET_REGIONS = ['BR', 'US', 'GB', 'CA', 'PT', 'AO', 'MZ', 'CV']
OUTPUT_FILE = 'playlist.m3u'

# Catalogos compactos lidos pelos apps SepulTV (br.json e intl.json), gerados a
# partir do mesmo texto gravado em OUTPUT_FILE.
SEPULTV_DIR = 'sepultv'

# Guarda de sanidade: a playlist nova so e publicada se tiver pelo menos esta
# fracao dos canais da playlist atual. Para uma reducao intencional (ex.: fontes
# removidas), rode uma vez com a variavel de ambiente PLAYLIST_FORCE=1.
MIN_CHANNEL_RATIO = 0.6
FORCE_ENV_VAR = 'PLAYLIST_FORCE'

SOURCE_TIMEOUT = 30                   # segundos para baixar cada fonte
SOURCE_RETRY_WAIT = 3                 # espera antes da (unica) nova tentativa

USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'

# Teste de canais
TEST_WORKERS = 40                     # threads; o teste e IO-bound, nao depende de CPU
TEST_TIMEOUT_BUDGET = 10              # segundos no total por canal (playlist + variante)
TEST_REQUEST_TIMEOUT = 6              # connect/read de cada requisicao
TEST_MAX_PLAYLIST_BYTES = 128 * 1024  # maximo lido de uma playlist HLS
TEST_MAX_VARIANTS = 2                 # variantes tentadas de uma master playlist
TEST_PROGRESS_EVERY = 500
TEST_MAX_PER_HOST = 4                 # canais simultaneos por host (teto do script antigo; Plex da 429 acima disso)
TEST_RETRY_WORKERS = 16               # reteste (mais brando) de falhas transitorias
TEST_RETRY_PAUSE = 15                 # segundos de espera antes do reteste

# Canais extras (VH1 e MTV) adicionados manualmente
EXTRA_CHANNELS = [
    # VH1 - Pluto TV US
    {'name': 'VH1 Classics', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/6076cd1df8576d0007c82193/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'VH1 I Love Reality', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/5d7154fa8326b6ce4ec31f2e/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'VH1 Hip Hop Family', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/5d71561df6f2e6d0b6493bf5/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'VH1 Queens of Reality', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/66abefe5d2d50d00082c7d12/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'US', 'source': 'Pluto TV US'},
    # VH1 - Pluto TV Italia
    {'name': 'VH1+ Music Legends', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/62e8cc10ca869f00078efca8/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'IT', 'source': 'Pluto TV IT'},
    {'name': "VH1+ Back to 90's", 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/6552085aab05240008b05f6c/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'IT', 'source': 'Pluto TV IT'},
    {'name': 'VH1+ Rock!', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/636a4173e34fd50007534542/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'IT', 'source': 'Pluto TV IT'},
    {'name': 'VH1+ Dance', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/65e5d9d2ec9fda0008c35f91/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'IT', 'source': 'Pluto TV IT'},
    {'name': 'VH1+ Classici', 'url': 'https://service-stitcher.clusters.pluto.tv/v1/stitch/embed/hls/channel/6690f892d51259000880d1c4/master.m3u8?deviceId=channel&deviceModel=web&deviceVersion=1.0&appVersion=1.0&deviceType=web&deviceMake=web&deviceDNT=1', 'region': 'IT', 'source': 'Pluto TV IT'},
    # VH1 - Outros
    {'name': 'VH1 Italia', 'url': 'https://content.uplynk.com/channel/36953f5b6546464590d2fcd954bc89cf.m3u8', 'region': 'IT', 'source': 'iptv-org'},
    # MTV - Pluto TV US
    {'name': "MTV Spankin' New", 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/5d14fdb8ca91eedee1633117/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=mtv-spankin&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'MTV en Español', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/5cf96d351652631e36d4331f/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=mtv-espanol&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'MTV Flow Latino', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/5d3609cd6a6c78d7672f2a81/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=mtv-flow&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'US', 'source': 'Pluto TV US'},
    # MTV - Pluto TV Europa
    {'name': 'MTV Music', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/6245d15062cd1f00070a2338/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=mtv-music&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'DE', 'source': 'Pluto TV DE'},
    {'name': 'MTV Classics FR', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/5f92b56a367e170007cd43f4/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=mtv-classics-fr&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'FR', 'source': 'Pluto TV FR'},
    {'name': 'MTV Originals ES', 'url': 'https://service-stitcher.clusters.pluto.tv/stitch/hls/channel/5f1aadf373bed3000794d1d7/master.m3u8?advertisingId=&appName=web&appVersion=DNT&deviceDNT=0&deviceId=mtv-originals&deviceMake=web&deviceModel=web&deviceType=web&deviceVersion=DNT&includeExtendedEvents=false&serverSideAds=false', 'region': 'ES', 'source': 'Pluto TV ES'},
    # Notícias BR - canais extras
    {'name': 'BandNews TV', 'url': 'https://evpp.mm.uol.com.br/geob_band/bandnewstv/playlist.m3u8', 'region': 'BR', 'source': 'Band'},
    # Rock/Metal - Pluto TV US
    {'name': 'XITE Rock x Metal', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/623a1b5188ecdc0007c9ef5a/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=rock&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'Vevo Rock', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/61d4b38226b8a50007fe03a6/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=rock&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'US', 'source': 'Pluto TV US'},
    {'name': 'Live Music', 'url': 'http://cfd-v4-service-channel-stitcher-use1-1.prd.pluto.tv/stitch/hls/channel/5873fc21cad696fb37aa9054/master.m3u8?appName=web&appVersion=unknown&deviceDNT=0&deviceId=rock&deviceMake=Chrome&deviceModel=web&deviceType=web&deviceVersion=unknown&includeExtendedEvents=false&serverSideAds=false', 'region': 'US', 'source': 'Pluto TV US'},
    # Rock/Metal - Stingray (Stirr OTT)
    {'name': 'Stingray Classic Rock', 'url': 'https://stirr.ott-channels.stingray.com/101/master.m3u8', 'region': 'US', 'source': 'Stirr/Stingray'},
    {'name': 'Stingray Rock Alternative', 'url': 'https://stirr.ott-channels.stingray.com/102/master.m3u8', 'region': 'US', 'source': 'Stirr/Stingray'},
    # Rock/Metal - Stingray (Lotus/Samsung)
    {'name': 'Stingray Classic Rock INT', 'url': 'https://lotus.stingray.com/manifest/ose-101ads-montreal/samsungtvplus/master.m3u8', 'region': 'INT', 'source': 'Stingray/Samsung'},
    {'name': 'Stingray Rock Alternative INT', 'url': 'https://lotus.stingray.com/manifest/ose-102ads-montreal/samsungtvplus/master.m3u8', 'region': 'INT', 'source': 'Stingray/Samsung'},
    # Rock/Metal - Canais independentes
    {'name': 'Rock TV Romania', 'url': 'https://tv.broadcasting.ro/rocktv/85c83a80-4f71-4f2d-a8d6-43f676896bcb.m3u8', 'region': 'RO', 'source': 'broadcasting.ro'},
    {'name': 'Rock TV Macedonia', 'url': 'https://stream.nasatv.com.mk/rocktv/hls/rocktv_live.m3u8', 'region': 'MK', 'source': 'nasatv.com.mk'},
    {'name': 'DJING Electro Rock', 'url': 'https://www.djing.com/tv/s-28676-05-electro-rock.m3u8', 'region': 'FR', 'source': 'DJing.com'},
    {'name': 'Now Rock AU', 'url': 'https://lightningnow90-samsungau.amagi.tv/playlist.m3u8', 'region': 'AU', 'source': 'Now Music/Amagi'},
]

# ============================================================
# CLASSIFICACAO DE CANAIS
# ============================================================
# 1. BR Noticias    - Canais de notícias brasileiros
# 2. BR TV Aberta   - Emissoras abertas, públicas, locais e web do Brasil
# 3. BR FAST        - Canais gratuitos de plataformas (Samsung, LG, TCL, Pluto...)
# 4. US / CA / UK   - Canais dos EUA, Canadá e Reino Unido
# 5. PT             - Portugal e países africanos de língua portuguesa
# 6. Musica         - Canais extras de música de outros países
# 7. Others         - Qualquer outro caso (não deve ocorrer)

# Keywords para identificar canais de notícias brasileiros
BR_NEWS_KEYWORDS = [
    'cnn brasil', 'jovem pan', 'record news', 'sbt news', 'bm&c news',
    '011 news', 'canal uol', 'norte news', 'bandnews',
    'tv 247', 'times brasil', 'canal rural', 'notícias agrícolas',
    'noticias agricolas', 'new brasil', 'terraviva', 'veja mais',
    'euronews portugu', 'breaking news',
]

# Ordem de relevância para BR Noticias (menor = mais relevante)
NEWS_RELEVANCE = [
    'cnn brasil',
    'record news',
    'bandnews',
    'jovem pan',
    'sbt news',
    'bm&c news',
    'times brasil',
    'canal uol',
    'canal rural',
    'terraviva',
    'new brasil',
    'veja mais',
    'euronews portugu',
    'breaking news',
    'notícias agrícolas',
    'noticias agricolas',
    'tv 247',
    '011 news',
    'norte news',
]


# ============================================================
# FUNCOES
# ============================================================

def clean_channel_name(name):
    """Remove números de canal, nomes de fontes, tags de resolução/status do nome."""
    if not name:
        return name

    # 1) Remove números de canal do início
    # Padrões: "123 Canal", "123. Canal", "123 - Canal", "123 | Canal", "#123 Canal"
    cleaned = re.sub(r'^[#]?\d{1,5}[\s.\-|:]+\s*', '', name).strip()
    if not cleaned:
        return name

    # 2) Remove nomes de fontes/plataformas
    source_patterns = [
        r'\s*[\-|]\s*(?:Pluto\s*TV|Samsung(?:\s*TV\s*Plus)?|Roku|Plex|Tubi|Stirr|DistroTV|Vizio|LG\s*Channels?|XUMO|Fire\s*TV)\s*$',
        r'\s*[(\[]\s*(?:Pluto\s*TV|Samsung|Roku|Plex|Tubi|DistroTV|Vizio)\s*[)\]]\s*$',
    ]
    for pattern in source_patterns:
        cleaned = re.sub(pattern, '', cleaned, flags=re.IGNORECASE).strip()

    # 3) Remove tags de resolução e status: (720p), (1080p), (1080i), [Geo-blocked], [Not 24/7]
    cleaned = re.sub(r'\s*\(\d{3,4}[pi]\)', '', cleaned).strip()
    cleaned = re.sub(r'\s*\[(?:Geo-blocked|Not 24/7|Offline|Downscaled)\]', '', cleaned, flags=re.IGNORECASE).strip()

    return cleaned if cleaned else name


def get_news_relevance(channel_name):
    """Retorna prioridade de relevância para canais de notícias."""
    name_lower = channel_name.lower()
    for i, keyword in enumerate(NEWS_RELEVANCE):
        if keyword in name_lower:
            return i
    return 999


def is_br_news(channel_name):
    """Verifica se um canal brasileiro é de notícias."""
    name_lower = channel_name.lower() if channel_name else ''
    return any(kw in name_lower for kw in BR_NEWS_KEYWORDS)


# Fontes brasileiras de TV aberta/pública/local (o resto do BR vai para BR FAST)
BR_OPEN_TV_SOURCES = {
    'IPTV-Org Brasil', 'Free-TV Brasil', 'FTA-IPTV Brasil', 'IPTV-Org Português',
    'Rede iTV Brasil', 'Olhos na TV Brasil', 'Nexonic Brasil', 'Band',
}

REGION_GROUPS = {
    'US': 'US', 'CA': 'CA', 'GB': 'UK',
    'PT': 'PT', 'AO': 'PT', 'MZ': 'PT', 'CV': 'PT',
}


def get_final_group(original_group, region, channel_name='', source=''):
    """Determina o grupo final do canal (ver CLASSIFICACAO DE CANAIS)."""
    region_upper = region.upper() if region else ''

    if region_upper == 'BR':
        if is_br_news(channel_name):
            return 'BR Noticias'
        return 'BR TV Aberta' if source in BR_OPEN_TV_SOURCES else 'BR FAST'

    if region_upper in REGION_GROUPS:
        return REGION_GROUPS[region_upper]

    if source.startswith('Extra') or region_upper not in TARGET_REGIONS:
        return 'Musica'

    return 'Others'


# Atributo "solto" depois da virgula (ex.: HP: #EXTINF:-1,tvg-id="X",tvg-logo="Y",Nome)
_EXTINF_STRAY_ATTR = re.compile(r'\s*[\w-]+="[^"]*"\s*,')
_EXTINF_HEAD = re.compile(r'^#EXTINF:\s*([^\s,]*)')
_EXTINF_DURATION = re.compile(r'-?\d+(?:\.\d+)?')


def find_extinf_name_start(extinf_line):
    """Retorna o indice onde comeca o nome do canal na linha EXTINF (-1 se nao houver).

    O nome vem depois da primeira virgula FORA de aspas (atributos podem conter
    virgulas entre aspas e o proprio nome pode conter virgulas).
    """
    start = -1
    in_quotes = False
    for i, c in enumerate(extinf_line):
        if c == '"':
            in_quotes = not in_quotes
        elif c == ',' and not in_quotes:
            start = i + 1
            break
    if start < 0:
        # Sem virgula fora de aspas (aspas desbalanceadas?): usa a ultima virgula
        return extinf_line.rfind(',') + 1 or -1
    # Algumas fontes colocam atributos depois da virgula, separados por virgulas
    while True:
        m = _EXTINF_STRAY_ATTR.match(extinf_line, start)
        if not m:
            return start
        start = m.end()


def extract_name_from_extinf(extinf_line):
    """Extrai o nome do canal de uma linha EXTINF."""
    start = find_extinf_name_start(extinf_line)
    return extinf_line[start:].strip() if start >= 0 else 'Unknown'


def insert_extinf_attr(extinf_line, attr):
    """Insere um atributo logo apos a duracao (#EXTINF:-1 attr ...).

    Funciona com qualquer duracao (-1, 0, ...); duracao invalida (ex.: "None")
    e normalizada para -1.
    """
    m = _EXTINF_HEAD.match(extinf_line)
    if not m:
        return extinf_line
    duration = m.group(1) if _EXTINF_DURATION.fullmatch(m.group(1)) else '-1'
    rest = extinf_line[m.end():]
    if not rest.startswith(','):
        rest = ' ' + rest.lstrip()
    return f'#EXTINF:{duration} {attr}{rest}'


def extract_group_from_extinf(extinf_line):
    """Extrai o group-title de uma linha EXTINF."""
    match = re.search(r'group-title="([^"]*)"', extinf_line)
    return match.group(1) if match else ''


def extract_logo_from_extinf(extinf_line):
    """Extrai o tvg-logo de uma linha EXTINF."""
    match = re.search(r'tvg-logo="([^"]*)"', extinf_line)
    return match.group(1) if match else ''


# ============================================================
# FALLBACK DE LOGOS
# ============================================================

LOGO_FALLBACKS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logo_fallbacks.json')

# Limites para o arquivo de fallback nao crescer sem controle com lixo
MAX_LOGO_FALLBACKS = 20000   # total de entradas (acima disso nao aprende novas)
MAX_LOGO_URL_LENGTH = 500
MAX_LOGO_KEY_LENGTH = 100

# Logo generico (SepulTV) para canais que continuam sem logo depois dos fallbacks.
# Arquivo em assets/logo_sepultv.jpg (512x512); o original fica em assets/logo_sepultv_original.png.
DEFAULT_LOGO_URL = 'https://raw.githubusercontent.com/tenorioabsgit/iptv-tool/main/assets/logo_sepultv.jpg'


def is_valid_logo_url(logo):
    """So aceita URLs http(s) de tamanho razoavel, sem espacos nem aspas."""
    return (isinstance(logo, str)
            and logo.lower().startswith(('http://', 'https://'))
            and len(logo) <= MAX_LOGO_URL_LENGTH
            and not re.search(r'[\s"<>]', logo))


def normalize_channel_name(name):
    """Normaliza nome do canal para matching de logos."""
    if not name:
        return '', ''
    n = name.lower().strip()
    # Remove sufixos de região/variante entre parênteses
    n = re.sub(r'\s*\([^)]*(?:br|us|ca|au|nz|gb|geo|h265|alt|in|desativado|charlotte county fa|greensboro nc|substitut)[^)]*\).*$', '', n, flags=re.IGNORECASE)
    n = re.sub(r'\s*\(australia\).*$', '', n, flags=re.IGNORECASE)
    n = re.sub(r'\s*\(nz\).*$', '', n, flags=re.IGNORECASE)
    n = re.sub(r'\s*\(nr\).*$', '', n, flags=re.IGNORECASE)
    # Remove sufixos sem parênteses: "alt", "H265", "Substituto ..."
    n = re.sub(r'\s+(?:alt|h265)\s*$', '', n, flags=re.IGNORECASE)
    n = re.sub(r'\s+substituto\s.*$', '', n, flags=re.IGNORECASE)
    # Remove notas/comentários tipo "note redirect is..." ou "find correct..."
    n = re.sub(r'\s+(?:note|find|path|via|test|not listed|replacement|cc path)[\s\S]*$', '', n, flags=re.IGNORECASE)
    # Remove acentos comuns para matching
    replacements = {'ã': 'a', 'á': 'a', 'à': 'a', 'â': 'a', 'é': 'e', 'ê': 'e',
                    'í': 'i', 'ó': 'o', 'ô': 'o', 'õ': 'o', 'ú': 'u', 'ç': 'c',
                    'ă': 'a', 'ü': 'u', 'ñ': 'n'}
    n_no_accent = ''.join(replacements.get(c, c) for c in n)
    return n.strip(), n_no_accent.strip()


def load_logo_fallbacks():
    """Carrega o mapeamento de fallback de logos do arquivo JSON.

    Retorna None se o arquivo existir mas nao puder ser lido (para nao ser sobrescrito).
    """
    if not os.path.exists(LOGO_FALLBACKS_FILE):
        return {}
    try:
        with open(LOGO_FALLBACKS_FILE, 'r', encoding='utf-8') as f:
            data = json.load(f)
        # Filtrar chaves que começam com _ (comentários) e valores que não são URLs
        return {k: v for k, v in data.items() if not k.startswith('_') and is_valid_logo_url(v)}
    except (OSError, ValueError, AttributeError) as e:
        print(f"  AVISO: Erro ao carregar logo_fallbacks.json: {e}")
        return None


def save_logo_fallbacks(fallbacks):
    """Salva o mapeamento de fallback de logos atualizado."""
    # Manter o comentário original
    data = {
        "_comment": "Fallback logos for channels without tvg-logo. Keys are normalized (lowercase). Auto-updated by generate_playlist.py",
    }
    # Ordenar por chave
    for k in sorted(fallbacks.keys()):
        if not k.startswith('_'):
            data[k] = fallbacks[k]
    try:
        # Arquivo temporario + troca: nunca deixa o JSON pela metade
        tmp_file = LOGO_FALLBACKS_FILE + '.tmp'
        with open(tmp_file, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.write('\n')
        os.replace(tmp_file, LOGO_FALLBACKS_FILE)
    except OSError as e:
        print(f"  AVISO: Erro ao salvar logo_fallbacks.json: {e}")


def update_extinf_logo(extinf_line, logo_url):
    """Adiciona ou atualiza o tvg-logo em uma linha EXTINF."""
    if 'tvg-logo="' in extinf_line:
        # lambda: a URL nao pode ser interpretada como template de regex (\1, \g<..>)
        return re.sub(r'tvg-logo="[^"]*"', lambda m: f'tvg-logo="{logo_url}"', extinf_line)
    # Sem tvg-logo: adicionar logo apos a duracao
    return insert_extinf_attr(extinf_line, f'tvg-logo="{logo_url}"')


def apply_logo_fallbacks(channels):
    """Aplica logos de fallback para canais sem logo.

    Estratégia em 2 camadas:
    1. Mapa runtime: logos de canais que JÁ têm logo na coleta atual (match por nome normalizado)
    2. Fallback hardcoded: logo_fallbacks.json com URLs curadas manualmente
    """
    fallbacks = load_logo_fallbacks()
    can_save = fallbacks is not None  # arquivo ilegivel: nao sobrescrever as URLs curadas
    fallbacks = fallbacks or {}

    # Camada 1: construir mapa runtime de nome -> logo a partir dos canais que já têm
    runtime_logos = {}
    for ch in channels:
        logo = ch.get('logo', '').strip()
        if logo:
            name = ch.get('name', '')
            norm, norm_no_accent = normalize_channel_name(name)
            if norm and norm not in runtime_logos:
                runtime_logos[norm] = logo
            if norm_no_accent and norm_no_accent not in runtime_logos:
                runtime_logos[norm_no_accent] = logo

    # Camada 2: aplicar fallbacks
    applied_runtime = 0
    applied_fallback = 0
    new_fallbacks = {}

    for ch in channels:
        logo = ch.get('logo', '').strip()
        if logo:
            # Canal já tem logo - registrar no fallback para uso futuro
            norm, norm_no_accent = normalize_channel_name(ch.get('name', ''))
            if (norm and norm not in fallbacks and norm not in new_fallbacks
                    and len(norm) <= MAX_LOGO_KEY_LENGTH and is_valid_logo_url(logo)
                    and len(fallbacks) + len(new_fallbacks) < MAX_LOGO_FALLBACKS):
                new_fallbacks[norm] = logo
            continue

        name = ch.get('name', '')
        norm, norm_no_accent = normalize_channel_name(name)
        found_logo = None

        # Tentar match no mapa runtime (canais com logo da mesma coleta)
        if norm in runtime_logos:
            found_logo = runtime_logos[norm]
            applied_runtime += 1
        elif norm_no_accent in runtime_logos:
            found_logo = runtime_logos[norm_no_accent]
            applied_runtime += 1
        # Tentar match no fallback hardcoded
        elif norm in fallbacks:
            found_logo = fallbacks[norm]
            applied_fallback += 1
        elif norm_no_accent in fallbacks:
            found_logo = fallbacks[norm_no_accent]
            applied_fallback += 1
        # Tentar match parcial: nome exato (lowercase) no fallback
        else:
            name_lower = name.lower().strip()
            if name_lower in fallbacks:
                found_logo = fallbacks[name_lower]
                applied_fallback += 1

        if found_logo:
            ch['logo'] = found_logo
            ch['extinf'] = update_extinf_logo(ch['extinf'], found_logo)

    # Atualizar fallback com novos logos descobertos
    if new_fallbacks and can_save:
        fallbacks.update(new_fallbacks)
        save_logo_fallbacks(fallbacks)
        print(f"  Fallback atualizado com {len(new_fallbacks)} novos logos")

    # Camada 3: logo generico para quem continua sem logo utilizavel, incluindo
    # caminhos relativos ou lixo (nao entra no fallback aprendido)
    applied_default = 0
    for ch in channels:
        logo = (ch.get('logo') or '').strip()
        if not (is_valid_logo_url(logo) or logo.startswith('data:image/')):
            ch['logo'] = DEFAULT_LOGO_URL
            ch['extinf'] = update_extinf_logo(ch['extinf'], DEFAULT_LOGO_URL)
            applied_default += 1

    print(f"  Logos aplicados via runtime match: {applied_runtime}")
    print(f"  Logos aplicados via fallback hardcoded: {applied_fallback}")
    print(f"  Logo generico aplicado: {applied_default}")

    return channels


def update_extinf_group(extinf_line, new_group):
    """Atualiza o group-title em uma linha EXTINF."""
    if 'group-title="' in extinf_line:
        return re.sub(r'group-title="[^"]*"', lambda m: f'group-title="{new_group}"', extinf_line)
    # Sem group-title (com ou sem outros atributos): adiciona logo apos a duracao
    return insert_extinf_attr(extinf_line, f'group-title="{new_group}"')


def download_m3u(url, name):
    """Baixa uma playlist M3U. Retorna (conteudo, qtd_canais, erro); erro e None se deu certo."""
    print(f"  Baixando {name}...")
    headers = {'User-Agent': USER_AGENT}
    error = None

    for attempt in range(2):  # uma nova tentativa em erro de rede/timeout/5xx
        if attempt:
            time.sleep(SOURCE_RETRY_WAIT)
        try:
            response = requests.get(url, headers=headers, timeout=SOURCE_TIMEOUT)
        except requests.RequestException as e:
            error = f'{type(e).__name__}: {e}'
            continue
        if response.status_code >= 500 or response.status_code == 429:
            error = f'HTTP {response.status_code}'
            continue
        if response.status_code >= 400:
            error = f'HTTP {response.status_code}'
            break
        try:
            # As fontes sao UTF-8, mas varias nao declaram charset (requests chutaria)
            content = response.content.decode('utf-8-sig')
        except UnicodeDecodeError:
            content = response.text
        channel_count = content.count('#EXTINF')
        if channel_count == 0:
            error = 'resposta sem nenhum #EXTINF'
            break
        print(f"    OK! {name} ({channel_count} canais)")
        return content, channel_count, None

    print(f"    ERRO em {name}: {error}")
    return None, 0, error


def update_extinf_name(extinf_line, new_name):
    """Atualiza o nome do canal na linha EXTINF (ver find_extinf_name_start)."""
    start = find_extinf_name_start(extinf_line)
    if start >= 0:
        return extinf_line[:start] + new_name
    return extinf_line


def parse_m3u_to_channels(content, source_name, region):
    """Converte conteudo M3U em lista de canais."""
    lines = content.split('\n')
    channels = []
    current_extinf = None

    for line in lines:
        line = line.strip()
        if line.startswith('#EXTINF'):
            current_extinf = line
        elif line.startswith('http') and current_extinf:
            raw_name = extract_name_from_extinf(current_extinf)
            name = clean_channel_name(raw_name)
            original_group = extract_group_from_extinf(current_extinf)
            logo = extract_logo_from_extinf(current_extinf)
            # Atualizar extinf com nome limpo
            extinf = update_extinf_name(current_extinf, name)
            channels.append({
                'name': name,
                'url': line,
                'extinf': extinf,
                'source': source_name,
                'region': region,
                'original_group': original_group,
                'logo': logo
            })
            current_extinf = None

    return channels


def filter_by_region_tags(channels, tags):
    """Mantem so os canais cujo nome contem uma das tags (ex.: '.US') e ajusta a regiao."""
    kept = []
    for ch in channels:
        for tag, reg in tags.items():
            if re.search(re.escape(tag) + r'\b', ch['name']):
                ch['region'] = reg
                kept.append(ch)
                break
    return kept


def deduplicate_channels(channels):
    """Remove canais duplicados baseado na URL do stream."""
    seen_urls = set()
    unique = []
    for ch in channels:
        url = ch['url'].split('?')[0].rstrip('/')
        if url not in seen_urls:
            seen_urls.add(url)
            unique.append(ch)
    removed = len(channels) - len(unique)
    if removed:
        print(f"  Duplicados removidos: {removed}")
    print(f"  Canais unicos: {len(unique)}")
    return unique


_thread_local = threading.local()


def get_session():
    """Sessao HTTP da thread atual (reaproveita conexoes entre canais do mesmo host)."""
    session = getattr(_thread_local, 'session', None)
    if session is None:
        session = requests.Session()
        session.headers['User-Agent'] = USER_AGENT
        session.max_redirects = 5
        _thread_local.session = session
    return session


_host_limits = {}
_host_limits_lock = threading.Lock()


def _host_limit(url):
    """Semaforo que limita os testes simultaneos no host da URL."""
    host = urlsplit(url).netloc.lower()
    with _host_limits_lock:
        limit = _host_limits.get(host)
        if limit is None:
            limit = _host_limits[host] = threading.BoundedSemaphore(TEST_MAX_PER_HOST)
    return limit


def _looks_like_hls(data):
    return data.lstrip(b'\xef\xbb\xbf \t\r\n').startswith(b'#EXTM3U')


def _looks_like_html(content_type, data):
    content_type = (content_type or '').lower()
    if 'text/html' in content_type or 'application/xhtml' in content_type:
        return True
    head = data.lstrip(b'\xef\xbb\xbf \t\r\n')[:64].lower()
    return head.startswith((b'<!doctype html', b'<html'))


def _is_hls_url(url):
    return urlsplit(url).path.lower().endswith(('.m3u8', '.m3u'))


def _hls_kind(text):
    """Classifica uma playlist HLS: 'master', 'media' ou None (invalida)."""
    if '#EXT-X-STREAM-INF' in text:
        return 'master'
    if '#EXTINF' in text or '#EXT-X-TARGETDURATION' in text:
        return 'media'
    return None


def _hls_variants(text, base_url):
    """URLs absolutas das variantes de uma master playlist, na ordem em que aparecem."""
    variants = []
    expect_uri = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('#EXT-X-STREAM-INF'):
            expect_uri = True
        elif expect_uri and line and not line.startswith('#'):
            variants.append(urljoin(base_url, line))
            expect_uri = False
    return variants


def _fetch_start(url, deadline):
    """GET (seguindo redirects) lendo so o inicio da resposta.

    Retorna (status_code, content_type, dados, url_final). Playlists HLS sao lidas
    ate TEST_MAX_PLAYLIST_BYTES; de qualquer outro conteudo so o primeiro bloco
    (nunca baixa o stream em si).
    """
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise requests.Timeout('orcamento de tempo do canal esgotado')
    response = get_session().get(url, timeout=min(TEST_REQUEST_TIMEOUT, remaining), stream=True)
    try:
        if response.status_code != 200:
            return response.status_code, '', b'', response.url
        chunks = response.iter_content(1024)
        data = next(chunks, b'')
        if _looks_like_hls(data):
            for chunk in chunks:
                data += chunk
                if len(data) >= TEST_MAX_PLAYLIST_BYTES or time.monotonic() >= deadline:
                    break
        return 200, response.headers.get('Content-Type', ''), data, response.url
    finally:
        response.close()


def check_stream(url, deadline):
    """Verifica se a URL parece um stream reproduzivel. Retorna 'OK' ou o motivo da falha.

    - HLS: precisa ser uma playlist valida; se for master, uma das primeiras
      variantes tem que responder com uma media playlist (segmentos nao sao baixados).
    - Outros (.ts, .mp4, .mpd...): HTTP 200 com conteudo que nao seja pagina HTML.
    """
    status, content_type, data, final_url = _fetch_start(url, deadline)
    if status != 200:
        return f'HTTP_{status}'
    if not data:
        return 'EMPTY'

    if not _looks_like_hls(data):
        if _looks_like_html(content_type, data):
            return 'HTML'
        if _is_hls_url(final_url):
            return 'NOT_HLS'
        return 'OK'

    text = data.decode('utf-8', errors='replace')
    kind = _hls_kind(text)
    if kind == 'media':
        return 'OK'
    if kind is None:
        return 'HLS_INVALID'

    failure = 'HLS_NO_VARIANT'
    for variant_url in _hls_variants(text, final_url)[:TEST_MAX_VARIANTS]:
        try:
            v_status, _, v_data, _ = _fetch_start(variant_url, deadline)
        except requests.Timeout:
            failure = 'VARIANT_TIMEOUT'
            continue
        except (requests.RequestException, OSError, ValueError):
            failure = 'VARIANT_ERROR'
            continue
        if v_status != 200:
            failure = f'VARIANT_HTTP_{v_status}'
        elif _looks_like_hls(v_data) and _hls_kind(v_data.decode('utf-8', errors='replace')) == 'media':
            return 'OK'
        else:
            failure = 'VARIANT_INVALID'
    return failure


def test_channel(channel, timeout=TEST_TIMEOUT_BUDGET):
    """Testa se um canal esta funcionando (timeout = orcamento total em segundos)."""
    try:
        with _host_limit(channel['url']):
            status = check_stream(channel['url'], time.monotonic() + timeout)
    except requests.Timeout:
        status = 'TIMEOUT'
    except (requests.RequestException, OSError, ValueError):
        # ValueError cobre URLs malformadas (inclui UnicodeError)
        status = 'ERROR'
    return {**channel, 'status': status}


# Falhas que podem ser so limite de requisicoes/instabilidade: merecem um reteste
_TRANSIENT_STATUS = re.compile(r'(?:VARIANT_)?(?:TIMEOUT|HTTP_429|HTTP_5\d\d)')


def _test_batch(channels, indexes, results, workers):
    """Testa channels[i] para cada i em indexes, gravando em results[i]."""
    working = 0
    with ThreadPoolExecutor(max_workers=workers) as executor:
        future_to_index = {executor.submit(test_channel, channels[i]): i for i in indexes}

        for done, future in enumerate(as_completed(future_to_index), 1):
            index = future_to_index[future]
            try:
                result = future.result()
            except Exception as e:  # rede de seguranca: um canal nunca derruba a execucao
                print(f"  AVISO: erro inesperado ao testar {channels[index]['url']!a}: {e!r}")
                result = {**channels[index], 'status': 'ERROR'}
            results[index] = result

            if result['status'] == 'OK':
                working += 1

            if done % TEST_PROGRESS_EVERY == 0 or done == len(indexes):
                print(f"  Progresso: {done}/{len(indexes)} ({working} OK)")


def test_channels_parallel(channels):
    """Testa canais em paralelo. Retorna (resultados na ordem de entrada, qtd OK)."""
    print(f"\nTestando {len(channels)} canais com {TEST_WORKERS} workers...")

    results = [None] * len(channels)

    # Ordem embaralhada (fixa) para nao disparar dezenas de requisicoes simultaneas
    # no mesmo host: as fontes listam centenas de canais seguidos do mesmo servidor.
    order = list(range(len(channels)))
    random.Random(0).shuffle(order)
    _test_batch(channels, order, results, TEST_WORKERS)

    retry = [i for i in order if _TRANSIENT_STATUS.fullmatch(results[i]['status'])]
    if retry:
        print(f"\nRetestando {len(retry)} canais com falha transitoria "
              f"(429/5xx/timeout) com {TEST_RETRY_WORKERS} workers...")
        time.sleep(TEST_RETRY_PAUSE)
        _test_batch(channels, retry, results, TEST_RETRY_WORKERS)

    working = sum(1 for r in results if r['status'] == 'OK')
    failures = Counter(r['status'] for r in results if r['status'] != 'OK')
    if failures:
        print("  Falhas por motivo: " + ", ".join(f"{k}={v}" for k, v in failures.most_common(12)))

    return results, working


def collect_all_channels():
    """Coleta canais de todas as fontes. Retorna (canais, fontes_com_falha)."""
    print("\nColetando canais...")

    all_channels = []
    failed_sources = []  # [(nome, erro)]

    # Download paralelo de todas as fontes
    def fetch_source(source_key, source):
        region = source.get('region', '')
        if region not in TARGET_REGIONS:
            return [], None
        content, count, error = download_m3u(source['url'], source['name'])
        if not content:
            return [], error
        channels = parse_m3u_to_channels(content, source['name'], region)
        by_name = source.get('region_from_name')
        if by_name:
            kept = filter_by_region_tags(channels, by_name)
            print(f"    {source['name']}: {len(kept)} de {len(channels)} canais nos paises-alvo")
            channels = kept
        return channels, None

    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = [(src, executor.submit(fetch_source, key, src)) for key, src in SOURCES.items()]
        # Junta na ordem de SOURCES (e nao na ordem de chegada): assim a deduplicacao
        # sempre mantem a mesma fonte quando uma URL aparece em mais de uma.
        for src, future in futures:
            try:
                channels, error = future.result()
            except Exception as e:  # uma fonte com conteudo inesperado nao derruba as outras
                channels, error = [], f'erro inesperado: {e!r}'
            if error:
                failed_sources.append((src['name'], error))
            all_channels.extend(channels)

    print(f"\nFontes com falha: {len(failed_sources)} de {len(SOURCES)}")
    for name, error in failed_sources:
        print(f"  - {name}: {error}")

    # Adicionar canais extras (VH1, MTV)
    if EXTRA_CHANNELS:
        print(f"\n  Adicionando {len(EXTRA_CHANNELS)} canais extras (VH1/MTV)...")
        for ch in EXTRA_CHANNELS:
            logo = ch.get('logo', '')
            extinf = f'#EXTINF:-1 tvg-name="{ch["name"]}" tvg-logo="{logo}",{ch["name"]}'
            all_channels.append({
                'name': ch['name'],
                'url': ch['url'],
                'extinf': extinf,
                'source': ch.get('source', 'Extra'),
                'region': ch.get('region', 'INT'),
                'original_group': '',
                'logo': logo
            })

    print(f"\nTotal coletados: {len(all_channels)}")
    all_channels = deduplicate_channels(all_channels)

    with_logo = sum(1 for ch in all_channels if ch.get('logo', '').strip())
    without_logo = len(all_channels) - with_logo
    print(f"  Canais com logo: {with_logo}")
    print(f"  Canais sem logo: {without_logo}")

    # Aplicar fallback de logos para canais sem logo
    # Sempre roda: alem dos fallbacks, aplica o logo generico a logos inutilizaveis
    print(f"\nAplicando fallback de logos...")
    all_channels = apply_logo_fallbacks(all_channels)

    return all_channels, failed_sources


def generate_m3u_content(channels):
    """Gera conteudo M3U."""
    lines = ['#EXTM3U']
    lines.append(f'# Atualizado: {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}')
    lines.append(f'# Canais: {len(channels)}')
    lines.append('')

    # Pré-calcular grupo final de cada canal
    enriched = []
    for ch in channels:
        original_group = ch.get('original_group', '')
        region = ch.get('region', '')
        channel_name = ch.get('name', '')
        source = ch.get('source', '')
        final_group = get_final_group(original_group, region, channel_name, source)
        enriched.append((ch, final_group))

    # Ordenar BR Notícias por relevância
    enriched.sort(key=lambda x: get_news_relevance(x[0].get('name', '')) if x[1] == 'BR Noticias' else 999)

    for ch, final_group in enriched:
        updated_extinf = update_extinf_group(ch['extinf'], final_group)
        lines.append(updated_extinf)
        lines.append(ch['url'])

    return '\n'.join(lines)


# ============================================================
# GUARDA DE SANIDADE
# ============================================================

def read_previous_channel_count(path):
    """Qtd de canais da playlist ja publicada (linha '# Canais: N' ou contagem de #EXTINF).

    Retorna None se o arquivo nao existir.
    """
    try:
        with open(path, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
    except OSError:
        return None
    match = re.search(r'^# Canais:\s*(\d+)\s*$', content, flags=re.MULTILINE)
    if match:
        return int(match.group(1))
    return sum(1 for line in content.splitlines() if line.startswith('#EXTINF'))


def check_sanity(new_count, previous_count, min_ratio=MIN_CHANNEL_RATIO):
    """Decide se a playlist nova pode ser publicada.

    Retorna None se estiver tudo bem, ou o motivo (string) para NAO publicar.
    """
    if new_count <= 0:
        return 'nenhum canal funcionando'
    if previous_count and new_count < previous_count * min_ratio:
        return (f'apenas {new_count} canais funcionando, menos de {min_ratio:.0%} '
                f'dos {previous_count} da playlist atual')
    return None


def write_run_summary(lines):
    """Imprime o resumo e, no GitHub Actions, acrescenta ao resumo do job."""
    print()
    for line in lines:
        print(line)
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        try:
            with open(summary_path, 'a', encoding='utf-8') as f:
                f.write('\n'.join(lines) + '\n\n')
        except OSError as e:
            print(f"  AVISO: nao foi possivel gravar o resumo do job: {e}")


# ============================================================
# MAIN
# ============================================================

def main():
    """Gera a playlist. Retorna o codigo de saida (0 = ok, 1 = nada foi publicado)."""
    print("=" * 60)
    print("IPTV PLAYLIST GENERATOR")
    print("=" * 60)
    print(f"Data: {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}")

    # 1. Coletar canais
    all_channels, failed_sources = collect_all_channels()

    summary = [f"- Fontes com falha: {len(failed_sources)} de {len(SOURCES)}"]
    summary += [f"  - {name}: {error}" for name, error in failed_sources]

    if not all_channels:
        write_run_summary(["ERRO: nenhum canal coletado; playlist NAO atualizada."] + summary)
        return 1

    # 2. Testar canais
    results, working = test_channels_parallel(all_channels)

    # Filtrar funcionando
    working_channels = [r for r in results if r['status'] == 'OK']

    print(f"\nResultado: {working}/{len(all_channels)} funcionando ({working*100//len(all_channels)}%)")
    summary.insert(0, f"- Canais funcionando: {working} de {len(all_channels)} testados")

    # 3. Guarda de sanidade: nao publicar uma playlist muito menor que a atual
    previous_count = read_previous_channel_count(OUTPUT_FILE)
    problem = check_sanity(len(working_channels), previous_count)
    forced = os.environ.get(FORCE_ENV_VAR, '').strip().lower() in ('1', 'true', 'yes')
    if problem and forced and working_channels:
        print(f"\nAVISO: {problem} - publicando mesmo assim ({FORCE_ENV_VAR} ativo)")
    elif problem:
        write_run_summary([f"ERRO: {problem}; playlist NAO atualizada."] + summary)
        return 1

    # 4. Gerar playlist
    playlist_content = generate_m3u_content(working_channels)

    # 5. Catalogos SepulTV: convertidos do proprio texto da playlist (mesmos canais,
    #    mesma ordem, mesmo "# Atualizado:"). Montados antes de gravar qualquer coisa:
    #    se a conversao falhar, a playlist tambem nao e trocada.
    sepultv_br, sepultv_intl = sepultv_export.catalogs_from_m3u(playlist_content)

    # 6. Salvar (arquivo temporario + troca, para nunca deixar um arquivo pela metade)
    tmp_file = OUTPUT_FILE + '.tmp'
    with open(tmp_file, 'w', encoding='utf-8') as f:
        f.write(playlist_content)
    os.replace(tmp_file, OUTPUT_FILE)
    sepultv_export.write_json_files(SEPULTV_DIR, {
        sepultv_export.BR_FILE: sepultv_br,
        sepultv_export.INTL_FILE: sepultv_intl,
    })

    print(f"\nPlaylist salva: {OUTPUT_FILE}")
    print(f"Total de canais: {len(working_channels)}")
    for file_name, catalog in ((sepultv_export.BR_FILE, sepultv_br), (sepultv_export.INTL_FILE, sepultv_intl)):
        total = sum(len(group['channels']) for group in catalog['groups'])
        print(f"SepulTV {SEPULTV_DIR}/{file_name}: {len(catalog['groups'])} grupos, {total} canais")
    write_run_summary(summary)
    return 0


if __name__ == '__main__':
    sys.exit(main())
