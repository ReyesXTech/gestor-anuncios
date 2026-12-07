"""Seed script: generate providers, listings with images, and some
intentionally incomplete listings to exercise the publish endpoint.

Usage (from backend/, venv active):
    python seed.py                       # 15 providers, 300 listings
    python seed.py --reset               # wipe first
    python seed.py --providers 5 --listings 50
    python seed.py --no-images
    python seed.py --skip-incomplete     # don't add incomplete listings
"""
from __future__ import annotations

import argparse
import random
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from PIL import Image as PILImage
from PIL import ImageDraw

from app.config import settings
from app.database import SessionLocal
from app.enums import CommissionType, Currency, PaymentMethod
from app.models import Category, Image as ImageRow
from app.models import Listing, Provider
from app.services.profit import calculate_native_profit

from app.tenant.context import DEFAULT_TENANT_ID, set_current_tenant
set_current_tenant(DEFAULT_TENANT_ID)


# ----------------------------------------------------------------------
# Sample data
# ----------------------------------------------------------------------
PROVIDER_NAMES = [
    ("Juan Pérez", "Bodega Juan"),
    ("María González", "Mercadito La Esquina"),
    ("Carlos Rodríguez", None),
    ("Ana Luisa Martínez", "Tienda El Sol"),
    ("Roberto Díaz", "Almacén Díaz"),
    ("Yamilé Castro", None),
    ("Luis Fernández", "Bazar Habana"),
    ("Dayana Suárez", "Cosméticos Dayana"),
    ("Pedro Alfonso", "Ferretería El Tornillo"),
    ("Yordanis Rivas", None),
    ("Mariela Cabrera", "Moda Mariela"),
    ("Alejandro Ruiz", "Electrónica AR"),
    ("Yisel Rodríguez", "Panadería La Espiga"),
    ("Ernesto Blanco", None),
    ("Lázara Mendoza", "Frutas y Verduras Lázara"),
]

VOUCHER_TEMPLATES = [
    (
        "Cliente: ______________________________\n"
        "Teléfono: +53 ______________________\n"
        "\n"
        "Productos:\n"
        "- ________________________  x____  ______ CUP\n"
        "- ________________________  x____  ______ CUP\n"
        "- ________________________  x____  ______ CUP\n"
        "\n"
        "Total: __________ CUP\n"
        "\n"
        "Fecha: ____ / ____ / ______\n"
        "Firma: ________________________"
    ),
    (
        "Pedido Nº: ______\n"
        "Cliente: ______________________________\n"
        "\n"
        "Productos:\n"
        "- ________________________  x____  $________\n"
        "- ________________________  x____  $________\n"
        "- ________________________  x____  $________\n"
        "\n"
        "Subtotal: $________\n"
        "Descuento: $________\n"
        "Total: $________\n"
        "\n"
        "Fecha de entrega: ____ / ____ / ______"
    ),
]

MESSAGING_TEMPLATES = [
    "🚚 La Habana (Centro) — 100 CUP\n🛵 Vedado — 200 CUP\n🏠 Guanabacoa — 250 CUP",
    "🚶 Recogida en tienda — 0 CUP\n🚚 Entrega en La Habana — 150 CUP\n🚚 Provincia (por agencia) — 350 CUP",
    "Entrega solo por Ómnibus Nacional:\n- Las Tunas — 500 CUP\n- Camagüey — 600 CUP",
]

LISTING_TITLES = [
    "Camiseta de algodón talla M", "Pantalón jean azul", "Zapatos deportivos Nike",
    "Gorra ajustable", "Mochila escolar impermeable", "Reloj Casio digital",
    "Collar de plata 925", "Aretes de acrílico", "Lentes de sol polarizados",
    "Bicicleta BMX 20 pulgadas", "Patineta profesional", "Balón de fútbol #5",
    "Raqueta de tenis Wilson", "Guantes de boxeo 12oz", "Cuerda para saltar",
    "Freidora de aire 4L", "Licuadora Oster 600W", "Cafetera eléctrica 12 tazas",
    "Ventilador de torre", "Plancha de vapor Philips", "Aspiradora vertical",
    "Juego de sartenes antiadherentes", "Set de cuchillos de acero inoxidable",
    "Vajilla de porcelana 16 piezas", "Juego de vasos de vidrio (6)",
    "Perfume importado 100ml", "Crema hidratante facial", "Set de maquillaje",
    "Shampoo anticaspa profesional", "Secador de pelo iónico",
    "Mascarilla facial de colágeno", "Rasuradora eléctrica recargable",
    "Smartphone Xiaomi Redmi 12", "Audífonos Bluetooth", "Parlante JBL portátil",
    "Powerbank 20000mAh", "Cargador rápido USB-C", "Cable HDMI 2m",
    "Mouse inalámbrico Logitech", "Teclado mecánico RGB", "Webcam Full HD",
    "Monitor LED 24 pulgadas", "Impresora multifuncional",
    "Cargador de laptop HP", "Funda para tablet 10 pulgadas",
    "Cuaderno profesional 100 hojas", "Set de bolígrafos (12)",
    "Mochila porta laptop", "Calculadora científica",
    "Lámpara LED de escritorio", "Extensión eléctrica 5 tomas",
]

DESCRIPTIONS = [
    "Producto nuevo, en caja. Entrego personalmente en La Habana.",
    "Importado, garantía de 30 días por defectos de fábrica.",
    "Usado en excelente estado, pocas señales de uso.",
    "Disponible solo por encargo. Precio negociable por volumen.",
    "Ideal para regalo. Se puede personalizar el empaque.",
    None, None, None,
]

COLORS_PALETTE = [
    (30, 136, 229), (100, 181, 246), (102, 187, 106),
    (255, 183, 77), (239, 83, 80), (171, 71, 188),
    (255, 112, 67), (38, 198, 218), (124, 179, 66),
    (236, 64, 122), (92, 107, 192), (141, 110, 99),
]

# Titles for the intentionally incomplete listings (used to exercise "skipped")
INCOMPLETE_TITLES = [
    "Borrador sin descripción A",
    "Borrador sin descripción B",
    "Producto sin detalles",
    "Oferta pendiente de datos",
]


# ----------------------------------------------------------------------
# Image generation
# ----------------------------------------------------------------------
def make_image(color, label):
    img = PILImage.new("RGB", (900, 675), color)
    draw = ImageDraw.Draw(img)
    draw.rectangle([(40, 560), (860, 640)], fill=(0, 0, 0))
    draw.text((60, 580), label, fill=(255, 255, 255))
    filename = f"{uuid.uuid4().hex}.webp"
    dest = settings.upload_path / filename
    img.save(dest, "WEBP", quality=80, method=4)
    return filename


# ----------------------------------------------------------------------
# Generation helpers
# ----------------------------------------------------------------------
def rand_phone():
    return "+53" + "".join(random.choices("0123456789", k=8))


def rand_price(currency):
    if currency == Currency.USD:
        base = random.uniform(5, 500)
    elif currency == Currency.CUP:
        base = random.uniform(500, 150000)
    elif currency == Currency.MLC:
        base = random.uniform(10, 800)
    else:
        base = random.uniform(5, 400)
    return Decimal(f"{base:.2f}")


# ----------------------------------------------------------------------
# Providers
# ----------------------------------------------------------------------
def seed_providers(db, count):
    providers = []
    sample = random.sample(PROVIDER_NAMES, min(count, len(PROVIDER_NAMES)))
    for name, business in sample:
        voucher = None
        if random.random() < 0.5:
            voucher = random.choice(VOUCHER_TEMPLATES)

        messaging = None
        if random.random() < 0.6:
            messaging = random.choice(MESSAGING_TEMPLATES)

        p = Provider(
            name=name,
            business_name=business,
            phone=rand_phone(),
            business_hours=random.choice([
                "Lun-Sáb 9:00-18:00",
                "Lun-Vie 8:30-17:30, Sáb 9:00-13:00",
                "Todos los días 10:00-20:00",
                None,
            ]),
            notes=random.choice([
                "Prefiere contacto por WhatsApp.",
                "Acepta transferencia con recargo del 5%.",
                None,
            ]),
            payment_voucher=voucher,
            messaging_list=messaging,
        )
        db.add(p)
        providers.append(p)
    db.flush()
    return providers


# ----------------------------------------------------------------------
# Listings (well-formed)
# ----------------------------------------------------------------------
def seed_listings(db, providers, category_ids, count, with_images):
    now = datetime.now(timezone.utc)
    commission_types = [None, CommissionType.percentage, CommissionType.fixed]
    commission_weights = [0.4, 0.35, 0.25]

    for i in range(count):
        provider = random.choice(providers) if random.random() > 0.05 else None
        title = random.choice(LISTING_TITLES)
        currency = random.choices(
            [Currency.CUP, Currency.USD, Currency.MLC, Currency.EUR],
            weights=[0.4, 0.45, 0.1, 0.05],
        )[0]
        price = rand_price(currency)

        ct = random.choices(commission_types, weights=commission_weights)[0]
        cv = None
        cc = None
        if ct == CommissionType.percentage:
            cv = Decimal(str(random.choice([5, 8, 10, 12, 15, 20])))
            cc = currency
        elif ct == CommissionType.fixed:
            cv = Decimal(str(random.choice([1, 2, 3, 5, 10, 20, 50])))
            cc = random.choice([Currency.USD, Currency.CUP])

        native = calculate_native_profit(price, ct, cv)
        pms = random.sample(list(PaymentMethod), k=random.randint(0, 3))

        has_msg = random.random() < 0.45
        msg_incl = has_msg and random.random() < 0.5
        msg_list = None
        if has_msg and random.random() < 0.4:
            msg_list = random.choice(MESSAGING_TEMPLATES)

        # ~90% of listings get a category
        category_id = None
        if category_ids and random.random() < 0.9:
            category_id = random.choice(category_ids)

        created = now - timedelta(
            days=random.randint(0, 90),
            hours=random.randint(0, 23),
        )

        listing = Listing(
            title=title,
            description=random.choice(DESCRIPTIONS),
            price=price,
            price_currency=currency,
            contact_phone=settings.user_phone
            if random.random() < 0.6
            else rand_phone(),
            provider_id=provider.id if provider else None,
            category_id=category_id,
            commission_type=ct,
            commission_value=cv,
            commission_currency=cc,
            native_profit=native,
            payment_methods=pms,
            has_messaging=has_msg,
            messaging_included=msg_incl,
            messaging_list=msg_list,
            created_at=created,
        )
        db.add(listing)
        db.flush()

        if with_images:
            n_imgs = random.randint(1, 4)
            for j in range(n_imgs):
                color = random.choice(COLORS_PALETTE)
                filename = make_image(color, f"{title[:30]} - {j+1}/{n_imgs}")
                db.add(
                    ImageRow(
                        listing_id=listing.id,
                        relative_path=f"uploads/{filename}",
                        sort_order=j,
                    )
                )

        if (i + 1) % 50 == 0:
            db.commit()
            print(f"  ...{i + 1}/{count} listings")

    db.commit()


# ----------------------------------------------------------------------
# Incomplete listings (to exercise the "skipped" section in publishable)
# ----------------------------------------------------------------------
def seed_incomplete_listings(db, providers, category_ids):
    """Create a handful of listings that are NOT publishable.

    Three kinds:
      - Missing description
      - Missing phone + description (still not publishable: description required)
      - No images and no description
    These will appear in `skipped_preview` of the publishable endpoint.
    """
    created_ids = []

    for i, base_title in enumerate(INCOMPLETE_TITLES):
        provider = random.choice(providers)
        title = f"{base_title} #{i + 1}"
        listing = Listing(
            title=title,
            description=None,  # <-- the reason it's not publishable
            price=Decimal(str(random.randint(50, 500))),
            price_currency=Currency.USD,
            contact_phone=None,
            provider_id=provider.id,
            category_id=category_ids[0] if category_ids and i % 2 == 0 else None,
            commission_type=None,
            commission_value=None,
            commission_currency=None,
            native_profit=None,
            payment_methods=[],
            has_messaging=False,
            messaging_included=False,
            messaging_list=None,
        )
        db.add(listing)
        db.flush()
        created_ids.append(listing.id)

    db.commit()
    print(f"  → {len(created_ids)} incomplete listings created (not publishable)")
    return created_ids


# ----------------------------------------------------------------------
# Main
# ----------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Seed the database.")
    parser.add_argument("--reset", action="store_true")
    parser.add_argument("--providers", type=int, default=15)
    parser.add_argument("--listings", type=int, default=300)
    parser.add_argument("--no-images", action="store_true")
    parser.add_argument(
        "--skip-incomplete",
        action="store_true",
        help="Do not create the intentionally incomplete listings",
    )
    args = parser.parse_args()

    with SessionLocal() as db:
        if args.reset:
            print("Deleting existing listings and providers...")
            db.query(ImageRow).delete()
            db.query(Listing).delete()
            db.query(Provider).delete()
            db.commit()

        # Load existing category IDs (must have been created by migration)
        category_ids = [c.id for c in db.query(Category).all()]
        if not category_ids:
            print("WARNING: no categories in DB. Run 'alembic upgrade head' first.")
        else:
            print(f"Using {len(category_ids)} existing categories")

        print(f"Creating {args.providers} providers...")
        providers = seed_providers(db, args.providers)
        db.commit()
        print(f"  → {len(providers)} providers created")

        print(f"Creating {args.listings} listings (images={not args.no_images})...")
        seed_listings(
            db, providers, category_ids, args.listings,
            with_images=not args.no_images,
        )
        print(f"  → {args.listings} listings created")

        if not args.skip_incomplete:
            print("Creating intentionally incomplete listings...")
            seed_incomplete_listings(db, providers, category_ids)

    print("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
