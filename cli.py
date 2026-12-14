import click,os
from flask.cli import with_appcontext
from .extensions import db
from .models import Role,User,Centre,AcademicYear,Subject,Batch,Chapter,BatchSubject,BatchSyllabus
from datetime import date
ROLE_DATA=[('super_admin','Full system access'),('operations_admin','Scheduling and logbook operations'),('academic_admin','Syllabus approvals and planning'),('faculty','Assigned classes and personal logbooks'),('management','Read-only dashboards')]
def register_cli(app):
 @app.cli.command('init-db')
 @with_appcontext
 def init_db():
    db.create_all()
    for n,d in ROLE_DATA:
     if not Role.query.filter_by(name=n).first(): db.session.add(Role(name=n,description=d))
    db.session.commit(); click.echo('Database tables and roles are ready.')
 @app.cli.command('create-admin')
 @click.option('--name',prompt='Full name')
 @click.option('--email',prompt='Email')
 @click.password_option()
 @with_appcontext
 def create_admin(name,email,password):
    email=email.strip().lower()
    if User.query.filter_by(email=email).first(): raise click.ClickException('Email already exists')
    role=Role.query.filter_by(name='super_admin').first()
    if not role: raise click.ClickException('Run init-db first')
    u=User(full_name=name,email=email,must_change_password=False); u.set_password(password); u.roles.append(role); db.session.add(u); db.session.commit(); click.echo('Super admin created.')
 @app.cli.command('seed-demo')
 @with_appcontext
 def seed_demo():
    from datetime import datetime, timedelta, time, timezone
    from .models import ClassSession,ClassFaculty,LogbookEntry,LogbookSubmission,CompletionRequest
    db.create_all()
    for n,d in ROLE_DATA:
     if not Role.query.filter_by(name=n).first(): db.session.add(Role(name=n,description=d))
    db.session.commit()
    if User.query.filter_by(email='admin@prepmed.local').first(): click.echo('Demo already seeded'); return
    centre=Centre(name='Kolkata Main Centre'); year=AcademicYear(name='2026-2027',start_date=date(2026,4,1),end_date=date(2027,3,31)); db.session.add_all([centre,year]); db.session.flush()
    subs=[]
    for n in ['Physics','Chemistry','Botany','Zoology']:
     s=Subject(name=n); db.session.add(s); subs.append(s)
    db.session.flush(); roles={r.name:r for r in Role.query.all()}
    demo=[('admin@prepmed.local','PrepMed Admin','super_admin'),('ops@prepmed.local','Operations Demo','operations_admin'),('academic@prepmed.local','Academic Admin Demo','academic_admin'),('faculty@prepmed.local','Faculty Demo','faculty'),('management@prepmed.local','Management Demo','management')]
    users={}
    for email,name,role_name in demo:
     u=User(email=email,full_name=name,centre_id=centre.id,must_change_password=True); u.set_password('PrepMed@2026'); u.roles.append(roles[role_name]); db.session.add(u); users[role_name]=u
    db.session.flush()
    chapter_map={}
    for subject in subs:
     chapter_map[subject.id]=[]
     for i in range(1,5):
      ch=Chapter(subject_id=subject.id,name=f'{subject.name} Chapter {i}',chapter_number=i); db.session.add(ch); db.session.flush(); chapter_map[subject.id].append(ch)
    batches=[]
    for bn in ['Avenger 2029','Durjoy 2029','Rudra 2027']:
     b=Batch(name=bn,batch_type='NEET',academic_year_id=year.id,centre_id=centre.id,status='Active'); db.session.add(b); db.session.flush(); batches.append(b)
     for subject in subs:
      db.session.add(BatchSubject(batch_id=b.id,subject_id=subject.id,faculty_id=users['faculty'].id))
      for ch in chapter_map[subject.id]:
       status='Completed' if ch.chapter_number==1 else ('Ongoing' if ch.chapter_number==2 else 'Pending Approval' if ch.chapter_number==3 else 'Not Started')
       bs=BatchSyllabus(batch_id=b.id,chapter_id=ch.id,status=status); db.session.add(bs); db.session.flush()
       if status=='Pending Approval': db.session.add(CompletionRequest(batch_syllabus_id=bs.id,faculty_id=users['faculty'].id,completion_date=date.today()-timedelta(days=1),academic_remarks='Demo chapter completion request'))
    db.session.flush()
    batch=batches[0]; physics=subs[0]
    samples=[(date.today()-timedelta(days=3),time(10,0),time(11,0),'Submitted'),(date.today()-timedelta(days=1),time(11,0),time(12,0),'Pending'),(date.today(),time(12,0),time(13,0),'Pending')]
    for class_date,st,en,status in samples:
     c=ClassSession(batch_id=batch.id,subject_id=physics.id,class_date=class_date,start_time=st,end_time=en,lecture_number='01',planned_topic='Demo: Motion in a Straight Line',class_type='Regular Class'); db.session.add(c); db.session.flush(); db.session.add(ClassFaculty(class_session_id=c.id,faculty_id=users['faculty'].id)); lb=LogbookEntry(class_session_id=c.id,visible_from=class_date+timedelta(days=1),status=status); db.session.add(lb); db.session.flush()
     if status=='Submitted': db.session.add(LogbookSubmission(logbook_id=lb.id,faculty_id=users['faculty'].id,actual_topic='Velocity and acceleration',lecture_status='Completed',next_dpp_topic='Equations of motion',faculty_comments='Demo submission',confirmed=True,confirmed_at=datetime.now(timezone.utc)))
    db.session.commit(); click.echo('Demo seeded. Login: admin@prepmed.local / PrepMed@2026. Change this password immediately; local development only.')
