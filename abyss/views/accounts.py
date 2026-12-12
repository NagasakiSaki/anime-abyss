from urllib.parse import urlsplit

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from sqlalchemy import select

from .. import db
from ..models import User
from ..services.accounts import register

bp = Blueprint("accounts", __name__)


def next_location():
    target = request.form.get("next", "")
    if target.startswith("/") and not target.startswith(("//", "/\\")) and "\\" not in target:
        parts = urlsplit(target)
        if not parts.netloc and not parts.scheme:
            return target
    return url_for("catalog.home")


@bp.route("/login", methods=("GET", "POST"))
def login_view():
    if current_user.is_authenticated:
        return redirect(url_for("catalog.home"))
    name = request.form.get("username", "").strip()
    if request.method == "POST":
        password = request.form.get("password", "")
        user = db.session.scalar(select(User).where(User.username == name)) if len(name) <= 32 else None
        if user is not None and len(password) <= 128 and user.verify_password(password):
            login_user(user)
            return redirect(next_location())
        flash("用户名或密码有误。", "error")
    return render_template("auth.html", mode="login", username=name, next=request.values.get("next", ""))


@bp.route("/register", methods=("GET", "POST"))
def register_view():
    if current_user.is_authenticated:
        return redirect(url_for("catalog.home"))
    name = request.form.get("username", "").strip()
    if request.method == "POST":
        try:
            password = request.form.get("password", "")
            if password != request.form.get("confirmation", ""):
                raise ValueError("两次密码输入不一致。")
            user = register(name, password)
            login_user(user)
            return redirect(next_location())
        except ValueError as error:
            flash(str(error), "error")
    return render_template("auth.html", mode="register", username=name, next=request.values.get("next", ""))


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("catalog.home"))


@bp.route("/account", methods=("GET", "POST"))
@login_required
def account():
    if request.method == "POST":
        old = request.form.get("current_password", "")
        new = request.form.get("password", "")
        if len(old) > 128 or not current_user.verify_password(old):
            flash("当前密码有误。", "error")
        elif not 8 <= len(new) <= 128 or new != request.form.get("confirmation", ""):
            flash("请确认两次新密码一致，长度为 8–128 字符。", "error")
        else:
            current_user.set_password(new)
            db.session.commit()
            flash("密码已更新。", "success")
            return redirect(url_for("accounts.account"))
    return render_template("auth.html", mode="account", username=current_user.username)

