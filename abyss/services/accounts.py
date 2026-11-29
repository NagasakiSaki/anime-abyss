import re

from sqlalchemy.exc import IntegrityError

from .. import db
from ..models import User


def register(username, password, admin=False):
    username = username.strip()
    if not re.fullmatch(r"[\w-]{3,32}", username):
        raise ValueError("用户名须为 3–32 个字母、数字、汉字、下划线或连字符。")
    if not 8 <= len(password) <= 128:
        raise ValueError("密码长度须为 8–128 个字符。")
    user = User(username=username, is_admin=admin)
    user.set_password(password)
    db.session.add(user)
    try:
        db.session.commit()
    except IntegrityError as error:
        db.session.rollback()
        raise ValueError("该用户名已被使用。") from error
    return user

