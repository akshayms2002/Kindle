from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_user, logout_user, login_required, current_user
from datetime import datetime
from models import db, User
from forms import LoginForm, ParentRegistrationForm, TeacherRegistrationForm, AdministratorRegistrationForm
import logging

auth_bp = Blueprint('auth', __name__)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Unified login for all user types"""
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    form = LoginForm()
    
    if form.validate_on_submit():
        email = form.email.data.lower().strip()
        password = form.password.data
        user_type = form.user_type.data
        remember = form.remember_me.data
        
        # Find user by email and user type
        user = User.query.filter_by(email=email, user_type=user_type).first()
        
        if user and user.check_password(password):
            if not user.is_active:
                flash('Your account has been deactivated. Please contact the administrator.', 'error')
                logger.warning(f'Login attempt with deactivated account: {email}')
                return render_template('auth/login.html', form=form)
            
            # Successful login
            login_user(user, remember=remember)
            user.last_login = datetime.utcnow()
            db.session.commit()
            
            logger.info(f'Successful login: {email} as {user_type}')
            
            # Redirect based on user type
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            
            if user_type == 'parent':
                return redirect(url_for('parent.dashboard'))
            elif user_type == 'teacher':
                return redirect(url_for('teacher.dashboard'))
            elif user_type == 'administrator':
                return redirect(url_for('admin.dashboard'))
        else:
            flash('Invalid email, password, or user type combination.', 'error')
            logger.warning(f'Failed login attempt: {email} as {user_type}')
    
    return render_template('auth/login.html', form=form)

@auth_bp.route('/register')
def register():
    """Registration selection page"""
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    return render_template('auth/register_select.html')

@auth_bp.route('/register/parent', methods=['GET', 'POST'])
def register_parent():
    """Parent registration"""
    if current_user.is_authenticated:
        return redirect(url_for('main.index'))
    
    form = ParentRegistrationForm()
    
    if form.validate_on_submit():
        try:
            # Create new parent user
            user = User(
                first_name=form.first_name.data.strip(),
                last_name=form.last_name.data.strip(),
                email=form.email.data.lower().strip(),
                phone=form.phone.data.strip(),
                address=form.address.data.strip(),
                user_type='parent',
                is_active=True
            )
            user.set_password(form.password.data)
            
            db.session.add(user)
            db.session.commit()
            
            logger.info(f'New parent registered: {user.email}')
            
            flash('Registration successful! You can now log in.', 'success')
            return redirect(url_for('auth.login'))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f'Registration error for {form.email.data}: {str(e)}')
            flash('An error occurred during registration. Please try again.', 'error')
    
    return render_template('auth/register_parent.html', form=form)

@auth_bp.route('/register/teacher', methods=['GET', 'POST'])
@login_required
def register_teacher():
    """Teacher registration"""
    if current_user.is_authenticated and current_user.user_type != 'administrator':
        return redirect(url_for('main.index'))
    
    form = TeacherRegistrationForm()
    
    if form.validate_on_submit():
        try:
            # Create new teacher user
            user = User(
                first_name=form.first_name.data.strip(),
                last_name=form.last_name.data.strip(),
                email=form.email.data.lower().strip(),
                phone=form.phone.data.strip(),
                address=form.address.data.strip(),
                user_type='teacher',
                is_active=True
            )
            user.set_password(form.password.data)
            
            db.session.add(user)
            db.session.commit()
            
            logger.info(f'New teacher registered: {user.email}')
            
            flash('Teacher Registration successful! You can now log in.', 'success')
            return redirect(url_for('admin.users'))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f'Registration error for {form.email.data}: {str(e)}')
            flash('An error occurred during registration. Please try again.', 'error')
    
    return render_template('admin/register_teacher.html', form=form)

@auth_bp.route('/register/administrator', methods=['GET', 'POST'])
@login_required
def register_administrator():
    """Administrator registration"""
    if current_user.is_authenticated and current_user.user_type != 'administrator':
        return redirect(url_for('main.index'))
    
    form = AdministratorRegistrationForm()
    
    if form.validate_on_submit():
        try:
            # Create new administrator user
            user = User(
                first_name=form.first_name.data.strip(),
                last_name=form.last_name.data.strip(),
                email=form.email.data.lower().strip(),
                phone=form.phone.data.strip(),
                address=form.address.data.strip(),
                user_type='administrator',
                is_active=True
            )
            user.set_password(form.password.data)
            
            db.session.add(user)
            db.session.commit()
            
            logger.info(f'New administrator registered: {user.email}')
            
            flash('Administrator registration successful! You can now log in with full system access.', 'success')
            return redirect(url_for('admin.dashboard'))
            
        except Exception as e:
            db.session.rollback()
            logger.error(f'Administrator registration error for {form.email.data}: {str(e)}')
            flash('An error occurred during registration. Please try again.', 'error')

    return render_template('admin/register_administrator.html', form=form)

@auth_bp.route('/logout')
@login_required
def logout():
    """User logout"""
    user_email = current_user.email
    logout_user()
    logger.info(f'User logged out: {user_email}')
    flash('You have been logged out successfully.', 'success')
    return redirect(url_for('main.index'))