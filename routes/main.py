from flask import Blueprint, render_template, redirect, url_for
from flask_login import current_user

main_bp = Blueprint('main', __name__)

@main_bp.route('/')
def index():
    """Home page - shows different content based on user type"""
    if current_user.is_authenticated:
        if current_user.user_type == 'parent':
            return redirect(url_for('parent.dashboard'))
        elif current_user.user_type == 'teacher':
            return redirect(url_for('teacher.dashboard'))
        elif current_user.user_type == 'administrator':
            return redirect(url_for('admin.dashboard'))
    
    return render_template('index.html')