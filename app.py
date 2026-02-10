import os
import random
from flask import Flask, render_template, redirect, url_for, request, flash, jsonify
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_socketio import SocketIO, emit
from models import db, bcrypt, User, Message

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'chatybit-secret-key-change-in-production')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///chatybit.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
bcrypt.init_app(app)
socketio = SocketIO(app, cors_allowed_origins='*')

with app.app_context():
    db.create_all()

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message_category = 'info'

AVATAR_COLORS = [
    '#6C63FF', '#FF6584', '#43E97B', '#FA709A', '#FEC163',
    '#A18CD1', '#FBC2EB', '#84FAB0', '#F6D365', '#FDA085',
]


@login_manager.user_loader
def load_user(user_id):
    return db.session.get(User, int(user_id))


# ─── Auth Routes ───────────────────────────────────────────────────────────────

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if current_user.is_authenticated:
        return redirect(url_for('chat'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')

        if not username or not email or not password:
            flash('All fields are required.', 'error')
            return redirect(url_for('signup'))

        if password != confirm:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('signup'))

        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return redirect(url_for('signup'))

        if User.query.filter_by(username=username).first():
            flash('Username already taken.', 'error')
            return redirect(url_for('signup'))

        if User.query.filter_by(email=email).first():
            flash('Email already registered.', 'error')
            return redirect(url_for('signup'))

        user = User(
            username=username,
            email=email,
            avatar_color=random.choice(AVATAR_COLORS),
        )
        user.set_password(password)
        db.session.add(user)
        db.session.commit()

        flash('Account created! Please log in.', 'success')
        return redirect(url_for('login'))

    return render_template('signup.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('chat'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        user = User.query.filter_by(username=username).first()
        if user and user.check_password(password):
            login_user(user, remember=True)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('chat'))
        else:
            flash('Invalid username or password.', 'error')
            return redirect(url_for('login'))

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))


# ─── Chat Routes ───────────────────────────────────────────────────────────────

@app.route('/')
@login_required
def chat():
    messages = Message.query.order_by(Message.timestamp.asc()).limit(100).all()
    return render_template('index.html', messages=messages)


@app.route('/api/messages')
@login_required
def get_messages():
    messages = Message.query.order_by(Message.timestamp.asc()).limit(100).all()
    return jsonify([m.to_dict() for m in messages])


# ─── SocketIO Events ──────────────────────────────────────────────────────────

@socketio.on('send_message')
def handle_message(data):
    if not current_user.is_authenticated:
        return

    content = data.get('message', '').strip()
    if not content:
        return

    msg = Message(content=content, user_id=current_user.id)
    db.session.add(msg)
    db.session.commit()

    emit('receive_message', msg.to_dict(), broadcast=True)


@socketio.on('connect')
def handle_connect():
    if current_user.is_authenticated:
        emit('user_joined', {
            'username': current_user.username,
            'message': f'{current_user.username} joined the chat'
        }, broadcast=True)


@socketio.on('disconnect')
def handle_disconnect():
    if current_user.is_authenticated:
        emit('user_left', {
            'username': current_user.username,
            'message': f'{current_user.username} left the chat'
        }, broadcast=True)


# ─── Main ──────────────────────────────────────────────────────────────────────

if __name__ == '__main__':
    socketio.run(app, debug=True, host='127.0.0.1', port=5000)