# Poojitha Botique

Secure boutique ordering site for `Poojitha Botique` with:

- React frontend with page routing
- account registration and sign-in
- protected order submission
- shipping address capture and payment method support
- PostgreSQL-backed users, sessions, and orders
- Gmail order notification support
- rate limiting, password hashing, CSRF protection, secure cookies, and strict headers
- Python backend with `Flask` and `psycopg`

## Security controls included

- Flask security headers with a restrictive Content Security Policy
- password hashing with Python `hashlib.scrypt`
- session tokens stored as SHA-256 hashes in PostgreSQL
- `HttpOnly` session cookies with `SameSite=Strict`
- CSRF token validation on every state-changing API call
- basic IP-based rate limiting on auth and order routes
- server-side input validation and parameterized SQL queries
- no-store caching on API responses
- generic login failure messages to reduce account enumeration

## Necessary actions

1. Copy `.env.example` to `.env`
2. Fill in:
   - `DATABASE_URL` for managed hosting, or local `DB_*` / `DB_ADMIN_*` values
   - `DB_PASSWORD`
   - `SMTP_APP_PASSWORD`
   - `ADMIN_EMAILS`
   - `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET` for online payments
3. Install Python packages:
   - `python -m pip install -r requirements.txt`
   - for one-time MySQL migration support: `python -m pip install -r requirements-migration.txt`
4. Install frontend packages:
   - `npm install`
5. Create the database and tables:
   - `python scripts/setup_db.py`
6. Build the React frontend:
   - `npm run client:build`
7. Start the app:
   - `python server.py`
8. Open:
   - `http://127.0.0.1:4173`

Optional npm wrappers are also available:

- `npm start`
- `npm run db:setup`
- `npm run db:migrate:mysql`
- `npm run client:dev`
- `npm run client:build`
- `npm run test:api`

## Automated tests

- Install test dependencies:
  - `python -m pip install -r requirements-dev.txt`
- Run the backend API test suite:
  - `python -m pytest`
  - or `npm run test:api`
- The tests create a temporary PostgreSQL database, stub email delivery, and remove the test database automatically after the run.

## Free hosting on Render

- This repo now includes `render.yaml` for a free Render web service + free Render Postgres database.
- Push the project to GitHub and create a new Render Blueprint from the repo.
- Before deploy, rebuild the frontend locally and commit `frontend/dist` when you make React UI changes:
  - `npm install`
  - `npm run client:build`
- Render start command uses:
  - `gunicorn -b 0.0.0.0:$PORT server:app`
- Set the secret env values in Render:
  - `ORDER_NOTIFICATION_EMAIL`
  - `ADMIN_EMAILS`
  - `SMTP_USER`
  - `SMTP_APP_PASSWORD`
  - `RAZORPAY_KEY_ID`
  - `RAZORPAY_KEY_SECRET`
- After the database is created on Render, run:
  - `python scripts/setup_db.py`
  - or use a one-off shell in Render to initialize the tables

## MySQL to Postgres migration

- Your previous MySQL connection is preserved under:
  - `MYSQL_SOURCE_HOST`
  - `MYSQL_SOURCE_PORT`
  - `MYSQL_SOURCE_DB`
  - `MYSQL_SOURCE_USER`
  - `MYSQL_SOURCE_PASSWORD`
- Set your new Postgres target using:
  - `DATABASE_URL`
  - or the `DB_*` and `DB_ADMIN_*` variables
- Install migration support:
  - `python -m pip install -r requirements-migration.txt`
- Initialize the Postgres schema:
  - `python scripts/setup_db.py`
- Migrate data from MySQL into an empty Postgres database:
  - `python scripts/migrate_mysql_to_postgres.py`
- If you need to overwrite existing Postgres data:
  - `python scripts/migrate_mysql_to_postgres.py --truncate-target`

## Gmail order notifications

- Order notifications are configured to send to `Santhoshmollala2709@gmail.com`
- Gmail requires an **App Password** for SMTP; your normal Gmail password usually will not work
- Fill `SMTP_APP_PASSWORD` in `.env`
- Each new order emails customer name, email, phone, address, payment details, order type, collection, outfit type, design notes, size details, and occasion

## Address and payment flow

- Users can now add a full delivery/contact address on the React `orders` page
- `Pay later` works immediately without gateway setup
- `Pay online with Razorpay` becomes available after adding:
  - `RAZORPAY_KEY_ID`
  - `RAZORPAY_KEY_SECRET`
- Online payments use Razorpay checkout in `INR` by default

## Razorpay live setup

1. Generate your Razorpay keys from the Dashboard in the correct mode:
   - use **Test mode** for trial payments
   - use **Live mode** for real customer payments
2. Open `.env` and fill:
   - `RAZORPAY_KEY_ID`
   - `RAZORPAY_KEY_SECRET`
3. Restart the server:
   - `npm start`
4. Confirm the app sees the keys:
   - open `http://127.0.0.1:4173/api/payments/config`
   - check `"enabled": true` under `razorpay`
5. After that:
   - new online orders can pay immediately
   - approved quotations with advance payment can be accepted and paid by the customer

## Quote payment behavior

- If a quotation has `0` advance amount, the customer can accept it and the order is placed immediately.
- If a quotation has an advance amount, the customer must pay before the order is marked as placed successfully.
- If Razorpay keys are missing, the app now shows a clear setup message instead of a generic server error.

## Admin approve / reject page

- Sign in with an email listed in `ADMIN_EMAILS`
- Open `http://127.0.0.1:4173/admin`
- Use `Approve` to mark an order as `confirmed`
- Use `Reject` to mark an order as `cancelled`
