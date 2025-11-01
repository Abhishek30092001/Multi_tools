from flask import Flask, render_template, redirect, url_for, flash, request
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
import os
from datetime import datetime

from modules.file_transfer import init_file_transfer
from modules.database_tool import init_database_tool
from modules.pdf_editor import init_pdf_editor
from modules.json_viewer import init_json_viewer
from modules.json_to_excel import init_json_excel
from modules.word_to_pdf import init_word_to_pdf
from modules.remove_bg import init_remove_bg
from modules.image_enhancer import init_image_enhancer
from modules.photo_editor import init_photo_editor


app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///multi_tools.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

# Initialize extensions
db = SQLAlchemy(app)
login_manager = LoginManager(app)
login_manager.login_view = 'login_signup'
login_manager.login_message_category = 'info'

# ------------------ Register blueprints ------------------
# register module blueprints (they expect app)
init_file_transfer(app)
init_database_tool(app)  
init_pdf_editor(app)
init_json_viewer(app)
init_json_excel(app)
init_word_to_pdf(app)
init_remove_bg(app)
init_image_enhancer(app)
init_photo_editor(app)

# ------------------ User Model ------------------
class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def create_tables():
    with app.app_context():
        db.create_all()

# ------------------ Routes ------------------
@app.route('/')
def index():
    tools = [
        {'name': 'Database Tools', 'icon': '🗃️', 'url': url_for('database_tool.database_index')},
        {'name': 'File Transfer', 'icon': '📤', 'url': url_for('file_transfer.index')},
        {'name': 'PDF Editor', 'icon': '📝', 'url': url_for('pdf_editor.index')},
        {'name': 'Json Viewer', 'icon': '🔍', 'url': url_for('json_viewer.index')},
        {'name': 'Json to Excel', 'icon': '📊', 'url': url_for('json_to_excel.index')},
        {'name': 'Word to PDF', 'icon': '📄', 'url': url_for('word_to_pdf.index')},
        {'name': 'BG Remover', 'icon': '🖼️', 'url': url_for('remove_bg.index')},
        {'name': 'Image Enhancer', 'icon': '✨', 'url': url_for('image_enhancer.index')},
        {'name': 'Photo Editor', 'icon': '🎨', 'url': url_for('photo_editor.index')},
    ]
    return render_template('index.html', tools=tools)


@app.route('/login-signup', methods=['GET', 'POST'])
def login_signup():
    if current_user.is_authenticated:
        return redirect(url_for('index'))

    if request.method == 'POST':
        if 'login' in request.form:
            username = request.form.get('username')
            password = request.form.get('password')
            user = User.query.filter_by(username=username).first()

            if user and user.check_password(password):
                login_user(user, remember=True)
                next_page = request.args.get('next')
                return redirect(next_page) if next_page else redirect(url_for('index'))
            else:
                flash('Invalid username or password', 'error')

        elif 'signup' in request.form:
            username = request.form.get('username')
            email = request.form.get('email')
            password = request.form.get('password')

            if User.query.filter_by(username=username).first():
                flash('Username already exists', 'error')
            elif User.query.filter_by(email=email).first():
                flash('Email already registered', 'error')
            else:
                user = User(username=username, email=email)
                user.set_password(password)
                db.session.add(user)
                db.session.commit()
                flash('Account created successfully! Please login.', 'success')
                return redirect(url_for('login_signup'))

    return render_template('login_signup.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out successfully.', 'success')
    return redirect(url_for('index'))


@app.route('/profile')
@login_required
def profile():
    return render_template('profile.html')


@app.route('/update-profile', methods=['POST'])
@login_required
def update_profile():
    username = request.form.get('username')
    email = request.form.get('email')

    existing_user = User.query.filter(User.username == username, User.id != current_user.id).first()
    if existing_user:
        flash('Username already taken.', 'error')
        return redirect(url_for('profile'))

    existing_email = User.query.filter(User.email == email, User.id != current_user.id).first()
    if existing_email:
        flash('Email already registered.', 'error')
        return redirect(url_for('profile'))

    current_user.username = username
    current_user.email = email
    db.session.commit()

    flash('Profile updated successfully!', 'success')
    return redirect(url_for('profile'))


@app.route('/change-password', methods=['POST'])
@login_required
def change_password():
    current_password = request.form.get('current_password')
    new_password = request.form.get('new_password')
    confirm_password = request.form.get('confirm_password')

    if not current_user.check_password(current_password):
        flash('Current password incorrect.', 'error')
        return redirect(url_for('profile'))

    if new_password != confirm_password:
        flash('New passwords do not match.', 'error')
        return redirect(url_for('profile'))

    if current_user.check_password(new_password):
        flash('New password must be different.', 'error')
        return redirect(url_for('profile'))

    current_user.set_password(new_password)
    db.session.commit()
    flash('Password changed successfully!', 'success')
    return redirect(url_for('profile'))


@app.route('/tools/<tool_name>')
@login_required
def tool_page(tool_name):
    # If a tool has a blueprint, redirect to its index
    if tool_name == 'file_transfer':
        return redirect(url_for('file_transfer.index'))
    if tool_name == 'database_tool':
        return redirect(url_for('database_tool.database_index'))
    if tool_name == 'pdf_editor':
        return redirect(url_for('pdf_editor.index'))
    if tool_name == 'json_viewer':
        return redirect(url_for('json_viewer.index')) 
    if tool_name == 'json_to_excel':
        return redirect(url_for('json_to_excel.index'))  
    if tool_name == 'word_to_pdf':
        return redirect(url_for('word_to_pdf.index')) 
    if tool_name == 'remove_bg':
        return redirect(url_for('remove_bg.index')) 
    if tool_name == 'image_enhancer':
        return redirect(url_for('image_enhancer.index')) 
    if tool_name == 'photo_editor':
        return redirect(url_for('photo_editor.index'))

    # Otherwise try to render templates/modules/<tool_name>.html
    template_path = f'modules/{tool_name}.html'
    return render_template(template_path, tool_name=tool_name.replace('_', ' ').title())

@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404


@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500


if __name__ == '__main__':
    os.makedirs('instance', exist_ok=True)
    create_tables()
    app.run(debug=True, host='0.0.0.0', port=8000)