from flask import Flask, request, jsonify, send_file
import io
import json
import time
import traceback

# Library Imports
import yaml
import xmltodict
import sqlparse
import autopep8
import jsbeautifier
import cssbeautifier
from bs4 import BeautifulSoup
from lxml import etree

app = Flask(__name__)

# Increase max upload size (e.g., 16MB) - Vercel limit is usually 4.5MB for body
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024 

# --- CORE LOGIC HANDLERS ---

def process_code(code, lang, action):
    """
    Central router for formatting, minifying, or converting code.
    Returns: (processed_code, error_message)
    """
    try:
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

        # 2. FORMATTERS & MINIFIERS
        if lang == 'json':
            obj = json.loads(code)
            if action == 'minify':
                return json.dumps(obj, separators=(',', ':')), None
            return json.dumps(obj, indent=4), None

        elif lang == 'python':
            # Python minification is unsafe (indentation reliance), so we only format.
            # We use autopep8 with aggressive level 1
            return autopep8.fix_code(code, options={'aggressive': 1}), None

        elif lang == 'html' or lang == 'xml':
            if action == 'minify':
                # Basic minification: remove newlines between tags
                # For robust HTML minification, distinct libraries are needed, 
                # but this covers 80% of cases.
                soup = BeautifulSoup(code, 'lxml')
                return str(soup).replace('\n', '').replace('  ', ''), None
            
            # Format
            soup = BeautifulSoup(code, 'xml' if lang == 'xml' else 'html.parser')
            return soup.prettify(), None

        elif lang == 'css':
            if action == 'minify':
                return cssbeautifier.beautify(code, {'newline_between_rules': False, 'selector_separator_newline': False, 'preserve_newlines': False}), None
            return cssbeautifier.beautify(code), None

        elif lang == 'javascript':
            opts = jsbeautifier.default_options()
            if action == 'minify':
                opts.preserve_newlines = False
                return jsbeautifier.beautify(code, opts).replace('\n', ' '), None
            return jsbeautifier.beautify(code), None

        elif lang == 'sql':
            if action == 'minify':
                return sqlparse.format(code, reindent=False, keyword_case='upper', strip_whitespace=True), None
            return sqlparse.format(code, reindent=True, keyword_case='upper'), None
            
        elif lang == 'yaml':
            # YAML doesn't really "minify" well either due to whitespace syntax
            obj = yaml.safe_load(code)
            return yaml.dump(obj, sort_keys=False, default_flow_style=False), None

        return code, "Language or action not supported."

    except json.JSONDecodeError as e:
        return None, f"Invalid JSON: {e.msg} at line {e.lineno} column {e.colno}"
    except yaml.YAMLError as e:
        return None, f"Invalid YAML: {str(e)}"
    except etree.XMLSyntaxError as e:
        return None, f"Invalid XML: {str(e)}"
    except Exception as e:
        return None, f"Error: {str(e)}"


# --- ROUTES ---

@app.route('/api/process', methods=['POST'])
def handle_process():
    start_time = time.time()
    data = request.json
    
    code = data.get('code', '')
    lang = data.get('language', 'json')
    action = data.get('action', 'format')

    if not code:
        return jsonify({'success': False, 'error': 'No code provided'})

    result, error = process_code(code, lang, action)
    
    duration = round(time.time() - start_time, 3)

    if error:
        return jsonify({'success': False, 'error': error})
    
    return jsonify({
        'success': True, 
        'result': result, 
        'time': duration
    })


@app.route('/api/upload', methods=['POST'])
def handle_upload():
    """
    Handles large file uploads. 
    Reads file -> Processes in memory -> Returns file stream (Download)
    """
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'error': 'No file part'})
            
        file = request.files['file']
        lang = request.form.get('language', 'json')
        action = request.form.get('action', 'format')
        
        if file.filename == '':
            return jsonify({'success': False, 'error': 'No selected file'})

        # Read file content
        content = file.read().decode('utf-8')
        
        # Process
        result, error = process_code(content, lang, action)
        
        if error:
             return jsonify({'success': False, 'error': error})

        # Return as downloadable file
        mem_file = io.BytesIO()
        mem_file.write(result.encode('utf-8'))
        mem_file.seek(0)
        
        return send_file(
            mem_file,
            as_attachment=True,
            download_name=f"prettified_{file.filename}",
            mimetype='text/plain'
        )

    except Exception as e:
        return jsonify({'success': False, 'error': f"Upload failed: {str(e)}"})

# For Local Testing
if __name__ == '__main__':
    app.run(debug=True, port=5000)
