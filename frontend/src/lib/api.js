const AUTH_SERVICE_ERROR =
  "Secure account service is offline. Start the Python/MySQL backend and try again.";
const WRONG_SERVER_ERROR =
  "Secure account service is not running on this site. Open the app through the Python backend.";
const CSRF_COOKIE_ENDPOINT = "/api/csrf-token";

let csrfToken = "";

function createError(message, status = 0) {
  const error = new Error(message);
  error.status = status;
  return error;
}

export async function ensureCsrfToken() {
  if (csrfToken) {
    return csrfToken;
  }

  let response;

  try {
    response = await fetch(CSRF_COOKIE_ENDPOINT, {
      credentials: "same-origin"
    });
  } catch {
    throw createError(AUTH_SERVICE_ERROR);
  }

  if (!response.ok) {
    if (response.status === 404) {
      throw createError(WRONG_SERVER_ERROR, response.status);
    }

    throw createError("Could not prepare secure session token.", response.status);
  }

  const data = await response.json();
  csrfToken = data.csrfToken;
  return csrfToken;
}

async function apiFetch(url, options = {}) {
  const requestOptions = {
    credentials: "same-origin",
    ...options,
    headers: {
      ...(options.headers || {})
    }
  };

  if (options.body && !requestOptions.headers["Content-Type"]) {
    requestOptions.headers["Content-Type"] = "application/json";
  }

  const method = (requestOptions.method || "GET").toUpperCase();

  if (method !== "GET") {
    requestOptions.headers["x-csrf-token"] = await ensureCsrfToken();
  }

  let response;

  try {
    response = await fetch(url, requestOptions);
  } catch {
    throw createError(AUTH_SERVICE_ERROR);
  }

  const isJson = response.headers.get("content-type")?.includes("application/json");
  const data = isJson ? await response.json() : null;

  if (!response.ok) {
    if (response.status === 404 && url.startsWith("/api/")) {
      throw createError(WRONG_SERVER_ERROR, response.status);
    }

    throw createError(data?.message || "Request failed.", response.status);
  }

  return data;
}

export async function getCurrentUser() {
  const data = await apiFetch("/api/auth/me");
  return data.user;
}

export async function getPaymentConfig() {
  const data = await apiFetch("/api/payments/config");
  return data.payment || {};
}

export function register(payload) {
  return apiFetch("/api/auth/register", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function login(payload) {
  return apiFetch("/api/auth/login", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function logout() {
  return apiFetch("/api/auth/logout", {
    method: "POST"
  });
}

export async function fetchOrders() {
  const data = await apiFetch("/api/orders");
  return data.orders || [];
}

export async function fetchAdminOrders() {
  const data = await apiFetch("/api/admin/orders");
  return data.orders || [];
}

export function createOrder(payload) {
  return apiFetch("/api/orders", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function acceptQuotation(orderId) {
  return apiFetch(`/api/orders/${orderId}/accept-quotation`, {
    method: "POST",
    body: JSON.stringify({})
  });
}

export function verifyRazorpayPayment(payload) {
  return apiFetch("/api/payments/razorpay/verify", {
    method: "POST",
    body: JSON.stringify(payload)
  });
}

export function updateOrderStatus(orderId, status) {
  return apiFetch(`/api/admin/orders/${orderId}/status`, {
    method: "PATCH",
    body: JSON.stringify({ status })
  });
}

export function approveOrderQuotation(orderId, payload) {
  return apiFetch(`/api/admin/orders/${orderId}/quotation`, {
    method: "POST",
    body: JSON.stringify(payload)
  });
}
