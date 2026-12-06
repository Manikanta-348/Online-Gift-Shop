from flask import Flask, render_template, request, redirect, url_for, session, flash
import mysql.connector
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'super_secret_gift_shop_key'

def get_db():
    return mysql.connector.connect(
        host="localhost",
        user="root",
        password="your_password",
        database="online_gift_shop"
    )

# --- 1. Authentication ---
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        db = get_db()
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        db.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['user_id']
            session['role'] = user['role']
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user['role'] == 'delivery':
                return redirect(url_for('delivery_dashboard'))
            return redirect(url_for('browse_gifts'))
        flash("Invalid credentials")
    return render_template('login.html')

# --- 2. Customer: Browse & Filter Gifts ---
@app.route('/')
def browse_gifts():
    category = request.args.get('category')
    search = request.args.get('search', '')
    db = get_db()
    cursor = db.cursor(dictionary=True)
    
    query = "SELECT * FROM products WHERE name LIKE %s AND stock_quantity > 0"
    params = [f"%{search}%"]
    if category:
        query += " AND category_id = %s"
        params.append(category)
        
    cursor.execute(query, tuple(params))
    products = cursor.fetchall()
    cursor.close()
    db.close()
    return render_template('index.html', products=products)

# --- 3. Shopping Cart & Order Calculation ---
@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    qty = int(request.form.get('quantity', 1))
    cart = session.get('cart', {})
    cart[str(product_id)] = cart.get(str(product_id), 0) + qty
    session['cart'] = cart
    return redirect(url_for('view_cart'))

@app.route('/checkout', methods=['POST'])
def checkout():
    if 'user_id' not in session:
        return redirect(url_for('login'))
        
    cart = session.get('cart', {})
    address = request.form['address']
    delivery_charges = 100.00
    discount = 100.00  # Promotional flat discount
    subtotal = 0.00

    db = get_db()
    cursor = db.cursor(dictionary=True)

    # Calculate subtotal & verify stock
    items = []
    for pid, qty in cart.items():
        cursor.execute("SELECT price, stock_quantity FROM products WHERE product_id = %s", (pid,))
        prod = cursor.fetchone()
        if prod and prod['stock_quantity'] >= qty:
            subtotal += float(prod['price']) * qty
            items.append((pid, qty, prod['price']))

    total_amount = max(0, subtotal + delivery_charges - discount)

    # Create Order
    cursor.execute(
        "INSERT INTO orders (customer_id, total_amount, order_status, payment_status, delivery_address) VALUES (%s, %s, 'Confirmed', 'Paid', %s)",
        (session['user_id'], total_amount, address)
    )
    order_id = cursor.lastrowid

    # Insert Order Items & Deduct Inventory
    for pid, qty, price in items:
        cursor.execute("INSERT INTO order_items (order_id, product_id, quantity, price) VALUES (%s, %s, %s, %s)", (order_id, pid, qty, price))
        cursor.execute("UPDATE products SET stock_quantity = stock_quantity - %s WHERE product_id = %s", (qty, pid))

    db.commit()
    cursor.close()
    db.close()
    session.pop('cart', None)
    return redirect(url_for('track_order', order_id=order_id))

# --- 4. Admin: Add Product & Sales Report ---
@app.route('/admin/add_product', methods=['POST'])
def add_product():
    if session.get('role') != 'admin':
        return "Access Denied", 403
    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "INSERT INTO products (category_id, name, description, price, stock_quantity) VALUES (%s, %s, %s, %s, %s)",
        (request.form['category_id'], request.form['name'], request.form['description'], request.form['price'], request.form['stock'])
    )
    db.commit()
    cursor.close()
    db.close()
    return redirect(url_for('admin_dashboard'))

# --- 5. Delivery Personnel: Update Delivery Status ---
@app.route('/delivery/update/<int:order_id>', methods=['POST'])
def update_delivery(order_id):
    if session.get('role') != 'delivery':
        return "Access Denied", 403
    status = request.form['status']  # 'Out for Delivery' or 'Delivered'
    db = get_db()
    cursor = db.cursor()
    cursor.execute("UPDATE orders SET order_status = %s WHERE order_id = %s", (status, order_id))
    db.commit()
    cursor.close()
    db.close()
    return redirect(url_for('delivery_dashboard'))

if __name__ == '__main__':
    app.run(debug=True)
