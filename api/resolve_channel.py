from http.server import BaseHTTPRequestHandler
import urllib.parse
import urllib.request
import json
import re
import random
import concurrent.futures

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        handle = params.get('h', [''])[0].strip().lstrip('@')
        mode = params.get('mode', ['auto'])[0].strip().lower()

        if not handle:
            self._send_json({'error': 'Missing handle'}, 400)
            return

        # 1. Mode automatique ou /releases : détecte si c'est un artiste YouTube Music avec onglet /releases
        if mode != 'videos':
            try:
                rel_url = f'https://www.youtube.com/@{urllib.parse.quote(handle)}/releases'
                req_rel = urllib.request.Request(rel_url, headers={
                    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
                    'Cookie': 'SOCS=CAI'
                })
                with urllib.request.urlopen(req_rel, timeout=6) as r_rel:
                    rel_html = r_rel.read().decode('utf-8', errors='ignore')

                olaks = list(dict.fromkeys(re.findall(r'OLAK5uy_[a-zA-Z0-9_-]+', rel_html)))
                if olaks:
                    api_headers = {
                        'Content-Type': 'application/json',
                        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)',
                        'Cookie': 'SOCS=CAI'
                    }

                    def fetch_olak_tracks(olak_id):
                        try:
                            b = json.dumps({
                                'context': {'client': {'clientName': 'WEB', 'clientVersion': '2.20261117.01.00'}},
                                'browseId': 'VL' + olak_id
                            }).encode('utf-8')
                            req_p = urllib.request.Request('https://www.youtube.com/youtubei/v1/browse?prettyPrint=false', data=b, headers=api_headers)
                            with urllib.request.urlopen(req_p, timeout=4) as rp:
                                raw_p = rp.read().decode('utf-8', errors='ignore')
                                return re.findall(r'"videoId":"([a-zA-Z0-9_-]{11})"', raw_p)
                        except Exception:
                            return []

                    all_vids = []
                    with concurrent.futures.ThreadPoolExecutor(max_workers=12) as ex:
                        for vids_chunk in ex.map(fetch_olak_tracks, olaks[:30]):
                            all_vids.extend(vids_chunk)

                    unique_vids = list(dict.fromkeys(all_vids))
                    if unique_vids:
                        random.shuffle(unique_vids)
                        self._send_json({
                            'mode': 'releases',
                            'handle': handle,
                            'releasesCount': len(olaks),
                            'totalTracks': len(unique_vids),
                            'videoIds': unique_vids
                        })
                        return
            except Exception:
                pass

        # 2. Fallback / Mode vidéos classiques : playlist Uploads UU...
        playlist_id = None
        channel_id = None

        try:
            yt_url = 'https://www.youtube.com/youtubei/v1/navigation/resolve_url?prettyPrint=false'
            body = json.dumps({
                'context': {'client': {'clientName': 'WEB', 'clientVersion': '2.20261117.01.00'}},
                'url': f'https://www.youtube.com/@{handle}'
            }).encode('utf-8')
            req = urllib.request.Request(yt_url, data=body, headers={
                'Content-Type': 'application/json',
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
            })
            with urllib.request.urlopen(req, timeout=4) as r:
                res = json.loads(r.read().decode('utf-8'))
                b_id = res.get('endpoint', {}).get('browseEndpoint', {}).get('browseId')
                if b_id and b_id.startswith('UC'):
                    channel_id = b_id
                    playlist_id = 'UU' + b_id[2:]
        except Exception:
            pass

        if not playlist_id:
            try:
                search_url = f'https://www.youtube.com/results?search_query=%40{urllib.parse.quote(handle)}'
                req2 = urllib.request.Request(search_url, headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'})
                with urllib.request.urlopen(req2, timeout=4) as r2:
                    html = r2.read().decode('utf-8', errors='ignore')
                    m = re.search(r'browseId":\s*"(UC[a-zA-Z0-9_-]{22})"', html)
                    if m:
                        channel_id = m.group(1)
                        playlist_id = 'UU' + channel_id[2:]
            except Exception:
                pass

        if playlist_id:
            self._send_json({
                'mode': 'uploads',
                'handle': handle,
                'channelId': channel_id,
                'playlistId': playlist_id
            })
        else:
            self._send_json({'error': 'Channel not found', 'handle': handle}, 404)

    def _send_json(self, data, code=200):
        content = json.dumps(data).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 's-maxage=3600, stale-while-revalidate')
        self.end_headers()
        self.wfile.write(content)
