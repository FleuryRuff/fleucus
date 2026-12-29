from http.server import BaseHTTPRequestHandler
import urllib.parse
import urllib.request
import json
import io
import colorsys

class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        params = urllib.parse.parse_qs(parsed.query)
        target_url = params.get('url', [''])[0].strip()

        if not target_url or not (target_url.startswith('http://') or target_url.startswith('https://')):
            self._send_json({'error': 'Invalid url', 'hex': '#38bdf8'}, 200)
            return

        try:
            from PIL import Image
            req = urllib.request.Request(target_url, headers={
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8'
            })
            with urllib.request.urlopen(req, timeout=6) as r:
                img_bytes = r.read()

            img = Image.open(io.BytesIO(img_bytes))
            n_frames = getattr(img, 'n_frames', 1)
            if n_frames > 3:
                try:
                    img.seek(min(n_frames // 3, 10))
                except Exception:
                    pass

            img = img.convert('RGB').resize((80, 80))
            quantized = img.quantize(colors=10, method=Image.Quantize.MEDIANCUT)
            palette = quantized.getpalette()
            color_counts = quantized.getcolors() or []

            total_pixels = sum(c for c, _ in color_counts) or 1
            best_score = -1.0
            best_rgb = None
            fallback_rgb = None
            fallback_score = -1.0

            for count, idx in color_counts:
                r = palette[idx * 3]
                g = palette[idx * 3 + 1]
                b = palette[idx * 3 + 2]
                h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                ratio = count / total_pixels

                f_score = ratio * (0.2 + s) * (0.2 + v)
                if f_score > fallback_score and v > 0.12:
                    fallback_score = f_score
                    fallback_rgb = (r, g, b)

                if v < 0.16 or (s < 0.10 and v > 0.90) or s < 0.12:
                    continue

                score = (ratio ** 0.45) * (s ** 1.35) * (0.35 + 0.65 * v)
                if score > best_score:
                    best_score = score
                    best_rgb = (r, g, b)

            chosen = best_rgb or fallback_rgb or (56, 189, 248)
            h, s, v = colorsys.rgb_to_hsv(chosen[0] / 255.0, chosen[1] / 255.0, chosen[2] / 255.0)
            v = max(0.72, min(0.98, v))
            if s >= 0.12:
                s = max(0.48, min(0.92, s))
            nr, ng, nb = colorsys.hsv_to_rgb(h, s, v)
            hex_color = f"#{int(round(nr*255)):02x}{int(round(ng*255)):02x}{int(round(nb*255)):02x}"

            self._send_json({'hex': hex_color})
        except Exception as e:
            self._send_json({'error': str(e), 'hex': '#38bdf8'}, 200)

    def _send_json(self, data, code=200):
        content = json.dumps(data).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 's-maxage=86400, stale-while-revalidate')
        self.end_headers()
        self.wfile.write(content)
