from app import app
from models import (
    db, User, Pet, Category, Product, ProductImage,
    PartnerAd, PromoCode, Review, GroomingRequest
)
from werkzeug.security import generate_password_hash
from datetime import datetime, timedelta


def init_database():
    with app.app_context():
        db.drop_all()
        db.create_all()

        admin = User(
            email='admin@dogcake.ru',
            phone='+7 900 000-00-01',
            password_hash=generate_password_hash('admin123'),
            full_name='Администратор Dog Cake',
            role='admin'
        )
        demo_user = User(
            email='user@dogcake.ru',
            phone='+7 900 000-00-00',
            password_hash=generate_password_hash('user123'),
            full_name='Иван Петров',
            role='user'
        )
        db.session.add_all([admin, demo_user])
        db.session.commit()

        cat_cakes = Category(name='Торты', slug='cakes')
        cat_muffins = Category(name='Маффины', slug='muffins')
        cat_cookies = Category(name='Печенье', slug='cookies')
        db.session.add_all([cat_cakes, cat_muffins, cat_cookies])
        db.session.commit()

        p1 = Product(
            name='Торт «Мясное многообразие»',
            brand='Dog Cake',
            description='Праздничный торт с мясом и овощами. Отличный выбор для дня рождения вашего пса.',
            price=500,
            discount=10,
            stock=5,
            is_featured=True,
            category_id=cat_cakes.id
        )
        p2 = Product(
            name='Маффин «5 минут счастья»',
            brand='Dog Cake',
            description='Натуральные ингредиенты. Вкусно, полезно и очень красиво.',
            price=50,
            discount=0,
            stock=20,
            is_featured=True,
            category_id=cat_muffins.id
        )
        p3 = Product(
            name='Печенье «Мясное ассорти»',
            brand='Dog Cake',
            description='Хрустящее лакомство в удобном контейнере. Идеально для дрессировки.',
            price=150,
            discount=0,
            stock=15,
            is_featured=False,
            category_id=cat_cookies.id
        )
        db.session.add_all([p1, p2, p3])
        db.session.commit()

        images = [
            ProductImage(product_id=p1.id, image_url='img/cake1.jpg'),
            ProductImage(product_id=p1.id, image_url='img/cake2.jpg'),
            ProductImage(product_id=p1.id, image_url='img/cake3.jpg'),
            ProductImage(product_id=p2.id, image_url='img/muffin1.jpg'),
            ProductImage(product_id=p2.id, image_url='img/muffin2.jpg'),
            ProductImage(product_id=p2.id, image_url='img/muffin3.jpg'),
            ProductImage(product_id=p3.id, image_url='img/cookie1.jpg'),
        ]
        db.session.add_all(images)
        db.session.commit()

        partner = PartnerAd(
            title='Клуб «Фауна» (Ижевск)',
            description='Ижевский городской клуб любителей животных. Груминг, выставки, соревнования и поддержка владельцев собак.',
            image_url='img/fauna_logo.jpg',
            link='https://vk.com/fauna_izhevsk',
            is_active=True
        )
        db.session.add(partner)

        promo = PromoCode(
            code='DOGCAKE10',
            discount_percent=10,
            is_active=True,
            is_used=False
        )
        db.session.add(promo)
        db.session.commit()

        pet = Pet(
            user_id=demo_user.id,
            name='Бублик',
            species='Собака',
            breed='Корги',
            age_months=18,
            weight_kg=12.5,
            phone='+7 900 000-00-00'
        )
        db.session.add(pet)
        db.session.commit()

        req = GroomingRequest(
            user_id=demo_user.id,
            pet_id=pet.id,
            pet_name='Бублик',
            species='Собака',
            breed='Корги',
            age_months=18,
            service='Комплексный уход',
            slot=datetime.now() - timedelta(days=2),
            phone='+7 900 000-00-00',
            comment='Всё прошло отлично!',
            status='Завершена'
        )
        db.session.add(req)
        db.session.commit()

        rev = Review(
            user_id=demo_user.id,
            grooming_id=req.id,
            rating=5,
            text='Очень доволен! Бублик теперь самый красивый пёс на районе.'
        )
        db.session.add(rev)
        db.session.commit()

        print('База данных Dog Cake успешно создана и заполнена!')


if __name__ == '__main__':
    init_database()