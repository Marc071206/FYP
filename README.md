# TECHSTORE

TECHSTORE is a Django technology store project with product browsing, cart and order management, PC building, memberships, vouchers, warranty tools, and Stripe Checkout test payments.

## Local setup

1. Create and activate a Python virtual environment.
2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Copy `.env.example` to `.env` and set the database and Stripe values.
4. Apply migrations:

   ```powershell
   python manage.py migrate
   ```

5. Start Django for local access:

   ```powershell
   python manage.py runserver 127.0.0.1:8000
   ```

   To test from a phone on the same Wi-Fi, use:

   ```powershell
   python manage.py runserver 0.0.0.0:8000
   ```

   Then open `http://<computer-lan-ip>:8000/` on the phone. Add that IP to `ALLOWED_HOSTS` in `.env`.

## Share repeatable test data with another tester

After applying migrations, run:

```powershell
py -3 manage.py seed_test_data
```

This command creates repeatable test accounts and demo records without requiring a
database dump. It is safe to run again.

Test accounts:

- Customer: `demo_customer` / `Demo1234!`
- Admin: `demo_admin` / `Demo1234!`

The seed includes products, membership-level vouchers, general vouchers, cart
items, delivery addresses, orders, wishlist items, PC Builder records, and
warranty records.

### Include local product images

Put product image files under `static/img/products/`, then set the matching
product's `image_url` to a path such as:

```text
/static/img/products/corsair-katar-pro.png
```

The image files are part of the project, so another tester receives them with
the repository. They do not need to upload images again after migration.

Each tester must still have their own MySQL database and `.env` configuration.
Using `127.0.0.1` means the database is local to that computer; it does not
automatically share data with another computer.

## Stripe test payments

The project uses Stripe Checkout in test mode. It does not store card details locally.

Set these values in `.env`:

```env
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
STRIPE_CURRENCY=myr
```

Start the Stripe CLI webhook forwarder in a second terminal:

```powershell
stripe.cmd listen --events checkout.session.completed,checkout.session.async_payment_succeeded --forward-to http://127.0.0.1:8000/orders/stripe/webhook/
```

Copy the displayed `whsec_...` value into `.env`, then restart Django. The webhook is the source of truth for fulfilling the order; successful fulfilment updates payment status, stock, vouchers, points, cart items, and the receipt.

## Checks and tests

```powershell
python manage.py check
python manage.py test orders --noinput
```

The Stripe CLI, Django server, and webhook forwarder must be running during an end-to-end payment test. Use Stripe test-mode cards only.

## Security notes

- Never commit `.env` or live Stripe keys.
- Keep `DEBUG=True` only for local development.
- Use a private `SECRET_KEY`, HTTPS, and a restricted `ALLOWED_HOSTS` list in production.
- Replace the local Stripe CLI webhook secret with a registered HTTPS webhook secret before deployment.
