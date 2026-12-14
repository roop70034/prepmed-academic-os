from datetime import date,datetime,time,timedelta,timezone
from io import BytesIO
from flask import Blueprint,render_template,request,redirect,url_for,flash,abort,send_file,jsonify
from flask_login import login_required,current_user
from sqlalchemy import and_,or_,extract
from .extensions import db
from .models import *
from .security import roles_required,any_role
bp=Blueprint('main',__name__)
OPS=('super_admin','operations_admin'); ACADEMIC=('super_admin','academic_admin'); ADMIN=('super_admin',); READ=('super_admin','operations_admin','academic_admin','management')
def audit(action,typ=None,eid=None,details=None): db.session.add(AuditLog(user_id=current_user.id,action=action,entity_type=typ,entity_id=str(eid) if eid else None,details=details))
def faculty_ids(cls): return [x.faculty_id for x in cls.faculty_assignments]
def refresh_logbook_statuses():
 today=date.today()
 for lb in LogbookEntry.query.all():
  if lb.class_session.status=='Cancelled': lb.status='Cancelled'; continue
  assigned=faculty_ids(lb.class_session)
  confirmed=[x.faculty_id for x in lb.submissions if x.confirmed]
  if assigned and all(fid in confirmed for fid in assigned): lb.status='Submitted'
  elif lb.status not in ('Correction Requested','Corrected'):
   lb.status='Overdue' if today>=lb.visible_from+timedelta(days=1) else 'Pending'
 db.session.commit()
def my_class_query():
 q=ClassSession.query
 if current_user.has_role('faculty') and not current_user.has_role(*OPS): q=q.join(ClassFaculty).filter(ClassFaculty.faculty_id==current_user.id)
 return q
@bp.get('/dashboard')
@login_required
def dashboard():
 refresh_logbook_statuses(); today=date.today()
 faculty_only=current_user.has_role('faculty') and not current_user.has_role('super_admin','operations_admin','academic_admin','management')
 if faculty_only:
  my_ids=[x.class_session_id for x in ClassFaculty.query.filter_by(faculty_id=current_user.id).all()]
  total_classes=ClassSession.query.filter(ClassSession.id.in_(my_ids),ClassSession.status!='Cancelled').count()
  my_log_ids=[x.id for x in LogbookEntry.query.filter(LogbookEntry.class_session_id.in_(my_ids)).all()]
  total_log=len(my_log_ids); submitted=LogbookEntry.query.filter(LogbookEntry.id.in_(my_log_ids),LogbookEntry.status=='Submitted').count(); pending=total_log-submitted
  allowed_ids=[x.batch_id for x in BatchSubject.query.filter_by(faculty_id=current_user.id).all()]
  batches=Batch.query.filter(Batch.id.in_(allowed_ids),Batch.status=='Active').all()
 else:
  total_classes=ClassSession.query.filter(ClassSession.status!='Cancelled').count(); total_log=LogbookEntry.query.count(); submitted=LogbookEntry.query.filter_by(status='Submitted').count(); pending=total_log-submitted
  batches=Batch.query.filter_by(status='Active').all()
 batch_stats=[]
 for b in batches:
  rows=BatchSyllabus.query.filter_by(batch_id=b.id).all(); done=sum(1 for x in rows if x.status=='Completed'); batch_stats.append({'name':b.name,'done':done,'total':len(rows),'pct':round(done/len(rows)*100,1) if rows else 0})
 if current_user.has_role('faculty') and not current_user.has_role(*OPS):
  classes=my_class_query().filter(ClassSession.class_date==today).order_by(ClassSession.start_time).all()
 else: classes=ClassSession.query.filter_by(class_date=today).order_by(ClassSession.start_time).all()
 return render_template('dashboard.html',today=today,total_classes=total_classes,total_log=total_log,submitted=submitted,pending=pending,batch_stats=batch_stats,classes=classes)
@bp.route('/change-password',methods=['GET','POST'])
@login_required
def change_password():
 if request.method=='POST':
  p=request.form.get('password','')
  if len(p)<12: flash('Use at least 12 characters.','danger')
  else: current_user.set_password(p); current_user.must_change_password=False; audit('password_changed','user',current_user.id); db.session.commit(); flash('Password updated.','success'); return redirect(url_for('main.dashboard'))
 return render_template('change_password.html')
@bp.route('/users',methods=['GET','POST'])
@roles_required(*ADMIN)
def users():
 if request.method=='POST':
  email=request.form.get('email','').strip().lower()
  if User.query.filter_by(email=email).first(): flash('Email already exists.','danger')
  else:
   u=User(full_name=request.form.get('full_name','').strip(),email=email,phone=request.form.get('phone'),centre_id=int(request.form['centre_id']) if request.form.get('centre_id') else None,active=True); u.set_password(request.form.get('password','Temp#Change12345')); u.roles=[Role.query.get(int(x)) for x in request.form.getlist('roles') if Role.query.get(int(x))]; db.session.add(u); db.session.flush(); audit('user_created','user',u.id); db.session.commit(); flash('User created. Ask them to change the temporary password.','success'); return redirect(url_for('main.users'))
 return render_template('users.html',users=User.query.order_by(User.full_name).all(),roles=Role.query.all(),centres=Centre.query.all())
@bp.post('/users/<int:uid>/toggle')
@roles_required(*ADMIN)
def user_toggle(uid):
 u=User.query.get_or_404(uid); u.active=not u.active; audit('user_status_changed','user',uid,{'active':u.active}); db.session.commit(); return redirect(url_for('main.users'))
@bp.route('/setup',methods=['GET','POST'])
@roles_required('super_admin','operations_admin')
def setup():
 if request.method=='POST':
  kind=request.form.get('kind')
  try:
   if kind=='centre': db.session.add(Centre(name=request.form['name'],address=request.form.get('address')))
   elif kind=='year': db.session.add(AcademicYear(name=request.form['name'],start_date=date.fromisoformat(request.form['start_date']),end_date=date.fromisoformat(request.form['end_date'])))
   elif kind=='subject':
    subject=Subject(name=request.form['name']); db.session.add(subject); db.session.flush()
    for batch in Batch.query.all():
     db.session.add(BatchSubject(batch_id=batch.id,subject_id=subject.id))
   elif kind=='batch':
    batch=Batch(name=request.form['name'],batch_type=request.form.get('batch_type'),academic_year_id=int(request.form['academic_year_id']),centre_id=int(request.form['centre_id']) if request.form.get('centre_id') else None,start_date=date.fromisoformat(request.form['start_date']) if request.form.get('start_date') else None,end_date=date.fromisoformat(request.form['end_date']) if request.form.get('end_date') else None); db.session.add(batch); db.session.flush()
    for subject in Subject.query.filter_by(active=True).all():
     db.session.add(BatchSubject(batch_id=batch.id,subject_id=subject.id))
     for ch in Chapter.query.filter_by(subject_id=subject.id).all(): db.session.add(BatchSyllabus(batch_id=batch.id,chapter_id=ch.id))
   elif kind=='chapter':
    chapter=Chapter(subject_id=int(request.form['subject_id']),name=request.form['name'],chapter_number=int(request.form['chapter_number']) if request.form.get('chapter_number') else None,syllabus_version=request.form.get('version') or 'NEET-UG'); db.session.add(chapter); db.session.flush()
    for mapping in BatchSubject.query.filter_by(subject_id=chapter.subject_id).all(): db.session.add(BatchSyllabus(batch_id=mapping.batch_id,chapter_id=chapter.id))
   elif kind=='mapping':
    batch_id=int(request.form['batch_id']); subject_id=int(request.form['subject_id']); faculty_id=int(request.form['faculty_id']) if request.form.get('faculty_id') else None
    mapping=BatchSubject.query.filter_by(batch_id=batch_id,subject_id=subject_id).first()
    if mapping: mapping.faculty_id=faculty_id
    else: db.session.add(BatchSubject(batch_id=batch_id,subject_id=subject_id,faculty_id=faculty_id))
    db.session.flush()
    for ch in Chapter.query.filter_by(subject_id=subject_id).all():
     if not BatchSyllabus.query.filter_by(batch_id=batch_id,chapter_id=ch.id).first(): db.session.add(BatchSyllabus(batch_id=batch_id,chapter_id=ch.id))
   db.session.flush(); audit('master_data_created',kind); db.session.commit(); flash('Saved successfully.','success')
  except Exception as e: db.session.rollback(); flash('Could not save. Check duplicate names and required fields.','danger')
  return redirect(url_for('main.setup'))
 return render_template('setup.html',centres=Centre.query.all(),years=AcademicYear.query.all(),batches=Batch.query.all(),subjects=Subject.query.all(),chapters=Chapter.query.all(),faculty=User.query.filter(User.roles.any(Role.name=='faculty'),User.active==True).all(),mappings=BatchSubject.query.all())
@bp.route('/classes',methods=['GET','POST'])
@roles_required(*OPS)
def classes():
 if request.method=='POST':
  try:
   b=Batch.query.get_or_404(int(request.form['batch_id'])); s=Subject.query.get_or_404(int(request.form['subject_id'])); d=date.fromisoformat(request.form['class_date']); st=time.fromisoformat(request.form['start_time']); en=time.fromisoformat(request.form['end_time']); fids=[int(x) for x in request.form.getlist('faculty_ids')]
   if en<=st: raise ValueError('End time must be after start time')
   duplicate=ClassSession.query.filter_by(batch_id=b.id,subject_id=s.id,class_date=d,start_time=st,end_time=en).filter(ClassSession.status!='Cancelled').first()
   if duplicate: raise ValueError(f'Duplicate class schedule detected (class #{duplicate.id})')
   if not fids: raise ValueError('Assign at least one faculty')
   if not BatchSubject.query.filter_by(batch_id=b.id,subject_id=s.id).first(): raise ValueError('Subject is not mapped to this batch')
   for fid in fids:
    clash=ClassSession.query.join(ClassFaculty).filter(ClassFaculty.faculty_id==fid,ClassSession.class_date==d,ClassSession.status!='Cancelled',ClassSession.start_time<en,ClassSession.end_time>st).first()
    if clash: raise ValueError(f'Faculty schedule overlaps with class #{clash.id}')
   c=ClassSession(batch_id=b.id,subject_id=s.id,class_date=d,start_time=st,end_time=en,lecture_number=request.form.get('lecture_number'),planned_topic=request.form.get('planned_topic'),class_type=request.form.get('class_type') or 'Regular Class'); db.session.add(c); db.session.flush()
   for fid in fids: db.session.add(ClassFaculty(class_session_id=c.id,faculty_id=fid))
   lb=LogbookEntry(class_session_id=c.id,visible_from=d+timedelta(days=1)); db.session.add(lb); audit('class_scheduled','class_session',c.id,{'faculty_ids':fids}); db.session.commit(); flash('Class scheduled. Its logbook becomes available to faculty on the following day.','success')
  except Exception as e: db.session.rollback(); flash(str(e),'danger')
  return redirect(url_for('main.classes'))
 return render_template('classes.html',classes=ClassSession.query.order_by(ClassSession.class_date.desc(),ClassSession.start_time).limit(300).all(),batches=Batch.query.all(),subjects=Subject.query.all(),faculty=User.query.filter(User.roles.any(Role.name=='faculty'),User.active==True).all())
@bp.post('/classes/<int:cid>/status')
@roles_required(*OPS)
def class_status(cid):
 c=ClassSession.query.get_or_404(cid); c.status=request.form.get('status','Scheduled'); audit('class_status_changed','class_session',cid,{'status':c.status}); db.session.commit(); return redirect(url_for('main.classes'))
@bp.get('/logbooks')
@login_required
def logbooks():
 if not any_role(*READ,'faculty'): abort(403)
 refresh_logbook_statuses(); q=LogbookEntry.query.join(ClassSession)
 if current_user.has_role('faculty') and not current_user.has_role(*OPS): q=q.join(ClassFaculty).filter(ClassFaculty.faculty_id==current_user.id)
 if request.args.get('status'): q=q.filter(LogbookEntry.status==request.args['status'])
 rows=q.order_by(ClassSession.class_date.desc()).limit(500).all()
 return render_template('logbooks.html',rows=rows,today=date.today())
@bp.get('/logbooks/<int:lid>')
@login_required
def logbook_detail(lid):
 lb=LogbookEntry.query.get_or_404(lid); cls=lb.class_session
 if current_user.has_role('faculty') and not current_user.has_role(*OPS) and current_user.id not in faculty_ids(cls): abort(403)
 if not any_role(*READ,'faculty'): abort(403)
 available=date.today()>=lb.visible_from
 submissions=lb.submissions
 revisions=LogbookRevision.query.join(LogbookSubmission).filter(LogbookSubmission.logbook_id==lid).order_by(LogbookRevision.created_at.desc()).all()
 mine=next((x for x in submissions if x.faculty_id==current_user.id),None)
 return render_template('logbook_detail.html',lb=lb,available=available,mine=mine,revisions=revisions)
@bp.post('/logbooks/<int:lid>/submit')
@roles_required('faculty','super_admin')
def logbook_submit(lid):
 lb=LogbookEntry.query.get_or_404(lid); cls=lb.class_session
 if cls.status=='Cancelled': abort(409)
 if current_user.id not in faculty_ids(cls) and not current_user.has_role('super_admin'): abort(403)
 if date.today()<lb.visible_from: abort(403)
 if not request.form.get('confirm'): flash('You must confirm this specific class submission.','danger'); return redirect(url_for('main.logbook_detail',lid=lid))
 if not request.form.get('actual_topic','').strip(): flash('Actual topic is required.','danger'); return redirect(url_for('main.logbook_detail',lid=lid))
 prior=LogbookSubmission.query.filter_by(logbook_id=lid,faculty_id=current_user.id).first()
 if prior: flash('This class submission is already confirmed. Raise a correction request instead of overwriting it.','warning'); return redirect(url_for('main.logbook_detail',lid=lid))
 sub=LogbookSubmission(logbook_id=lid,faculty_id=current_user.id,actual_topic=request.form['actual_topic'].strip(),lecture_status=request.form['lecture_status'],next_dpp_topic=request.form.get('next_dpp_topic'),faculty_comments=request.form.get('faculty_comments'),confirmed=True,confirmed_at=datetime.now(timezone.utc)); db.session.add(sub); db.session.flush()
 required=faculty_ids(cls); confirmed=[x.faculty_id for x in LogbookSubmission.query.filter_by(logbook_id=lid,confirmed=True).all()]
 lb.status='Submitted' if all(x in confirmed for x in required) else 'Pending'
 audit('logbook_confirmed','logbook',lid,{'submission_id':sub.id,'faculty_id':current_user.id,'class_id':cls.id}); db.session.commit(); flash('Your confirmation for this class has been recorded.','success'); return redirect(url_for('main.logbook_detail',lid=lid))
@bp.post('/logbooks/<int:lid>/comment')
@roles_required(*OPS)
def logbook_comment(lid):
 lb=LogbookEntry.query.get_or_404(lid); text=request.form.get('comment','').strip()
 if text: lb.operations_comment=text; db.session.add(OperationsComment(logbook_id=lid,author_id=current_user.id,comment=text)); audit('operations_comment_added','logbook',lid); db.session.commit()
 return redirect(url_for('main.logbook_detail',lid=lid))
@bp.post('/logbooks/<int:lid>/correction')
@roles_required('faculty','super_admin')
def correction_request(lid):
 lb=LogbookEntry.query.get_or_404(lid); sub=LogbookSubmission.query.filter_by(logbook_id=lid,faculty_id=current_user.id).first_or_404()
 if not sub.confirmed: abort(400)
 reason=request.form.get('reason','').strip()
 if not reason: flash('A correction reason is required.','danger'); return redirect(url_for('main.logbook_detail',lid=lid))
 values={k:request.form.get(k) for k in ['actual_topic','lecture_status','next_dpp_topic','faculty_comments']}; req=CorrectionRequest(submission_id=sub.id,faculty_id=current_user.id,requested_values=values,reason=reason); db.session.add(req); lb.status='Correction Requested'; audit('correction_requested','correction_request'); db.session.commit(); flash('Correction request submitted for Operations review.','success'); return redirect(url_for('main.logbook_detail',lid=lid))
@bp.get('/corrections')
@login_required
def corrections():
 q=CorrectionRequest.query
 if current_user.has_role('faculty') and not current_user.has_role(*OPS): q=q.filter_by(faculty_id=current_user.id)
 elif not any_role(*OPS): abort(403)
 return render_template('corrections.html',rows=q.order_by(CorrectionRequest.created_at.desc()).all())
@bp.post('/corrections/<int:rid>/review')
@roles_required(*OPS)
def correction_review(rid):
 r=CorrectionRequest.query.get_or_404(rid); decision=request.form.get('decision'); reason=request.form.get('reason')
 if r.status!='Pending': abort(409)
 if decision not in ('Approved','Rejected'): abort(400)
 if decision=='Approved':
  old_values={k:getattr(r.submission,k) for k in ['actual_topic','lecture_status','next_dpp_topic','faculty_comments']}
  for k,v in r.requested_values.items(): setattr(r.submission,k,v)
  db.session.add(LogbookRevision(submission_id=r.submission_id,changed_by=current_user.id,old_values=old_values,new_values=r.requested_values))
  r.submission.updated_at=datetime.now(timezone.utc); r.status='Approved'
 else: r.status='Rejected'
 r.reviewed_by=current_user.id; r.review_reason=reason
 lb=LogbookEntry.query.get(r.submission.logbook_id); lb.status='Corrected' if decision=='Approved' else 'Submitted'; audit('correction_reviewed','correction_request',rid,{'decision':decision,'reason':reason}); db.session.commit(); return redirect(url_for('main.corrections'))
@bp.get('/syllabus')
@login_required
def syllabus():
 if not any_role('super_admin','academic_admin','management','faculty'): abort(403)
 batches=Batch.query.all(); selected=int(request.args.get('batch_id') or (batches[0].id if batches else 0)); rows=BatchSyllabus.query.filter_by(batch_id=selected).all() if selected else []
 subject_stats={}
 for s in Subject.query.all():
  rs=[x for x in rows if x.chapter.subject_id==s.id]; done=sum(x.status=='Completed' for x in rs); subject_stats[s.name]={'done':done,'total':len(rs),'pct':round(done/len(rs)*100,2) if rs else 0}
 done=sum(x.status=='Completed' for x in rows); total=len(rows)
 requests=CompletionRequest.query.join(BatchSyllabus).filter(BatchSyllabus.batch_id==selected).order_by(CompletionRequest.created_at.desc()).all() if selected else []
 return render_template('syllabus.html',batches=batches,selected=selected,rows=rows,subject_stats=subject_stats,pct=round(done/total*100,2) if total else 0,requests=requests)
@bp.post('/syllabus/request')
@roles_required('faculty','super_admin')
def syllabus_request():
 item=BatchSyllabus.query.get_or_404(int(request.form['batch_syllabus_id']))
 mapping=BatchSubject.query.filter_by(batch_id=item.batch_id,subject_id=item.chapter.subject_id).first()
 if not mapping or (mapping.faculty_id and mapping.faculty_id!=current_user.id and not current_user.has_role('super_admin')): abort(403)
 if CompletionRequest.query.filter_by(batch_syllabus_id=item.id,status='Pending Approval').first(): flash('A request is already pending for this chapter.','warning')
 else: db.session.add(CompletionRequest(batch_syllabus_id=item.id,faculty_id=current_user.id,completion_date=date.fromisoformat(request.form['completion_date']),academic_remarks=request.form.get('remarks'))); item.status='Pending Approval'; audit('chapter_completion_requested','batch_syllabus',item.id); db.session.commit(); flash('Chapter completion sent for Academic Admin approval.','success')
 return redirect(url_for('main.syllabus',batch_id=item.batch_id))
@bp.post('/syllabus/approve/<int:rid>')
@roles_required(*ACADEMIC)
def syllabus_approve(rid):
 r=CompletionRequest.query.get_or_404(rid); decision=request.form.get('decision')
 if r.status!='Pending Approval': abort(409)
 r.reviewed_by=current_user.id
 if decision=='Approved':
  r.status='Approved'; r.syllabus.status='Completed'; r.syllabus.academic_remarks=r.academic_remarks
  for plan in PlanningItem.query.filter_by(batch_syllabus_id=r.batch_syllabus_id).all(): plan.status='Completed'
 else:
  rejection=request.form.get('reason','').strip()
  if not rejection: flash('A rejection reason is required.','danger'); return redirect(url_for('main.syllabus',batch_id=r.syllabus.batch_id))
  r.status='Rejected'; r.syllabus.status='Rework Required'; r.rejection_reason=rejection
 audit('chapter_completion_reviewed','completion_request',rid,{'decision':decision}); db.session.commit(); return redirect(url_for('main.syllabus',batch_id=r.syllabus.batch_id))
@bp.route('/planning',methods=['GET','POST'])
@roles_required(*ACADEMIC)
def planning():
 if request.method=='POST':
  item=BatchSyllabus.query.get_or_404(int(request.form['batch_syllabus_id'])); p=PlanningItem(batch_syllabus_id=item.id,faculty_id=int(request.form['faculty_id']) if request.form.get('faculty_id') else None,target_date=date.fromisoformat(request.form['target_date']) if request.form.get('target_date') else None,planned_class_count=int(request.form.get('planned_class_count') or 1),priority=request.form.get('priority','Medium'),remarks=request.form.get('remarks')); item.status='Ongoing' if item.status=='Not Started' else item.status; db.session.add(p); audit('academic_plan_created','planning_item'); db.session.commit(); flash('Academic plan created.','success'); return redirect(url_for('main.planning'))
 plans=PlanningItem.query.order_by(PlanningItem.target_date).all()
 for plan in plans:
  if plan.status not in ('Completed','Delayed') and plan.target_date and plan.target_date<date.today(): plan.status='Delayed'
 db.session.commit()
 scheduled_counts={p.id:ClassSession.query.filter_by(planning_item_id=p.id).count() for p in plans}
 return render_template('planning.html',plans=plans,scheduled_counts=scheduled_counts,items=BatchSyllabus.query.filter(BatchSyllabus.status.in_(['Not Started','Ongoing','Rework Required'])).all(),faculty=User.query.filter(User.roles.any(Role.name=='faculty'),User.active==True).all(),classes=ClassSession.query.all())
@bp.post('/planning/<int:pid>/generate')
@roles_required(*OPS)
def generate_plan_classes(pid):
 p=PlanningItem.query.get_or_404(pid); item=p.batch_syllabus
 if not p.faculty_id: flash('Assign faculty to the plan first.','danger'); return redirect(url_for('main.planning'))
 try:
  d=date.fromisoformat(request.form['class_date']); st=time.fromisoformat(request.form['start_time']); en=time.fromisoformat(request.form['end_time'])
  if en<=st: raise ValueError('End must be later than start')
  duplicate=ClassSession.query.filter_by(batch_id=item.batch_id,subject_id=item.chapter.subject_id,class_date=d,start_time=st,end_time=en).filter(ClassSession.status!='Cancelled').first()
  if duplicate: raise ValueError(f'Duplicate class schedule detected (class #{duplicate.id})')
  clash=ClassSession.query.join(ClassFaculty).filter(ClassFaculty.faculty_id==p.faculty_id,ClassSession.class_date==d,ClassSession.status!='Cancelled',ClassSession.start_time<en,ClassSession.end_time>st).first()
  if clash: raise ValueError(f'Faculty schedule overlaps class #{clash.id}')
  c=ClassSession(batch_id=item.batch_id,subject_id=item.chapter.subject_id,class_date=d,start_time=st,end_time=en,planned_topic=item.chapter.name,class_type='Regular Class',planning_item_id=p.id); db.session.add(c); db.session.flush(); db.session.add(ClassFaculty(class_session_id=c.id,faculty_id=p.faculty_id)); db.session.add(LogbookEntry(class_session_id=c.id,visible_from=d+timedelta(days=1))); p.status='In Progress'; audit('plan_class_generated','class_session',c.id,{'planning_item_id':p.id}); db.session.commit(); flash('Class generated with an individual logbook.','success')
 except Exception as e: db.session.rollback(); flash(str(e),'danger')
 return redirect(url_for('main.planning'))
@bp.get('/reports')
@roles_required(*READ)
def reports(): return render_template('reports.html')
@bp.get('/reports/export/<fmt>')
@roles_required(*READ)
def export_report(fmt):
 from openpyxl import Workbook
 from reportlab.lib import colors
 from reportlab.lib.pagesizes import landscape,A4
 from reportlab.platypus import SimpleDocTemplate,Table,TableStyle,Paragraph
 from reportlab.lib.styles import getSampleStyleSheet
 if fmt not in ('xlsx','pdf'): abort(404)
 q=LogbookEntry.query.join(ClassSession).outerjoin(LogbookSubmission)
 if request.args.get('academic_year_id'): q=q.join(Batch).filter(Batch.academic_year_id==int(request.args['academic_year_id']))
 if request.args.get('centre_id'): 
  if not request.args.get('academic_year_id'): q=q.join(Batch)
  q=q.filter(Batch.centre_id==int(request.args['centre_id']))
 if request.args.get('batch_id'): q=q.filter(ClassSession.batch_id==int(request.args['batch_id']))
 if request.args.get('subject_id'): q=q.filter(ClassSession.subject_id==int(request.args['subject_id']))
 if request.args.get('faculty_id'): q=q.filter(LogbookSubmission.faculty_id==int(request.args['faculty_id']))
 if request.args.get('month'): q=q.filter(extract('month',ClassSession.class_date)==int(request.args['month']))
 rows=q.order_by(ClassSession.class_date,ClassSession.start_time).all(); data=[['Date','Day','Batch','Subject','Faculty','Time','Lecture No.','Actual Topic','Next DPP Topic','Faculty Comments','Faculty Confirmation','Confirmation Time','Operations Comment']]
 for lb in rows:
  c=lb.class_session
  for sub in lb.submissions or [None]:
   data.append([c.class_date.isoformat(),c.class_date.strftime('%A'),c.batch.name,c.subject.name,sub.faculty.full_name if sub else '',f'{c.start_time:%H:%M}-{c.end_time:%H:%M}',c.lecture_number or '',sub.actual_topic if sub else '',sub.next_dpp_topic if sub else '',sub.faculty_comments if sub else '', 'Yes' if sub and sub.confirmed else 'No',sub.confirmed_at.strftime('%Y-%m-%d %H:%M') if sub and sub.confirmed_at else '',lb.operations_comment or ''])
 out=BytesIO()
 if fmt=='xlsx':
  wb=Workbook(); ws=wb.active; ws.title='Monthly Logbook'
  for row in data: ws.append(row)
  ws.freeze_panes='A2'; ws.auto_filter.ref=ws.dimensions
  for col in ws.columns:
   letter=col[0].column_letter; ws.column_dimensions[letter].width=min(max(max(len(str(c.value or '')) for c in col)+2,12),42)
  wb.save(out); mime='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'; name='prepmed-logbook.xlsx'
 else:
  doc=SimpleDocTemplate(out,pagesize=landscape(A4)); styles=getSampleStyleSheet(); t=Table(data,repeatRows=1)
  t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#102b4e')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTSIZE',(0,0),(-1,-1),6),('GRID',(0,0),(-1,-1),.25,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP')]))
  doc.build([Paragraph('PrepMed Academic OS — Digital Logbook',styles['Title']),t]); mime='application/pdf'; name='prepmed-logbook.pdf'
 out.seek(0); return send_file(out,mimetype=mime,as_attachment=True,download_name=name)
@bp.get('/api/summary')
@roles_required(*READ)
def api_summary():
 batches=Batch.query.all(); data=[]
 for b in batches:
  items=BatchSyllabus.query.filter_by(batch_id=b.id).all(); done=sum(x.status=='Completed' for x in items); data.append({'batch':b.name,'completed':done,'total':len(items),'percent':round(done/len(items)*100,2) if items else 0})
 return jsonify(data)
