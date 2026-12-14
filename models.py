from datetime import datetime, timezone
from werkzeug.security import generate_password_hash, check_password_hash
from flask_login import UserMixin
from .extensions import db

def utcnow(): return datetime.now(timezone.utc)

user_roles = db.Table('user_roles',
    db.Column('user_id', db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), primary_key=True),
    db.Column('role_id', db.Integer, db.ForeignKey('roles.id', ondelete='CASCADE'), primary_key=True))

class TimestampMixin:
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

class Role(db.Model):
    __tablename__='roles'
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.String(40),unique=True,nullable=False)
    description=db.Column(db.String(255))

class User(UserMixin,TimestampMixin,db.Model):
    __tablename__='users'
    id=db.Column(db.Integer,primary_key=True)
    full_name=db.Column(db.String(120),nullable=False)
    email=db.Column(db.String(255),unique=True,nullable=False,index=True)
    phone=db.Column(db.String(30))
    password_hash=db.Column(db.String(255),nullable=False)
    centre_id=db.Column(db.Integer,db.ForeignKey('centres.id'))
    active=db.Column(db.Boolean,nullable=False,default=True)
    must_change_password=db.Column(db.Boolean,nullable=False,default=True)
    roles=db.relationship('Role',secondary=user_roles,lazy='selectin')
    def set_password(self,p): self.password_hash=generate_password_hash(p,method='scrypt')
    def check_password(self,p): return check_password_hash(self.password_hash,p)
    def has_role(self,*names): return any(r.name in names for r in self.roles)
    @property
    def is_active(self): return self.active

class Centre(TimestampMixin,db.Model):
    __tablename__='centres'
    id=db.Column(db.Integer,primary_key=True); name=db.Column(db.String(120),unique=True,nullable=False); address=db.Column(db.String(255)); active=db.Column(db.Boolean,default=True,nullable=False)
class AcademicYear(TimestampMixin,db.Model):
    __tablename__='academic_years'
    id=db.Column(db.Integer,primary_key=True); name=db.Column(db.String(30),unique=True,nullable=False); start_date=db.Column(db.Date,nullable=False); end_date=db.Column(db.Date,nullable=False); active=db.Column(db.Boolean,default=True,nullable=False)
class Batch(TimestampMixin,db.Model):
    __tablename__='batches'
    id=db.Column(db.Integer,primary_key=True); name=db.Column(db.String(120),nullable=False,index=True); batch_type=db.Column(db.String(60)); academic_year_id=db.Column(db.Integer,db.ForeignKey('academic_years.id'),nullable=False); centre_id=db.Column(db.Integer,db.ForeignKey('centres.id')); start_date=db.Column(db.Date); end_date=db.Column(db.Date); status=db.Column(db.String(30),default='Active',nullable=False)
    academic_year=db.relationship('AcademicYear'); centre=db.relationship('Centre')
    __table_args__=(db.UniqueConstraint('name','academic_year_id',name='uq_batch_year'),)
class Subject(TimestampMixin,db.Model):
    __tablename__='subjects'
    id=db.Column(db.Integer,primary_key=True); name=db.Column(db.String(80),unique=True,nullable=False); active=db.Column(db.Boolean,default=True,nullable=False)
class BatchSubject(db.Model):
    __tablename__='batch_subjects'
    id=db.Column(db.Integer,primary_key=True); batch_id=db.Column(db.Integer,db.ForeignKey('batches.id',ondelete='CASCADE'),nullable=False); subject_id=db.Column(db.Integer,db.ForeignKey('subjects.id'),nullable=False); faculty_id=db.Column(db.Integer,db.ForeignKey('users.id'))
    batch=db.relationship('Batch'); subject=db.relationship('Subject'); faculty=db.relationship('User')
    __table_args__=(db.UniqueConstraint('batch_id','subject_id',name='uq_batch_subject'),)
class Chapter(TimestampMixin,db.Model):
    __tablename__='chapters'
    id=db.Column(db.Integer,primary_key=True); subject_id=db.Column(db.Integer,db.ForeignKey('subjects.id'),nullable=False); name=db.Column(db.String(180),nullable=False); chapter_number=db.Column(db.Integer); syllabus_version=db.Column(db.String(50),default='NEET-UG'); subject=db.relationship('Subject')
    __table_args__=(db.UniqueConstraint('subject_id','name','syllabus_version',name='uq_chapter_subject_version'),)
class BatchSyllabus(TimestampMixin,db.Model):
    __tablename__='batch_syllabus'
    id=db.Column(db.Integer,primary_key=True); batch_id=db.Column(db.Integer,db.ForeignKey('batches.id',ondelete='CASCADE'),nullable=False); chapter_id=db.Column(db.Integer,db.ForeignKey('chapters.id'),nullable=False); status=db.Column(db.String(30),nullable=False,default='Not Started'); target_date=db.Column(db.Date); academic_remarks=db.Column(db.Text)
    batch=db.relationship('Batch'); chapter=db.relationship('Chapter')
    __table_args__=(db.UniqueConstraint('batch_id','chapter_id',name='uq_batch_chapter'),)
class ClassSession(TimestampMixin,db.Model):
    __tablename__='class_sessions'
    id=db.Column(db.Integer,primary_key=True); batch_id=db.Column(db.Integer,db.ForeignKey('batches.id'),nullable=False); subject_id=db.Column(db.Integer,db.ForeignKey('subjects.id'),nullable=False); class_date=db.Column(db.Date,nullable=False,index=True); start_time=db.Column(db.Time,nullable=False); end_time=db.Column(db.Time,nullable=False); lecture_number=db.Column(db.String(30)); planned_topic=db.Column(db.String(255)); class_type=db.Column(db.String(60),default='Regular Class'); status=db.Column(db.String(30),default='Scheduled'); planning_item_id=db.Column(db.Integer,db.ForeignKey('planning_items.id'))
    batch=db.relationship('Batch'); subject=db.relationship('Subject'); faculty_assignments=db.relationship('ClassFaculty',cascade='all, delete-orphan',lazy='selectin'); logbook=db.relationship('LogbookEntry',uselist=False,back_populates='class_session',cascade='all, delete-orphan')
class ClassFaculty(db.Model):
    __tablename__='class_faculty'
    id=db.Column(db.Integer,primary_key=True); class_session_id=db.Column(db.Integer,db.ForeignKey('class_sessions.id',ondelete='CASCADE'),nullable=False); faculty_id=db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False); faculty=db.relationship('User')
    __table_args__=(db.UniqueConstraint('class_session_id','faculty_id',name='uq_class_faculty'),)
class LogbookEntry(TimestampMixin,db.Model):
    __tablename__='logbook_entries'
    id=db.Column(db.Integer,primary_key=True); class_session_id=db.Column(db.Integer,db.ForeignKey('class_sessions.id',ondelete='CASCADE'),nullable=False,unique=True); visible_from=db.Column(db.Date,nullable=False); status=db.Column(db.String(30),default='Pending',nullable=False); operations_comment=db.Column(db.Text)
    class_session=db.relationship('ClassSession',back_populates='logbook'); submissions=db.relationship('LogbookSubmission',cascade='all, delete-orphan',lazy='selectin')
class LogbookSubmission(TimestampMixin,db.Model):
    __tablename__='logbook_submissions'
    id=db.Column(db.Integer,primary_key=True); logbook_id=db.Column(db.Integer,db.ForeignKey('logbook_entries.id',ondelete='CASCADE'),nullable=False); faculty_id=db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False); actual_topic=db.Column(db.Text,nullable=False); lecture_status=db.Column(db.String(30),nullable=False); next_dpp_topic=db.Column(db.Text); faculty_comments=db.Column(db.Text); confirmed=db.Column(db.Boolean,nullable=False,default=False); confirmed_at=db.Column(db.DateTime(timezone=True)); submitted_at=db.Column(db.DateTime(timezone=True),default=utcnow); faculty=db.relationship('User')
    __table_args__=(db.UniqueConstraint('logbook_id','faculty_id',name='uq_logbook_faculty_submission'),)
class OperationsComment(TimestampMixin,db.Model):
    __tablename__='operations_comments'
    id=db.Column(db.Integer,primary_key=True); logbook_id=db.Column(db.Integer,db.ForeignKey('logbook_entries.id',ondelete='CASCADE'),nullable=False); author_id=db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False); comment=db.Column(db.Text,nullable=False); author=db.relationship('User')
class CorrectionRequest(TimestampMixin,db.Model):
    __tablename__='correction_requests'
    id=db.Column(db.Integer,primary_key=True); submission_id=db.Column(db.Integer,db.ForeignKey('logbook_submissions.id'),nullable=False); faculty_id=db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False); requested_values=db.Column(db.JSON,nullable=False); reason=db.Column(db.Text,nullable=False); status=db.Column(db.String(30),default='Pending',nullable=False); reviewed_by=db.Column(db.Integer,db.ForeignKey('users.id')); review_reason=db.Column(db.Text); submission=db.relationship('LogbookSubmission'); faculty=db.relationship('User',foreign_keys=[faculty_id])
class CompletionRequest(TimestampMixin,db.Model):
    __tablename__='completion_requests'
    id=db.Column(db.Integer,primary_key=True); batch_syllabus_id=db.Column(db.Integer,db.ForeignKey('batch_syllabus.id'),nullable=False); faculty_id=db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False); completion_date=db.Column(db.Date,nullable=False); academic_remarks=db.Column(db.Text); status=db.Column(db.String(30),default='Pending Approval',nullable=False); reviewed_by=db.Column(db.Integer,db.ForeignKey('users.id')); rejection_reason=db.Column(db.Text); syllabus=db.relationship('BatchSyllabus'); faculty=db.relationship('User',foreign_keys=[faculty_id])
class PlanningItem(TimestampMixin,db.Model):
    __tablename__='planning_items'
    id=db.Column(db.Integer,primary_key=True); batch_syllabus_id=db.Column(db.Integer,db.ForeignKey('batch_syllabus.id'),nullable=False); faculty_id=db.Column(db.Integer,db.ForeignKey('users.id')); target_date=db.Column(db.Date); planned_class_count=db.Column(db.Integer,default=1); priority=db.Column(db.String(20),default='Medium'); status=db.Column(db.String(30),default='Planned'); remarks=db.Column(db.Text); batch_syllabus=db.relationship('BatchSyllabus'); faculty=db.relationship('User')
class AuditLog(db.Model):
    __tablename__='audit_logs'
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey('users.id')); action=db.Column(db.String(100),nullable=False); entity_type=db.Column(db.String(80)); entity_id=db.Column(db.String(80)); details=db.Column(db.JSON); created_at=db.Column(db.DateTime(timezone=True),nullable=False,default=utcnow); user=db.relationship('User')
class PasswordResetToken(db.Model):
    __tablename__='password_reset_tokens'
    id=db.Column(db.Integer,primary_key=True); user_id=db.Column(db.Integer,db.ForeignKey('users.id',ondelete='CASCADE'),nullable=False); token_hash=db.Column(db.String(255),nullable=False,unique=True); expires_at=db.Column(db.DateTime(timezone=True),nullable=False); used_at=db.Column(db.DateTime(timezone=True)); user=db.relationship('User')

class LogbookRevision(db.Model):
    __tablename__='logbook_revisions'
    id=db.Column(db.Integer,primary_key=True); submission_id=db.Column(db.Integer,db.ForeignKey('logbook_submissions.id',ondelete='CASCADE'),nullable=False); changed_by=db.Column(db.Integer,db.ForeignKey('users.id'),nullable=False); old_values=db.Column(db.JSON,nullable=False); new_values=db.Column(db.JSON,nullable=False); created_at=db.Column(db.DateTime(timezone=True),nullable=False,default=utcnow); submission=db.relationship('LogbookSubmission'); actor=db.relationship('User')
