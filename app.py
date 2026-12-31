# app.py
from dotenv import load_dotenv
load_dotenv(override=True)

import os
import uuid
from decimal import Decimal
from functools import wraps

from boto3.dynamodb.conditions import Key
from flask import Flask, render_template, request, redirect, session
from markupsafe import escape

from cognito_auth import sign_up, confirm_sign_up, resend_code, sign_in, AuthError
from db import bookings, publish
from utils.data import transport_data

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "dev-only-change-me")

LOGIN_FORM = """<form method="POST">
  <input name="email" type="email" placeholder="Email" required>
  <input name="password" type="password" placeholder="Password" required>
  <button>Login</button></form>"""

REGISTER_FORM = """<form method="POST">
  <input name="email" type="email" placeholder="Email" required>
  <input name="password" type="password"
         placeholder="Password (8+ characters, upper and lower case, a number)" required>
  <button>Register</button></form>"""

CONFIRM_FORM = """<form method="POST">
  <input name="code" placeholder="6-digit code" inputmode="numeric">
  <button name="action" value="confirm">Confirm email</button>
  <button name="action" value="resend">Resend code</button></form>"""

SEARCH_FORM = """<form method="POST">
  <select name="mode"><option>bus</option><option>train</option><option>flight</option></select>
  <input name="source" placeholder="From city" required>
  <input name="destination" placeholder="To city" required>
  <button>Search</button></form>"""


def login_required(view):
    """Send users who aren't logged in to the login page."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if 'user' not in session:
            return redirect('/login')
        return view(*args, **kwargs)
    return wrapper


def page(title, html="", message=None):
    return render_template(
        "page.html",
        title=title,
        html=html,
        message=message,
        logged_in="user" in session,
    )


@app.route("/")
def home():
    html = """
    <div class="hero">
      <h1>Your journey starts here</h1>
      <p>Book buses and trains in one place, with instant email confirmations
         and an AI travel assistant.</p>
      <a class="cta" href="/search">Plan my trip</a>
    </div>
    <div class="features">
      <div class="feature">
        <div class="icon">🚌</div>
        <h3>Smart search</h3>
        <p>Compare buses and trains between any two cities.</p>
      </div>
      <div class="feature">
        <div class="icon">🔔</div>
        <h3>Live alerts</h3>
        <p>Every booking and cancellation sends an instant email.</p>
      </div>
      <div class="feature">
        <div class="icon">🤖</div>
        <h3>AI assistant</h3>
        <p>Ask in plain language and get the cheapest options.</p>
      </div>
    </div>
    """
    return page("Home", html)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        try:
            sign_up(email, request.form['password'])
        except AuthError as e:
            return page("Register", REGISTER_FORM, message=str(e))
        session['pending_email'] = email
        return redirect('/confirm')
    return page("Register", REGISTER_FORM)


@app.route('/confirm', methods=['GET', 'POST'])
def confirm():
    email = session.get('pending_email')
    if not email:
        return redirect('/register')
    if request.method == 'POST':
        if request.form.get('action') == 'resend':
            try:
                resend_code(email)
            except AuthError as e:
                return page("Confirm", CONFIRM_FORM, message=str(e))
            return page("Confirm", CONFIRM_FORM, message="A new code was sent.")
        try:
            confirm_sign_up(email, request.form.get('code', '').strip())
        except AuthError as e:
            return page("Confirm", CONFIRM_FORM, message=str(e))
        session.pop('pending_email', None)
        return redirect('/login')
    return page("Confirm", CONFIRM_FORM,
                message=f"We sent a 6-digit code to {escape(email)}.")


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email'].strip().lower()
        try:
            info = sign_in(email, request.form['password'])
        except AuthError as e:
            if e.code == "UserNotConfirmedException":
                session['pending_email'] = email
                return redirect('/confirm')
            return page("Login", LOGIN_FORM, message=str(e))
        session['user'] = info['email']
        session['name'] = info['name']
        return redirect('/dashboard')
    return page("Login", LOGIN_FORM)


@app.route('/logout')
def logout():
    session.clear()
    return redirect('/')


@app.route('/dashboard')
@login_required
def dashboard():
    email = session['user']
    name = session.get('name', email)
    items = bookings.query(KeyConditionExpression=Key("email").eq(email))["Items"]

    rows = ""
    for b in items:
        status = b.get('status', 'CONFIRMED')
        pay_button = ""
        if status == 'PENDING_PAYMENT':
            pay_button = (
                f"<form method='POST' action='/pay_pending'>"
                f"<input type='hidden' name='booking_id' value='{escape(b['booking_id'])}'>"
                f"<button>Pay now</button></form>"
            )
        rows += (
            f"<li><span>{escape(b['type'])}: {escape(b['details'])} "
            f"on {escape(b['date'])}, Rs {b['price']} "
            f"<em>[{escape(status)}]</em></span>"
            f"<div>{pay_button}"
            f"<form method='POST' action='/remove_booking'>"
            f"<input type='hidden' name='booking_id' value='{escape(b['booking_id'])}'>"
            f"<button>Cancel</button></form></div></li>"
        )
    html = (
        f"<h2>Welcome, {escape(name)}</h2>"
        f"<h3>Your bookings</h3>"
        f"<ul>{rows or '<li>No bookings yet.</li>'}</ul>"
    )
    return page("Dashboard", html)


@app.route('/pay_pending', methods=['POST'])
@login_required
def pay_pending():
    booking_id = request.form['booking_id']
    item = bookings.get_item(
        Key={'email': session['user'], 'booking_id': booking_id}
    ).get('Item')
    if not item or item.get('status') != 'PENDING_PAYMENT':
        return redirect('/dashboard')
    html = (
        f"<h2>Confirm and pay</h2>"
        f"<p>{escape(item['details'])} on {escape(item['date'])}, Rs {item['price']}</p>"
        f"<form method='POST' action='/payment_pending'>"
        f"<input type='hidden' name='booking_id' value='{escape(booking_id)}'>"
        f"<input name='method' placeholder='Payment method (e.g. UPI)' required>"
        f"<input name='reference' placeholder='Transaction reference' required>"
        f"<button>Pay now</button></form>"
    )
    return page("Payment", html)


@app.route('/payment_pending', methods=['POST'])
@login_required
def payment_pending():
    booking_id = request.form['booking_id']
    bookings.update_item(
        Key={'email': session['user'], 'booking_id': booking_id},
        UpdateExpression="SET #s = :c, payment_method = :m, payment_reference = :r",
        ConditionExpression="#s = :p",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":c": "CONFIRMED",
            ":p": "PENDING_PAYMENT",
            ":m": request.form['method'],
            ":r": request.form['reference'],
        },
    )
    item = bookings.get_item(
        Key={'email': session['user'], 'booking_id': booking_id}
    )['Item']
    publish(
        "TravelGo Booking Confirmation",
        f"Booking {booking_id} confirmed: {item['details']} "
        f"on {item['date']} for Rs {item['price']}",
    )
    return redirect('/dashboard')


@app.route('/search', methods=['GET', 'POST'])
@login_required
def search():
    if request.method == 'GET':
        return page("Search", SEARCH_FORM)

    mode = request.form['mode']
    src = request.form['source'].strip().lower()
    dst = request.form['destination'].strip().lower()
    results = [
        t for t in transport_data.get(mode, [])
        if t['source'].lower() == src and t['destination'].lower() == dst
    ]

    rows = ""
    for t in results:
        rows += (
            f"<li><span>{escape(t['details'])} &middot; Rs {t['price']}</span>"
            f"<form method='POST' action='/book'>"
            f"<input type='hidden' name='type' value='{escape(mode)}'>"
            f"<input type='hidden' name='source' value='{escape(t['source'])}'>"
            f"<input type='hidden' name='destination' value='{escape(t['destination'])}'>"
            f"<input type='hidden' name='details' value='{escape(t['details'])}'>"
            f"<input type='hidden' name='price' value='{t['price']}'>"
            f"<input name='date' type='date' required>"
            f"<button>Book</button></form></li>"
        )
    return page("Results", SEARCH_FORM + f"<ul>{rows or '<li>No results found.</li>'}</ul>")


@app.route('/book', methods=['POST'])
@login_required
def book():
    session['pending_booking'] = {
        "booking_id": str(uuid.uuid4())[:8],
        "type": request.form['type'],
        "source": request.form['source'],
        "destination": request.form['destination'],
        "date": request.form['date'],
        "details": request.form['details'],
        "price": request.form['price'],
        "email": session['user'],
    }
    b = session['pending_booking']
    html = (
        f"<h2>Confirm and pay</h2>"
        f"<p>{escape(b['details'])} on {escape(b['date'])}, Rs {b['price']}</p>"
        f"<form method='POST' action='/payment'>"
        f"<input name='method' placeholder='Payment method (e.g. UPI)' required>"
        f"<input name='reference' placeholder='Transaction reference' required>"
        f"<button>Pay now</button></form>"
    )
    return page("Payment", html)


@app.route('/payment', methods=['POST'])
@login_required
def payment():
    if 'pending_booking' not in session:
        return redirect('/search')
    booking = session.pop('pending_booking')
    booking['price'] = Decimal(booking['price'])
    booking['payment_method'] = request.form['method']
    booking['payment_reference'] = request.form['reference']
    booking['status'] = 'CONFIRMED'
    bookings.put_item(Item=booking)
    publish(
        "TravelGo Booking Confirmation",
        f"Booking {booking['booking_id']} confirmed: {booking['details']} "
        f"on {booking['date']} for Rs {booking['price']}",
    )
    return redirect('/dashboard')


@app.route('/remove_booking', methods=['POST'])
@login_required
def remove_booking():
    booking_id = request.form['booking_id']
    bookings.delete_item(Key={'email': session['user'], 'booking_id': booking_id})
    publish("TravelGo Cancellation", f"Booking {booking_id} cancelled.")
    return redirect('/dashboard')


@app.route('/assistant', methods=['GET', 'POST'])
@login_required
def assistant():
    form = (
        "<h2>Travel assistant</h2>"
        "<form method='POST'>"
        "<input name='question' size='60' "
        "placeholder='e.g. cheapest bus from Hyderabad to Bangalore' required>"
        "<button>Ask</button></form>"
    )
    if request.method == 'GET':
        return page("Assistant", form)

    import re
    from booking_agent import make_agent
    agent = make_agent(session['user'])
    raw = str(agent(request.form['question']))
    answer = re.sub(r"<thinking>.*?</thinking>", "", raw, flags=re.S).strip()
    return page("Assistant", form + f"<pre>{escape(answer)}</pre>")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "8000")), debug=True)