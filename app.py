import os
import uuid
from datetime import date, timedelta
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for, session,
                   flash, abort, send_from_directory, make_response, jsonify, g)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

from db import get_db, close_db, init_db, query, execute
from helpers import inr, nice_date, days_left, amount_in_words
from invoice_pdf import build_invoice_pdf

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

CAMPAIGN_STATUSES = ["Pitched", "Negotiating", "Confirmed", "In Progress", "Posted", "Paid", "Cancelled"]
SCRIPT_STATUSES = ["Draft", "Sent to Brand", "Changes Requested", "Approved"]
DEADLINE_TYPES = ["Script", "Shoot", "Draft Video", "Posting", "Invoice", "Payment", "Other"]
PLATFORMS = ["Instagram", "YouTube", "YouTube Shorts", "LinkedIn", "X (Twitter)", "Other"]
ALLOWED_IMAGES = {"png", "jpg", "jpeg", "gif", "webp"}


def create_app(test_config=None):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "change-this-in-production"),
        DATABASE=os.path.join(BASE_DIR, "creatorhub.db"),
        UPLOAD_FOLDER=os.path.join(BASE_DIR, "uploads"),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,  # 5 MB per upload
    )
    if test_config:
        app.config.update(test_config)
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)

    app.teardown_appcontext(close_db)
    with app.app_context():
        init_db()

    app.jinja_env.filters["inr"] = inr
    app.jinja_env.filters["nicedate"] = nice_date
    app.jinja_env.globals["days_left"] = days_left

    register_routes(app)
    return app


# ---------- auth helpers ----------

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def current_user():
    if "user" not in g:
        g.user = query("SELECT * FROM users WHERE id = ?", (session.get("user_id"),), one=True)
    return g.user


def own_campaign(campaign_id):
    c = query("SELECT * FROM campaigns WHERE id = ? AND user_id = ?",
              (campaign_id, session["user_id"]), one=True)
    if c is None:
        abort(404)
    return c


def own_script(script_id):
    s = query("""SELECT s.*, c.title AS campaign_title, c.brand_name, c.id AS cid
                 FROM scripts s JOIN campaigns c ON c.id = s.campaign_id
                 WHERE s.id = ? AND c.user_id = ?""", (script_id, session["user_id"]), one=True)
    if s is None:
        abort(404)
    return s


def own_moodboard(board_id):
    m = query("""SELECT m.*, c.title AS campaign_title, c.brand_name
                 FROM moodboards m JOIN campaigns c ON c.id = m.campaign_id
                 WHERE m.id = ? AND c.user_id = ?""", (board_id, session["user_id"]), one=True)
    if m is None:
        abort(404)
    return m


def own_invoice(invoice_id):
    inv = query("SELECT * FROM invoices WHERE id = ? AND user_id = ?",
                (invoice_id, session["user_id"]), one=True)
    if inv is None:
        abort(404)
    return inv


def next_invoice_no(user_id):
    year = date.today().year
    prefix = f"INV-{year}-"
    row = query("SELECT invoice_no FROM invoices WHERE user_id = ? AND invoice_no LIKE ? "
                "ORDER BY id DESC LIMIT 1", (user_id, prefix + "%"), one=True)
    n = 1
    if row:
        try:
            n = int(row["invoice_no"].split("-")[-1]) + 1
        except ValueError:
            n = 1
    return f"{prefix}{n:03d}"


def to_float(val, default=0.0):
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def register_routes(app):

    @app.context_processor
    def inject_user():
        user = current_user() if "user_id" in session else None
        return {"user": user}

    @app.route("/")
    def index():
        if "user_id" in session:
            return redirect(url_for("dashboard"))
        return render_template("landing.html")

    # ---------- register / login ----------

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            confirm = request.form.get("confirm", "")
            handle = request.form.get("handle", "").strip()

            error = None
            if not name or not email or not password:
                error = "Name, email and password are required."
            elif "@" not in email or "." not in email:
                error = "Please enter a valid email."
            elif len(password) < 6:
                error = "Password should be at least 6 characters."
            elif password != confirm:
                error = "Passwords do not match."
            elif query("SELECT id FROM users WHERE email = ?", (email,), one=True):
                error = "An account with this email already exists."

            if error:
                flash(error, "error")
                return render_template("register.html", form=request.form)

            uid = execute("INSERT INTO users (full_name, email, password_hash, handle) VALUES (?, ?, ?, ?)",
                          (name, email, generate_password_hash(password), handle))
            session.clear()
            session["user_id"] = uid
            flash("Account created. Fill in your profile so your invoices have your details.", "success")
            return redirect(url_for("profile"))
        return render_template("register.html", form={})

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "POST":
            email = request.form.get("email", "").strip().lower()
            password = request.form.get("password", "")
            user = query("SELECT * FROM users WHERE email = ?", (email,), one=True)
            if user is None or not check_password_hash(user["password_hash"], password):
                flash("Wrong email or password.", "error")
                return render_template("login.html", email=email)
            session.clear()
            session["user_id"] = user["id"]
            nxt = request.args.get("next")
            if nxt and nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("dashboard"))
        return render_template("login.html", email="")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("You have been logged out.", "success")
        return redirect(url_for("login"))

    # ---------- dashboard ----------

    @app.route("/dashboard")
    @login_required
    def dashboard():
        uid = session["user_id"]
        active = query("SELECT COUNT(*) n FROM campaigns WHERE user_id = ? "
                       "AND status IN ('Confirmed', 'In Progress')", (uid,), one=True)["n"]
        total_campaigns = query("SELECT COUNT(*) n FROM campaigns WHERE user_id = ?", (uid,), one=True)["n"]
        pending = query("SELECT COALESCE(SUM(total), 0) s FROM invoices WHERE user_id = ? AND status = 'Unpaid'",
                        (uid,), one=True)["s"]
        earned = query("SELECT COALESCE(SUM(total), 0) s FROM invoices WHERE user_id = ? AND status = 'Paid'",
                       (uid,), one=True)["s"]
        in_review = query("""SELECT COUNT(*) n FROM scripts s JOIN campaigns c ON c.id = s.campaign_id
                             WHERE c.user_id = ? AND s.status IN ('Sent to Brand', 'Changes Requested')""",
                          (uid,), one=True)["n"]
        upcoming = query("""SELECT d.*, c.title AS campaign_title, c.brand_name FROM deadlines d
                            JOIN campaigns c ON c.id = d.campaign_id
                            WHERE c.user_id = ? AND d.done = 0
                            ORDER BY d.due_date LIMIT 6""", (uid,))
        recent = query("SELECT * FROM campaigns WHERE user_id = ? ORDER BY id DESC LIMIT 5", (uid,))
        return render_template("dashboard.html", active=active, total_campaigns=total_campaigns,
                               pending=pending, earned=earned, in_review=in_review,
                               upcoming=upcoming, recent=recent)

    # ---------- campaigns ----------

    @app.route("/campaigns")
    @login_required
    def campaigns():
        status = request.args.get("status", "")
        q = request.args.get("q", "").strip()
        sql = "SELECT * FROM campaigns WHERE user_id = ?"
        args = [session["user_id"]]
        if status:
            sql += " AND status = ?"
            args.append(status)
        if q:
            sql += " AND (title LIKE ? OR brand_name LIKE ?)"
            args += [f"%{q}%", f"%{q}%"]
        sql += " ORDER BY COALESCE(post_date, '9999') ASC"
        rows = query(sql, args)
        return render_template("campaigns.html", campaigns=rows, statuses=CAMPAIGN_STATUSES,
                               status=status, q=q)

    def campaign_form_data():
        f = request.form
        return (f.get("title", "").strip(), f.get("brand_name", "").strip(), f.get("brand_contact", "").strip(),
                f.get("brand_email", "").strip(), f.get("platform", ""), f.get("deliverables", "").strip(),
                to_float(f.get("fee")), f.get("status", "Pitched"), f.get("start_date") or None,
                f.get("post_date") or None, f.get("notes", "").strip())

    @app.route("/campaigns/new", methods=["GET", "POST"])
    @login_required
    def campaign_new():
        if request.method == "POST":
            data = campaign_form_data()
            if not data[0] or not data[1]:
                flash("Campaign title and brand name are required.", "error")
                return render_template("campaign_form.html", c=request.form, statuses=CAMPAIGN_STATUSES,
                                       platforms=PLATFORMS, editing=False)
            cid = execute("""INSERT INTO campaigns (title, brand_name, brand_contact, brand_email, platform,
                             deliverables, fee, status, start_date, post_date, notes, user_id)
                             VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", data + (session["user_id"],))
            # add the posting date as a deadline automatically
            if data[9]:
                execute("INSERT INTO deadlines (campaign_id, title, kind, due_date) VALUES (?, ?, ?, ?)",
                        (cid, "Post goes live", "Posting", data[9]))
            flash("Campaign added.", "success")
            return redirect(url_for("campaign_detail", campaign_id=cid))
        return render_template("campaign_form.html", c={}, statuses=CAMPAIGN_STATUSES,
                               platforms=PLATFORMS, editing=False)

    @app.route("/campaigns/<int:campaign_id>")
    @login_required
    def campaign_detail(campaign_id):
        c = own_campaign(campaign_id)
        scripts = query("SELECT * FROM scripts WHERE campaign_id = ? ORDER BY updated_at DESC", (campaign_id,))
        deadlines = query("SELECT * FROM deadlines WHERE campaign_id = ? ORDER BY done, due_date", (campaign_id,))
        boards = query("""SELECT m.*, (SELECT COUNT(*) FROM moodboard_items i WHERE i.moodboard_id = m.id) AS item_count
                          FROM moodboards m WHERE campaign_id = ?""", (campaign_id,))
        invoices = query("SELECT * FROM invoices WHERE campaign_id = ? ORDER BY id DESC", (campaign_id,))
        return render_template("campaign_detail.html", c=c, scripts=scripts, deadlines=deadlines,
                               boards=boards, invoices=invoices, deadline_types=DEADLINE_TYPES,
                               statuses=CAMPAIGN_STATUSES)

    @app.route("/campaigns/<int:campaign_id>/edit", methods=["GET", "POST"])
    @login_required
    def campaign_edit(campaign_id):
        c = own_campaign(campaign_id)
        if request.method == "POST":
            data = campaign_form_data()
            if not data[0] or not data[1]:
                flash("Campaign title and brand name are required.", "error")
                return redirect(url_for("campaign_edit", campaign_id=campaign_id))
            execute("""UPDATE campaigns SET title=?, brand_name=?, brand_contact=?, brand_email=?, platform=?,
                       deliverables=?, fee=?, status=?, start_date=?, post_date=?, notes=? WHERE id=?""",
                    data + (campaign_id,))
            flash("Campaign updated.", "success")
            return redirect(url_for("campaign_detail", campaign_id=campaign_id))
        return render_template("campaign_form.html", c=c, statuses=CAMPAIGN_STATUSES,
                               platforms=PLATFORMS, editing=True)

    @app.route("/campaigns/<int:campaign_id>/status", methods=["POST"])
    @login_required
    def campaign_status(campaign_id):
        own_campaign(campaign_id)
        status = request.form.get("status")
        if status in CAMPAIGN_STATUSES:
            execute("UPDATE campaigns SET status = ? WHERE id = ?", (status, campaign_id))
        return redirect(url_for("campaign_detail", campaign_id=campaign_id))

    @app.route("/campaigns/<int:campaign_id>/delete", methods=["POST"])
    @login_required
    def campaign_delete(campaign_id):
        own_campaign(campaign_id)
        execute("DELETE FROM campaigns WHERE id = ?", (campaign_id,))
        flash("Campaign deleted.", "success")
        return redirect(url_for("campaigns"))

    # ---------- scripts ----------

    @app.route("/scripts")
    @login_required
    def scripts():
        rows = query("""SELECT s.*, c.title AS campaign_title, c.brand_name FROM scripts s
                        JOIN campaigns c ON c.id = s.campaign_id WHERE c.user_id = ?
                        ORDER BY s.updated_at DESC""", (session["user_id"],))
        camps = query("SELECT id, title, brand_name FROM campaigns WHERE user_id = ? ORDER BY title",
                      (session["user_id"],))
        return render_template("scripts.html", scripts=rows, campaigns=camps)

    @app.route("/scripts/new", methods=["POST"])
    @login_required
    def script_new():
        campaign_id = int(request.form.get("campaign_id") or 0)
        own_campaign(campaign_id)
        title = request.form.get("title", "").strip() or "Untitled script"
        sid = execute("INSERT INTO scripts (campaign_id, title, body) VALUES (?, ?, ?)",
                      (campaign_id, title, request.form.get("body", "")))
        return redirect(url_for("script_edit", script_id=sid))

    @app.route("/scripts/<int:script_id>", methods=["GET", "POST"])
    @login_required
    def script_edit(script_id):
        s = own_script(script_id)
        if request.method == "POST":
            title = request.form.get("title", "").strip() or s["title"]
            body = request.form.get("body", "")
            status = request.form.get("status", s["status"])
            feedback = request.form.get("brand_feedback", "").strip()
            if status not in SCRIPT_STATUSES:
                status = s["status"]
            version = s["version"]
            # keep the old text as a version before overwriting it
            if body != (s["body"] or ""):
                execute("INSERT INTO script_versions (script_id, version, body) VALUES (?, ?, ?)",
                        (script_id, version, s["body"]))
                version += 1
            execute("""UPDATE scripts SET title=?, body=?, status=?, brand_feedback=?, version=?,
                       updated_at=CURRENT_TIMESTAMP WHERE id=?""",
                    (title, body, status, feedback, version, script_id))
            flash("Script saved.", "success")
            return redirect(url_for("script_edit", script_id=script_id))
        versions = query("SELECT * FROM script_versions WHERE script_id = ? ORDER BY version DESC", (script_id,))
        return render_template("script_edit.html", s=s, statuses=SCRIPT_STATUSES, versions=versions)

    @app.route("/scripts/<int:script_id>/autosave", methods=["POST"])
    @login_required
    def script_autosave(script_id):
        own_script(script_id)
        data = request.get_json(silent=True) or {}
        body = data.get("body")
        if body is None:
            return jsonify(ok=False), 400
        # autosave does not create a new version, only the Save button does
        execute("UPDATE scripts SET body = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (body, script_id))
        return jsonify(ok=True)

    @app.route("/scripts/<int:script_id>/restore/<int:version_id>", methods=["POST"])
    @login_required
    def script_restore(script_id, version_id):
        s = own_script(script_id)
        v = query("SELECT * FROM script_versions WHERE id = ? AND script_id = ?", (version_id, script_id), one=True)
        if v is None:
            abort(404)
        execute("INSERT INTO script_versions (script_id, version, body) VALUES (?, ?, ?)",
                (script_id, s["version"], s["body"]))
        execute("UPDATE scripts SET body = ?, version = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                (v["body"], s["version"] + 1, script_id))
        flash(f"Restored version {v['version']}.", "success")
        return redirect(url_for("script_edit", script_id=script_id))

    @app.route("/scripts/<int:script_id>/delete", methods=["POST"])
    @login_required
    def script_delete(script_id):
        s = own_script(script_id)
        execute("DELETE FROM scripts WHERE id = ?", (script_id,))
        flash("Script deleted.", "success")
        return redirect(url_for("campaign_detail", campaign_id=s["cid"]))

    # ---------- deadlines ----------

    @app.route("/deadlines")
    @login_required
    def deadlines():
        rows = query("""SELECT d.*, c.title AS campaign_title, c.brand_name FROM deadlines d
                        JOIN campaigns c ON c.id = d.campaign_id WHERE c.user_id = ?
                        ORDER BY d.done, d.due_date""", (session["user_id"],))
        groups = {"Overdue": [], "Today": [], "This week": [], "Later": [], "Done": []}
        for d in rows:
            left = days_left(d["due_date"])
            if d["done"]:
                groups["Done"].append(d)
            elif left is None or left > 7:
                groups["Later"].append(d)
            elif left < 0:
                groups["Overdue"].append(d)
            elif left == 0:
                groups["Today"].append(d)
            else:
                groups["This week"].append(d)
        camps = query("SELECT id, title, brand_name FROM campaigns WHERE user_id = ? ORDER BY title",
                      (session["user_id"],))
        return render_template("deadlines.html", groups=groups, campaigns=camps, types=DEADLINE_TYPES)

    @app.route("/deadlines/add", methods=["POST"])
    @login_required
    def deadline_add():
        campaign_id = int(request.form.get("campaign_id") or 0)
        own_campaign(campaign_id)
        title = request.form.get("title", "").strip()
        due = request.form.get("due_date", "")
        if not title or not due:
            flash("Deadline needs a title and a date.", "error")
        else:
            execute("INSERT INTO deadlines (campaign_id, title, kind, due_date) VALUES (?, ?, ?, ?)",
                    (campaign_id, title, request.form.get("kind", "Other"), due))
            flash("Deadline added.", "success")
        return redirect(request.form.get("back") or url_for("campaign_detail", campaign_id=campaign_id))

    def own_deadline(deadline_id):
        d = query("""SELECT d.* FROM deadlines d JOIN campaigns c ON c.id = d.campaign_id
                     WHERE d.id = ? AND c.user_id = ?""", (deadline_id, session["user_id"]), one=True)
        if d is None:
            abort(404)
        return d

    @app.route("/deadlines/<int:deadline_id>/toggle", methods=["POST"])
    @login_required
    def deadline_toggle(deadline_id):
        d = own_deadline(deadline_id)
        execute("UPDATE deadlines SET done = ? WHERE id = ?", (0 if d["done"] else 1, deadline_id))
        return redirect(request.form.get("back") or url_for("deadlines"))

    @app.route("/deadlines/<int:deadline_id>/delete", methods=["POST"])
    @login_required
    def deadline_delete(deadline_id):
        own_deadline(deadline_id)
        execute("DELETE FROM deadlines WHERE id = ?", (deadline_id,))
        return redirect(request.form.get("back") or url_for("deadlines"))

    # ---------- moodboards ----------

    @app.route("/moodboards")
    @login_required
    def moodboards():
        boards = query("""SELECT m.*, c.title AS campaign_title, c.brand_name,
                          (SELECT COUNT(*) FROM moodboard_items i WHERE i.moodboard_id = m.id) AS item_count,
                          (SELECT content FROM moodboard_items i WHERE i.moodboard_id = m.id
                             AND item_type = 'image' ORDER BY id LIMIT 1) AS cover
                          FROM moodboards m JOIN campaigns c ON c.id = m.campaign_id
                          WHERE c.user_id = ? ORDER BY m.id DESC""", (session["user_id"],))
        camps = query("SELECT id, title, brand_name FROM campaigns WHERE user_id = ? ORDER BY title",
                      (session["user_id"],))
        return render_template("moodboards.html", boards=boards, campaigns=camps)

    @app.route("/moodboards/new", methods=["POST"])
    @login_required
    def moodboard_new():
        campaign_id = int(request.form.get("campaign_id") or 0)
        own_campaign(campaign_id)
        name = request.form.get("name", "").strip() or "New moodboard"
        mid = execute("INSERT INTO moodboards (campaign_id, name, description) VALUES (?, ?, ?)",
                      (campaign_id, name, request.form.get("description", "").strip()))
        return redirect(url_for("moodboard_view", board_id=mid))

    @app.route("/moodboards/<int:board_id>")
    @login_required
    def moodboard_view(board_id):
        m = own_moodboard(board_id)
        items = query("SELECT * FROM moodboard_items WHERE moodboard_id = ? ORDER BY id", (board_id,))
        return render_template("moodboard.html", m=m, items=items)

    @app.route("/moodboards/<int:board_id>/add", methods=["POST"])
    @login_required
    def moodboard_add(board_id):
        own_moodboard(board_id)
        item_type = request.form.get("item_type")
        caption = request.form.get("caption", "").strip()
        content = None

        if item_type == "image":
            file = request.files.get("image")
            if not file or file.filename == "":
                flash("Choose an image to upload.", "error")
                return redirect(url_for("moodboard_view", board_id=board_id))
            ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
            if ext not in ALLOWED_IMAGES:
                flash("Only PNG, JPG, GIF or WEBP images are allowed.", "error")
                return redirect(url_for("moodboard_view", board_id=board_id))
            fname = f"{uuid.uuid4().hex[:12]}_{secure_filename(file.filename)}"
            file.save(os.path.join(app.config["UPLOAD_FOLDER"], fname))
            content = fname
        elif item_type == "color":
            content = request.form.get("color", "").strip()
            if not (content.startswith("#") and len(content) in (4, 7)):
                flash("Pick a valid colour.", "error")
                return redirect(url_for("moodboard_view", board_id=board_id))
        elif item_type == "note":
            content = request.form.get("note", "").strip()
        elif item_type == "link":
            content = request.form.get("link", "").strip()
            if content and not content.startswith(("http://", "https://")):
                content = "https://" + content
        if not content:
            flash("Nothing to add.", "error")
            return redirect(url_for("moodboard_view", board_id=board_id))

        execute("INSERT INTO moodboard_items (moodboard_id, item_type, content, caption) VALUES (?, ?, ?, ?)",
                (board_id, item_type, content, caption))
        return redirect(url_for("moodboard_view", board_id=board_id))

    @app.route("/moodboards/<int:board_id>/items/<int:item_id>/delete", methods=["POST"])
    @login_required
    def moodboard_item_delete(board_id, item_id):
        own_moodboard(board_id)
        item = query("SELECT * FROM moodboard_items WHERE id = ? AND moodboard_id = ?", (item_id, board_id), one=True)
        if item:
            if item["item_type"] == "image":
                path = os.path.join(app.config["UPLOAD_FOLDER"], item["content"])
                if os.path.exists(path):
                    os.remove(path)
            execute("DELETE FROM moodboard_items WHERE id = ?", (item_id,))
        return redirect(url_for("moodboard_view", board_id=board_id))

    @app.route("/moodboards/<int:board_id>/delete", methods=["POST"])
    @login_required
    def moodboard_delete(board_id):
        m = own_moodboard(board_id)
        execute("DELETE FROM moodboards WHERE id = ?", (board_id,))
        flash("Moodboard deleted.", "success")
        return redirect(url_for("campaign_detail", campaign_id=m["campaign_id"]))

    @app.route("/uploads/<path:filename>")
    @login_required
    def uploaded_file(filename):
        # only serve images that belong to this user's moodboards
        owner = query("""SELECT i.id FROM moodboard_items i JOIN moodboards m ON m.id = i.moodboard_id
                         JOIN campaigns c ON c.id = m.campaign_id
                         WHERE i.content = ? AND c.user_id = ?""", (filename, session["user_id"]), one=True)
        if owner is None:
            abort(404)
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    # ---------- invoices ----------

    @app.route("/invoices")
    @login_required
    def invoices():
        rows = query("""SELECT i.*, c.title AS campaign_title FROM invoices i
                        LEFT JOIN campaigns c ON c.id = i.campaign_id
                        WHERE i.user_id = ? ORDER BY i.id DESC""", (session["user_id"],))
        return render_template("invoices.html", invoices=rows)

    @app.route("/invoices/new", methods=["GET", "POST"])
    @login_required
    def invoice_new():
        user = current_user()
        camps = query("SELECT * FROM campaigns WHERE user_id = ? ORDER BY title", (session["user_id"],))

        if request.method == "POST":
            f = request.form
            descs = f.getlist("item_desc")
            qtys = f.getlist("item_qty")
            rates = f.getlist("item_rate")
            items = []
            for d, q_, r in zip(descs, qtys, rates):
                d = d.strip()
                if not d:
                    continue
                qty = to_float(q_, 1)
                rate = to_float(r)
                items.append((d, qty, rate, round(qty * rate, 2)))

            errors = []
            if not f.get("from_name", "").strip():
                errors.append("Your name is required.")
            if not f.get("to_name", "").strip():
                errors.append("Brand name is required.")
            if not items:
                errors.append("Add at least one line item.")
            if any(i[1] <= 0 or i[2] < 0 for i in items):
                errors.append("Quantity must be more than 0 and rate can't be negative.")
            if errors:
                for e in errors:
                    flash(e, "error")
                return render_template("invoice_form.html", form=f, campaigns=camps,
                                       items=list(zip(descs, qtys, rates)) or [("", "1", "")])

            subtotal = round(sum(i[3] for i in items), 2)
            tax_rate = to_float(f.get("tax_rate"))
            tax_amount = round(subtotal * tax_rate / 100, 2)
            total = round(subtotal + tax_amount, 2)
            campaign_id = f.get("campaign_id") or None
            if campaign_id:
                own_campaign(int(campaign_id))

            inv_id = execute("""INSERT INTO invoices (user_id, campaign_id, invoice_no, invoice_date, due_date,
                     from_name, from_address, from_email, from_phone, from_pan, from_gstin,
                     bank_name, account_name, account_no, ifsc, upi_id,
                     to_name, to_address, to_email, to_gstin,
                     tax_rate, subtotal, tax_amount, total, notes)
                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                             (session["user_id"], campaign_id, f.get("invoice_no") or next_invoice_no(session["user_id"]),
                              f.get("invoice_date") or date.today().isoformat(), f.get("due_date") or None,
                              f.get("from_name", "").strip(), f.get("from_address", "").strip(),
                              f.get("from_email", "").strip(), f.get("from_phone", "").strip(),
                              f.get("from_pan", "").strip().upper(), f.get("from_gstin", "").strip().upper(),
                              f.get("bank_name", "").strip(), f.get("account_name", "").strip(),
                              f.get("account_no", "").strip(), f.get("ifsc", "").strip().upper(),
                              f.get("upi_id", "").strip(),
                              f.get("to_name", "").strip(), f.get("to_address", "").strip(),
                              f.get("to_email", "").strip(), f.get("to_gstin", "").strip().upper(),
                              tax_rate, subtotal, tax_amount, total, f.get("notes", "").strip()))
            for d, qty, rate, amt in items:
                execute("INSERT INTO invoice_items (invoice_id, description, qty, rate, amount) VALUES (?, ?, ?, ?, ?)",
                        (inv_id, d, qty, rate, amt))
            if f.get("save_profile"):
                execute("""UPDATE users SET address=?, phone=?, pan=?, gstin=?, bank_name=?, account_name=?,
                           account_no=?, ifsc=?, upi_id=? WHERE id=?""",
                        (f.get("from_address", "").strip(), f.get("from_phone", "").strip(),
                         f.get("from_pan", "").strip().upper(), f.get("from_gstin", "").strip().upper(),
                         f.get("bank_name", "").strip(), f.get("account_name", "").strip(),
                         f.get("account_no", "").strip(), f.get("ifsc", "").strip().upper(),
                         f.get("upi_id", "").strip(), session["user_id"]))
            flash("Invoice created. You can download the PDF below.", "success")
            return redirect(url_for("invoice_view", invoice_id=inv_id))

        # GET: prefill from profile and (optionally) the chosen campaign
        form = {
            "invoice_no": next_invoice_no(session["user_id"]),
            "invoice_date": date.today().isoformat(),
            "due_date": (date.today() + timedelta(days=15)).isoformat(),
            "from_name": user["full_name"], "from_address": user["address"] or "",
            "from_email": user["email"], "from_phone": user["phone"] or "",
            "from_pan": user["pan"] or "", "from_gstin": user["gstin"] or "",
            "bank_name": user["bank_name"] or "", "account_name": user["account_name"] or user["full_name"],
            "account_no": user["account_no"] or "", "ifsc": user["ifsc"] or "", "upi_id": user["upi_id"] or "",
            "tax_rate": "0",
        }
        items = [("", "1", "")]
        cid = request.args.get("campaign_id", type=int)
        if cid:
            c = own_campaign(cid)
            form.update({"campaign_id": str(cid), "to_name": c["brand_name"], "to_email": c["brand_email"] or ""})
            items = [(f"{c['title']} - {c['deliverables'] or 'content creation'}", "1",
                      str(int(c["fee"])) if c["fee"] else "")]
        return render_template("invoice_form.html", form=form, campaigns=camps, items=items)

    @app.route("/invoices/<int:invoice_id>")
    @login_required
    def invoice_view(invoice_id):
        inv = own_invoice(invoice_id)
        items = query("SELECT * FROM invoice_items WHERE invoice_id = ?", (invoice_id,))
        return render_template("invoice_view.html", inv=inv, items=items, words=amount_in_words(inv["total"]))

    @app.route("/invoices/<int:invoice_id>/pdf")
    @login_required
    def invoice_pdf(invoice_id):
        inv = own_invoice(invoice_id)
        items = query("SELECT * FROM invoice_items WHERE invoice_id = ?", (invoice_id,))
        pdf = build_invoice_pdf(inv, items)
        resp = make_response(pdf)
        resp.headers["Content-Type"] = "application/pdf"
        resp.headers["Content-Disposition"] = f'attachment; filename="{inv["invoice_no"]}.pdf"'
        return resp

    @app.route("/invoices/<int:invoice_id>/status", methods=["POST"])
    @login_required
    def invoice_status(invoice_id):
        inv = own_invoice(invoice_id)
        new = "Paid" if inv["status"] == "Unpaid" else "Unpaid"
        execute("UPDATE invoices SET status = ? WHERE id = ?", (new, invoice_id))
        flash(f"Invoice marked as {new}.", "success")
        return redirect(request.form.get("back") or url_for("invoice_view", invoice_id=invoice_id))

    @app.route("/invoices/<int:invoice_id>/delete", methods=["POST"])
    @login_required
    def invoice_delete(invoice_id):
        own_invoice(invoice_id)
        execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))
        flash("Invoice deleted.", "success")
        return redirect(url_for("invoices"))

    # ---------- profile ----------

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            f = request.form
            if not f.get("full_name", "").strip():
                flash("Name can't be empty.", "error")
                return redirect(url_for("profile"))
            execute("""UPDATE users SET full_name=?, handle=?, phone=?, address=?, pan=?, gstin=?,
                       bank_name=?, account_name=?, account_no=?, ifsc=?, upi_id=? WHERE id=?""",
                    (f.get("full_name", "").strip(), f.get("handle", "").strip(), f.get("phone", "").strip(),
                     f.get("address", "").strip(), f.get("pan", "").strip().upper(),
                     f.get("gstin", "").strip().upper(), f.get("bank_name", "").strip(),
                     f.get("account_name", "").strip(), f.get("account_no", "").strip(),
                     f.get("ifsc", "").strip().upper(), f.get("upi_id", "").strip(), session["user_id"]))
            flash("Profile saved.", "success")
            return redirect(url_for("profile"))
        return render_template("profile.html")

    @app.errorhandler(404)
    def not_found(e):
        return render_template("404.html"), 404

    @app.errorhandler(413)
    def too_large(e):
        flash("That file is too big. The limit is 5 MB.", "error")
        return redirect(request.referrer or url_for("moodboards"))


app = create_app()

if __name__ == "__main__":
    app.run(debug=True)
