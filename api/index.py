from flask import Flask, request, jsonify, send_file
import io
import json
import time
import yaml
import xmltodict
import sqlparse
import autopep8
import jsbeautifier
import cssbeautifier
from bs4 import BeautifulSoup
from lxml import etree

app = Flask(__name__)
# Increase max upload to 16MB (Vercel standard limit for Pro, Hobby might be lower but this is safe)
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 

def process_code(code, lang, action):
    try:
        # Fallback for mismatched actions
        if action in ['json2xml', 'json2yaml'] and lang != 'json': action = 'format'
        if action == 'xml2json' and lang != 'xml': action = 'format'
        if action == 'yaml2json' and lang != 'yaml': action = 'format'

        # --- CONVERTERS ---
        if action == 'json2xml':
            return xmltodict.unparse({'root': json.loads(code)}, pretty=True), None
        elif action == 'xml2json':
            return json.dumps(xmltodict.parse(code), indent=2), None
        elif action == 'json2yaml':
            return yaml.dump(json.loads(code), sort_keys=False), None
        elif action == 'yaml2json':
            return json.dumps(yaml.safe_load(code), indent=2), None

        # --- FORMATTERS ---
        if lang == 'json':
            obj = json.loads(code)
            if action == 'minify': return json.dumps(obj, separators=(',', ':')), None
            return json.dumps(obj, indent=4), None

        elif lang == 'javascript':
            opts = jsbeautifier.default_options()
            if action == 'minify':
                opts.preserve_newlines = False
                return jsbeautifier.beautify(code, opts).replace('\n', ' '), None
            return jsbeautifier.beautify(code, opts), None

        elif lang == 'python':
            return autopep8.fix_code(code, options={'aggressive': 1}), None

        elif lang == 'html' or lang == 'xml':
            if action == 'minify':
                soup = BeautifulSoup(code, 'lxml')
                return str(soup).replace('\n', '').replace('  ', ''), None
            soup = BeautifulSoup(code, 'xml' if lang == 'xml' else 'html.parser')
            return soup.prettify(), None

        elif lang == 'css':
            if action == 'minify':
                return cssbeautifier.beautify(code, {'newline_between_rules': False, 'preserve_newlines': False}), None
            return cssbeautifier.beautify(code), None

        elif lang == 'sql':
            if action == 'minify':
                return sqlparse.format(code, reindent=False, keyword_case='upper', strip_whitespace=True), None
            return sqlparse.format(code, reindent=True, keyword_case='upper'), None
            
        elif lang == 'yaml':
            return yaml.dump(yaml.safe_load(code), sort_keys=False), None

        return code, "Language not supported."

    except Exception as e:
        return None, f"Error: {str(e)}"

@app.route('/api/process', methods=['POST'])
def handle_process():
    data = request.json
    start = time.time()
    result, error = process_code(data.get('code',''), data.get('language','json'), data.get('action','format'))
    if error: return jsonify({'success': False, 'error': error})
    return jsonify({'success': True, 'result': result, 'time': round(time.time()-start, 3)})

@app.route('/api/upload', methods=['POST'])
def handle_upload():
    try:
        if 'file' not in request.files: return jsonify({'success': False, 'error': 'No file part'})
        file = request.files['file']
        if file.filename == '': return jsonify({'success': False, 'error': 'No selected file'})
        
        # Read content (in memory)
        content = file.read().decode('utf-8')
        
        # Process
        result, error = process_code(content, request.form.get('language'), request.form.get('action'))
        if error: return jsonify({'success': False, 'error': error})
        
        # Prepare Download Stream
        mem_file = io.BytesIO()
        mem_file.write(result.encode('utf-8'))
        mem_file.seek(0)
        
        return send_file(
            mem_file, 
            as_attachment=True, 
            download_name=f"processed_{file.filename}", 
            mimetype='text/plain'
        )
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})