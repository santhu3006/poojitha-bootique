from __future__ import annotations


def get_csrf_token(client) -> str:
    response = client.get("/api/csrf-token")
    assert response.status_code == 200
    return response.get_json()["csrfToken"]


def auth_headers(csrf_token: str) -> dict[str, str]:
    return {"x-csrf-token": csrf_token}


def register_user(client, *, full_name: str, email: str, password: str):
    csrf_token = get_csrf_token(client)
    response = client.post(
        "/api/auth/register",
        json={"fullName": full_name, "email": email, "password": password},
        headers=auth_headers(csrf_token),
    )
    return response, csrf_token


def login_user(client, *, email: str, password: str):
    csrf_token = get_csrf_token(client)
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
        headers=auth_headers(csrf_token),
    )
    return response, csrf_token


def create_order_payload(**overrides):
    payload = {
        "orderType": "boutique",
        "collectionName": "Festive Glow",
        "outfitType": "Saree",
        "designTitle": "",
        "designNotes": "",
        "sizeDetails": "M blouse size 34",
        "occasion": "Festival",
        "contactPhone": "+91 9876543210",
        "addressLine1": "12 Test Street",
        "addressLine2": "Near Sample Circle",
        "city": "Hyderabad",
        "stateName": "Telangana",
        "postalCode": "500001",
        "country": "India",
        "paymentMethod": "pay_later",
        "orderTotal": "",
    }
    payload.update(overrides)
    return payload


def test_register_login_logout_cycle(client):
    register_response, csrf_token = register_user(
        client,
        full_name="Test User",
        email="user@example.com",
        password="Strong@Test123!",
    )

    assert register_response.status_code == 201
    register_data = register_response.get_json()
    assert register_data["user"]["email"] == "user@example.com"
    assert register_data["user"]["isAdmin"] is False

    me_response = client.get("/api/auth/me")
    assert me_response.status_code == 200
    assert me_response.get_json()["user"]["email"] == "user@example.com"

    logout_response = client.post("/api/auth/logout", headers=auth_headers(csrf_token))
    assert logout_response.status_code == 200

    me_after_logout = client.get("/api/auth/me")
    assert me_after_logout.status_code == 401

    login_response, _login_csrf = login_user(
        client,
        email="user@example.com",
        password="Strong@Test123!",
    )
    assert login_response.status_code == 200
    assert login_response.get_json()["user"]["email"] == "user@example.com"


def test_state_changing_routes_require_csrf(client):
    response = client.post(
        "/api/auth/register",
        json={"fullName": "Test User", "email": "user@example.com", "password": "Strong@Test123!"},
    )

    assert response.status_code == 403
    assert response.get_json()["message"] == "Invalid CSRF token."


def test_customer_can_create_and_list_orders(client):
    register_response, csrf_token = register_user(
        client,
        full_name="Order User",
        email="orders@example.com",
        password="Strong@Test123!",
    )
    assert register_response.status_code == 201

    create_response = client.post(
        "/api/orders",
        json=create_order_payload(),
        headers=auth_headers(csrf_token),
    )

    assert create_response.status_code == 201
    create_data = create_response.get_json()
    assert create_data["paymentFlow"] == "none"
    assert create_data["notification"] == "sent"
    assert create_data["order"]["status"] == "pending"

    orders_response = client.get("/api/orders")
    assert orders_response.status_code == 200
    orders = orders_response.get_json()["orders"]
    assert len(orders) == 1
    assert orders[0]["collectionName"] == "Festive Glow"
    assert orders[0]["paymentStatus"] == "not_required"


def test_regular_user_cannot_access_admin_routes(client):
    register_response, _csrf_token = register_user(
        client,
        full_name="Regular User",
        email="regular@example.com",
        password="Strong@Test123!",
    )
    assert register_response.status_code == 201

    admin_response = client.get("/api/admin/orders")
    assert admin_response.status_code == 403
    assert admin_response.get_json()["message"] == "Admin access is required."


def test_admin_can_quote_order_and_customer_can_accept_it(client, app_server):
    customer_client = client
    customer_register, customer_csrf = register_user(
        customer_client,
        full_name="Customer User",
        email="customer@example.com",
        password="Strong@Test123!",
    )
    assert customer_register.status_code == 201

    order_response = customer_client.post(
        "/api/orders",
        json=create_order_payload(orderType="custom", designTitle="Reception Lehenga", designNotes="Pastel pink"),
        headers=auth_headers(customer_csrf),
    )
    assert order_response.status_code == 201
    order_id = order_response.get_json()["order"]["id"]

    with app_server.app.test_client() as admin_client:
        admin_register, admin_csrf = register_user(
            admin_client,
            full_name="Admin User",
            email="admin@example.com",
            password="Strong@Test123!",
        )
        assert admin_register.status_code == 201
        assert admin_register.get_json()["user"]["isAdmin"] is True

        admin_orders_response = admin_client.get("/api/admin/orders")
        assert admin_orders_response.status_code == 200
        admin_orders = admin_orders_response.get_json()["orders"]
        assert len(admin_orders) == 1
        assert admin_orders[0]["customerEmail"] == "customer@example.com"

        quotation_response = admin_client.post(
            f"/api/admin/orders/{order_id}/quotation",
            json={
                "quotedAmount": "2500",
                "quotedAdvanceAmount": "0",
                "quotedCurrency": "INR",
                "estimatedDeliveryDays": "7",
                "quotationNotes": "Includes stitching and one fitting session.",
            },
            headers=auth_headers(admin_csrf),
        )
        assert quotation_response.status_code == 200
        quotation_data = quotation_response.get_json()
        assert quotation_data["notification"] == "sent"
        assert quotation_data["order"]["status"] == "confirmed"
        assert quotation_data["order"]["quotedAmount"] == 2500.0

    customer_orders_after_quote = customer_client.get("/api/orders")
    order_after_quote = customer_orders_after_quote.get_json()["orders"][0]
    assert order_after_quote["quotedAmount"] == 2500.0
    assert order_after_quote["status"] == "confirmed"

    accept_response = customer_client.post(
        f"/api/orders/{order_id}/accept-quotation",
        json={},
        headers=auth_headers(customer_csrf),
    )
    assert accept_response.status_code == 200
    accept_data = accept_response.get_json()
    assert accept_data["paymentFlow"] == "none"
    assert accept_data["notification"] == "sent"
    assert accept_data["message"] == "Quotation accepted. Your order has been placed successfully."

    customer_orders_after_accept = customer_client.get("/api/orders")
    accepted_order = customer_orders_after_accept.get_json()["orders"][0]
    assert accepted_order["quotationAcceptedAt"] is not None
    assert accepted_order["paymentStatus"] == "not_required"
