from flask_wtf import FlaskForm
from flask_wtf.file import FileField, FileAllowed
from wtforms import StringField, PasswordField, SelectField, TextAreaField, BooleanField, SubmitField, DateField, IntegerField
from wtforms.validators import DataRequired, Email, Length, EqualTo, ValidationError, Optional
from models import User
from datetime import date
from wtforms.validators import DataRequired, Email
from flask_wtf.file import FileAllowed, FileRequired
from wtforms.fields import EmailField
class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    user_type = SelectField('Login As', choices=[
        ('parent', 'Parent'),
        ('teacher', 'Teacher'),
        ('administrator', 'Administrator')
    ], validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Login')

class ParentRegistrationForm(FlaskForm):
    first_name = StringField('First Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='First name must be between 2 and 50 characters')
    ])
    last_name = StringField('Last Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='Last name must be between 2 and 50 characters')
    ])
    email = StringField('Email', validators=[
        DataRequired(), 
        Email(message='Please enter a valid email address')
    ])
    phone = StringField('Phone Number', validators=[
        DataRequired(), 
        Length(min=10, max=20, message='Phone number must be between 10 and 20 characters')
    ])
    address = TextAreaField('Address', validators=[
        DataRequired(), 
        Length(min=10, max=500, message='Address must be between 10 and 500 characters')
    ])
    password = PasswordField('Password', validators=[
        DataRequired(),
        Length(min=8, message='Password must be at least 8 characters long')
    ])
    password_confirm = PasswordField('Confirm Password', validators=[
        DataRequired(),
        EqualTo('password', message='Passwords must match')
    ])
    submit = SubmitField('Register as Parent')
    
    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('Email already registered. Please use a different email.')

class TeacherRegistrationForm(FlaskForm):
    first_name = StringField('First Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='First name must be between 2 and 50 characters')
    ])
    last_name = StringField('Last Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='Last name must be between 2 and 50 characters')
    ])
    email = StringField('Email', validators=[
        DataRequired(), 
        Email(message='Please enter a valid email address')
    ])
    phone = StringField('Phone Number', validators=[
        DataRequired(), 
        Length(min=10, max=20, message='Phone number must be between 10 and 20 characters')
    ])
    address = TextAreaField('Address', validators=[
        DataRequired(), 
        Length(min=10, max=500, message='Address must be between 10 and 500 characters')
    ])
    image = FileField('Profile Image', validators=[
        Optional(),
        FileAllowed(['jpg', 'jpeg', 'png', 'gif'], 'Images only!')
    ])
    password = PasswordField('Password', validators=[
        DataRequired(),
        Length(min=8, message='Password must be at least 8 characters long')
    ])
    password_confirm = PasswordField('Confirm Password', validators=[
        DataRequired(),
        EqualTo('password', message='Passwords must match')
    ])
    submit = SubmitField('Register as Teacher')
    
    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('Email already registered. Please use a different email.')

class AdministratorRegistrationForm(FlaskForm):
    first_name = StringField('First Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='First name must be between 2 and 50 characters')
    ])
    last_name = StringField('Last Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='Last name must be between 2 and 50 characters')
    ])
    email = StringField('Email', validators=[
        DataRequired(), 
        Email(message='Please enter a valid email address')
    ])
    phone = StringField('Phone Number', validators=[
        DataRequired(), 
        Length(min=10, max=20, message='Phone number must be between 10 and 20 characters')
    ])
    address = TextAreaField('Address', validators=[
        DataRequired(), 
        Length(min=10, max=500, message='Address must be between 10 and 500 characters')
    ])
    admin_code = StringField('Administrator Access Code', validators=[
        DataRequired(),
        Length(min=8, max=20, message='Access code must be between 8 and 20 characters')
    ])
    password = PasswordField('Password', validators=[
        DataRequired(),
        Length(min=8, message='Password must be at least 8 characters long')
    ])
    password_confirm = PasswordField('Confirm Password', validators=[
        DataRequired(),
        EqualTo('password', message='Passwords must match')
    ])
    submit = SubmitField('Register as Administrator')
    
    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user:
            raise ValidationError('Email already registered. Please use a different email.')
    
    def validate_admin_code(self, admin_code):
        # You can set your own admin access code here
        # In production, this should be stored in environment variables
        ADMIN_ACCESS_CODE = "ADMIN2024SECURE"
        if admin_code.data != ADMIN_ACCESS_CODE:
            raise ValidationError('Invalid administrator access code. Please contact the system administrator.')

class ChildRegistrationForm(FlaskForm):
    first_name = StringField('First Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='First name must be between 2 and 50 characters')
    ])
    last_name = StringField('Last Name', validators=[
        DataRequired(), 
        Length(min=2, max=50, message='Last name must be between 2 and 50 characters')
    ])
    date_of_birth = DateField('Date of Birth', validators=[
        DataRequired()
    ])
    gender = SelectField('Gender', choices=[
        ('', 'Select Gender'),
        ('male', 'Male'),
        ('female', 'Female')
    ], validators=[DataRequired()])
    guardian_email = StringField('Guardian Email', validators=[
        DataRequired(), 
        Email(message='Please enter a valid email address')
    ])
    image = FileField('Child Photo', validators=[
        Optional(),
        FileAllowed(['jpg', 'jpeg', 'png', 'gif'], 'Images only!')
    ])
    notes = TextAreaField('Additional Notes', validators=[
        Optional(),
        Length(max=1000, message='Notes cannot exceed 1000 characters')
    ])
    submit = SubmitField('Register Child')

    def validate_guardian_email(self, guardian_email):
        user = User.query.filter_by(email=guardian_email.data.lower().strip()).first()
        if not user:
            raise ValidationError('Guardian email not found. Please ensure the parent is registered in the system.')
        if user.user_type != 'parent':
            raise ValidationError('The provided email does not belong to a parent account.')
        if not user.is_active:
            raise ValidationError('The guardian account is inactive. Please contact administration.')

    def validate_date_of_birth(self, date_of_birth):
        if date_of_birth.data > date.today():
            raise ValidationError('Date of birth cannot be in the future.')

        age_years = (date.today() - date_of_birth.data).days / 365.25
        if age_years > 8:
            raise ValidationError('Child appears to be too old for this system (over 5 years).')
        if age_years < 0:
            raise ValidationError('Invalid date of birth.')
        if age_years < 2:
            raise ValidationError('Child appears to be too young for this system (under 2 years).')

from flask_wtf import FlaskForm
from wtforms import StringField, DateField, SelectField, TextAreaField, BooleanField, IntegerField, FileField
from wtforms.validators import DataRequired, Optional, Length, Email
from flask_wtf.file import FileAllowed

class ChildForm(FlaskForm):
    first_name = StringField('First Name', validators=[DataRequired(), Length(max=50)])
    last_name = StringField('Last Name', validators=[DataRequired(), Length(max=50)])
    date_of_birth = DateField('Date of Birth', validators=[DataRequired()])
    gender = SelectField('Gender', choices=[('male', 'Male'), ('female', 'Female')], validators=[Optional()])
    guardian_email = StringField('Guardian Email', validators=[DataRequired(), Email()])
    birth_order = IntegerField('Birth Order', validators=[Optional()])
    # image = FileField('Child Photo', validators=[FileAllowed(['jpg', 'jpeg', 'png'], 'Images only!')])
    notes = TextAreaField('Additional Notes', validators=[Optional(), Length(max=1000)])

    def validate_guardian_email(self, guardian_email):
        user = User.query.filter_by(email=guardian_email.data.lower().strip()).first()
        if not user:
            raise ValidationError('Guardian email not found. Please ensure the parent is registered in the system.')
        if user.user_type != 'parent':
            raise ValidationError('The provided email does not belong to a parent account.')
        if not user.is_active:
            raise ValidationError('The guardian account is inactive. Please contact administration.')

    def validate_date_of_birth(self, date_of_birth):
        if date_of_birth.data > date.today():
            raise ValidationError('Date of birth cannot be in the future.')

        age_years = (date.today() - date_of_birth.data).days / 365.25
        if age_years > 8:
            raise ValidationError('Child appears to be too old for this system (over 5 years).')
        if age_years < 0:
            raise ValidationError('Invalid date of birth.')
        if age_years < 2:
            raise ValidationError('Child appears to be too young for this system (under 2 years).')