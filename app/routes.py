from datetime import date, datetime
from flask import Blueprint, render_template, request, redirect, url_for, flash, abort
from flask_login import login_user, logout_user, login_required, current_user
from sqlalchemy.exc import IntegrityError
from sqlalchemy import or_
from .extensions import db
from .models import *
from .services import audit, refresh_notifications

bp = Blueprint("main", __name__)

def admin_required():
    if not current_user.is_authenticated or current_user.role != "admin":
        abort(403)


def notify_loan_created(loan_type, borrower, loan_id):
    message = f"Novo empréstimo ({loan_type}) registrado para {borrower} por {current_user.name}."
    db.session.add(Notification(kind="emprestimo_criado", message=message))

@bp.before_app_request
def require_initial_admin():
    if request.endpoint in ("static", "main.setup_admin"):
        return None
    if User.query.filter_by(role="admin", active=True).count() == 0:
        return redirect(url_for("main.setup_admin"))

@bp.route("/setup-admin", methods=["GET", "POST"])
def setup_admin():
    if User.query.filter_by(role="admin", active=True).count() > 0:
        return redirect(url_for("main.login"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        
        if not all((name, username, email, password)) or len(password) < 10:
            flash("Preencha todos os campos e use uma senha com pelo menos 10 caracteres.", "danger")
        else:
            user = User(name=name, username=username, email=email, role="admin", active=True)
            user.set_password(password)
            db.session.add(user)
            try:
                db.session.commit()
                login_user(user)
                return redirect(url_for("main.dashboard"))
            except IntegrityError:
                db.session.rollback()
                flash("Login ou e-mail já em uso.", "danger")
    return render_template("setup_admin.html")

@bp.route("/login", methods=["GET","POST"])
def login():
    if current_user.is_authenticated: 
        return redirect(url_for("main.dashboard"))
    if request.method == "POST":
        user = User.query.filter_by(username=request.form.get("username","").strip()).first()
        if user and user.active and user.check_password(request.form.get("password","")):
            login_user(user)
            return redirect(url_for("main.dashboard"))
        flash("Usuário ou senha inválidos.", "danger")
    return render_template("login.html")

@bp.route("/logout", methods=["POST"])
@login_required
def logout():
    logout_user()
    return redirect(url_for("main.login"))

@bp.route("/")
@login_required
def dashboard():
    refresh_notifications()
    stats = {
        "activities": Activity.query.filter(Activity.status != "Concluída").count(),
        "loans_today": ContingencyLoan.query.filter_by(loan_date=date.today()).count(),
        "interlibs": InterLibraryLoan.query.filter_by(status="Pendente").count(),
        "notifications": Notification.query.filter(
            ~Notification.reads.any(NotificationRead.user_id == current_user.id)
        ).count()
    }
    return render_template("dashboard.html", stats=stats)

@bp.route("/atividades", methods=["GET", "POST"])
@login_required
def activities():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        description = request.form.get("description", "").strip()
        priority = request.form.get("priority", "Normal")
        if not title or not description:
            flash("Informe o título e a descrição da atividade.", "danger")
        else:
            act = Activity(title=title, description=description, priority=priority, created_by_id=current_user.id)
            db.session.add(act); db.session.flush()
            audit(current_user, "NOVA ATIVIDADE", "Activity", act.id, title)
            db.session.commit(); flash("Atividade registrada.", "success")
            return redirect(url_for("main.activities"))
    rows = Activity.query.order_by(Activity.status, Activity.created_at.desc()).all()
    return render_template("activities.html", rows=rows)

@bp.route("/atividades/<int:id>", methods=["GET", "POST"])
@login_required
def activity_detail(id):
    act = db.get_or_404(Activity, id)
    if request.method == "POST" and "body" in request.form:
        body = request.form.get("body", "").strip()
        if body:
            db.session.add(ActivityMessage(activity_id=act.id, user_id=current_user.id, body=body))
            act.updated_at = datetime.utcnow(); db.session.commit()
            return redirect(url_for("main.activity_detail", id=act.id) + "#chat")
    if request.method == "POST" and "status" in request.form:
        act.status = request.form.get("status"); db.session.commit()
        flash("Status atualizado.", "success")
        return redirect(url_for("main.activity_detail", id=act.id))
    return render_template("activity_detail.html", act=act)

# ==========================================
# ÁREA DE EMPRÉSTIMOS
# ==========================================
@bp.route("/emprestimos")
@login_required
def loans_dashboard():
    return render_template("loans_dashboard.html")

@bp.route("/emprestimos/contingencia", methods=["GET", "POST"])
@login_required
def loan_contingency():
    if request.method == "POST":
        # Captura a data enviada ou usa hoje como padrão
        date_str = request.form.get("loan_date")
        dt_loan = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else date.today()
        
        loan = ContingencyLoan(
            loan_date=dt_loan,
            user_name=request.form["user_name"], user_document=request.form.get("user_document"),
            user_phone=request.form.get("user_phone"), user_registration=request.form.get("user_registration"),
            expected_return_date=datetime.strptime(request.form["expected_return_date"], "%Y-%m-%d").date() if request.form.get("expected_return_date") else None,
            notes=request.form.get("notes"), created_by_id=current_user.id, status="Emprestado"
        )
        db.session.add(loan); db.session.flush()
        book_titles = request.form.getlist("book_title[]"); copy_codes = request.form.getlist("copy_code[]"); item_notes = request.form.getlist("item_notes[]")
        for i in range(len(book_titles)):
            if book_titles[i].strip():
                db.session.add(ContingencyLoanItem(loan_id=loan.id, book_title=book_titles[i], copy_code=copy_codes[i] if i < len(copy_codes) else "", item_notes=item_notes[i] if i < len(item_notes) else ""))
        notify_loan_created("da escola", loan.user_name, loan.id)
        db.session.commit(); flash("Empréstimo registrado!", "success")
        return redirect(url_for("main.loan_contingency"))

    query = ContingencyLoan.query
    term = request.args.get("q", "").strip()
    date_from = request.args.get("data_inicio", "").strip()
    date_to = request.args.get("data_fim", "").strip()
    if term:
        like = f"%{term}%"
        query = query.filter(or_(ContingencyLoan.user_name.ilike(like), ContingencyLoan.user_registration.ilike(like)))
    if date_from:
        try: query = query.filter(ContingencyLoan.loan_date >= datetime.strptime(date_from, "%Y-%m-%d").date())
        except ValueError: date_from = ""
    if date_to:
        try: query = query.filter(ContingencyLoan.loan_date <= datetime.strptime(date_to, "%Y-%m-%d").date())
        except ValueError: date_to = ""

    rows = query.order_by(ContingencyLoan.loan_date.desc(), ContingencyLoan.id.desc()).all()
    return render_template("loan_contingency.html", rows=rows, term=term, date_from=date_from, date_to=date_to, today=date.today())

@bp.route("/emprestimos/contingencia/<int:id>/pergamum", methods=["POST"])
@login_required
def loan_contingency_pergamum_toggle(id):
    loan = db.get_or_404(ContingencyLoan, id)
    ja_cadastrado = loan.pergamum_status in ("Cadastrado", "Sim", "Passado")
    loan.pergamum_status = "Pendente" if ja_cadastrado else "Cadastrado"
    db.session.commit()
    if loan.pergamum_status == "Cadastrado":
        flash("Empréstimo marcado como cadastrado no Pergamum.", "success")
    else:
        flash("Empréstimo voltou para Pendente no Pergamum.", "info")
    return redirect(url_for("main.loan_contingency"))


@bp.route("/emprestimos/contingencia/<int:id>/devolver", methods=["POST"])
@login_required
def loan_contingency_return(id):
    loan = db.get_or_404(ContingencyLoan, id)
    if loan.status == "Devolvido":
        loan.status = "Emprestado"
        loan.returned_at = None
        flash("Empréstimo voltou para Emprestado.", "info")
    else:
        loan.status = "Devolvido"
        loan.returned_at = datetime.utcnow()
        flash("Empréstimo marcado como Devolvido.", "success")
    db.session.commit()
    return redirect(url_for("main.loan_contingency"))

@bp.route("/emprestimos/contingencia/<int:id>")
@login_required
def loan_contingency_detail(id):
    loan = db.get_or_404(ContingencyLoan, id)
    return render_template("loan_contingency_detail.html", loan=loan)

@bp.route("/emprestimos/contingencia/<int:id>/editar", methods=["GET", "POST"])
@login_required
def loan_contingency_edit(id):
    loan = db.get_or_404(ContingencyLoan, id)
    if request.method == "POST":
        date_str = request.form.get("loan_date")
        if date_str:
            loan.loan_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            
        loan.user_name = request.form["user_name"]; loan.user_document = request.form.get("user_document")
        loan.user_phone = request.form.get("user_phone"); loan.user_registration = request.form.get("user_registration")
        loan.notes = request.form.get("notes")
        due = request.form.get("expected_return_date")
        loan.expected_return_date = datetime.strptime(due, "%Y-%m-%d").date() if due else None
        
        for item in loan.items: db.session.delete(item)
        db.session.flush()
        
        book_titles = request.form.getlist("book_title[]"); copy_codes = request.form.getlist("copy_code[]"); item_notes = request.form.getlist("item_notes[]")
        for i in range(len(book_titles)):
            if book_titles[i].strip():
                db.session.add(ContingencyLoanItem(loan_id=loan.id, book_title=book_titles[i], copy_code=copy_codes[i] if i < len(copy_codes) else "", item_notes=item_notes[i] if i < len(item_notes) else ""))
        db.session.commit(); flash("Empréstimo atualizado!", "success")
        return redirect(url_for("main.loan_contingency_detail", id=loan.id))
    return render_template("loan_contingency_edit.html", loan=loan)

@bp.route("/emprestimos/contingencia/<int:id>/excluir", methods=["POST"])
@login_required
def loan_contingency_delete(id):
    loan = db.get_or_404(ContingencyLoan, id)
    db.session.delete(loan); db.session.commit()
    flash("Empréstimo excluído.", "success")
    return redirect(url_for("main.loan_contingency"))

# ==========================================
# INTER-BIBLIOTECAS
# ==========================================
@bp.route("/emprestimos/interbibliotecas", methods=["GET", "POST"])
@login_required
def loan_interlibrary():
    if request.method == "POST":
        date_str = request.form.get("loan_date")
        dt_loan = datetime.strptime(date_str, "%Y-%m-%d").date() if date_str else date.today()
        
        loan = InterLibraryLoan(
            loan_date=dt_loan,
            campus_origin=request.form.get("campus_origin", "").strip(),
            campus_destination=request.form.get("campus_destination", "").strip(),
            requesting_library=request.form["requesting_library"], address=request.form.get("address"),
            phone=request.form.get("phone"), contact_person=request.form.get("contact_person"), contact_email=request.form.get("contact_email"),
            student_name=request.form.get("student_name"), student_registration=request.form.get("student_registration"),
            book_reference=request.form["book_reference"], copy_code=request.form.get("copy_code"),
            item_value=request.form.get("item_value"), notes=request.form.get("notes"),
            created_by_id=current_user.id, status="Emprestado"
        )
        db.session.add(loan)
        notify_loan_created("interbiblioteca", loan.student_name or loan.requesting_library, loan.id)
        db.session.commit(); flash("Empréstimo registrado!", "success")
        return redirect(url_for("main.loan_interlibrary"))
    
    query = InterLibraryLoan.query
    term = request.args.get("q", "").strip()
    date_from = request.args.get("data_inicio", "").strip()
    date_to = request.args.get("data_fim", "").strip()
    if term:
        like = f"%{term}%"
        query = query.filter(or_(InterLibraryLoan.requesting_library.ilike(like), InterLibraryLoan.campus_origin.ilike(like), InterLibraryLoan.campus_destination.ilike(like), InterLibraryLoan.student_name.ilike(like), InterLibraryLoan.student_registration.ilike(like)))
    if date_from:
        try: query = query.filter(InterLibraryLoan.loan_date >= datetime.strptime(date_from, "%Y-%m-%d").date())
        except ValueError: date_from = ""
    if date_to:
        try: query = query.filter(InterLibraryLoan.loan_date <= datetime.strptime(date_to, "%Y-%m-%d").date())
        except ValueError: date_to = ""

    rows = query.order_by(InterLibraryLoan.loan_date.desc(), InterLibraryLoan.id.desc()).all()
    return render_template("loan_interlibrary.html", rows=rows, term=term, date_from=date_from, date_to=date_to)

@bp.route("/emprestimos/interbibliotecas/<int:id>/pergamum", methods=["POST"])
@login_required
def loan_interlibrary_pergamum_toggle(id):
    loan = db.get_or_404(InterLibraryLoan, id)
    # "Sim" era o valor usado pela versão anterior do sistema.
    ja_cadastrado = loan.pergamum_status in ("Cadastrado", "Sim", "Passado")
    loan.pergamum_status = "Pendente" if ja_cadastrado else "Cadastrado"
    db.session.commit()
    if loan.pergamum_status == "Cadastrado":
        flash("Empréstimo marcado como cadastrado no Pergamum.", "success")
    else:
        flash("Empréstimo voltou para Pendente no Pergamum.", "info")
    return redirect(url_for("main.loan_interlibrary"))


@bp.route("/emprestimos/interbibliotecas/<int:id>/devolver", methods=["POST"])
@login_required
def loan_interlibrary_return(id):
    loan = db.get_or_404(InterLibraryLoan, id)
    if loan.status == "Devolvido":
        loan.status = "Emprestado"
        loan.return_date = None
        flash("Empréstimo voltou para Emprestado.", "info")
    else:
        loan.status = "Devolvido"
        loan.return_date = date.today()
        flash("Empréstimo marcado como Devolvido.", "success")
    db.session.commit()
    return redirect(url_for("main.loan_interlibrary"))

@bp.route("/emprestimos/interbibliotecas/<int:id>")
@login_required
def loan_interlibrary_detail(id):
    loan = db.get_or_404(InterLibraryLoan, id)
    return render_template("loan_interlibrary_detail.html", loan=loan)

@bp.route("/emprestimos/interbibliotecas/<int:id>/editar", methods=["GET", "POST"])
@login_required
def loan_interlibrary_edit(id):
    loan = db.get_or_404(InterLibraryLoan, id)
    if request.method == "POST":
        date_str = request.form.get("loan_date")
        if date_str:
            loan.loan_date = datetime.strptime(date_str, "%Y-%m-%d").date()
            
        loan.campus_origin = request.form.get("campus_origin", "").strip()
        loan.campus_destination = request.form.get("campus_destination", "").strip()
        loan.requesting_library = request.form["requesting_library"]; loan.address = request.form.get("address")
        loan.phone = request.form.get("phone"); loan.contact_person = request.form.get("contact_person")
        loan.contact_email = request.form.get("contact_email"); loan.student_name = request.form.get("student_name")
        loan.student_registration = request.form.get("student_registration"); loan.book_reference = request.form["book_reference"]
        loan.copy_code = request.form.get("copy_code"); loan.item_value = request.form.get("item_value")
        loan.notes = request.form.get("notes")
        db.session.commit(); flash("Solicitação atualizada!", "success")
        return redirect(url_for("main.loan_interlibrary_detail", id=loan.id))
    return render_template("loan_interlibrary_edit.html", loan=loan)

@bp.route("/emprestimos/interbibliotecas/<int:id>/excluir", methods=["POST"])
@login_required
def loan_interlibrary_delete(id):
    loan = db.get_or_404(InterLibraryLoan, id)
    db.session.delete(loan); db.session.commit(); flash("Solicitação excluída.", "success")
    return redirect(url_for("main.loan_interlibrary"))

# ==========================================
# CHAT, NOTIFICAÇÕES E USUÁRIOS
# ==========================================
@bp.route("/chat", methods=["GET", "POST"])
@login_required
def chat():
    if request.method == "POST":
        body = request.form.get("body", "").strip()
        if body:
            db.session.add(ChatMessage(user_id=current_user.id, body=body))
            db.session.commit(); return redirect(url_for("main.chat"))
    messages = ChatMessage.query.order_by(ChatMessage.created_at.asc()).limit(200).all()
    return render_template("chat.html", messages=messages)

@bp.route("/notificacoes")
@login_required
def notifications():
    refresh_notifications()
    rows = Notification.query.order_by(Notification.created_at.desc()).all()
    read_ids = {r.notification_id for r in NotificationRead.query.filter_by(user_id=current_user.id).all()}
    return render_template("notifications.html", rows=rows, read_ids=read_ids)

@bp.route("/notificacoes/<int:nid>/lida", methods=["POST"])
@login_required
def notification_read(nid):
    n = db.get_or_404(Notification, nid)
    existing = NotificationRead.query.filter_by(notification_id=n.id, user_id=current_user.id).first()
    if not existing:
        db.session.add(NotificationRead(notification_id=n.id, user_id=current_user.id))
        db.session.commit()
    return redirect(url_for("main.notifications"))

@bp.route("/notificacoes/marcar-todas-lidas", methods=["POST"])
@login_required
def notifications_read_all():
    already_read = {r.notification_id for r in NotificationRead.query.filter_by(user_id=current_user.id).all()}
    unread = Notification.query.filter(~Notification.id.in_(already_read)).all() if already_read else Notification.query.all()
    for n in unread:
        db.session.add(NotificationRead(notification_id=n.id, user_id=current_user.id))
    db.session.commit()
    flash("Todas as notificações foram marcadas como lidas.", "success")
    return redirect(url_for("main.notifications"))

@bp.route("/usuarios", methods=["GET", "POST"])
@login_required
def users():
    admin_required()
    if request.method == "POST":
        password = request.form.get("password", "")
        if len(password) < 10:
            flash("A senha precisa ter pelo menos 10 caracteres.", "danger")
        else:
            u = User(name=request.form["name"], username=request.form["username"].strip(), email=request.form["email"].strip(), role="servidor", active=True)
            u.set_password(password); db.session.add(u)
            try:
                db.session.commit(); flash("Usuário criado.", "success")
            except IntegrityError:
                db.session.rollback(); flash("Login ou e-mail já utilizado.", "danger")
    return render_template("users.html", users=User.query.order_by(User.name).all())

@bp.route("/alterar-senha", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        current_password = request.form.get("current_password", "")
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not current_user.check_password(current_password):
            flash("A sua senha atual está incorreta.", "danger")
        elif new_password != confirm_password:
            flash("A nova senha e a confirmação não coincidem.", "danger")
        elif len(new_password) < 10:
            flash("A nova senha precisa ter pelo menos 10 caracteres.", "danger")
        else:
            current_user.set_password(new_password)
            db.session.commit()
            flash("Sua senha foi alterada com sucesso!", "success")
            return redirect(url_for("main.dashboard"))

    return render_template("change_password.html")