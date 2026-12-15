from flask import Blueprint,render_template,request,redirect,url_for,flash
from flask_login import login_user,logout_user,login_required,current_user
from .extensions import db,limiter
from .models import User,AuditLog
bp=Blueprint('auth',__name__,url_prefix='/auth')
@bp.route('/login',methods=['GET','POST'])
@limiter.limit('5 per minute',methods=['POST'])
def login():
    if current_user.is_authenticated: return redirect(url_for('main.dashboard'))
    if request.method=='POST':
        user=User.query.filter_by(email=request.form.get('email','').strip().lower()).first()
        if not user or not user.check_password(request.form.get('password','')) or not user.active:
            flash('Email or password is incorrect.','danger'); return render_template('login.html'),401
        login_user(user,remember=bool(request.form.get('remember')))
        db.session.add(AuditLog(user_id=user.id,action='login',entity_type='user',entity_id=str(user.id))); db.session.commit()
        return redirect(url_for('main.change_password') if user.must_change_password else url_for('main.dashboard'))
    return render_template('login.html')
@bp.post('/logout')
@login_required
def logout():
    db.session.add(AuditLog(user_id=current_user.id,action='logout',entity_type='user',entity_id=str(current_user.id))); db.session.commit(); logout_user(); return redirect(url_for('auth.login'))
