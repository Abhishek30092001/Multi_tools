from flask import Blueprint, render_template, request, jsonify, send_file
import os
import tempfile
from datetime import datetime
from io import BytesIO
import pythoncom
import win32com.client
import time

# Create blueprint
word_to_pdf_bp = Blueprint('word_to_pdf', __name__, 
                          template_folder='templates',
                          static_folder='static',
                          url_prefix='/word-to-pdf')

def init_word_to_pdf(app):
    app.register_blueprint(word_to_pdf_bp)

@word_to_pdf_bp.route('/')
def index():
    return render_template('modules/word_to_pdf.html')

@word_to_pdf_bp.route('/convert', methods=['POST'])
def convert_word_to_pdf():
    temp_word_path = None
    temp_pdf_path = None
    word = None
    doc = None
    
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check if file is a Word document
        allowed_extensions = ['.doc', '.docx', '.docm', '.dot', '.dotx']
        file_ext = os.path.splitext(file.filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return jsonify({
                'success': False, 
                'message': f'Please upload a valid Word document. Supported formats: {", ".join(allowed_extensions)}'
            })
        
        # Create temporary files
        temp_word_path = tempfile.NamedTemporaryFile(delete=False, suffix=file_ext).name
        file.save(temp_word_path)
        
        temp_pdf_path = tempfile.NamedTemporaryFile(delete=False, suffix='.pdf').name
        
        # Initialize COM for Word application
        pythoncom.CoInitialize()
        
        # Convert using Word application
        word = win32com.client.Dispatch("Word.Application")
        word.Visible = False
        word.DisplayAlerts = False  # Suppress alerts
        
        # Open the document
        doc = word.Documents.Open(temp_word_path)
        
        # Export as PDF with comprehensive settings
        doc.ExportAsFixedFormat(
            OutputFileName=temp_pdf_path,
            ExportFormat=17,  # wdExportFormatPDF = 17
            OpenAfterExport=False,
            OptimizeFor=0,    # wdExportOptimizeForPrint = 0
            CreateBookmarks=1, # wdExportCreateHeadingBookmarks = 1
            DocStructureTags=True,
            BitmapMissingFonts=True,
            UseISO19005_1=True  # PDF/A compliance
        )
        
        doc.Close()
        word.Quit()
        pythoncom.CoUninitialize()
        
        # Wait a moment for file to be released
        time.sleep(1)
        
        # Read the PDF file
        with open(temp_pdf_path, 'rb') as pdf_file:
            pdf_data = pdf_file.read()
        
        # Verify PDF file
        if len(pdf_data) == 0:
            raise Exception("Generated PDF file is empty")
        
        if not pdf_data.startswith(b'%PDF'):
            raise Exception("Generated file is not a valid PDF")
        
        # Generate filename
        original_name = os.path.splitext(file.filename)[0]
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        pdf_filename = f'{original_name}_{timestamp}.pdf'
        
        return jsonify({
            'success': True,
            'pdf_data': pdf_data.hex(),  # Send as hex for JSON
            'filename': pdf_filename,
            'message': 'Conversion successful'
        })
            
    except Exception as e:
        # Clean up in case of error
        try:
            if doc:
                doc.Close()
            if word:
                word.Quit()
            pythoncom.CoUninitialize()
        except:
            pass
            
        # Clean up temporary files
        try:
            if temp_word_path and os.path.exists(temp_word_path):
                os.unlink(temp_word_path)
            if temp_pdf_path and os.path.exists(temp_pdf_path):
                os.unlink(temp_pdf_path)
        except:
            pass
            
        return jsonify({
            'success': False,
            'message': f'Conversion failed: {str(e)}'
        })

@word_to_pdf_bp.route('/download', methods=['POST'])
def download_pdf():
    try:
        data = request.get_json()
        pdf_hex = data.get('pdf_data', '')
        filename = data.get('filename', 'converted.pdf')
        
        if not pdf_hex:
            return jsonify({'success': False, 'message': 'No PDF data provided'})
        
        # Convert hex back to bytes
        pdf_data = bytes.fromhex(pdf_hex)
        
        return send_file(
            BytesIO(pdf_data),
            as_attachment=True,
            download_name=filename,
            mimetype='application/pdf'
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Download failed: {str(e)}'
        })

@word_to_pdf_bp.route('/upload', methods=['POST'])
def upload_file():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check file type
        allowed_extensions = ['.doc', '.docx', '.docm', '.dot', '.dotx']
        file_ext = os.path.splitext(file.filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return jsonify({
                'success': False, 
                'message': f'Please upload a valid Word document. Supported formats: {", ".join(allowed_extensions)}'
            })
        
        # Get file info
        file_data = file.read()
        file_size = len(file_data)
        
        # Check file size (limit to 50MB)
        max_size = 50 * 1024 * 1024  # 50MB
        if file_size > max_size:
            return jsonify({
                'success': False,
                'message': f'File size too large. Maximum size is 50MB. Your file is {file_size/(1024*1024):.1f}MB.'
            })
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'size': file_size,
            'message': 'File ready for conversion'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing file: {str(e)}'
        })