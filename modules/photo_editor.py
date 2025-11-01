from flask import Blueprint, render_template, request, jsonify, send_file
import os
import tempfile
from datetime import datetime
from io import BytesIO
import base64
from PIL import Image, ImageEnhance, ImageFilter, ImageOps
import numpy as np

# Create blueprint
photo_editor_bp = Blueprint('photo_editor', __name__, 
                           template_folder='templates',
                           static_folder='static',
                           url_prefix='/photo-editor')

def init_photo_editor(app):
    app.register_blueprint(photo_editor_bp)

@photo_editor_bp.route('/')
def index():
    return render_template('modules/photo_editor.html')

@photo_editor_bp.route('/upload', methods=['POST'])
def upload_image():
    try:
        if 'file' not in request.files:
            return jsonify({'success': False, 'message': 'No file uploaded'})
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'success': False, 'message': 'No file selected'})
        
        # Check if file is an image
        allowed_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp']
        file_ext = os.path.splitext(file.filename.lower())[1]
        
        if file_ext not in allowed_extensions:
            return jsonify({
                'success': False, 
                'message': f'Please upload a valid image. Supported formats: {", ".join(allowed_extensions)}'
            })
        
        # Read and process image
        image_data = file.read()
        image = Image.open(BytesIO(image_data))
        
        # Convert to RGB if necessary
        if image.mode != 'RGB':
            image = image.convert('RGB')
        
        # Create preview
        preview_image = image.copy()
        preview_image.thumbnail((800, 800))
        
        buffered = BytesIO()
        preview_image.save(buffered, format="JPEG", quality=85)
        preview_data = base64.b64encode(buffered.getvalue()).decode()
        
        # Store original image data
        original_buffered = BytesIO()
        image.save(original_buffered, format="JPEG", quality=95)
        original_data = base64.b64encode(original_buffered.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'preview': preview_data,
            'original_data': original_data,
            'dimensions': f'{image.width} x {image.height}',
            'message': 'Image uploaded successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error processing image: {str(e)}'
        })

@photo_editor_bp.route('/apply-filter', methods=['POST'])
def apply_filter():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        filter_type = data.get('filter_type', '')
        intensity = data.get('intensity', 1.0)
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        image = Image.open(BytesIO(image_bytes))
        
        # Apply filters
        processed_image = apply_image_filter(image, filter_type, intensity)
        
        # Convert back to base64
        buffered = BytesIO()
        processed_image.save(buffered, format="JPEG", quality=95)
        processed_data = base64.b64encode(buffered.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'processed_data': processed_data,
            'message': f'Filter {filter_type} applied successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error applying filter: {str(e)}'
        })

@photo_editor_bp.route('/adjust', methods=['POST'])
def adjust_image():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        adjustments = data.get('adjustments', {})
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        image = Image.open(BytesIO(image_bytes))
        
        # Apply adjustments
        processed_image = apply_image_adjustments(image, adjustments)
        
        # Convert back to base64
        buffered = BytesIO()
        processed_image.save(buffered, format="JPEG", quality=95)
        processed_data = base64.b64encode(buffered.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'processed_data': processed_data,
            'message': 'Adjustments applied successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error applying adjustments: {str(e)}'
        })

@photo_editor_bp.route('/download', methods=['POST'])
def download_image():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        filename = data.get('filename', 'edited_photo.jpg')
        format_type = data.get('format', 'JPEG')
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        
        # Generate filename with timestamp
        original_name = os.path.splitext(filename)[0]
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        download_filename = f'{original_name}_edited_{timestamp}.{format_type.lower()}'
        
        return send_file(
            BytesIO(image_bytes),
            as_attachment=True,
            download_name=download_filename,
            mimetype=f'image/{format_type.lower()}'
        )
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Download failed: {str(e)}'
        })

@photo_editor_bp.route('/crop', methods=['POST'])
def crop_image():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        crop_data = data.get('crop_data', {})
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        image = Image.open(BytesIO(image_bytes))
        
        # Apply crop
        left = crop_data.get('left', 0)
        top = crop_data.get('top', 0)
        width = crop_data.get('width', image.width)
        height = crop_data.get('height', image.height)
        
        # Ensure crop values are within image bounds
        left = max(0, min(left, image.width - 1))
        top = max(0, min(top, image.height - 1))
        width = max(1, min(width, image.width - left))
        height = max(1, min(height, image.height - top))
        
        cropped_image = image.crop((left, top, left + width, top + height))
        
        # Convert back to base64
        buffered = BytesIO()
        cropped_image.save(buffered, format="JPEG", quality=95)
        processed_data = base64.b64encode(buffered.getvalue()).decode()
        
        return jsonify({
            'success': True,
            'processed_data': processed_data,
            'message': 'Image cropped successfully'
        })
        
    except Exception as e:
        return jsonify({
            'success': False,
            'message': f'Error cropping image: {str(e)}'
        })

def apply_image_filter(image, filter_type, intensity=1.0):
    """Apply various filters to the image"""
    if filter_type == 'grayscale':
        return ImageOps.grayscale(image)
    
    elif filter_type == 'sepia':
        # Convert to sepia
        sepia = image.convert('RGB')
        width, height = sepia.size
        pixels = sepia.load()
        
        for py in range(height):
            for px in range(width):
                r, g, b = sepia.getpixel((px, py))
                
                tr = int(0.393 * r + 0.769 * g + 0.189 * b)
                tg = int(0.349 * r + 0.686 * g + 0.168 * b)
                tb = int(0.272 * r + 0.534 * g + 0.131 * b)
                
                pixels[px, py] = (min(255, tr), min(255, tg), min(255, tb))
        
        return sepia
    
    elif filter_type == 'blur':
        return image.filter(ImageFilter.GaussianBlur(radius=intensity))
    
    elif filter_type == 'sharpen':
        return image.filter(ImageFilter.SHARPEN)
    
    elif filter_type == 'edge_enhance':
        return image.filter(ImageFilter.EDGE_ENHANCE)
    
    elif filter_type == 'emboss':
        return image.filter(ImageFilter.EMBOSS)
    
    elif filter_type == 'contour':
        return image.filter(ImageFilter.CONTOUR)
    
    elif filter_type == 'vintage':
        # Vintage filter - reduce saturation and add warm tone
        enhancer = ImageEnhance.Color(image)
        vintage = enhancer.enhance(0.7)
        enhancer = ImageEnhance.Contrast(vintage)
        return enhancer.enhance(1.1)
    
    elif filter_type == 'clarity':
        # Enhance clarity
        enhancer = ImageEnhance.Sharpness(image)
        return enhancer.enhance(intensity)
    
    else:
        return image

def apply_image_adjustments(image, adjustments):
    """Apply various image adjustments"""
    processed_image = image.copy()
    
    # Brightness
    if 'brightness' in adjustments:
        enhancer = ImageEnhance.Brightness(processed_image)
        processed_image = enhancer.enhance(adjustments['brightness'])
    
    # Contrast
    if 'contrast' in adjustments:
        enhancer = ImageEnhance.Contrast(processed_image)
        processed_image = enhancer.enhance(adjustments['contrast'])
    
    # Saturation
    if 'saturation' in adjustments:
        enhancer = ImageEnhance.Color(processed_image)
        processed_image = enhancer.enhance(adjustments['saturation'])
    
    # Sharpness
    if 'sharpness' in adjustments:
        enhancer = ImageEnhance.Sharpness(processed_image)
        processed_image = enhancer.enhance(adjustments['sharpness'])
    
    # Rotation
    if 'rotation' in adjustments:
        processed_image = processed_image.rotate(adjustments['rotation'], expand=True)
    
    # Flip
    if adjustments.get('flip_horizontal', False):
        processed_image = processed_image.transpose(Image.FLIP_LEFT_RIGHT)
    
    if adjustments.get('flip_vertical', False):
        processed_image = processed_image.transpose(Image.FLIP_TOP_BOTTOM)
    
    return processed_image