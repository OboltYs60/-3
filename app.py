import os
import uuid
from datetime import datetime, timedelta
from functools import wraps

from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from werkzeug.security import generate_password_hash, check_password_hash

from models import (
    db, User, Pet, Category, Product, ProductImage,
    Order, OrderItem, GroomingRequest, Review, PartnerAd, PromoCode
)

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///zooshop.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.secret_key = 'dogcake_super_secret_key_123'
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
app.config['PRODUCT_UPLOAD_FOLDER'] = os.path.join('static', 'img')
app.config['PARTNER_UPLOAD_FOLDER'] = os.path.join('static', 'partners')
app.config['MAX_CONTENT_LENGTH'] = 5 * 1024 * 1024

os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['PRODUCT_UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['PARTNER_UPLOAD_FOLDER'], exist_ok=True)

ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'webp', 'gif'}

db.init_app(app)


def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS


def save_image(file, folder):
    if not file or file.filename == '':
        return None
    if not allowed_file(file.filename):
        return None
    ext = file.filename.rsplit('.', 1)[1].lower()
    name = f"{uuid.uuid4().hex}.{ext}"
    path = os.path.join(folder, name)
    file.save(path)
    return name


def get_current_user():
    uid = session.get('user_id')
    if not uid:
        return None
    user = User.query.get(uid)
    if not user:
        session.pop('user_id', None)
        session.pop('user_name', None)
        session.modified = True
    return user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash('Пожалуйста, войдите в систему.', 'warning')
            return redirect(url_for('login'))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not user:
            flash('Требуется вход администратора.', 'warning')
            return redirect(url_for('login'))
        if user.role != 'admin':
            abort(403)
        return view(*args, **kwargs)
    return wrapper


def get_cart():
    return session.get('cart', {})


def cart_count():
    return sum(get_cart().values())


@app.context_processor
def inject_globals():
    user = get_current_user()
    unread = 0
    if user:
        unread = GroomingRequest.query.filter_by(user_id=user.id, status='Подтверждена').count()
    return {
        'cart_count': cart_count(),
        'current_user': user,
        'partners': PartnerAd.query.filter_by(is_active=True).all(),
        'unread_notifications': unread
    }


@app.route('/')
def index():
    q = request.args.get('q', '').strip()
    cat = request.args.get('cat', '').strip()
    sort = request.args.get('sort', '').strip()

    query = Product.query
    if q:
        query = query.filter(
            db.or_(
                Product.name.ilike(f'%{q}%'),
                Product.description.ilike(f'%{q}%'),
                Product.brand.ilike(f'%{q}%')
            )
        )
    if cat:
        query = query.join(Category).filter(Category.slug == cat)

    if sort == 'price_asc':
        query = query.order_by(Product.price.asc())
    elif sort == 'price_desc':
        query = query.order_by(Product.price.desc())
    else:
        query = query.order_by(Product.is_featured.desc(), Product.id.desc())

    products = query.all()
    categories = Category.query.order_by(Category.name).all()
    featured = Product.query.filter_by(is_featured=True).limit(3).all()
    return render_template('index.html', products=products, categories=categories,
                           q=q, active_cat=cat, sort=sort, featured=featured)


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/product/<int:id>')
def product_detail(id):
    product = Product.query.get_or_404(id)
    related = Product.query.filter(
        Product.category_id == product.category_id,
        Product.id != product.id
    ).limit(3).all()
    return render_template('product.html', product=product, related=related)


@app.route('/add_to_cart/<int:id>')
def add_to_cart(id):
    product = Product.query.get_or_404(id)
    if product.stock is not None and product.stock <= 0:
        flash('Товар закончился.', 'danger')
        return redirect(url_for('cart'))
    cart = get_cart()
    cart[str(id)] = cart.get(str(id), 0) + 1
    session['cart'] = cart
    session.modified = True
    flash(f'«{product.name}» добавлен в корзину.', 'success')
    return redirect(request.referrer or url_for('cart'))


@app.route('/cart/increase/<int:id>')
def cart_increase(id):
    cart = get_cart()
    key = str(id)
    if key in cart:
        cart[key] += 1
        session['cart'] = cart
        session.modified = True
    return redirect(url_for('cart'))


@app.route('/cart/decrease/<int:id>')
def cart_decrease(id):
    cart = get_cart()
    key = str(id)
    if key in cart:
        cart[key] -= 1
        if cart[key] <= 0:
            del cart[key]
        session['cart'] = cart
        session.modified = True
    return redirect(url_for('cart'))


@app.route('/cart/remove/<int:id>')
def cart_remove(id):
    cart = get_cart()
    cart.pop(str(id), None)
    session['cart'] = cart
    session.modified = True
    return redirect(url_for('cart'))


@app.route('/cart/apply_promo', methods=['POST'])
@login_required
def apply_promo():
    user = get_current_user()
    code = request.form.get('promo_code', '').strip().upper()
    promo = PromoCode.query.filter_by(code=code, is_active=True, is_used=False).first()
    if not promo:
        flash('Промокод не найден или уже использован.', 'danger')
        return redirect(url_for('cart'))

    user_orders = Order.query.filter_by(user_id=user.id).count()
    if user_orders > 0:
        flash('Промокод доступен только для первой покупки.', 'warning')
        return redirect(url_for('cart'))

    session['promo_code'] = promo.code
    session['promo_percent'] = promo.discount_percent
    session.modified = True
    flash(f'Промокод применён: −{promo.discount_percent}% на вкусняшки.', 'success')
    return redirect(url_for('cart'))


@app.route('/cart/clear_promo')
def clear_promo():
    session.pop('promo_code', None)
    session.pop('promo_percent', None)
    session.modified = True
    return redirect(url_for('cart'))


@app.route('/cart')
def cart():
    cart = get_cart()
    items = []
    subtotal = 0
    discount_total = 0
    promo_percent = session.get('promo_percent', 0)
    promo_code = session.get('promo_code')

    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if product:
            base = product.final_price
            line = base * qty
            subtotal += line
            if promo_code and product.category and product.category.slug in ('cakes', 'muffins', 'cookies'):
                disc = round(line * promo_percent / 100, 2)
                discount_total += disc
                line -= disc
            items.append({'product': product, 'qty': qty, 'line_total': round(line, 2)})

    total = round(subtotal - discount_total, 2)
    return render_template('cart.html', items=items, total=total, subtotal=round(subtotal, 2),
                           discount_total=round(discount_total, 2), promo_code=promo_code,
                           promo_percent=promo_percent)


@app.route('/checkout', methods=['POST'])
@login_required
def checkout():
    user = get_current_user()
    cart = get_cart()
    if not cart:
        flash('Корзина пуста.', 'info')
        return redirect(url_for('cart'))

    address = request.form.get('address', '').strip()
    phone = request.form.get('phone', '').strip()
    comment = request.form.get('comment', '').strip()
    if not address:
        flash('Укажите адрес доставки.', 'danger')
        return redirect(url_for('cart'))

    promo_code = session.get('promo_code')
    promo_percent = session.get('promo_percent', 0)
    promo_obj = None
    if promo_code:
        promo_obj = PromoCode.query.filter_by(code=promo_code, is_active=True, is_used=False).first()
        if not promo_obj:
            promo_code = None
            promo_percent = 0

    subtotal = 0
    discount_total = 0
    order_items = []
    for pid, qty in cart.items():
        product = Product.query.get(int(pid))
        if not product:
            continue
        if product.stock is not None and product.stock < qty:
            flash(f'Недостаточно товара «{product.name}» на складе.', 'danger')
            return redirect(url_for('cart'))
        price = product.final_price
        line = price * qty
        subtotal += line
        if promo_obj and product.category and product.category.slug in ('cakes', 'muffins', 'cookies'):
            disc = round(line * promo_percent / 100, 2)
            discount_total += disc
            line -= disc
        order_items.append((product, qty, round(line / qty, 2)))

    total = round(subtotal - discount_total, 2)

    order = Order(
        user_id=user.id,
        status='Новый',
        total=total,
        address=address,
        phone=phone or user.phone,
        comment=comment,
        promo_code=promo_code,
        promo_discount=round(discount_total, 2)
    )
    db.session.add(order)
    db.session.flush()

    for product, qty, price in order_items:
        db.session.add(OrderItem(
            order_id=order.id,
            product_id=product.id,
            qty=qty,
            price=price
        ))
        if product.stock is not None:
            product.stock -= qty

    if promo_obj and discount_total > 0:
        promo_obj.is_used = True
        promo_obj.used_by_user_id = user.id
        promo_obj.used_at = datetime.now()

    db.session.commit()
    session['cart'] = {}
    session.pop('promo_code', None)
    session.pop('promo_percent', None)
    session.modified = True
    flash('Заказ успешно оформлен! Спасибо за покупку!', 'success')
    return redirect(url_for('profile'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        phone = request.form.get('phone', '').strip()
        password = request.form.get('password', '')
        full_name = request.form.get('full_name', '').strip()
        if not email or not password or not full_name or not phone:
            flash('Заполните все поля.', 'danger')
            return redirect(url_for('register'))
        if len(password) < 6:
            flash('Пароль должен быть не менее 6 символов.', 'danger')
            return redirect(url_for('register'))
        if User.query.filter_by(email=email).first():
            flash('Пользователь с таким email уже существует.', 'danger')
            return redirect(url_for('register'))
        user = User(
            email=email,
            phone=phone,
            password_hash=generate_password_hash(password),
            full_name=full_name
        )
        db.session.add(user)
        db.session.commit()
        flash('Регистрация прошла успешно! Теперь вы можете войти.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['user_name'] = user.full_name
            flash('Вы успешно вошли!', 'success')
            return redirect(url_for('index'))
        flash('Неверный email или пароль.', 'danger')
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('user_name', None)
    flash('Вы вышли из системы.', 'info')
    return redirect(url_for('index'))


@app.route('/profile', methods=['GET', 'POST'])
@login_required
def profile():
    user = get_current_user()
    pets = Pet.query.filter_by(user_id=user.id).all()
    orders = Order.query.filter_by(user_id=user.id).order_by(Order.created_at.desc()).all()
    grooming = GroomingRequest.query.filter_by(user_id=user.id).order_by(GroomingRequest.slot.desc()).all()

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        breed = request.form.get('breed', '').strip()
        age = request.form.get('age_months')
        weight = request.form.get('weight_kg')
        phone = request.form.get('phone', '').strip()
        species = request.form.get('species', 'Собака')

        if not name:
            flash('Укажите кличку питомца.', 'danger')
            return redirect(url_for('profile'))

        photo_name = save_image(request.files.get('photo'), app.config['UPLOAD_FOLDER'])
        pet = Pet(
            user_id=user.id,
            name=name,
            species=species,
            breed=breed,
            age_months=int(age) if age else None,
            weight_kg=float(weight) if weight else None,
            phone=phone or user.phone,
            photo_url=f'uploads/{photo_name}' if photo_name else None
        )
        db.session.add(pet)
        db.session.commit()
        flash('Питомец добавлен в профиль!', 'success')
        return redirect(url_for('profile'))

    return render_template('profile.html', user=user, pets=pets, orders=orders, grooming=grooming)


@app.route('/pet/delete/<int:id>')
@login_required
def pet_delete(id):
    user = get_current_user()
    pet = Pet.query.get_or_404(id)
    if pet.user_id != user.id:
        abort(403)
    db.session.delete(pet)
    db.session.commit()
    flash('Питомец удалён.', 'info')
    return redirect(url_for('profile'))


def generate_grooming_slots():
    slots = []
    today = datetime.now().date()
    current = today
    work_days = 0
    while work_days < 5:
        if current.weekday() < 5:
            slots.append(current)
            work_days += 1
        current += timedelta(days=1)

    result = []
    for day in slots:
        for hour in (10, 12, 14, 16, 18):
            slot_dt = datetime(day.year, day.month, day.day, hour, 0)
            taken = GroomingRequest.query.filter(
                GroomingRequest.slot == slot_dt,
                GroomingRequest.status.in_(['Ожидает', 'Подтверждена'])
            ).first() is not None
            result.append({
                'date': day,
                'time': f'{hour:02d}:00–{hour + 2:02d}:00',
                'slot': slot_dt,
                'taken': taken
            })
    return result


@app.route('/grooming', methods=['GET', 'POST'])
@login_required
def grooming():
    user = get_current_user()
    pets = Pet.query.filter_by(user_id=user.id).all()
    slots = generate_grooming_slots()

    if request.method == 'POST':
        pet_id = request.form.get('pet_id')
        service = request.form.get('service', '').strip()
        slot_str = request.form.get('slot', '')
        phone = request.form.get('phone', '').strip()
        comment = request.form.get('comment', '').strip()
        breed = request.form.get('breed', '').strip()
        age = request.form.get('age_months')

        if not pet_id or not slot_str or not service:
            flash('Заполните обязательные поля.', 'danger')
            return redirect(url_for('grooming'))

        try:
            slot = datetime.strptime(slot_str, '%Y-%m-%d %H:%M')
        except ValueError:
            flash('Некорректная дата.', 'danger')
            return redirect(url_for('grooming'))

        taken = GroomingRequest.query.filter(
            GroomingRequest.slot == slot,
            GroomingRequest.status.in_(['Ожидает', 'Подтверждена'])
        ).first()
        if taken:
            flash('Этот слот уже занят. Выберите другое время.', 'warning')
            return redirect(url_for('grooming'))

        pet = Pet.query.get(int(pet_id))
        if not pet or pet.user_id != user.id:
            abort(403)

        req = GroomingRequest(
            user_id=user.id,
            pet_id=pet.id,
            pet_name=pet.name,
            species=pet.species,
            breed=breed or pet.breed,
            age_months=int(age) if age else pet.age_months,
            service=service,
            slot=slot,
            phone=phone or pet.phone or user.phone,
            comment=comment,
            status='Ожидает'
        )
        db.session.add(req)
        db.session.commit()
        flash('Заявка на груминг отправлена! Ожидайте подтверждения.', 'success')
        return redirect(url_for('profile'))

    reviews = Review.query.filter_by(is_hidden=False).order_by(Review.created_at.desc()).limit(6).all()
    avg = db.session.query(db.func.avg(Review.rating)).filter(Review.is_hidden == False).scalar()
    avg_rating = round(float(avg), 1) if avg else None
    return render_template('grooming.html', pets=pets, slots=slots, reviews=reviews, avg_rating=avg_rating)


@app.route('/review/<int:grooming_id>', methods=['POST'])
@login_required
def add_review(grooming_id):
    user = get_current_user()
    req = GroomingRequest.query.get_or_404(grooming_id)
    if req.user_id != user.id:
        abort(403)
    if req.status != 'Завершена':
        flash('Отзыв можно оставить только после завершения услуги.', 'warning')
        return redirect(url_for('profile'))
    if req.review:
        flash('Отзыв уже оставлен.', 'info')
        return redirect(url_for('profile'))

    rating = request.form.get('rating', type=int)
    text = request.form.get('text', '').strip()
    if not rating or rating < 1 or rating > 5:
        flash('Поставьте оценку от 1 до 5 звёзд.', 'danger')
        return redirect(url_for('profile'))

    review = Review(user_id=user.id, grooming_id=req.id, rating=rating, text=text)
    db.session.add(review)
    db.session.commit()
    flash('Спасибо за отзыв!', 'success')
    return redirect(url_for('profile'))


@app.route('/admin')
@admin_required
def admin():
    products = Product.query.order_by(Product.id.desc()).all()
    orders = Order.query.order_by(Order.created_at.desc()).all()
    users = User.query.all()
    categories = Category.query.order_by(Category.name).all()
    grooming = GroomingRequest.query.order_by(GroomingRequest.slot.desc()).all()
    partners = PartnerAd.query.order_by(PartnerAd.id.desc()).all()
    promos = PromoCode.query.order_by(PromoCode.id.desc()).all()
    reviews = Review.query.order_by(Review.created_at.desc()).all()
    return render_template('admin.html', products=products, orders=orders, users=users,
                           categories=categories, grooming=grooming, partners=partners,
                           promos=promos, reviews=reviews)


@app.route('/admin/product/add', methods=['POST'])
@admin_required
def admin_product_add():
    name = request.form.get('name', '').strip()
    category_id = request.form.get('category_id')
    price = request.form.get('price')
    description = request.form.get('description', '').strip()
    brand = request.form.get('brand', 'Dog Cake').strip()
    stock = request.form.get('stock', 0)
    discount = request.form.get('discount', 0)
    is_featured = bool(request.form.get('is_featured'))

    if not name or not price or not category_id:
        flash('Заполните обязательные поля товара.', 'danger')
        return redirect(url_for('admin'))

    product = Product(
        name=name,
        category_id=int(category_id),
        price=float(price),
        description=description,
        brand=brand,
        stock=int(stock or 0),
        discount=int(discount or 0),
        is_featured=is_featured
    )
    db.session.add(product)
    db.session.flush()

    files = request.files.getlist('images')
    for f in files:
        img_name = save_image(f, app.config['PRODUCT_UPLOAD_FOLDER'])
        if img_name:
            db.session.add(ProductImage(product_id=product.id, image_url=f'img/{img_name}'))

    db.session.commit()
    flash('Товар добавлен.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/product/delete/<int:id>')
@admin_required
def admin_product_delete(id):
    product = Product.query.get_or_404(id)
    db.session.delete(product)
    db.session.commit()
    flash('Товар удалён.', 'info')
    return redirect(url_for('admin'))


@app.route('/admin/order/status/<int:id>', methods=['POST'])
@admin_required
def admin_order_status(id):
    order = Order.query.get_or_404(id)
    status = request.form.get('status', 'Новый')
    order.status = status
    db.session.commit()
    flash('Статус заказа обновлён.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/grooming/approve/<int:id>', methods=['POST'])
@admin_required
def admin_grooming_approve(id):
    req = GroomingRequest.query.get_or_404(id)
    req.status = 'Подтверждена'
    req.admin_comment = request.form.get('admin_comment', '').strip()
    db.session.commit()
    flash('Заявка подтверждена.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/grooming/reject/<int:id>', methods=['POST'])
@admin_required
def admin_grooming_reject(id):
    req = GroomingRequest.query.get_or_404(id)
    req.status = 'Отклонена'
    req.admin_comment = request.form.get('admin_comment', '').strip()
    db.session.commit()
    flash('Заявка отклонена.', 'info')
    return redirect(url_for('admin'))


@app.route('/admin/grooming/complete/<int:id>', methods=['POST'])
@admin_required
def admin_grooming_complete(id):
    req = GroomingRequest.query.get_or_404(id)
    req.status = 'Завершена'
    db.session.commit()
    flash('Заявка завершена. Клиент может оставить отзыв.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/partner/add', methods=['POST'])
@admin_required
def admin_partner_add():
    title = request.form.get('title', '').strip()
    description = request.form.get('description', '').strip()
    link = request.form.get('link', '').strip()
    if not title:
        flash('Укажите название партнёра.', 'danger')
        return redirect(url_for('admin'))

    img_name = save_image(request.files.get('image'), app.config['PARTNER_UPLOAD_FOLDER'])
    partner = PartnerAd(
        title=title,
        description=description,
        link=link,
        image_url=f'partners/{img_name}' if img_name else None,
        is_active=True
    )
    db.session.add(partner)
    db.session.commit()
    flash('Партнёр добавлен.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/partner/delete/<int:id>')
@admin_required
def admin_partner_delete(id):
    partner = PartnerAd.query.get_or_404(id)
    db.session.delete(partner)
    db.session.commit()
    flash('Партнёр удалён.', 'info')
    return redirect(url_for('admin'))


@app.route('/admin/partner/toggle/<int:id>')
@admin_required
def admin_partner_toggle(id):
    partner = PartnerAd.query.get_or_404(id)
    partner.is_active = not partner.is_active
    db.session.commit()
    flash('Статус партнёра изменён.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/promo/add', methods=['POST'])
@admin_required
def admin_promo_add():
    code = request.form.get('code', '').strip().upper()
    percent = request.form.get('discount_percent', 10, type=int)
    if not code:
        flash('Укажите код промокода.', 'danger')
        return redirect(url_for('admin'))
    if PromoCode.query.filter_by(code=code).first():
        flash('Такой промокод уже существует.', 'danger')
        return redirect(url_for('admin'))
    promo = PromoCode(code=code, discount_percent=percent, is_active=True, is_used=False)
    db.session.add(promo)
    db.session.commit()
    flash('Промокод создан.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/promo/delete/<int:id>')
@admin_required
def admin_promo_delete(id):
    promo = PromoCode.query.get_or_404(id)
    db.session.delete(promo)
    db.session.commit()
    flash('Промокод удалён.', 'info')
    return redirect(url_for('admin'))


@app.route('/admin/promo/toggle/<int:id>')
@admin_required
def admin_promo_toggle(id):
    promo = PromoCode.query.get_or_404(id)
    promo.is_active = not promo.is_active
    db.session.commit()
    flash('Статус промокода изменён.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/review/toggle/<int:id>')
@admin_required
def admin_review_toggle(id):
    review = Review.query.get_or_404(id)
    review.is_hidden = not review.is_hidden
    db.session.commit()
    flash('Статус отзыва изменён.', 'success')
    return redirect(url_for('admin'))


@app.route('/admin/review/delete/<int:id>')
@admin_required
def admin_review_delete(id):
    review = Review.query.get_or_404(id)
    db.session.delete(review)
    db.session.commit()
    flash('Отзыв удалён.', 'info')
    return redirect(url_for('admin'))


@app.errorhandler(403)
def forbidden(e):
    return render_template('error.html', code=403, message='Доступ запрещён'), 403


@app.errorhandler(404)
def not_found(e):
    return render_template('error.html', code=404, message='Страница не найдена'), 404


@app.errorhandler(500)
def server_error(e):
    return render_template('error.html', code=500, message='Внутренняя ошибка сервера'), 500


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)