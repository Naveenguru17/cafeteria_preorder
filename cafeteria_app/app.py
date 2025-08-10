from flask import Flask, render_template, request, redirect, url_for, session, jsonify
import json, os, datetime

app = Flask(__name__)
app.secret_key = "cafeteria_secret"

USERS_FILE = "users.json"
RESTAURANTS_FILE = "cafeteria_data.json"
ORDERS_FILE = "orders.json"
CART_FILE = "cart.json"

# ---------- JSON Helpers ----------
def load_json(file_path):
    if os.path.exists(file_path) and os.path.getsize(file_path) > 0:
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return []

def save_json(file_path, data):
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=4)

# ---------- Cart Helpers ----------
def load_cart():
    if os.path.exists(CART_FILE) and os.path.getsize(CART_FILE) > 0:
        with open(CART_FILE, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
            except Exception:
                return {}
    return {}

def save_cart(cart_dict):
    save_json(CART_FILE, cart_dict)

# ---------- Initialize Files ----------
def ensure_files():
    if not os.path.exists(USERS_FILE):
        save_json(USERS_FILE, [])
    if not os.path.exists(RESTAURANTS_FILE):
        save_json(RESTAURANTS_FILE, [])
    if not os.path.exists(ORDERS_FILE):
        save_json(ORDERS_FILE, [])
    if not os.path.exists(CART_FILE):
        save_json(CART_FILE, {})

# ---------- Landing ----------
@app.route("/")
def landing():
    return render_template("landing.html")

# ---------- Signup ----------
@app.route("/signup", methods=["GET", "POST"])
def signup():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        role = request.form.get("role", "").strip()

        if not username or not password or not role:
            return render_template("signup.html", error="Please fill all fields")

        users = load_json(USERS_FILE)

        if any(u.get("username") == username for u in users):
            error = "Username already exists"
        else:
            new_user = {"username": username, "password": password, "role": role}

            if role == "admin":
                restaurants = load_json(RESTAURANTS_FILE)
                next_id = max([r.get("id", 0) for r in restaurants], default=0) + 1
                new_user["restaurant_id"] = next_id

                restaurants.append({
                    "id": next_id,
                    "name": f"New Restaurant {next_id}",
                    "location": "Add location",
                    "description": "Add description here",
                    "image": "",
                    "menu": {
                        "Breakfast": [],
                        "Lunch": [],
                        "Snack": [],
                        "Beverage": []
                    }
                })
                save_json(RESTAURANTS_FILE, restaurants)

            users.append(new_user)
            save_json(USERS_FILE, users)
            return redirect(url_for("login"))

    return render_template("signup.html", error=error)

# ---------- Login ----------
@app.route("/login", methods=["GET", "POST"])
def login():
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        role = request.form.get("role", "").strip()

        users = load_json(USERS_FILE)
        for user in users:
            if user.get("username") == username and user.get("password") == password and user.get("role") == role:
                session["username"] = username
                if role == "admin":
                    return redirect(url_for("admin_dashboard", restaurant_id=user.get("restaurant_id")))
                else:
                    return redirect(url_for("restaurants_list", username=username))
        error = "Invalid credentials"
    return render_template("login.html", error=error)

# ---------- Admin Dashboard ----------
@app.route("/admin/dashboard/<int:restaurant_id>")
def admin_dashboard(restaurant_id):
    restaurants = load_json(RESTAURANTS_FILE)
    orders = load_json(ORDERS_FILE)

    restaurant = next((r for r in restaurants if r.get("id") == restaurant_id), None)
    if not restaurant:
        return "Restaurant not found", 404

    restaurant_orders = [o for o in orders if o.get("restaurant_id") == restaurant_id]
    orders_with_items = []
    for o in restaurant_orders:
        orders_with_items.append({
            **o,
            "items_list": o.get("items", [])
        })

    return render_template("admin_dashboard.html", restaurant=restaurant, orders=orders_with_items)

# ---------- Update Order Status ----------
@app.route("/admin/update_status/<int:order_id>/<status>")
def update_order_status(order_id, status):
    orders = load_json(ORDERS_FILE)
    for order in orders:
        if order.get("order_id") == order_id:
            order["status"] = status
    save_json(ORDERS_FILE, orders)
    return redirect(request.referrer or url_for("landing"))

# ---------- Update Menu ----------
@app.route("/admin/update_menu/<int:restaurant_id>", methods=["POST"])
def update_menu(restaurant_id):
    restaurants = load_json(RESTAURANTS_FILE)
    restaurant = next((r for r in restaurants if r.get("id") == restaurant_id), None)
    if not restaurant:
        return "Restaurant not found", 404

    for category in restaurant.get("menu", {}):
        new_items = []
        idx = 0
        while True:
            name_key = f"{category}_{idx}_name"
            if name_key not in request.form:
                break
            name = request.form.get(name_key, "").strip()
            if name:
                try:
                    price = int(request.form.get(f"{category}_{idx}_price", 0))
                except:
                    price = 0
                available = request.form.get(f"{category}_{idx}_available") == "true"
                new_items.append({
                    "name": name,
                    "price": price,
                    "available": available
                })
            idx += 1
        restaurant["menu"][category] = new_items

    save_json(RESTAURANTS_FILE, restaurants)
    return redirect(url_for("admin_dashboard", restaurant_id=restaurant_id))

# ---------- Restaurants List ----------
@app.route("/restaurants/<username>")
def restaurants_list(username):
    restaurants = load_json(RESTAURANTS_FILE)
    return render_template("restaurants.html", restaurants=restaurants, username=username)

# ---------- Restaurant Menu ----------
@app.route("/restaurant/<int:restaurant_id>/<username>", methods=["GET", "POST"])
def restaurant_menu(restaurant_id, username):
    restaurants = load_json(RESTAURANTS_FILE)
    restaurant = next((r for r in restaurants if r.get("id") == restaurant_id), None)
    if not restaurant:
        return "Restaurant not found", 404

    if request.method == "POST":
        cart = load_cart()
        if username not in cart:
            cart[username] = []

        for category, items in restaurant.get("menu", {}).items():
            for idx, item in enumerate(items):
                qty_key = f"{category}_{idx}_qty"
                if qty_key in request.form:
                    qty = int(request.form.get(qty_key, 0))
                    if qty > 0 and item.get("available", False):
                        # Merge if already exists
                        merged = False
                        for ci in cart[username]:
                            if ci["restaurant_id"] == restaurant_id and ci["name"] == item["name"]:
                                ci["quantity"] += qty
                                merged = True
                                break
                        if not merged:
                            cart[username].append({
                                "restaurant_id": restaurant_id,
                                "name": item["name"],
                                "price": item["price"],
                                "quantity": qty
                            })
        save_cart(cart)
        return redirect(url_for("view_cart", username=username))

    return render_template("restaurant_menu.html", restaurant=restaurant, username=username)

# ---------- View Cart ----------
@app.route("/cart/<username>")
def view_cart(username):
    cart = load_cart()
    user_cart = cart.get(username, [])
    total = sum(item["price"] * item["quantity"] for item in user_cart)
    return render_template("cart.html", cart_items=user_cart, total=total, username=username)

# ---------- Update Cart ----------
@app.route("/cart/update/<username>", methods=["POST"])
def update_cart(username):
    cart = load_cart()
    user_cart = cart.get(username, [])
    updated_cart = []
    for idx, item in enumerate(user_cart):
        qty_key = f"qty_{idx}"
        if qty_key in request.form:
            qty = int(request.form.get(qty_key, 0))
            if qty > 0:
                item["quantity"] = qty
                updated_cart.append(item)
        else:
            updated_cart.append(item)
    cart[username] = updated_cart
    save_cart(cart)
    return redirect(url_for("view_cart", username=username))

# ---------- Confirm Order ----------
@app.route("/cart/confirm/<username>", methods=["POST"])
def confirm_cart(username):
    cart = load_cart()
    user_cart = cart.get(username, [])
    if not user_cart:
        return redirect(url_for("restaurants_list", username=username))

    restaurant_id = user_cart[0]["restaurant_id"]
    orders = load_json(ORDERS_FILE)
    new_order_id = max([o.get("order_id", 0) for o in orders], default=0) + 1
    order_items = [{"name": i["name"], "quantity": i["quantity"]} for i in user_cart]

    orders.append({
        "order_id": new_order_id,
        "restaurant_id": restaurant_id,
        "user": username,
        "items": order_items,
        "status": "Pending",
        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    })
    save_json(ORDERS_FILE, orders)
    cart[username] = []
    save_cart(cart)

    return redirect(url_for("view_order", order_id=new_order_id))

# ---------- View Order ----------
@app.route("/order/<int:order_id>")
def view_order(order_id):
    orders = load_json(ORDERS_FILE)
    restaurants = load_json(RESTAURANTS_FILE)
    order = next((o for o in orders if o.get("order_id") == order_id), None)
    if not order:
        return "Order not found", 404

    restaurant = next((r for r in restaurants if r.get("id") == order["restaurant_id"]), None)
    restaurant_name = restaurant["name"] if restaurant else "Unknown"

    return render_template("view_order.html",
                           order=order,
                           order_items=order.get("items", []),
                           restaurant_name=restaurant_name)

# ---------- Order Status API ----------
@app.route("/order_status/<int:order_id>")
def order_status(order_id):
    orders = load_json(ORDERS_FILE)
    order = next((o for o in orders if o.get("order_id") == order_id), None)
    if not order:
        return jsonify({"status": "Not Found"}), 404
    return jsonify({"status": order.get("status", "Unknown")})

# ---------- My Orders ----------
@app.route("/my_orders/<username>")
def my_orders(username):
    orders = load_json(ORDERS_FILE)
    restaurants = load_json(RESTAURANTS_FILE)

    user_orders = []
    for order in orders:
        if order["user"] == username:
            restaurant = next((r for r in restaurants if r["id"] == order["restaurant_id"]), None)
            user_orders.append({
                "order_id": order["order_id"],
                "restaurant_name": restaurant["name"] if restaurant else "Unknown",
                "status": order.get("status", "Pending"),
                "timestamp": order.get("timestamp", "")
            })

    return render_template("my_orders.html", username=username, orders=user_orders)

if __name__ == "__main__":
    ensure_files()
    app.run(debug=True)
