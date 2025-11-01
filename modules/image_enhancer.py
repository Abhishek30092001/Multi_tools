from flask import Blueprint, render_template, request, jsonify, send_file
import os
import tempfile
from datetime import datetime
from io import BytesIO
import base64
from PIL import Image, ImageEnhance, ImageFilter
import cv2
import numpy as np
import torch
from torchvision import transforms
import requests
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create blueprint
image_enhancer_bp = Blueprint('image_enhancer', __name__, 
                             template_folder='templates',
                             static_folder='static',
                             url_prefix='/image-enhancer')

def init_image_enhancer(app):
    app.register_blueprint(image_enhancer_bp)

# AI Enhancement Modules
class AIImageEnhancer:
    def __init__(self):
        self.device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
        logger.info(f"Using device: {self.device}")
    
    def esrgan_enhance(self, image):
        """Enhanced Super-Resolution using ESRGAN techniques"""
        try:
            # Convert to numpy for processing
            img_array = np.array(image)
            
            # Multiple enhancement steps
            # 1. Noise reduction
            denoised = cv2.fastNlMeansDenoisingColored(img_array, None, 10, 10, 7, 21)
            
            # 2. Sharpening using unsharp mask
            gaussian = cv2.GaussianBlur(denoised, (0, 0), 2.0)
            sharpened = cv2.addWeighted(denoised, 1.5, gaussian, -0.5, 0)
            
            # 3. Contrast enhancement using CLAHE
            lab = cv2.cvtColor(sharpened, cv2.COLOR_RGB2LAB)
            lab_planes = list(cv2.split(lab))
            clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8))
            lab_planes[0] = clahe.apply(lab_planes[0])
            lab = cv2.merge(lab_planes)
            enhanced = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
            
            return Image.fromarray(enhanced)
            
        except Exception as e:
            logger.error(f"ESRGAN enhancement error: {e}")
            return image
    
    def face_enhancement(self, image):
        """Specialized face enhancement (simplified version)"""
        try:
            # Convert to numpy
            img_array = np.array(image)
            
            # Skin smoothing while preserving details
            smoothed = cv2.bilateralFilter(img_array, 9, 75, 75)
            
            # Enhance eyes and facial features
            # Create a mask for sharpening important features
            gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            edges = cv2.Canny(gray, 50, 150)
            
            # Apply selective sharpening to edges (facial features)
            kernel = np.array([[-1,-1,-1], [-1,9,-1], [-1,-1,-1]])
            sharpened = cv2.filter2D(img_array, -1, kernel)
            
            # Blend original and sharpened based on edges
            alpha = 0.3
            beta = 1 - alpha
            blended = cv2.addWeighted(smoothed, beta, sharpened, alpha, 0)
            
            # Color correction for skin tones
            hsv = cv2.cvtColor(blended, cv2.COLOR_RGB2HSV)
            hsv[:, :, 1] = cv2.multiply(hsv[:, :, 1], 1.1)  # Increase saturation
            hsv[:, :, 2] = cv2.multiply(hsv[:, :, 2], 1.05)  # Increase brightness
            color_corrected = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
            
            return Image.fromarray(color_corrected)
            
        except Exception as e:
            logger.error(f"Face enhancement error: {e}")
            return image
    
    def professional_upscale(self, image, scale_factor=2):
        """Professional upscaling with multiple techniques"""
        try:
            width, height = image.size
            new_width = int(width * scale_factor)
            new_height = int(height * scale_factor)
            
            # Use multiple resampling methods for better results
            if scale_factor <= 2:
                # LANCZOS for moderate upscaling
                upscaled = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            else:
                # BICUBIC for larger upscaling
                upscaled = image.resize((new_width, new_height), Image.Resampling.BICUBIC)
            
            # Post-processing for upscaled images
            # 1. Sharpening
            enhancer = ImageEnhance.Sharpness(upscaled)
            upscaled = enhancer.enhance(1.4)
            
            # 2. Mild noise reduction
            upscaled_array = np.array(upscaled)
            denoised = cv2.fastNlMeansDenoisingColored(upscaled_array, None, 5, 5, 7, 15)
            
            return Image.fromarray(denoised)
            
        except Exception as e:
            logger.error(f"Professional upscale error: {e}")
            return image

# Initialize AI enhancer
ai_enhancer = AIImageEnhancer()

@image_enhancer_bp.route('/')
def index():
    return render_template('modules/image_enhancer.html')

@image_enhancer_bp.route('/upload', methods=['POST'])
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
        
        # Check file size (max 20MB)
        file.seek(0, os.SEEK_END)
        file_length = file.tell()
        file.seek(0)
        
        if file_length > 20 * 1024 * 1024:  # 20MB
            return jsonify({
                'success': False,
                'message': 'File size too large. Maximum size is 20MB.'
            })
        
        # Read and process image
        image_data = file.read()
        image = Image.open(BytesIO(image_data))
        
        # Convert to RGB if necessary
        if image.mode in ('RGBA', 'P', 'LA'):
            image = image.convert('RGB')
        
        # Store original dimensions
        original_width, original_height = image.size
        
        # Create preview
        preview_image = image.copy()
        preview_image.thumbnail((800, 800), Image.Resampling.LANCZOS)
        
        buffered = BytesIO()
        preview_image.save(buffered, format="JPEG", quality=90)
        preview_data = base64.b64encode(buffered.getvalue()).decode()
        
        # Store original image data
        original_buffered = BytesIO()
        image.save(original_buffered, format="JPEG", quality=95)
        original_data = base64.b64encode(original_buffered.getvalue()).decode()
        
        # Analyze image for enhancement suggestions
        analysis = analyze_image_for_enhancement(image)
        
        return jsonify({
            'success': True,
            'filename': file.filename,
            'preview': preview_data,
            'original_data': original_data,
            'original_width': original_width,
            'original_height': original_height,
            'dimensions': f'{original_width} x {original_height}',
            'analysis': analysis,
            'message': 'Image uploaded successfully'
        })
        
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return jsonify({
            'success': False,
            'message': f'Error processing image: {str(e)}'
        })

@image_enhancer_bp.route('/enhance', methods=['POST'])
def enhance_image():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        enhancement_type = data.get('enhancement_type', 'quality')
        scale_factor = float(data.get('scale_factor', 2))
        strength = data.get('strength', 'medium')
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        image = Image.open(BytesIO(image_bytes))
        
        # Apply enhancement based on type and strength
        if enhancement_type == 'quality':
            enhanced_image = enhance_image_quality(image, strength)
        elif enhancement_type == 'upscale':
            enhanced_image = upscale_image(image, scale_factor, strength)
        elif enhancement_type == 'clarity':
            enhanced_image = enhance_clarity(image, strength)
        elif enhancement_type == 'sharpness':
            enhanced_image = enhance_sharpness(image, strength)
        elif enhancement_type == 'color':
            enhanced_image = enhance_colors(image, strength)
        elif enhancement_type == 'denoise':
            enhanced_image = reduce_noise(image, strength)
        elif enhancement_type == 'face':
            enhanced_image = enhance_faces(image, strength)
        elif enhancement_type == 'professional':
            enhanced_image = professional_enhancement(image, strength)
        else:
            enhanced_image = enhance_image_quality(image, strength)
        
        # Convert back to base64
        buffered = BytesIO()
        if enhanced_image.mode == 'RGBA':
            enhanced_image = enhanced_image.convert('RGB')
        enhanced_image.save(buffered, format="JPEG", quality=95)
        enhanced_data = base64.b64encode(buffered.getvalue()).decode()
        
        # Get enhanced dimensions
        enhanced_width, enhanced_height = enhanced_image.size
        
        return jsonify({
            'success': True,
            'enhanced_data': enhanced_data,
            'enhanced_width': enhanced_width,
            'enhanced_height': enhanced_height,
            'enhanced_dimensions': f'{enhanced_width} x {enhanced_height}',
            'scale_factor': f'{enhanced_width/image.size[0]:.1f}x',
            'message': f'Image enhanced successfully ({enhancement_type})'
        })
        
    except Exception as e:
        logger.error(f"Enhancement error: {e}")
        return jsonify({
            'success': False,
            'message': f'Error enhancing image: {str(e)}'
        })

@image_enhancer_bp.route('/batch_enhance', methods=['POST'])
def batch_enhance():
    """Apply multiple enhancements sequentially"""
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        enhancements = data.get('enhancements', ['quality', 'clarity', 'sharpness'])
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        current_image = Image.open(BytesIO(image_bytes))
        
        enhancement_history = []
        
        for enhancement in enhancements:
            if enhancement == 'quality':
                current_image = enhance_image_quality(current_image, 'high')
            elif enhancement == 'clarity':
                current_image = enhance_clarity(current_image, 'high')
            elif enhancement == 'sharpness':
                current_image = enhance_sharpness(current_image, 'high')
            elif enhancement == 'color':
                current_image = enhance_colors(current_image, 'high')
            elif enhancement == 'denoise':
                current_image = reduce_noise(current_image, 'high')
            elif enhancement == 'upscale':
                current_image = upscale_image(current_image, 2, 'high')
            
            enhancement_history.append(enhancement)
        
        # Convert back to base64
        buffered = BytesIO()
        if current_image.mode == 'RGBA':
            current_image = current_image.convert('RGB')
        current_image.save(buffered, format="JPEG", quality=95)
        enhanced_data = base64.b64encode(buffered.getvalue()).decode()
        
        enhanced_width, enhanced_height = current_image.size
        
        return jsonify({
            'success': True,
            'enhanced_data': enhanced_data,
            'enhanced_width': enhanced_width,
            'enhanced_height': enhanced_height,
            'enhanced_dimensions': f'{enhanced_width} x {enhanced_height}',
            'enhancements_applied': enhancement_history,
            'message': f'Batch enhancement complete: {", ".join(enhancement_history)}'
        })
        
    except Exception as e:
        logger.error(f"Batch enhancement error: {e}")
        return jsonify({
            'success': False,
            'message': f'Error in batch enhancement: {str(e)}'
        })

@image_enhancer_bp.route('/download', methods=['POST'])
def download_image():
    try:
        data = request.get_json()
        image_data = data.get('image_data', '')
        filename = data.get('filename', 'enhanced_photo.jpg')
        
        if not image_data:
            return jsonify({'success': False, 'message': 'No image data provided'})
        
        # Convert base64 back to image
        image_bytes = base64.b64decode(image_data)
        
        # Generate filename with timestamp
        original_name = os.path.splitext(filename)[0]
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        download_filename = f'{original_name}_enhanced_{timestamp}.jpg'
        
        return send_file(
            BytesIO(image_bytes),
            as_attachment=True,
            download_name=download_filename,
            mimetype='image/jpeg'
        )
        
    except Exception as e:
        logger.error(f"Download error: {e}")
        return jsonify({
            'success': False,
            'message': f'Download failed: {str(e)}'
        })

def analyze_image_for_enhancement(image):
    """Analyze image to suggest optimal enhancements"""
    analysis = {
        'suggestions': [],
        'estimated_quality': 'good',
        'needs_enhancement': []
    }
    
    try:
        # Convert to numpy for analysis
        img_array = np.array(image)
        
        # Analyze brightness
        gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
        brightness = np.mean(gray)
        
        if brightness < 80:
            analysis['suggestions'].append('Low brightness detected - try brightness enhancement')
            analysis['needs_enhancement'].append('brightness')
        elif brightness > 180:
            analysis['suggestions'].append('High brightness detected - consider tone adjustment')
        
        # Analyze sharpness (using variance of Laplacian)
        sharpness = cv2.Laplacian(gray, cv2.CV_64F).var()
        if sharpness < 100:
            analysis['suggestions'].append('Low sharpness detected - sharpening recommended')
            analysis['needs_enhancement'].append('sharpness')
            analysis['estimated_quality'] = 'needs_improvement'
        
        # Analyze noise (using median absolute deviation)
        from scipy import stats
        noise_level = stats.median_abs_deviation(gray)
        if noise_level > 15:
            analysis['suggestions'].append('Noise detected - denoising recommended')
            analysis['needs_enhancement'].append('denoise')
        
        # Analyze color saturation
        hsv = cv2.cvtColor(img_array, cv2.COLOR_RGB2HSV)
        saturation = np.mean(hsv[:, :, 1])
        if saturation < 50:
            analysis['suggestions'].append('Low color saturation - color enhancement recommended')
            analysis['needs_enhancement'].append('color')
        
        if not analysis['suggestions']:
            analysis['suggestions'].append('Image quality is good! Try professional enhancement for best results.')
    
    except Exception as e:
        logger.error(f"Image analysis error: {e}")
        analysis['suggestions'] = ['Try professional enhancement for optimal results']
    
    return analysis

def enhance_image_quality(image, strength='medium'):
    """Enhanced overall image quality with strength control"""
    if image.mode != 'RGB':
        image = image.convert('RGB')
    
    strength_multipliers = {
        'low': 0.7,
        'medium': 1.0,
        'high': 1.3,
        'maximum': 1.6
    }
    mult = strength_multipliers.get(strength, 1.0)
    
    # Use AI enhancement for high/maximum strength
    if strength in ['high', 'maximum']:
        image = ai_enhancer.esrgan_enhance(image)
    
    # Traditional enhancements
    enhancer = ImageEnhance.Sharpness(image)
    image = enhancer.enhance(1.3 * mult)
    
    enhancer = ImageEnhance.Contrast(image)
    image = enhancer.enhance(1.2 * mult)
    
    enhancer = ImageEnhance.Color(image)
    image = enhancer.enhance(1.1 * mult)
    
    enhancer = ImageEnhance.Brightness(image)
    image = enhancer.enhance(1.05 * mult)
    
    return image

def upscale_image(image, scale_factor=2, strength='medium'):
    """Advanced upscaling with strength control"""
    strength_multipliers = {
        'low': 0.8,
        'medium': 1.0,
        'high': 1.2,
        'maximum': 1.4
    }
    mult = strength_multipliers.get(strength, 1.0)
    
    # Use professional upscaling for better results
    if strength in ['high', 'maximum']:
        return ai_enhancer.professional_upscale(image, scale_factor)
    
    width, height = image.size
    new_width = int(width * scale_factor)
    new_height = int(height * scale_factor)
    
    # Use appropriate resampling method
    if scale_factor <= 2:
        upscaled = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
    else:
        upscaled = image.resize((new_width, new_height), Image.Resampling.BICUBIC)
    
    # Post-processing
    enhancer = ImageEnhance.Sharpness(upscaled)
    upscaled = enhancer.enhance(1.3 * mult)
    
    return upscaled

def enhance_clarity(image, strength='medium'):
    """Enhanced clarity with strength control"""
    if image.mode == 'RGBA':
        image = image.convert('RGB')
    
    strength_multipliers = {
        'low': 0.7,
        'medium': 1.0,
        'high': 1.5,
        'maximum': 2.0
    }
    mult = strength_multipliers.get(strength, 1.0)
    
    img_array = np.array(image)
    
    # Apply CLAHE with strength adjustment
    lab = cv2.cvtColor(img_array, cv2.COLOR_RGB2LAB)
    lab_planes = list(cv2.split(lab))
    clahe = cv2.createCLAHE(clipLimit=2.0 * mult, tileGridSize=(8, 8))
    lab_planes[0] = clahe.apply(lab_planes[0])
    lab = cv2.merge(lab_planes)
    img_array = cv2.cvtColor(lab, cv2.COLOR_LAB2RGB)
    
    enhanced = Image.fromarray(img_array)
    
    # Additional sharpening based on strength
    enhancer = ImageEnhance.Sharpness(enhanced)
    enhanced = enhancer.enhance(1.4 * mult)
    
    return enhanced

def enhance_sharpness(image, strength='medium'):
    """Enhanced sharpness with strength control"""
    strength_multipliers = {
        'low': 0.5,
        'medium': 1.0,
        'high': 1.8,
        'maximum': 2.5
    }
    mult = strength_multipliers.get(strength, 1.0)
    
    # Apply unsharp mask with strength adjustment
    image = image.filter(ImageFilter.UnsharpMask(
        radius=2, 
        percent=150 * mult, 
        threshold=3
    ))
    
    # Additional sharpness enhancement
    enhancer = ImageEnhance.Sharpness(image)
    image = enhancer.enhance(2.0 * mult)
    
    return image

def enhance_colors(image, strength='medium'):
    """Enhanced color processing with strength control - FIXED VERSION"""
    strength_multipliers = {
        'low': 0.8,
        'medium': 1.0,
        'high': 1.4,
        'maximum': 1.8
    }
    mult = strength_multipliers.get(strength, 1.0)
    
    # Increase color saturation
    enhancer = ImageEnhance.Color(image)
    image = enhancer.enhance(1.3 * mult)
    
    # Improve contrast
    enhancer = ImageEnhance.Contrast(image)
    image = enhancer.enhance(1.2 * mult)
    
    # Advanced color balance using numpy - FIXED VERSION
    if image.mode == 'RGBA':
        image = image.convert('RGB')
    
    img_array = np.array(image)
    
    # Normalize and enhance color channels - FIXED: Use proper histogram equalization
    # Convert to YUV color space for better color processing
    yuv = cv2.cvtColor(img_array, cv2.COLOR_RGB2YUV)
    
    # Equalize the Y channel (luminance) only
    yuv[:, :, 0] = cv2.equalizeHist(yuv[:, :, 0])
    
    # Convert back to RGB
    img_array = cv2.cvtColor(yuv, cv2.COLOR_YUV2RGB)
    
    # Apply color vibrancy in HSV space
    hsv = cv2.cvtColor(img_array, cv2.COLOR_RGB2HSV)
    
    # Increase saturation - use np.clip to prevent overflow
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (1.1 * mult), 0, 255).astype(np.uint8)
    
    # Convert back to RGB
    img_array = cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB)
    
    enhanced = Image.fromarray(img_array)
    
    return enhanced

def reduce_noise(image, strength='medium'):
    """Advanced noise reduction with strength control"""
    if image.mode == 'RGBA':
        image = image.convert('RGB')
    
    strength_params = {
        'low': {'h': 5, 'hColor': 5},
        'medium': {'h': 10, 'hColor': 10},
        'high': {'h': 15, 'hColor': 15},
        'maximum': {'h': 20, 'hColor': 20}
    }
    params = strength_params.get(strength, strength_params['medium'])
    
    img_array = np.array(image)
    
    # Apply non-local means denoising
    denoised = cv2.fastNlMeansDenoisingColored(
        img_array, 
        None, 
        params['h'], 
        params['hColor'], 
        7, 
        21
    )
    
    enhanced = Image.fromarray(denoised)
    
    # Apply slight sharpening to restore details
    enhancer = ImageEnhance.Sharpness(enhanced)
    enhanced = enhancer.enhance(1.2)
    
    return enhanced

def enhance_faces(image, strength='medium'):
    """Face-specific enhancement"""
    return ai_enhancer.face_enhancement(image)

def professional_enhancement(image, strength='medium'):
    """Comprehensive professional enhancement"""
    # Apply multiple enhancements in optimal order
    image = reduce_noise(image, strength)
    image = enhance_clarity(image, strength)
    image = enhance_colors(image, strength)
    image = enhance_sharpness(image, strength)
    
    return image