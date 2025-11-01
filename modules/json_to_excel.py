from flask import Blueprint, render_template, request, jsonify, send_file
import json
import pandas as pd
import tempfile
import os
from io import BytesIO
from datetime import datetime

# Create blueprint
json_excel_bp = Blueprint('json_to_excel', __name__, 
                         template_folder='templates',
                         static_folder='static',
                         url_prefix='/json-to-excel')

def init_json_excel(app):
    app.register_blueprint(json_excel_bp)

@json_excel_bp.route('/')
def index():
    return render_template('modules/json_to_excel.html')

@json_excel_bp.route('/convert', methods=['POST'])
def convert_json_to_excel():
    try:
        data = request.get_json()
        json_input = data.get('json_input', '')
        
        if not json_input:
            return jsonify({
                'success': False,
                'message': 'No JSON data provided'
            })
        
        # Parse JSON
        try:
            json_data = json.loads(json_input)
        except json.JSONDecodeError as e:
            return jsonify({
                'success': False,
                'message': f'Invalid JSON: {str(e)}'
            })
        
        # Convert JSON to DataFrame
        df = flatten_json_to_dataframe(json_data)
        
        # Create Excel file in memory
        output = BytesIO()
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            df.to_excel(writer, index=False, sheet_name='Data')
        
        output.seek(0)
        
        # Generate filename with timestamp
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        filename = f'converted_data_{timestamp}.xlsx'
        
        return send_file(
            output,
            as_attachment=True,
            download_name=filename,
            mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Conversion error: {str(e)}'
        })

@json_excel_bp.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        if file and (file.filename.lower().endswith('.json') or 
                     file.content_type == 'application/json'):
            content = file.read().decode('utf-8')
            
            # Validate JSON
            try:
                json_data = json.loads(content)
                sample_data = get_json_sample(json_data)
                
                return jsonify({
                    'success': True,
                    'json_input': content,
                    'sample_data': sample_data,
                    'filename': file.filename,
                    'message': 'File uploaded successfully'
                })
            except json.JSONDecodeError as e:
                return jsonify({
                    'success': False,
                    'message': f'Invalid JSON file: {str(e)}'
                })
        else:
            return jsonify({'success': False, 'message': 'Please upload a valid JSON file'})
            
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing file: {str(e)}'
        })

@json_excel_bp.route('/preview', methods=['POST'])
def preview_data():
    try:
        data = request.get_json()
        json_input = data.get('json_input', '')
        
        if not json_input:
            return jsonify({'success': False, 'message': 'No JSON data provided'})
        
        # Parse JSON
        json_data = json.loads(json_input)
        
        # Get preview data
        preview_info = get_json_preview(json_data)
        
        return jsonify({
            'success': True,
            'preview': preview_info
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Preview error: {str(e)}'
        })

def flatten_json_to_dataframe(data):
    """Convert JSON data to flattened DataFrame"""
    if isinstance(data, list):
        # If it's a list of objects
        if all(isinstance(item, dict) for item in data):
            return pd.DataFrame(data)
        else:
            # If it's a simple list, convert to DataFrame with one column
            return pd.DataFrame({'data': data})
    elif isinstance(data, dict):
        # If it's a single object
        return pd.DataFrame([data])
    else:
        # If it's a simple value
        return pd.DataFrame({'value': [data]})

def get_json_sample(data, max_rows=5):
    """Get sample data for preview"""
    if isinstance(data, list):
        return data[:max_rows]
    elif isinstance(data, dict):
        return [data]
    else:
        return [{'value': data}]

def get_json_preview(data):
    """Get preview information about JSON data"""
    preview = {
        'type': type(data).__name__,
        'size': len(data) if isinstance(data, (list, dict)) else 1,
        'sample_rows': []
    }
    
    if isinstance(data, list):
        preview['sample_rows'] = data[:3]  # First 3 rows for preview
        if data and isinstance(data[0], dict):
            preview['columns'] = list(data[0].keys())
        else:
            preview['columns'] = ['data']
    elif isinstance(data, dict):
        preview['sample_rows'] = [data]
        preview['columns'] = list(data.keys())
    else:
        preview['sample_rows'] = [{'value': data}]
        preview['columns'] = ['value']
    
    return preview