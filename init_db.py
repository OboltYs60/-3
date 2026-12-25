import argparse
from datetime import date, datetime, timedelta

from werkzeug.security import generate_password_hash

from app import app, ensure_schema
from models import (
    db, User, Pet, Category, Product, ProductImage, Order, OrderItem,
    GroomingRequest, Review, ProductReview, CustomCakeRequest,
    Notification, PartnerAd, PromoCode, GalleryItem, FaqItem,
)


def init_database(reset=True):
    with app.app_context():
        if reset:
            db.drop_all()
        db.create_all()
        ensure_schema()
        if not reset and User.query.first() is not None:
            return False

        admin = User(
            email='admin@dogcake.ru',
            phone='+7 900 000-00-01',
            password_hash=generate_password_hash('admin123'),
            full_name='Администратор Dog Cake',
            role='admin',
        )
        demo_user = User(
            email='user@dogcake.ru',
            phone='+7 900 000-00-00',
            password_hash=generate_password_hash('user123'),
            full_name='Иван Петров',
            role='user',
        )
        db.session.add_all([admin, demo_user])
        db.session.commit()

        cat_cakes = Category(name='Торты', slug='cakes')
        cat_muffins = Category(name='Маффины', slug='muffins')
        cat_cookies = Category(name='Печенье', slug='cookies')
        db.session.add_all([cat_cakes, cat_muffins, cat_cookies])
        db.session.commit()

        cake = Product(
            name='Торт «Мясо много не бывает»',
            brand='Dog Cake',
            description='Праздничный торт ручной работы. Оформление обсуждается индивидуально.',
            composition='печень и лёгкое говядины или курицы',
            weight_info='от 300 г',
            unit='за кг',
            price=500,
            discount=0,
            stock=10,
            is_featured=True,
            is_active=True,
            category_id=cat_cakes.id,
        )
        muffin = Product(
            name='Маффин «5 минут счастья»',
            brand='Dog Cake',
            description='Натуральный маффин ручной работы. Оформление обсуждается индивидуально.',
            composition='печень и лёгкое говядины или курицы',
            weight_info='100 г',
            unit='за шт',
            price=50,
            discount=0,
            stock=50,
            is_featured=True,
            is_active=True,
            category_id=cat_muffins.id,
        )
        cookie = Product(
            name='Печенье «И мне, и тебе»',
            brand='Dog Cake',
            description='Палочки из куриной печени. Удобно как поощрение собаке — можно угоститься и хозяину.',
            composition='куриная печень',
            weight_info='100 г',
            unit='за 100 г',
            price=150,
            discount=0,
            stock=30,
            is_featured=False,
            is_active=True,
            category_id=cat_cookies.id,
        )
        db.session.add_all([cake, muffin, cookie])
        db.session.commit()

        images = [
            ProductImage(product_id=cake.id, image_url='img/cake1.jpg'),
            ProductImage(product_id=cake.id, image_url='img/cake2.jpg'),
            ProductImage(product_id=cake.id, image_url='img/cake3.jpg'),
            ProductImage(product_id=muffin.id, image_url='img/muffin1.jpg'),
            ProductImage(product_id=muffin.id, image_url='img/muffin2.jpg'),
            ProductImage(product_id=muffin.id, image_url='img/muffin3.jpg'),
            ProductImage(product_id=cookie.id, image_url='img/cookie.jpg'),
        ]
        db.session.add_all(images)

        partner = PartnerAd(
            title='Клуб «Фауна»',
            description='Ижевский городской клуб любителей животных: груминг, выставки и поддержка владельцев собак.',
            phone='+7 922 681-88-75',
            address='Ижевск, ул. Ключевой посёлок, 83в',
            image_url='img/fauna_logo.jpg',
            link='https://vk.com/fauna_izhevsk',
            is_active=True,
        )
        db.session.add(partner)
        db.session.add(PromoCode(
            code='DOGCAKE10', discount_percent=10, is_active=True, is_used=False,
        ))

        pet = Pet(
            user_id=demo_user.id, name='Бублик', species='Собака', breed='Корги',
            age_months=18, weight_kg=12.5, phone='+7 900 000-00-00',
        )
        db.session.add(pet)
        db.session.commit()

        past_order = Order(
            user_id=demo_user.id,
            status='Доставлен',
            total=300,
            address='г. Ижевск, ул. Пушкинская, 10',
            phone='+7 900 000-00-00',
            comment='Покажите, пожалуйста, палочки покрупнее.',
            preferred_date=date.today() - timedelta(days=1),
        )
        db.session.add(past_order)
        db.session.flush()
        db.session.add(OrderItem(
            order_id=past_order.id, product_id=cookie.id, qty=2, price=150,
        ))

        req = GroomingRequest(
            user_id=demo_user.id, pet_id=pet.id, pet_name='Бублик', species='Собака',
            breed='Корги', age_months=18, service='Комплексный уход',
            slot=datetime.now() - timedelta(days=2), phone='+7 900 000-00-00',
            comment='Всё прошло отлично!', status='Завершена', duration_hours=2,
        )
        db.session.add(req)
        db.session.commit()

        db.session.add(Review(
            user_id=demo_user.id, grooming_id=req.id, rating=5,
            text='Очень довольны! Бублик теперь самый красивый пёс на районе.',
        ))
        db.session.add(ProductReview(
            user_id=demo_user.id, product_id=cookie.id, rating=5,
            text='Палочки из куриной печени — любимое поощрение. Хватит надолго.',
            image_url='img/cookie.jpg',
        ))

        gallery = [
            GalleryItem(title='Торт «Мясо много не бывает»', description='Ручная работа, оформление на заказ', image_url='img/cake1.jpg'),
            GalleryItem(title='Торт-сердце', description='Нежное оформление для дня рождения', image_url='img/cake2.jpg'),
            GalleryItem(title='Торт с сердцем и лапкой', description='Наш вариант для особого повода', image_url='img/cake3.jpg'),
            GalleryItem(title='Маффины «5 минут счастья»', description='Свежая выпечка для любимого питомца', image_url='img/muffin2.jpg'),
            GalleryItem(title='Корги с угощением', description='Наш постоянный дегустатор', image_url='img/muffin1.jpg'),
            GalleryItem(title='Печенье «И мне, и тебе»', description='Куриная печень в удобной упаковке', image_url='img/cookie.jpg'),
        ]
        db.session.add_all(gallery)

        faqs = [
            FaqItem(
                question='Как сделать заказ?',
                answer='Добавьте лакомства в корзину, укажите адрес и телефон — мы примем заказ. Кондитер свяжется с вами для подтверждения.',
                position=1,
            ),
            FaqItem(
                question='Когда будет готов заказ?',
                answer='Обычно сегодня заказали — завтра забрали. Точное время и способ получения согласует кондитер.',
                position=2,
            ),
            FaqItem(
                question='Из чего сделаны лакомства?',
                answer='В карточке каждого товара указан состав. Например, торт и маффин — из печени и лёгкого говядины или курицы, печенье — из куриной печени.',
                position=3,
            ),
            FaqItem(
                question='Можно заказать индивидуальное оформление?',
                answer='Да. Откройте раздел «Торт на заказ», выберите форму, начинку, вес, надпись и добавьте фото-пожелание. Мы обсудим оформление индивидуально.',
                position=4,
            ),
            FaqItem(
                question='Как записаться на груминг?',
                answer='Заполните заявку на странице «Груминг», выберите питомца, услугу и свободное время. После подтверждения администратором вы получите уведомление.',
                position=5,
            ),
            FaqItem(
                question='Как работает промокод?',
                answer='Промокод одноразовый и действует на первую покупку лакомств. Введите его в корзине до оформления заказа.',
                position=6,
            ),
        ]
        db.session.add_all(faqs)
        db.session.commit()

        print('База данных Dog Cake v2 создана и заполнена.')
        print('Товары: торт, маффин, печенье. Партнёр: Фауна. Промокод: DOGCAKE10.')
        return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Подготовка базы данных Dog Cake v2')
    parser.add_argument(
        '--reset', action='store_true',
        help='Полностью пересоздать базу и удалить все аккаунты и заказы',
    )
    args = parser.parse_args()
    created = init_database(reset=args.reset)
    if not created:
        print('База уже создана. Аккаунты и заказы сохранены.')
        print('Для полного сброса запустите: python init_db.py --reset')
