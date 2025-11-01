from flask import Blueprint, render_template, request, jsonify, send_file
import json
import os
import tempfile
from io import StringIO

# Create blueprint
json_viewer_bp = Blueprint('json_viewer', __name__, 
                          template_folder='templates',
                          static_folder='static',
                          url_prefix='/json-viewer')

def init_json_viewer(app):
    app.register_blueprint(json_viewer_bp)

@json_viewer_bp.route('/')
def index():
    return render_template('modules/json_viewer.html')

@json_viewer_bp.route('/format', methods=['POST'])
def format_json():
    try:
        data = request.get_json()
        json_input = data.get('json_input', '')
        action = data.get('action', 'format')
        
        if action == 'format':
            # Parse and format JSON
            parsed_json = json.loads(json_input)
            formatted_json = json.dumps(parsed_json, indent=2, ensure_ascii=False)
            return jsonify({
                'success': True,
                'formatted_json': formatted_json,
                'message': 'JSON formatted successfully'
            })
        
        elif action == 'fix_syntax':
            # Try to fix common JSON syntax issues
            try:
                parsed_json = json.loads(json_input)
                formatted_json = json.dumps(parsed_json, indent=2, ensure_ascii=False)
                return jsonify({
                    'success': True,
                    'formatted_json': formatted_json,
                    'message': 'JSON syntax fixed successfully'
                })
            except json.JSONDecodeError as e:
                # Try to fix common issues
                fixed_json = fix_json_syntax(json_input)
                try:
                    parsed_json = json.loads(fixed_json)
                    formatted_json = json.dumps(parsed_json, indent=2, ensure_ascii=False)
                    return jsonify({
                        'success': True,
                        'formatted_json': formatted_json,
                        'message': 'JSON syntax fixed successfully'
                    })
                except json.JSONDecodeError:
                    return jsonify({
                        'success': False,
                        'message': f'Unable to fix JSON syntax: {str(e)}'
                    })
        
    except json.JSONDecodeError as e:
        return jsonify({
            'success': False,
            'message': f'Invalid JSON: {str(e)}'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error: {str(e)}'
        })

@json_viewer_bp.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        if file and file.filename.lower().endswith('.json'):
            content = file.read().decode('utf-8')
            parsed_json = json.loads(content)
            formatted_json = json.dumps(parsed_json, indent=2, ensure_ascii=False)
            
            return jsonify({
                'success': True,
                'formatted_json': formatted_json,
                'filename': file.filename,
                'message': 'File uploaded and formatted successfully'
            })
        else:
            return jsonify({'success': False, 'message': 'Please upload a valid JSON file'})
            
    except json.JSONDecodeError as e:
        return jsonify({
            'success': False,
            'message': f'Invalid JSON file: {str(e)}'
        })
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing file: {str(e)}'
        })

@json_viewer_bp.route('/download', methods=['POST'])
def download_json():
    try:
        data = request.get_json()
        json_content = data.get('json_content', '')
        filename = data.get('filename', 'formatted.json')
        
        # Create temporary file
        temp_file = tempfile.NamedTemporaryFile(delete=False, suffix='.json', mode='w', encoding='utf-8')
        temp_file.write(json_content)
        temp_file.close()
        
        return send_file(
            temp_file.name,
            as_attachment=True,
            download_name=filename,
            mimetype='application/json'
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error creating download: {str(e)}'
        })

def fix_json_syntax(json_string):
    """Attempt to fix common JSON syntax issues"""
    fixed = json_string.strip()
    
    # Add missing quotes around keys
    import re
    # Pattern to match unquoted keys
    pattern = r'(\s*)(\w+)(\s*):'
    fixed = re.sub(pattern, r'\1"\2"\3:', fixed)
    
    # Replace single quotes with double quotes
    fixed = fixed.replace("'", '"')
    
    # Fix trailing commas
    fixed = re.sub(r',\s*}', '}', fixed)
    fixed = re.sub(r',\s*]', ']', fixed)
    
    return fixed









    