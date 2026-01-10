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
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 

def process_code(code, lang, action):
    try:
        # SAFETY CHECK: If action is a specific converter, ensure the language matches.
        # This prevents the "Invalid JSON" error when a user selects JS but leaves action on "json2xml".
        if action in ['json2xml', 'json2yaml'] and lang != 'json':
            action = 'format' # Fallback to just formatting
        
        if action in ['xml2json'] and lang != 'xml':
            action = 'format'
        
        if action in ['yaml2json'] and lang != 'yaml':
            action = 'format'

        # 1. CONVERTERS
        if action == 'json2xml':
            obj = json.loads(code)
            return xmltodict.unparse({'root': obj}, pretty=True), None
        
        elif action == 'xml2json':
            obj = xmltodict.parse(code)
            return json.dumps(obj, indent=2), None
            
        elif action == 'json2yaml':
            obj = json.loads(code)
            return yaml.dump(obj, sort_keys=False), None
            
        elif action == 'yaml2json':
            obj = yaml.safe_load(code)
            return json.dumps(obj, indent=2), None

        # 2. FORMATTERS
        if lang == 'json':
            obj = json.loads(code)
            if action == 'minify':
                return json.dumps(obj, separators=(',', ':')), None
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
            obj = yaml.safe_load(code)
            return yaml.dump(obj, sort_keys=False), None

        return code, "Language not supported."

    except json.JSONDecodeError as e:
        return None, f"Invalid JSON: {e.msg} at line {e.lineno}"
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
    if 'file' not in request.files: return jsonify({'success': False, 'error': 'No file'})
    file = request.files['file']
    result, error = process_code(file.read().decode('utf-8'), request.form.get('language'), request.form.get('action'))
    if error: return jsonify({'success': False, 'error': error})
    
    mem_file = io.BytesIO()
    mem_file.write(result.encode('utf-8'))
    mem_file.seek(0)
    return send_file(mem_file, as_attachment=True, download_name=f"prettified_{file.filename}", mimetype='text/plain')