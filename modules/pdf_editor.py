from flask import Blueprint, render_template, request, jsonify, send_file
import os
import tempfile
from datetime import datetime
from io import BytesIO
import base64
import PyPDF2
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from PIL import Image
import json

# Create blueprint
pdf_editor_bp = Blueprint('pdf_editor', __name__, 
                         template_folder='templates',
                         static_folder='static',
                         url_prefix='/pdf-editor')

def init_pdf_editor(app):
    app.register_blueprint(pdf_editor_bp)

@pdf_editor_bp.route('/')
def index():
    return render_template('modules/pdf_editor.html')

@pdf_editor_bp.route('/upload', methods=['POST'])
def upload_pdf():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check if file is a PDF
        if not file.filename.lower().endswith('.pdf'):
            return jsonify({'success': False, 'message': 'Please upload a valid PDF file'})
        
        # Read PDF file
        pdf_data = file.read()
        
        # Get PDF information using PyPDF2 (more reliable)
        try:
            pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_data))
            page_count = len(pdf_reader.pages)
            
            # Generate preview images using a fallback method
            previews = generate_pdf_previews(pdf_data, page_count)
            
        except Exception as e:
            return jsonify({
                'success': False, 
                'message': f'Error reading PDF: {str(e)}. The PDF might be corrupted or encrypted.'
            })
        
        # Store original PDF data
        original_data = base64.b64encode(pdf_data).decode()
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'page_count': page_count,
            'previews': previews,
            'original_data': original_data,
            'message': f'PDF uploaded successfully with {page_count} pages'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing PDF: {str(e)}'
        })

def generate_pdf_previews(pdf_data, page_count):
    """Generate preview images for PDF pages with fallback methods"""
    previews = []
    
    try:
        # Try using PyMuPDF (fitz) if available
        import fitz
        pdf_document = fitz.open(stream=pdf_data, filetype="pdf")
        for page_num in range(min(page_count, 10)):  # Limit to first 10 pages for performance
            page = pdf_document.load_page(page_num)
            pix = page.get_pixmap(matrix=fitz.Matrix(1.0, 1.0))  # Lower resolution for speed
            img_data = pix.tobytes("png")
            preview_base64 = base64.b64encode(img_data).decode()
            previews.append(preview_base64)
        pdf_document.close()
        
    except ImportError:
        # Fallback: Use PyPDF2 + reportlab to generate simple page representations
        pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_data))
        for page_num in range(min(page_count, 10)):
            # Create a simple placeholder image
            previews.append(generate_placeholder_preview(page_num + 1, page_count))
    
    except Exception:
        # Final fallback: Use placeholder images
        for page_num in range(min(page_count, 10)):
            previews.append(generate_placeholder_preview(page_num + 1, page_count))
    
    return previews

def generate_placeholder_preview(page_num, total_pages):
    """Generate a placeholder image when PDF preview is not available"""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []
    
    # Add title
    title = Paragraph(f"PDF Page {page_num} of {total_pages}", styles['Title'])
    story.append(title)
    story.append(Spacer(1, 20))
    
    # Add content
    content = Paragraph("PDF preview not available. You can still edit and download the PDF.", styles['Normal'])
    story.append(content)
    
    doc.build(story)
    
    # Convert to image (simplified - in production, you'd use proper conversion)
    img_data = base64.b64encode(buffer.getvalue()).decode()
    return img_data

@pdf_editor_bp.route('/extract-text', methods=['POST'])
def extract_text():
    try:
        data = request.get_json()
        pdf_data = data.get('pdf_data', '')
        page_number = data.get('page_number', 0)
        
        if not pdf_data:
            return jsonify({'success': False, 'message': 'No PDF data provided'})
        
        # Convert base64 back to PDF
        pdf_bytes = base64.b64decode(pdf_data)
        
        # Extract text using PyPDF2
        pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_bytes))
        
        if page_number < len(pdf_reader.pages):
            page = pdf_reader.pages[page_number]
            text = page.extract_text()
        else:
            text = ""
        
        return jsonify({
            'success': True,
            'text': text,
            'message': 'Text extracted successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error extracting text: {str(e)}'
        })

@pdf_editor_bp.route('/add-text', methods=['POST'])
def add_text():
    try:
        data = request.get_json()
        pdf_data = data.get('pdf_data', '')
        page_number = data.get('page_number', 0)
        text_content = data.get('text', '')
        x_position = data.get('x', 100)
        y_position = data.get('y', 100)
        font_size = data.get('font_size', 12)
        
        if not pdf_data or not text_content:
            return jsonify({'success': False, 'message': 'No PDF data or text provided'})
        
        # Convert base64 back to PDF
        pdf_bytes = base64.b64decode(pdf_data)
        
        # Use PyPDF2 for basic text addition (simplified version)
        pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_bytes))
        pdf_writer = PyPDF2.PdfWriter()
        
        # Copy all pages
        for i, page in enumerate(pdf_reader.pages):
            if i == page_number:
                # For the target page, we'll create a new page with added text
                # This is a simplified version - in production, use reportlab for proper text addition
                packet = BytesIO()
                can = canvas.Canvas(packet, pagesize=letter)
                can.setFont("Helvetica", font_size)
                can.drawString(x_position, y_position, text_content)
                can.save()
                
                # Move to the beginning of the StringIO buffer
                packet.seek(0)
                new_pdf = PyPDF2.PdfReader(packet)
                
                # Merge the original page with the new content
                page.merge_page(new_pdf.pages[0])
            
            pdf_writer.add_page(page)
        
        # Save modified PDF
        output_buffer = BytesIO()
        pdf_writer.write(output_buffer)
        modified_data = base64.b64encode(output_buffer.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'modified_data': modified_data,
            'message': 'Text added successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error adding text: {str(e)}'
        })

@pdf_editor_bp.route('/merge', methods=['POST'])
def merge_pdfs():
    try:
        files = request.files.getlist('files')
        if not files:
            return jsonify({'success': False, 'message': 'No files uploaded'})
        
        merger = PyPDF2.PdfMerger()
        valid_files = 0
        
        for file in files:
            if file and file.filename.lower().endswith('.pdf'):
                try:
                    merger.append(file)
                    valid_files += 1
                except Exception as e:
                    continue  # Skip invalid PDFs
        
        if valid_files == 0:
            return jsonify({'success': False, 'message': 'No valid PDF files found'})
        
        # Create merged PDF
        output_buffer = BytesIO()
        merger.write(output_buffer)
        merger.close()
        
        merged_data = base64.b64encode(output_buffer.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'merged_data': merged_data,
            'message': f'{valid_files} PDFs merged successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error merging PDFs: {str(e)}'
        })

@pdf_editor_bp.route('/split', methods=['POST'])
def split_pdf():
    try:
        data = request.get_json()
        pdf_data = data.get('pdf_data', '')
        pages_to_split = data.get('pages', [])
        
        if not pdf_data:
            return jsonify({'success': False, 'message': 'No PDF data provided'})
        
        # Convert base64 back to PDF
        pdf_bytes = base64.b64decode(pdf_data)
        pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_bytes))
        
        split_pdfs = []
        
        for page_range in pages_to_split:
            pdf_writer = PyPDF2.PdfWriter()
            
            if '-' in page_range:
                # Range of pages (e.g., "1-3")
                try:
                    start, end = map(int, page_range.split('-'))
                    for page_num in range(start-1, end):
                        if page_num < len(pdf_reader.pages):
                            pdf_writer.add_page(pdf_reader.pages[page_num])
                except ValueError:
                    continue
            else:
                # Single page
                try:
                    page_num = int(page_range) - 1
                    if page_num < len(pdf_reader.pages):
                        pdf_writer.add_page(pdf_reader.pages[page_num])
                except ValueError:
                    continue
            
            # Save split PDF
            output_buffer = BytesIO()
            pdf_writer.write(output_buffer)
            split_data = base64.b64encode(output_buffer.getvalue()).decode()
            split_pdfs.append({
                'range': page_range,
                'data': split_data
            })
        
        return jsonify({
            'success': True,
            'split_pdfs': split_pdfs,
            'message': f'PDF split into {len(split_pdfs)} parts'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error splitting PDF: {str(e)}'
        })

@pdf_editor_bp.route('/convert-to-image', methods=['POST'])
def convert_to_image():
    try:
        data = request.get_json()
        pdf_data = data.get('pdf_data', '')
        page_number = data.get('page_number', 0)
        
        if not pdf_data:
            return jsonify({'success': False, 'message': 'No PDF data provided'})
        
        # Convert base64 back to PDF
        pdf_bytes = base64.b64decode(pdf_data)
        
        try:
            # Try using PyMuPDF for better image conversion
            import fitz
            pdf_document = fitz.open(stream=pdf_bytes, filetype="pdf")
            
            if page_number < len(pdf_document):
                page = pdf_document.load_page(page_number)
                pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5))
                img_data = pix.tobytes("png")
                img_base64 = base64.b64encode(img_data).decode()
            else:
                return jsonify({'success': False, 'message': 'Invalid page number'})
            
            pdf_document.close()
            
        except ImportError:
            # Fallback: Generate a simple image
            img_base64 = generate_simple_page_image(page_number + 1)
        
        return jsonify({
            'success': True,
            'image_data': img_base64,
            'message': 'PDF page converted to image successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error converting PDF to image: {str(e)}'
        })

def generate_simple_page_image(page_number):
    """Generate a simple placeholder image when conversion fails"""
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)
    styles = getSampleStyleSheet()
    story = []
    
    title = Paragraph(f"Page {page_number}", styles['Title'])
    story.append(title)
    story.append(Spacer(1, 20))
    
    content = Paragraph("Image conversion not available", styles['Normal'])
    story.append(content)
    
    doc.build(story)
    return base64.b64encode(buffer.getvalue()).decode()

@pdf_editor_bp.route('/download', methods=['POST'])
def download_pdf():
    try:
        data = request.get_json()
        pdf_data = data.get('pdf_data', '')
        filename = data.get('filename', 'edited_document.pdf')
        
        if not pdf_data:
            return jsonify({'success': False, 'message': 'No PDF data provided'})
        
        # Convert base64 back to PDF
        pdf_bytes = base64.b64decode(pdf_data)
        
        # Generate filename with timestamp
        original_name = os.path.splitext(filename)[0]
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        download_filename = f'{original_name}_edited_{timestamp}.pdf'
        
        return send_file(
            BytesIO(pdf_bytes),
            as_attachment=True,
            download_name=download_filename,
            mimetype='application/pdf'
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Download failed: {str(e)}'
        })

@pdf_editor_bp.route('/get-page-info', methods=['POST'])
def get_page_info():
    try:
        data = request.get_json()
        pdf_data = data.get('pdf_data', '')
        
        if not pdf_data:
            return jsonify({'success': False, 'message': 'No PDF data provided'})
        
        # Convert base64 back to PDF
        pdf_bytes = base64.b64decode(pdf_data)
        pdf_reader = PyPDF2.PdfReader(BytesIO(pdf_bytes))
        
        page_info = []
        for page_num in range(len(pdf_reader.pages)):
            page = pdf_reader.pages[page_num]
            page_info.append({
                'page_number': page_num + 1,
                'width': 612,  # Default letter size
                'height': 792   # Default letter size
            })
        
        return jsonify({
            'success': True,
            'page_info': page_info,
            'message': 'Page information retrieved successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error getting page info: {str(e)}'
        })




# import os
# import base64
# from flask import Blueprint, render_template, request, flash, send_file, current_app, jsonify
# from flask_login import login_required, current_user
# import fitz  # PyMuPDF
# from werkzeug.utils import secure_filename
# import tempfile
# import json
# import io

# def init_pdf_editor(app):
#     pdf_editor_bp = Blueprint('pdf_editor', __name__, 
#                              template_folder='templates',
#                              static_folder='static',
#                              url_prefix='/pdf-editor')
    
#     ALLOWED_EXTENSIONS = {'pdf'}
#     UPLOAD_FOLDER = 'instance/uploads/pdf_editor'
    
#     # Ensure upload directory exists
#     os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    
#     def allowed_file(filename):
#         return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS
    
#     @pdf_editor_bp.route('/')
#     @login_required
#     def index():
#         return render_template('pdf_editor.html')
    
#     @pdf_editor_bp.route('/upload', methods=['POST'])
#     @login_required
#     def upload_pdf():
#         try:
#             if 'pdf_file' not in request.files:
#                 return jsonify({'success': False, 'error': 'No file selected'})
            
#             file = request.files['pdf_file']
#             if file.filename == '':
#                 return jsonify({'success': False, 'error': 'No file selected'})
            
#             if file and allowed_file(file.filename):
#                 # Create user directory if it doesn't exist
#                 user_dir = os.path.join(UPLOAD_FOLDER, str(current_user.id))
#                 os.makedirs(user_dir, exist_ok=True)
                
#                 filename = secure_filename(file.filename)
#                 filepath = os.path.join(user_dir, filename)
#                 file.save(filepath)
                
#                 # Extract PDF content and generate preview images
#                 pdf_data = extract_pdf_content(filepath)
                
#                 # Clean up uploaded file
#                 os.remove(filepath)
                
#                 return jsonify({
#                     'success': True,
#                     'filename': filename,
#                     'pages': pdf_data['pages'],
#                     'total_pages': pdf_data['total_pages'],
#                     'page_images': pdf_data['page_images']
#                 })
#             else:
#                 return jsonify({'success': False, 'error': 'Please upload a valid PDF file'})
                
#         except Exception as e:
#             current_app.logger.error(f'PDF upload error: {str(e)}')
#             return jsonify({'success': False, 'error': f'Error processing PDF: {str(e)}'})
    
#     @pdf_editor_bp.route('/save', methods=['POST'])
#     @login_required
#     def save_pdf():
#         try:
#             data = request.get_json()
#             if not data:
#                 return jsonify({'success': False, 'error': 'No data received'})
                
#             pages_data = data.get('pages', [])
#             filename = data.get('filename', 'edited_document.pdf')
            
#             # Create edited PDF
#             pdf_bytes = create_edited_pdf(pages_data)
            
#             # Save to temporary file
#             temp_dir = tempfile.gettempdir()
#             output_path = os.path.join(temp_dir, secure_filename(filename))
            
#             with open(output_path, 'wb') as f:
#                 f.write(pdf_bytes)
            
#             return jsonify({
#                 'success': True,
#                 'download_url': f'/pdf-editor/download/{filename}',
#                 'filename': filename
#             })
            
#         except Exception as e:
#             current_app.logger.error(f'PDF save error: {str(e)}')
#             return jsonify({'success': False, 'error': str(e)})
    
#     @pdf_editor_bp.route('/download/<filename>')
#     @login_required
#     def download_pdf(filename):
#         try:
#             temp_dir = tempfile.gettempdir()
#             file_path = os.path.join(temp_dir, secure_filename(filename))
            
#             if os.path.exists(file_path):
#                 response = send_file(
#                     file_path,
#                     as_attachment=True,
#                     download_name=filename,
#                     mimetype='application/pdf'
#                 )
                
#                 # Clean up temp file after download
#                 @response.call_on_close
#                 def cleanup():
#                     try:
#                         if os.path.exists(file_path):
#                             os.remove(file_path)
#                     except:
#                         pass
                
#                 return response
#             else:
#                 flash('File not found', 'error')
#                 return jsonify({'success': False, 'error': 'File not found'})
                
#         except Exception as e:
#             current_app.logger.error(f'PDF download error: {str(e)}')
#             flash(f'Download error: {str(e)}', 'error')
#             return jsonify({'success': False, 'error': str(e)})
    
#     def extract_pdf_content(filepath):
#         """Extract text and generate preview images from PDF"""
#         try:
#             doc = fitz.open(filepath)
#             pages_data = []
#             page_images = []
            
#             for page_num in range(len(doc)):
#                 page = doc[page_num]
                
#                 # Generate preview image with better quality
#                 mat = fitz.Matrix(2.0, 2.0)  # Higher resolution
#                 pix = page.get_pixmap(matrix=mat)
#                 img_data = pix.tobytes("png")
#                 img_base64 = base64.b64encode(img_data).decode('utf-8')
#                 page_images.append(f"data:image/png;base64,{img_base64}")
                
#                 # Get text blocks with positions
#                 text_blocks = []
#                 try:
#                     blocks = page.get_text("dict")
                    
#                     for block in blocks.get("blocks", []):
#                         if "lines" in block:  # Text block
#                             for line in block["lines"]:
#                                 for span in line["spans"]:
#                                     if span['text'].strip():  # Only non-empty text
#                                         text_blocks.append({
#                                             'text': span['text'],
#                                             'x': span['bbox'][0],
#                                             'y': span['bbox'][1],
#                                             'width': span['bbox'][2] - span['bbox'][0],
#                                             'height': span['bbox'][3] - span['bbox'][1],
#                                             'size': span['size'],
#                                             'font': span['font'],
#                                             'color': span.get('color', 0),
#                                             'flags': span.get('flags', 0)
#                                         })
#                 except Exception as e:
#                     current_app.logger.warning(f"Text extraction warning on page {page_num}: {e}")
                
#                 pages_data.append({
#                     'page_number': page_num + 1,
#                     'text_blocks': text_blocks,
#                     'width': page.rect.width,
#                     'height': page.rect.height
#                 })
            
#             doc.close()
            
#             return {
#                 'pages': pages_data,
#                 'total_pages': len(doc),
#                 'page_images': page_images
#             }
            
#         except Exception as e:
#             current_app.logger.error(f"PDF extraction error: {e}")
#             raise e
    
#     def create_edited_pdf(pages_data):
#         """Create a new PDF with edited text"""
#         try:
#             doc = fitz.open()
            
#             for page_data in pages_data:
#                 # Create a new page with the same dimensions
#                 page = doc.new_page(width=page_data['width'], height=page_data['height'])
                
#                 # Add edited text blocks
#                 for block in page_data.get('edited_blocks', []):
#                     if block.get('text', '').strip():  # Only add non-empty text
#                         try:
#                             # Use the original font properties
#                             page.insert_text(
#                                 point=(block['x'], block['y'] + block.get('size', 12)),
#                                 text=block['text'],
#                                 fontsize=block.get('size', 12),
#                                 color=block.get('color', 0),
#                                 fontflags=block.get('flags', 0)
#                             )
#                         except Exception as e:
#                             current_app.logger.warning(f"Text insertion warning: {e}")
#                             # Fallback
#                             page.insert_text(
#                                 point=(block['x'], block['y'] + 12),
#                                 text=block['text'],
#                                 fontsize=block.get('size', 12)
#                             )
            
#             pdf_bytes = doc.write()
#             doc.close()
            
#             return pdf_bytes
            
#         except Exception as e:
#             current_app.logger.error(f"PDF creation error: {e}")
#             raise e
    
#     app.register_blueprint(pdf_editor_bp)