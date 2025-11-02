from http.server import BaseHTTPRequestHandler
import json, re, xml.dom.minidom

class handler(BaseHTTPRequestHandler):

    def _cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(200); self._cors(); self.end_headers()

    def do_GET(self):
        self.send_response(200); self._cors()
        self.send_header('Content-Type','application/json'); self.end_headers()
        self.wfile.write(json.dumps({'status':'ok','message':'Code Prettifier API running'}).encode())

    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length','0'))
            data = json.loads(self.rfile.read(n).decode('utf-8'))
            code = data.get('code','')
            lang = data.get('language','json')

            if not code.strip():
                raise ValueError('No code provided')

            if lang == 'json':
                out = prettify_json(code)
            elif lang == 'html':
                out = prettify_html(code)
            elif lang == 'css':
                out = prettify_css(code)
            elif lang == 'xml':
                try:
                    out = prettify_xml(code)  # strict try
                except Exception as e1:
                    # attempt lightweight sanitation then retry
                    sanitized = sanitize_xml(code)
                    try:
                        out = prettify_xml(sanitized)
                    except Exception as e2:
                        raise ValueError(f'Invalid XML: {e2}')
            else:
                raise ValueError(f'Unsupported language: {lang}')

            self.send_response(200); self._cors()
            self.send_header('Content-Type','application/json'); self.end_headers()
            self.wfile.write(json.dumps({'success': True, 'prettified': out}).encode())

        except ValueError as e:
            self.send_response(400); self._cors()
            self.send_header('Content-Type','application/json'); self.end_headers()
            self.wfile.write(json.dumps({'success': False, 'error': str(e)}).encode())
        except Exception as e:
            self.send_response(500); self._cors()
            self.send_header('Content-Type','application/json'); self.end_headers()
            self.wfile.write(json.dumps({'success': False, 'error': f'Server error: {e}'}).encode())

def prettify_json(code):
    obj = json.loads(code)
    return json.dumps(obj, indent=2, ensure_ascii=False)

def prettify_html(code):
    # lightweight tag-based indentation
    s = re.sub(r'>\s+<', '><', code.strip())
    indent = 0; lines=[]; token=''; in_tag=False
    for ch in s:
        if ch == '<':
            if token.strip(): lines.append('  '*indent + token.strip()); token=''
            in_tag=True; token += ch
        elif ch == '>':
            token += ch; ct = token.strip().lower()
            if ct.startswith('</'):
                indent = max(0, indent-1); lines.append('  '*indent + token.strip())
            elif ct.endswith('/>') or ct.startswith('<!') or ct.startswith('<?'):
                lines.append('  '*indent + token.strip())
            else:
                lines.append('  '*indent + token.strip())
                if not any(x in ct for x in ['<br','<img','<input','<meta','<link']): indent += 1
            token=''; in_tag=False
        else:
            token += ch
    if token.strip(): lines.append('  '*indent + token.strip())
    return '\n'.join(lines)

def prettify_css(code):
    s = re.sub(r'\s+',' ', code.strip())
    s = s.replace('{',' {\n  ').replace('}','\n}\n').replace(';',';\n  ')
    s = re.sub(r'\n\s*\n','\n', s); s = re.sub(r'  \n}','\n}', s)
    return s.strip()

def prettify_xml(code):
    dom = xml.dom.minidom.parseString(code)
    pretty = dom.toprettyxml(indent='  ')
    # remove blank lines
    return '\n'.join([ln for ln in pretty.split('\n') if ln.strip()])

def sanitize_xml(code):
    # remove BOM
    code = code.lstrip('\ufeff')
    # replace stray & not starting an entity with &amp;
    code = re.sub(r'&(?![a-zA-Z#][a-zA-Z0-9]*;)', '&amp;', code)
    # normalize nth-of-type(0N) → nth-of-type(N) inside text nodes
    code = re.sub(r'\(0(\d+)\)', r'(\1)', code)
    return code
