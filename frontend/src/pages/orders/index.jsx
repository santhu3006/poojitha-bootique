import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import SiteLayout from "../../components/SiteLayout";
import StatusPill from "../../components/StatusPill";
import { useAuth } from "../../context/AuthContext";
import {
  acceptQuotation,
  createOrder,
  ensureCsrfToken,
  fetchOrders,
  getPaymentConfig,
  logout
} from "../../lib/api";
import { formatDateTime, formatMoney, formatStatus } from "../../lib/format";
import { openRazorpayCheckout } from "../../lib/razorpay";

const DEFAULT_PAYMENT_CONFIG = {
  razorpay: {
    enabled: false,
    keyId: null,
    currency: "INR",
    merchantName: "Poojitha Botique"
  }
};

const INITIAL_FORM_STATE = {
  orderType: "boutique",
  collectionName: "Bridal Edit",
  outfitType: "",
  designTitle: "",
  designNotes: "",
  sizeDetails: "",
  occasion: "",
  contactPhone: "",
  addressLine1: "",
  addressLine2: "",
  city: "",
  stateName: "",
  postalCode: "",
  country: "India",
  paymentMethod: "pay_later",
  orderTotal: ""
};

function hasQuotation(order) {
  return order.quotedAmount !== null && order.quotedAmount !== undefined;
}

function getQuotedAdvanceAmount(order) {
  if (order.quotedAdvanceAmount === null || order.quotedAdvanceAmount === undefined) {
    return 0;
  }

  return Number(order.quotedAdvanceAmount);
}

function requiresQuotedPayment(order) {
  return hasQuotation(order) && getQuotedAdvanceAmount(order) > 0;
}

function isQuoteAccepted(order) {
  return Boolean(order.quotationAcceptedAt);
}

function isQuotePaid(order) {
  return order.paymentStatus === "paid";
}

function OrderQuoteSummary({ isSubmitting, onAccept, order }) {
  if (!hasQuotation(order)) {
    return null;
  }

  const currency = order.quotedCurrency || order.currency || "INR";
  const needsPayment = requiresQuotedPayment(order);
  const canAccept = order.status !== "cancelled" && !isQuoteAccepted(order);

  let stateText = "Review the quotation and accept it to place your order.";
  let stateVariant = "info";

  if (isQuoteAccepted(order) && (isQuotePaid(order) || !needsPayment)) {
    stateText = isQuotePaid(order)
      ? `Payment received on ${formatDateTime(order.paymentVerifiedAt)}. Order placed successfully.`
      : `Quotation accepted on ${formatDateTime(order.quotationAcceptedAt)}. Order placed successfully.`;
    stateVariant = "success";
  } else if (needsPayment && order.paymentStatus === "pending") {
    stateText = "Advance payment is pending. Complete payment to place this order.";
    stateVariant = "warning";
  } else if (needsPayment) {
    stateText = "Review the quotation and pay the advance to place your order.";
  }

  const buttonText =
    needsPayment && order.paymentStatus === "pending"
      ? "Complete Payment"
      : needsPayment
        ? `Accept Quotation & Pay ${formatMoney(order.quotedAdvanceAmount, currency)}`
        : "Accept Quotation";

  return (
    <div className="quote-summary">
      <strong>Quotation Ready</strong>
      <span>Total: {formatMoney(order.quotedAmount, currency)}</span>
      <span>
        Advance:{" "}
        {needsPayment ? formatMoney(order.quotedAdvanceAmount, currency) : "Not required"}
      </span>
      <span>Delivery: {order.estimatedDeliveryDays || "Not shared"} day(s)</span>
      <span>Sent: {formatDateTime(order.quotationSentAt)}</span>
      <span>{order.quotationNotes || "No quotation notes shared."}</span>
      <span className={`quote-note is-${stateVariant}`}>{stateText}</span>
      {canAccept ? (
        <div className="quote-action-row">
          <button className="btn" type="button" disabled={isSubmitting} onClick={onAccept}>
            {isSubmitting ? "Processing..." : buttonText}
          </button>
        </div>
      ) : null}
    </div>
  );
}

function LoadingOrdersPage() {
  return (
    <SiteLayout headerAction={{ label: "Orders", to: "/orders" }}>
      <main className="orders-page">
        <section className="section auth-section">
          <div className="container auth-layout orders-layout">
            <div className="auth-card auth-shell">
              <div className="orders-card">
                <strong>Loading your orders...</strong>
                <span>Just a moment while we prepare your boutique dashboard.</span>
              </div>
            </div>
          </div>
        </section>
      </main>
    </SiteLayout>
  );
}

export default function OrdersPage() {
  const navigate = useNavigate();
  const { isLoading: authLoading, setUser, user } = useAuth();
  const [orders, setOrders] = useState([]);
  const [paymentConfig, setPaymentConfig] = useState(DEFAULT_PAYMENT_CONFIG);
  const [formValues, setFormValues] = useState(INITIAL_FORM_STATE);
  const [status, setStatus] = useState({ message: "", isError: false });
  const [isPageLoading, setIsPageLoading] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [processingQuotationId, setProcessingQuotationId] = useState(null);

  useEffect(() => {
    document.title = "Orders | Poojitha Botique";
  }, []);

  const canUseOnlinePayment = Boolean(paymentConfig?.razorpay?.enabled);
  const showOnlinePaymentFields =
    formValues.paymentMethod === "razorpay" && Boolean(canUseOnlinePayment);

  const submitLabel = useMemo(() => {
    if (!user) {
      return "Sign in to order";
    }

    if (user.isAdmin) {
      return "Admin account";
    }

    return formValues.paymentMethod === "razorpay"
      ? "Continue to Payment"
      : "Submit Order Request";
  }, [formValues.paymentMethod, user]);

  const paymentHelpText = canUseOnlinePayment
    ? `Pay securely in ${paymentConfig.razorpay.currency || "INR"} using Razorpay.`
    : "Online payment is currently unavailable. Add Razorpay keys on the server to enable it.";

  const reloadOrders = useCallback(async () => {
    const nextOrders = await fetchOrders();
    setOrders(nextOrders);
  }, []);

  useEffect(() => {
    if (!canUseOnlinePayment && formValues.paymentMethod === "razorpay") {
      setFormValues((currentValue) => ({
        ...currentValue,
        paymentMethod: "pay_later",
        orderTotal: ""
      }));
    }
  }, [canUseOnlinePayment, formValues.paymentMethod]);

  useEffect(() => {
    if (authLoading) {
      return;
    }

    if (!user) {
      navigate("/signin?reason=auth", { replace: true });
      return;
    }

    if (user.isAdmin) {
      navigate("/admin", { replace: true });
      return;
    }

    let isActive = true;

    const loadPage = async () => {
      setIsPageLoading(true);

      try {
        await ensureCsrfToken();
        const nextPaymentConfig = await getPaymentConfig();
        const nextOrders = await fetchOrders();

        if (!isActive) {
          return;
        }

        setPaymentConfig(nextPaymentConfig || DEFAULT_PAYMENT_CONFIG);
        setOrders(nextOrders);
      } catch (error) {
        if (!isActive) {
          return;
        }

        if (error.status === 401) {
          setUser(null);
          navigate("/signin?reason=auth", { replace: true });
          return;
        }

        setStatus({ message: error.message, isError: true });
      } finally {
        if (isActive) {
          setIsPageLoading(false);
        }
      }
    };

    loadPage();

    return () => {
      isActive = false;
    };
  }, [authLoading, navigate, setUser, user]);

  const handleFieldChange = (event) => {
    const { name, value } = event.target;

    setFormValues((currentValue) => ({
      ...currentValue,
      [name]: value
    }));

    if (status.message) {
      setStatus({ message: "", isError: false });
    }
  };

  const handleLogout = async () => {
    try {
      await logout();
      setUser(null);
      navigate("/signin?logged_out=1", { replace: true });
    } catch (error) {
      setStatus({ message: error.message, isError: true });
    }
  };

  const handleSubmit = async (event) => {
    event.preventDefault();

    if (!user) {
      setStatus({ message: "Please sign in before placing an order.", isError: true });
      return;
    }

    setIsSubmitting(true);
    setStatus({ message: "", isError: false });

    const payload = {
      orderType: formValues.orderType,
      collectionName: formValues.collectionName.trim(),
      outfitType: formValues.outfitType.trim(),
      designTitle: formValues.designTitle.trim(),
      designNotes: formValues.designNotes.trim(),
      sizeDetails: formValues.sizeDetails.trim(),
      occasion: formValues.occasion.trim(),
      contactPhone: formValues.contactPhone.trim(),
      addressLine1: formValues.addressLine1.trim(),
      addressLine2: formValues.addressLine2.trim(),
      city: formValues.city.trim(),
      stateName: formValues.stateName.trim(),
      postalCode: formValues.postalCode.trim(),
      country: formValues.country.trim(),
      paymentMethod: formValues.paymentMethod,
      orderTotal: formValues.orderTotal.trim()
    };

    try {
      const result = await createOrder(payload);

      if (result.paymentFlow === "razorpay") {
        const verification = await openRazorpayCheckout({
          checkout: result.checkout,
          orderId: result.order.id
        });

        setStatus({
          message: verification.message || "Payment verified and order submitted successfully.",
          isError: false
        });
      } else {
        setStatus({
          message: result.message || "Order request submitted.",
          isError: false
        });
      }

      setFormValues(INITIAL_FORM_STATE);
      await reloadOrders();
    } catch (error) {
      setStatus({ message: error.message, isError: true });

      try {
        await reloadOrders();
      } catch {
        return;
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleAcceptQuotation = async (orderId) => {
    setProcessingQuotationId(orderId);
    setStatus({ message: "", isError: false });

    try {
      const result = await acceptQuotation(orderId);

      if (result.paymentFlow === "razorpay") {
        const verification = await openRazorpayCheckout({
          checkout: result.checkout,
          orderId: result.order.id,
          dismissMessage: "Payment window closed. Your quotation is still waiting for payment."
        });

        setStatus({
          message: verification.message || "Payment received. Your order has been placed successfully.",
          isError: false
        });
      } else {
        setStatus({
          message: result.message || "Quotation accepted successfully.",
          isError: false
        });
      }

      await reloadOrders();
    } catch (error) {
      setStatus({ message: error.message, isError: true });

      try {
        await reloadOrders();
      } catch {
        return;
      }
    } finally {
      setProcessingQuotationId(null);
    }
  };

  const statusClassName = status.isError ? "form-status is-error" : "form-status";

  if (authLoading || isPageLoading) {
    return <LoadingOrdersPage />;
  }

  return (
    <SiteLayout headerAction={{ label: "Orders", to: "/orders" }}>
      <main className="orders-page">
        <section className="section auth-section">
          <div className="container auth-layout orders-layout">
            <div className="auth-card auth-shell">
              <div className="section-heading compact-heading">
                <p className="eyebrow">Orders page</p>
                <h1>Your boutique orders in one place.</h1>
                <p className="section-text">
                  Place a new order from Poojitha Botique, request your own custom design, and
                  review recent order requests after sign in.
                </p>
              </div>

              <section className="orders-shell">
                <div className="account-summary">
                  <strong>{user?.fullName}</strong>
                  <span>{user?.email}</span>
                  {user?.isAdmin ? (
                    <a className="btn btn-outline admin-link" href="/admin">
                      Manage Orders
                    </a>
                  ) : null}
                  <button className="btn btn-secondary" type="button" onClick={handleLogout}>
                    Sign Out
                  </button>
                </div>

                <section>
                  <div>
                    <p className="eyebrow">New order</p>
                    <h2 className="auth-side-title">Place your request after sign-in.</h2>
                  </div>

                  <form className="order-form" onSubmit={handleSubmit} noValidate>
                    <fieldset className="choice-group">
                      <legend>What would you like to order?</legend>

                      <label className="choice-card">
                        <input
                          type="radio"
                          name="orderType"
                          value="boutique"
                          checked={formValues.orderType === "boutique"}
                          onChange={handleFieldChange}
                        />
                        <span>
                          <strong>Design by Poojitha Botique</strong>
                          <small>Choose from our in-house boutique collections</small>
                        </span>
                      </label>

                      <label className="choice-card">
                        <input
                          type="radio"
                          name="orderType"
                          value="custom"
                          checked={formValues.orderType === "custom"}
                          onChange={handleFieldChange}
                        />
                        <span>
                          <strong>I want my own design</strong>
                          <small>Share your idea and we will tailor it for you</small>
                        </span>
                      </label>
                    </fieldset>

                    <div className={formValues.orderType === "boutique" ? "order-panel" : "order-panel is-hidden"}>
                      <label>
                        Select Collection
                        <select
                          name="collectionName"
                          value={formValues.collectionName}
                          onChange={handleFieldChange}
                        >
                          <option value="Bridal Edit">Bridal Edit</option>
                          <option value="Festive Glow">Festive Glow</option>
                          <option value="Daily Grace">Daily Grace</option>
                        </select>
                      </label>

                      <label>
                        Preferred Outfit Type
                        <input
                          type="text"
                          name="outfitType"
                          value={formValues.outfitType}
                          onChange={handleFieldChange}
                          placeholder="Saree, lehenga, gown, kurti set..."
                        />
                      </label>
                    </div>

                    <div className={formValues.orderType === "custom" ? "order-panel" : "order-panel is-hidden"}>
                      <label>
                        Design Title
                        <input
                          type="text"
                          name="designTitle"
                          value={formValues.designTitle}
                          onChange={handleFieldChange}
                          placeholder="Example: Pastel reception lehenga"
                        />
                      </label>

                      <label>
                        Design Details
                        <textarea
                          name="designNotes"
                          rows="4"
                          value={formValues.designNotes}
                          onChange={handleFieldChange}
                          placeholder="Share fabric, colors, sleeve style, neckline, embroidery, or inspiration details..."
                        ></textarea>
                      </label>
                    </div>

                    <label>
                      Size / Measurements
                      <input
                        type="text"
                        name="sizeDetails"
                        value={formValues.sizeDetails}
                        onChange={handleFieldChange}
                        placeholder="Example: M, blouse size 34, or custom measurements"
                        required
                      />
                    </label>

                    <label>
                      Occasion
                      <input
                        type="text"
                        name="occasion"
                        value={formValues.occasion}
                        onChange={handleFieldChange}
                        placeholder="Wedding, festival, engagement, casual wear..."
                      />
                    </label>

                    <label>
                      Contact Phone
                      <input
                        type="tel"
                        name="contactPhone"
                        value={formValues.contactPhone}
                        onChange={handleFieldChange}
                        placeholder="+91 98765 43210"
                      />
                    </label>

                    <div className="order-section-heading">
                      <p className="eyebrow">Address</p>
                      <h3>Where should we deliver or reach you?</h3>
                    </div>

                    <label>
                      Address Line 1
                      <input
                        type="text"
                        name="addressLine1"
                        value={formValues.addressLine1}
                        onChange={handleFieldChange}
                        placeholder="House number, street, area"
                        required
                      />
                    </label>

                    <label>
                      Address Line 2
                      <input
                        type="text"
                        name="addressLine2"
                        value={formValues.addressLine2}
                        onChange={handleFieldChange}
                        placeholder="Apartment, landmark, or optional details"
                      />
                    </label>

                    <div className="form-grid-two">
                      <label>
                        City
                        <input
                          type="text"
                          name="city"
                          value={formValues.city}
                          onChange={handleFieldChange}
                          placeholder="City"
                          required
                        />
                      </label>

                      <label>
                        State
                        <input
                          type="text"
                          name="stateName"
                          value={formValues.stateName}
                          onChange={handleFieldChange}
                          placeholder="State"
                          required
                        />
                      </label>
                    </div>

                    <div className="form-grid-two">
                      <label>
                        Postal Code
                        <input
                          type="text"
                          name="postalCode"
                          value={formValues.postalCode}
                          onChange={handleFieldChange}
                          placeholder="Postal / PIN code"
                          required
                        />
                      </label>

                      <label>
                        Country
                        <input
                          type="text"
                          name="country"
                          value={formValues.country}
                          onChange={handleFieldChange}
                          placeholder="Country"
                          required
                        />
                      </label>
                    </div>

                    <div className="order-section-heading">
                      <p className="eyebrow">Payment</p>
                      <h3>Choose how you want to proceed.</h3>
                    </div>

                    <fieldset className="choice-group">
                      <legend>Select payment method</legend>

                      <label className="choice-card">
                        <input
                          type="radio"
                          name="paymentMethod"
                          value="pay_later"
                          checked={formValues.paymentMethod === "pay_later"}
                          onChange={handleFieldChange}
                        />
                        <span>
                          <strong>Pay later</strong>
                          <small>Submit the request now and confirm pricing later</small>
                        </span>
                      </label>

                      <label className={`choice-card ${canUseOnlinePayment ? "" : "is-disabled"}`}>
                        <input
                          type="radio"
                          name="paymentMethod"
                          value="razorpay"
                          checked={formValues.paymentMethod === "razorpay"}
                          onChange={handleFieldChange}
                          disabled={!canUseOnlinePayment}
                        />
                        <span>
                          <strong>Pay online with Razorpay</strong>
                          <small>Accept UPI, cards, netbanking, and wallets</small>
                        </span>
                      </label>
                    </fieldset>

                    <div className={showOnlinePaymentFields ? "payment-panel" : "payment-panel is-hidden"}>
                      <label>
                        Advance Amount (₹)
                        <input
                          type="number"
                          name="orderTotal"
                          min="1"
                          step="0.01"
                          value={formValues.orderTotal}
                          onChange={handleFieldChange}
                          placeholder="Enter the advance amount to pay now"
                          required={showOnlinePaymentFields}
                        />
                      </label>
                      <p className="payment-help">{paymentHelpText}</p>
                    </div>

                    <button className="btn" type="submit" disabled={isSubmitting}>
                      {isSubmitting ? "Submitting..." : submitLabel}
                    </button>
                    <p className={statusClassName} aria-live="polite">
                      {status.message}
                    </p>
                  </form>
                </section>

                <div className="orders-card">
                  <div className="orders-heading">
                    <strong>Your recent orders</strong>
                    <span>Visible after you sign in</span>
                  </div>

                  {orders.length === 0 ? (
                    <div className="orders-empty">No orders yet. Submit your first request.</div>
                  ) : (
                    <ul className="orders-list">
                      {orders.map((order) => {
                        const showQuotedPaymentState = requiresQuotedPayment(order);
                        const paymentState = showQuotedPaymentState
                          ? order.paymentStatus === "paid"
                            ? "paid"
                            : "pending"
                          : order.paymentStatus || "not_required";

                        return (
                          <li key={order.id}>
                            <strong>
                              {order.orderType === "custom"
                                ? order.designTitle || "Custom Design"
                                : `${order.collectionName || "Boutique Collection"}${
                                    order.outfitType ? ` - ${order.outfitType}` : ""
                                  }`}
                            </strong>
                            <span>
                              {order.occasion || "General occasion"} • {order.sizeDetails}
                            </span>
                            <span>
                              {order.addressLine1 || "Address pending"} •{" "}
                              {[order.city, order.postalCode].filter(Boolean).join(" ")}
                            </span>
                            <div className="orders-tag-row">
                              <StatusPill
                                label={formatStatus(order.status)}
                                variant={String(order.status || "pending")}
                              />
                              <StatusPill
                                label={
                                  showQuotedPaymentState
                                    ? `Payment: ${formatStatus(paymentState)}`
                                    : order.paymentMethod === "razorpay"
                                      ? `Payment: ${formatStatus(order.paymentStatus || "pending")}`
                                      : "Payment: Pay Later"
                                }
                                variant={`payment-${paymentState}`}
                              />
                            </div>
                            <OrderQuoteSummary
                              order={order}
                              isSubmitting={processingQuotationId === order.id}
                              onAccept={() => handleAcceptQuotation(order.id)}
                            />
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              </section>
            </div>
          </div>
        </section>
      </main>
    </SiteLayout>
  );
}
