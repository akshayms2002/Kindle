from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import json
import os

db = SQLAlchemy()

class User(UserMixin, db.Model):

	__tablename__ = 'users'

	id = db.Column(db.Integer, primary_key=True)
	first_name = db.Column(db.String(50), nullable=False)
	last_name = db.Column(db.String(50), nullable=False)
	email = db.Column(db.String(120), unique=True, nullable=False, index=True)
	password_hash = db.Column(db.String(255), nullable=False)
	user_type = db.Column(db.Enum('parent', 'teacher', 'administrator'), nullable=False)
	phone = db.Column(db.String(20), nullable=False)
	address = db.Column(db.Text, nullable=False)
	image = db.Column(db.String(255), nullable=True)

	# Status and metadata
	is_active = db.Column(db.Boolean, default=True)
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
	last_login = db.Column(db.DateTime, nullable=True)

	# Relationships
	children = db.relationship('Child', backref='guardian', lazy=True, foreign_keys='Child.guardian_id')
	assessments_created = db.relationship('Assessment', backref='assessor', lazy=True, foreign_keys='Assessment.assessor_id')
	complaints = db.relationship('Complaint', backref='parent', lazy=True, foreign_keys='Complaint.parent_id')
	announcements_created = db.relationship('Announcement', backref='sender', lazy=True, foreign_keys='Announcement.sender_id')
	enquiries = db.relationship('Enquiry', backref='sender', lazy=True, foreign_keys='Enquiry.sender_id')
	activity_logs = db.relationship('ActivityLog', backref='teacher', lazy=True, foreign_keys='ActivityLog.teacher_id')


	def set_password(self, password):
		self.password_hash = generate_password_hash(password)

	def check_password(self, password):
		return check_password_hash(self.password_hash, password)

	def get_full_name(self):
		return f"{self.first_name} {self.last_name}"

	def to_dict(self):
		return {
			'id': self.id,
			'first_name': self.first_name,
			'last_name': self.last_name,
			'email': self.email,
			'user_type': self.user_type,
			'phone': self.phone,
			'image':self.image,
			'is_active': self.is_active,
			'created_at': self.created_at.isoformat() if self.created_at else None,
			'last_login': self.last_login.isoformat() if self.last_login else None
		}

class Child(db.Model):

	__tablename__ = 'children'

	id = db.Column(db.Integer, primary_key=True)
	first_name = db.Column(db.String(50), nullable=False)
	last_name = db.Column(db.String(50), nullable=False)
	date_of_birth = db.Column(db.Date, nullable=False)
	gender = db.Column(db.Enum('male', 'female'), nullable=True)
	guardian_email=db.Column(db.String(120), nullable=False, index=True)
	image = db.Column(db.String(255), nullable=True)
	category = db.Column(db.Integer, nullable=True)
	# assessment_status = db.Column(db.Enum('pending', 'recorded'), default='pending')
	# Parent relationship
	guardian_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
  
	# Multiple birth information
	is_multiple_birth = db.Column(db.Boolean, default=False)
	birth_order = db.Column(db.Integer, nullable=True)  # 1 for first twin, 2 for second, etc.

	# Additional information
	notes = db.Column(db.Text, nullable=True)
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

	# Relationships
	assessments = db.relationship('Assessment', backref='child', lazy=True)
	analytics_results = db.relationship('ChildAnalyticsResult', backref='child', lazy=True)

	def get_age_in_months(self):
		"""Calculate age in months from date of birth"""
		today = datetime.now().date()
		months = (today.year - self.date_of_birth.year) * 12 + (today.month - self.date_of_birth.month)
		return months

	def get_age_in_years(self):
		"""Calculate age in years from date of birth"""
		today = datetime.now().date()
		return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))

	def get_full_name(self):
		return f"{self.first_name} {self.last_name}"

	def to_dict(self):
		return {
			'id': self.id,
			'first_name': self.first_name,
			'last_name': self.last_name,
			'date_of_birth': self.date_of_birth.isoformat(),
			'age_months': self.get_age_in_months(),
			'age_years': self.get_age_in_years(),
			'gender': self.gender,
			'image':self.image,
			'guardian_id': self.guardian_id,
			'is_multiple_birth': self.is_multiple_birth,
			'birth_order': self.birth_order,
			'notes': self.notes,
			'created_at': self.created_at.isoformat()
		}

class Complaint(db.Model):
	__tablename__ = 'complaints'
	
	id = db.Column(db.Integer, primary_key=True)
	parent_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	subject = db.Column(db.String(255), nullable=False)
	body = db.Column(db.Text, nullable=False)
	image = db.Column(db.String(255), nullable=True)  # Store image file path instead of binary
	status = db.Column(db.Enum('pending', 'resolved', 'deleted'), default='pending')
	reported_date = db.Column(db.DateTime, default=datetime.utcnow)
	
	# Additional fields for better tracking
	resolved_date = db.Column(db.DateTime, nullable=True)
	resolved_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
	resolution_notes = db.Column(db.Text, nullable=True)
	# Relationships
	resolver = db.relationship('User', foreign_keys=[resolved_by], backref='resolved_complaints')
	
	def to_dict(self):
		return {
			'id': self.id,
			'parent_id': self.parent_id,
			'parent_name': self.parent.get_full_name() if self.parent else None,
			'subject': self.subject,
			'body': self.body,
			'image': self.image,
			'status': self.status,
			'reported_date': self.reported_date.isoformat(),
			'resolved_date': self.resolved_date.isoformat() if self.resolved_date else None,
			'resolved_by': self.resolved_by,
			'resolution_notes': self.resolution_notes
		}

class Announcement(db.Model):
	"""System announcements from teachers/administrators"""
	__tablename__ = 'announcements'
	
	id = db.Column(db.Integer, primary_key=True)
	title = db.Column(db.String(255), nullable=False)
	content = db.Column(db.Text, nullable=False)
	sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	announcement_type = db.Column(db.Enum('general', 'event', 'emergency'), default='general')
	
	# Scheduling and visibility
	is_active = db.Column(db.Boolean, default=True)
	is_urgent = db.Column(db.Boolean, default=False)
	publish_date = db.Column(db.DateTime, default=datetime.utcnow)
	
	# Metadata
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	
	
	def is_visible(self):
		"""Check if announcement should be visible based on dates"""
		now = datetime.utcnow()
		if not self.is_active:
			return False
		if self.publish_date > now:
			return False
		return True
	
	def to_dict(self):
		return {
			'id': self.id,
			'title': self.title,
			'content': self.content,
			'sender_id': self.sender_id,
			'sender_name': self.sender.get_full_name() if self.sender else None,
			'sender_role': self.sender.user_type if self.sender else None,
			'announcement_type': self.announcement_type,
			'is_active': self.is_active,
			'is_urgent': self.is_urgent,
			'publish_date': self.publish_date.isoformat(),
			'created_at': self.created_at.isoformat(),
		}

class Assessment(db.Model):
	"""Assessment records for children"""
	__tablename__ = 'assessments'
	
	id = db.Column(db.Integer, primary_key=True)
	child_id = db.Column(db.Integer, db.ForeignKey('children.id'), nullable=False)
	assessor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	
	# Assessment details
	title = db.Column(db.String(100), nullable=False)
	description = db.Column(db.Text, nullable=True)
	assessment_type = db.Column(db.String(50), nullable=True)  # 'initial', 'progress', 'final', etc.
	
	# Assessment data stored as JSON for flexibility
	assessment_data = db.Column(db.JSON, nullable=True)
	
	# Scores and ratings
	overall_score = db.Column(db.Float, nullable=True)
	cognitive_score = db.Column(db.Float, nullable=True)
	language_score = db.Column(db.Float, nullable=True)
	motor_score = db.Column(db.Float, nullable=True)
	social_emotional_score = db.Column(db.Float, nullable=True)
	participation_score = db.Column(db.Float, nullable=True)
	
	# Observations and recommendations
	observations = db.Column(db.Text, nullable=True)
	recommendations = db.Column(db.Text, nullable=True)
	
	# Status and metadata
	status = db.Column(db.Enum('draft', 'completed', 'reviewed'), default='draft')
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	completed_at = db.Column(db.DateTime, nullable=True)
	
	# ML-derived insights
	performance_group = db.Column(db.String(50), nullable=True)  # 'good', 'medium', 'bad'
	is_at_risk = db.Column(db.Boolean, default=False)
	risk_score = db.Column(db.Integer, nullable=True)  # 0-100
	weakest_skill = db.Column(db.String(50), nullable=True)
	
	def to_dict(self):
		return {
			'id': self.id,
			'child_id': self.child_id,
			'assessor_id': self.assessor_id,
			'title': self.title,
			'description': self.description,
			'assessment_type': self.assessment_type,
			'overall_score': self.overall_score,
			'cognitive_score': self.cognitive_score,
			'language_score': self.language_score,
			'motor_score': self.motor_score,
			'social_emotional_score': self.social_emotional_score,
			'observations': self.observations,
			'recommendations': self.recommendations,
			'status': self.status,
			'created_at': self.created_at.isoformat(),
			'completed_at': self.completed_at.isoformat() if self.completed_at else None,
			'child_name': self.child.get_full_name() if self.child else None,
			'assessor_name': self.assessor.get_full_name() if self.assessor else None,
			'performance_group': self.performance_group,
			'is_at_risk': self.is_at_risk,
			'risk_score': self.risk_score,
			'weakest_skill': self.weakest_skill
		}

class ChildAnalyticsResult(db.Model):
	"""Stores ML-derived analytics results for children"""
	__tablename__ = 'child_analytics_results'
	
	id = db.Column(db.Integer, primary_key=True)
	child_id = db.Column(db.Integer, db.ForeignKey('children.id'), nullable=False)
	
	# Performance classification
	performance_group = db.Column(db.String(50), nullable=True)  # 'good', 'medium', 'bad'
	
	# Early intervention alert
	is_at_risk = db.Column(db.Boolean, default=False)
	risk_score = db.Column(db.Integer, nullable=True)  # 0-100
	
	# Skill gap analysis
	weakest_skill = db.Column(db.String(50), nullable=True)
	weakest_score = db.Column(db.Float, nullable=True)
	skill_ranking = db.Column(db.JSON, nullable=True)  # Ordered list of skills from weakest to strongest
	cluster = db.Column(db.Integer, nullable=True)
	
	# Metadata
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
	
	def to_dict(self):
		return {
			'id': self.id,
			'child_id': self.child_id,
			'performance_group': self.performance_group,
			'is_at_risk': self.is_at_risk,
			'risk_score': self.risk_score,
			'weakest_skill': self.weakest_skill,
			'weakest_score': self.weakest_score,
			'skill_ranking': self.skill_ranking,
			'cluster': self.cluster,
			'created_at': self.created_at.isoformat(),
			'updated_at': self.updated_at.isoformat()
		}

class Enquiry(db.Model):
	"""General enquiries and support requests"""
	__tablename__ = 'enquiries'
	
	id = db.Column(db.Integer, primary_key=True)
	sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	message = db.Column(db.Text, nullable=False)
	enquiry_date = db.Column(db.DateTime, default=datetime.utcnow)
	response = db.Column(db.Text, nullable=True)
	responded_date = db.Column(db.DateTime, nullable=True)
	responded_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
	status = db.Column(db.Enum('pending', 'responded', 'closed'), default='pending')
	priority = db.Column(db.Enum('low', 'medium', 'high'), default='medium')
	category = db.Column(db.String(100), nullable=True)
	
	# Relationships
	responder = db.relationship('User', foreign_keys=[responded_by], backref='responded_enquiries')
	
	def to_dict(self):
		return {
			'id': self.id,
			'sender_id': self.sender_id,
			'sender_name': self.sender.get_full_name() if self.sender else None,
			'sender_email': self.sender.email if self.sender else None,
			'sender_type': self.sender.user_type if self.sender else None,
			'message': self.message,
			'enquiry_date': self.enquiry_date.isoformat(),
			'response': self.response,
			'responded_date': self.responded_date.isoformat() if self.responded_date else None,
			'responded_by': self.responded_by,
			'responder_name': self.responder.get_full_name() if self.responder else None,
			'status': self.status,
			'priority': self.priority,
			'category': self.category
		}

# Chat Models
class Conversation(db.Model):
	"""Represents a chat conversation between two users"""
	__tablename__ = 'conversations'
	
	id = db.Column(db.Integer, primary_key=True)
	user1_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	user2_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	last_message_at = db.Column(db.DateTime, default=datetime.utcnow)
	
	# Relationships
	user1 = db.relationship('User', foreign_keys=[user1_id], backref='conversations_as_user1')
	user2 = db.relationship('User', foreign_keys=[user2_id], backref='conversations_as_user2')
	messages = db.relationship('ChatMessage', backref='conversation', lazy=True, cascade='all, delete-orphan')
	
	def get_other_user(self, current_user_id):
		"""Get the other user in the conversation"""
		return self.user2 if self.user1_id == current_user_id else self.user1
	
	def get_unread_count(self, user_id):
		"""Get count of unread messages for a specific user"""
		return ChatMessage.query.filter_by(
			conversation_id=self.id,
			is_read=False
		).filter(ChatMessage.sender_id != user_id).count()
	
	def to_dict(self, current_user_id):
		other_user = self.get_other_user(current_user_id)
		last_message = ChatMessage.query.filter_by(conversation_id=self.id).order_by(ChatMessage.created_at.desc()).first()
		
		return {
			'id': self.id,
			'other_user': {
				'id': other_user.id,
				'name': other_user.get_full_name(),
				'user_type': other_user.user_type,
				'image': other_user.image
			},
			'last_message': {
				'text': last_message.message_text if last_message else None,
				'timestamp': last_message.created_at.isoformat() if last_message else None,
				'sender_name': last_message.sender.get_full_name() if last_message else None
			},
			'unread_count': self.get_unread_count(current_user_id),
			'created_at': self.created_at.isoformat(),
			'last_message_at': self.last_message_at.isoformat()
		}

class Attachment(db.Model):
	"""File attachments for chat messages"""
	__tablename__ = 'attachments'
	
	id = db.Column(db.Integer, primary_key=True)
	filename = db.Column(db.String(255), nullable=False)
	original_filename = db.Column(db.String(255), nullable=False)
	file_path = db.Column(db.String(500), nullable=False)
	file_type = db.Column(db.String(50), nullable=False)  # image, document, video, audio
	file_size = db.Column(db.Integer, nullable=False)  # in bytes
	mime_type = db.Column(db.String(100), nullable=False)
	uploaded_by = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	
	# Relationships
	uploader = db.relationship('User', backref='uploaded_attachments')
	
	def get_file_size_formatted(self):
		"""Return formatted file size"""
		size = self.file_size
		for unit in ['B', 'KB', 'MB', 'GB']:
			if size < 1024.0:
				return f"{size:.1f} {unit}"
			size /= 1024.0
		return f"{size:.1f} TB"
	
	def is_image(self):
		"""Check if attachment is an image"""
		return self.file_type == 'image'
	
	def is_document(self):
		"""Check if attachment is a document"""
		return self.file_type == 'document'
	
	def is_video(self):
		"""Check if attachment is a video"""
		return self.file_type == 'video'
	
	def is_audio(self):
		"""Check if attachment is audio"""
		return self.file_type == 'audio'
	
	def to_dict(self):
		return {
			'id': self.id,
			'filename': self.filename,
			'original_filename': self.original_filename,
			'file_type': self.file_type,
			'file_size': self.file_size,
			'file_size_formatted': self.get_file_size_formatted(),
			'mime_type': self.mime_type,
			'uploaded_by': self.uploaded_by,
			'uploader_name': self.uploader.get_full_name() if self.uploader else None,
			'created_at': self.created_at.isoformat(),
			'is_image': self.is_image(),
			'is_document': self.is_document(),
			'is_video': self.is_video(),
			'is_audio': self.is_audio()
		}

class ChatMessage(db.Model):
	"""Chat messages between users"""
	__tablename__ = 'chat_messages'
	
	id = db.Column(db.Integer, primary_key=True)
	conversation_id = db.Column(db.Integer, db.ForeignKey('conversations.id'), nullable=False)
	sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	receiver_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
	
	# Message content
	message_text = db.Column(db.Text, nullable=True)
	attachment_id = db.Column(db.Integer, db.ForeignKey('attachments.id'), nullable=True)
	
	# Reply functionality
	parent_message_id = db.Column(db.Integer, db.ForeignKey('chat_messages.id'), nullable=True)
	
	# Message metadata
	is_read = db.Column(db.Boolean, default=False)
	created_at = db.Column(db.DateTime, default=datetime.utcnow)
	read_at = db.Column(db.DateTime, nullable=True)
	
	# Relationships
	sender = db.relationship('User', foreign_keys=[sender_id], backref='sent_messages')
	receiver = db.relationship('User', foreign_keys=[receiver_id], backref='received_messages')
	attachment = db.relationship('Attachment', backref='messages')
	parent_message = db.relationship('ChatMessage', remote_side=[id], backref='replies')
	
	def mark_as_read(self):
		"""Mark message as read"""
		if not self.is_read:
			self.is_read = True
			self.read_at = datetime.utcnow()
			db.session.commit()
	
	def to_dict(self):
		return {
			'id': self.id,
			'conversation_id': self.conversation_id,
			'sender_id': self.sender_id,
			'receiver_id': self.receiver_id,
			'message_text': self.message_text,
			'attachment': self.attachment.to_dict() if self.attachment else None,
			'parent_message_id': self.parent_message_id,
			'parent_message': {
				'id': self.parent_message.id,
				'message_text': self.parent_message.message_text,
				'sender_name': self.parent_message.sender.get_full_name(),
				'created_at': self.parent_message.created_at.isoformat()
			} if self.parent_message else None,
			'is_read': self.is_read,
			'created_at': self.created_at.isoformat(),
			'read_at': self.read_at.isoformat() if self.read_at else None,
			'sender_name': self.sender.get_full_name() if self.sender else None,
			'receiver_name': self.receiver.get_full_name() if self.receiver else None,
			'sender_type': self.sender.user_type if self.sender else None
		}

class SkillDomain(db.Model):
    """Represents a skill domain for activities"""
    __tablename__ = 'skill_domains'

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.Text, nullable=True)

    # Relationships
    activities = db.relationship('Activity', backref='skill_domain_obj', lazy=True)

    def to_dict(self):
        return {
            'id': self.id,
            'name': self.name,
            'description': self.description
        }

class Activity(db.Model):
    """Activities for skill development"""
    __tablename__ = 'activities'
    
    id = db.Column(db.Integer, primary_key=True)
    skill_domain_id = db.Column(db.Integer, db.ForeignKey('skill_domains.id'), nullable=False)
    activity_name = db.Column(db.String(255), nullable=False)
    activity = db.Column(db.Text, nullable=True)  # Stores activity description and implementation
    skills_developed = db.Column(db.Text, nullable=True)
    implementation_count = db.Column(db.Integer, default=0)
    
    # Metadata
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    activity_logs = db.relationship('ActivityLog', backref='activity_obj', lazy=True, cascade='all, delete-orphan')

    def increment_implementation_count(self):
        """Increment the implementation count when an activity is used"""
        self.implementation_count += 1
        db.session.commit()
    
    def to_dict(self):
        return {
            'id': self.id,
            'skill_domain_id': self.skill_domain_id,
            'skill_domain_name': self.skill_domain_obj.name if self.skill_domain_obj else None,
            'domain_description': self.skill_domain_obj.description if self.skill_domain_obj else None,
            'activity_name': self.activity_name,
            'activity': self.activity,
            'skills_developed': self.skills_developed,
            'implementation_count': self.implementation_count,
            'created_at': self.created_at.isoformat() if self.created_at else None,
            'updated_at': self.updated_at.isoformat() if self.updated_at else None
        }

class ActivityLog(db.Model):
    """Logs when an activity is suggested/used by a teacher"""
    __tablename__ = 'activity_log'

    id = db.Column(db.Integer, primary_key=True)
    teacher_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    activity_id = db.Column(db.Integer, db.ForeignKey('activities.id'), nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow)
    assessment_status = db.Column(db.Enum('pending', 'recorded'), default='pending')
    assessment_date = db.Column(db.DateTime, nullable=True)

    def to_dict(self):
        return {
            'id': self.id,
            'teacher_id': self.teacher_id,
            'activity_id': self.activity_id,
            'timestamp': self.timestamp.isoformat(),
            'assessment_status': self.assessment_status,
            'assessment_date': self.assessment_date.isoformat() if self.assessment_date else None
        }