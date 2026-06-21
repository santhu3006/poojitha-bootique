import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import SiteLayout from "../../components/SiteLayout";
import StatusPill from "../../components/StatusPill";
import { useAuth } from "../../context/AuthContext";
import {
  approveOrderQuotation,
  ensureCsrfToken,
  fetchAdminOrders,
  logout,
  updateOrderStatus
} from "../../lib/api";
import {
  buildAddress,
  formatDateTime,
  formatMoney,
  formatOrderType,
  formatPaymentMethod,
  formatStatus,
  getOrderTitle,
  isSameLocalDay
} from "../../lib/format";

const STATUS_BREAKDOWN = [
  { key: "pending", label: "Pending" },
  { key: "reviewing", label: "Reviewing" },
  { key: "confirmed", label: "Confirmed" },
  { key: "completed", label: "Completed" },
  { key: "cancelled", label: "Cancelled" }
];

function getPendingCount(orders) {
  return orders.filter((order) => ["pending", "reviewing"].includes(order.status)).length;
}

function getApprovedCount(orders) {
  return orders.filter((order) => ["confirmed", "completed"].includes(order.status)).length;
}

function getResolvedCount(orders) {
  return orders.filter((order) => ["confirmed", "completed", "cancelled"].includes(order.status))
    .length;
}

function DetailPair({ label, value }) {
  return (
    <div className="detail-pair">
      <strong>{label}</strong>
      <span>{value || "Not provided"}</span>
    </div>
  );
}

function QuotationSummary({ order }) {
  if (order.quotedAmount === null || order.quotedAmount === undefined) {
    return null;
  }

  const currency = order.quotedCurrency || order.currency || "INR";
  const quotedAdvance =
    order.quotedAdvanceAmount !== null && order.quotedAdvanceAmount !== undefined
      ? formatMoney(order.quotedAdvanceAmount, currency)
      : "Not required";

  return (
    <div className="quote-summary">
      <strong>Quotation Sent</strong>
      <span>Total: {formatMoney(order.quotedAmount, currency)}</span>
      <span>Advance: {quotedAdvance}</span>
      <span>Delivery: {order.estimatedDeliveryDays || "Not shared"} day(s)</span>
      <span>{order.quotationNotes || "No quotation notes shared."}</span>
      <span>
        {order.quotationAcceptedAt
          ? `Customer confirmed: ${formatDateTime(order.quotationAcceptedAt)}`
          : "Customer confirmation is still pending."}
      </span>
      <span>
        {order.paymentStatus === "paid"
          ? `Payment received: ${formatDateTime(order.paymentVerifiedAt)}`
          : order.quotedAdvanceAmount !== null &&
              order.quotedAdvanceAmount !== undefined &&
              Number(order.quotedAdvanceAmount) > 0
            ? "Waiting for customer advance payment."
            : "No advance payment required."}
      </span>
    </div>
  );
}

function LoadingAdminPage() {
  return (
    <SiteLayout headerAction={{ label: "Dashboard", to: "/admin" }} showWebsiteLink>
      <main className="orders-page">
        <section className="section auth-section">
          <div className="container auth-layout admin-layout">
            <div className="auth-card auth-shell">
              <div className="orders-card">
                <strong>Loading the admin dashboard...</strong>
                <span>We’re pulling in the latest boutique orders for you.</span>
              </div>
            </div>
          </div>
        </section>
      </main>
    </SiteLayout>
  );
}

export default function AdminPage() {
  const navigate = useNavigate();
  const { isLoading: authLoading, setUser, user } = useAuth();
  const [allOrders, setAllOrders] = useState([]);
  const [activeFilter, setActiveFilter] = useState("all");
  const [status, setStatus] = useState({ message: "", isError: false });
  const [isPageLoading, setIsPageLoading] = useState(true);
  const [submittingQuoteId, setSubmittingQuoteId] = useState(null);
  const [updatingStatusId, setUpdatingStatusId] = useState(null);

  useEffect(() => {
    document.title = "Admin Dashboard | Poojitha Botique";
  }, []);

  const filteredOrders = useMemo(() => {
    switch (activeFilter) {
      case "pending":
        return allOrders.filter((order) => ["pending", "reviewing"].includes(order.status));
      case "approved":
        return allOrders.filter((order) => ["confirmed", "completed"].includes(order.status));
      case "rejected":
        return allOrders.filter((order) => order.status === "cancelled");
      case "custom":
        return allOrders.filter((order) => order.orderType === "custom");
      default:
        return allOrders;
    }
  }, [activeFilter, allOrders]);

  const dashboardStats = useMemo(
    () => ({
      pendingCount: getPendingCount(allOrders),
      approvedCount: getApprovedCount(allOrders),
      resolvedCount: getResolvedCount(allOrders),
      customCount: allOrders.filter((order) => order.orderType === "custom").length,
      todayCount: allOrders.filter((order) => isSameLocalDay(order.createdAt)).length
    }),
    [allOrders]
  );

  const latestOrder = allOrders[0] || null;
  const ordersToolbarCopy =
    activeFilter === "all"
      ? `Showing all ${allOrders.length} orders`
      : `Showing ${filteredOrders.length} ${activeFilter} order${
          filteredOrders.length === 1 ? "" : "s"
        }`;

  const loadOrders = useCallback(
    async (successMessage = "") => {
      const orders = await fetchAdminOrders();
      setAllOrders(orders);

      if (successMessage) {
        setStatus({ message: successMessage, isError: false });
      }
    },
    []
  );

  useEffect(() => {
    if (authLoading) {
      return;
    }

    if (!user) {
      navigate("/signin?reason=auth", { replace: true });
      return;
    }

    if (!user.isAdmin) {
      navigate("/orders", { replace: true });
      return;
    }

    let isActive = true;

    const bootstrap = async () => {
      setIsPageLoading(true);

      try {
        await ensureCsrfToken();
        const orders = await fetchAdminOrders();

        if (isActive) {
          setAllOrders(orders);
        }
      } catch (error) {
        if (!isActive) {
          return;
        }

        if (error.status === 401) {
          setUser(null);
          navigate("/signin?reason=auth", { replace: true });
          return;
        }

        if (error.status === 403) {
          navigate("/orders", { replace: true });
          return;
        }

        setStatus({ message: error.message, isError: true });
      } finally {
        if (isActive) {
          setIsPageLoading(false);
        }
      }
    };

    bootstrap();

    return () => {
      isActive = false;
    };
  }, [authLoading, navigate, setUser, user]);

  const handleLogout = async () => {
    try {
      await logout();
      setUser(null);
      navigate("/signin?logged_out=1", { replace: true });
    } catch (error) {
      setStatus({ message: error.message, isError: true });
    }
  };

  const handleRefresh = async () => {
    setStatus({ message: "", isError: false });

    try {
      await loadOrders("Dashboard refreshed.");
    } catch (error) {
      setStatus({ message: error.message, isError: true });
    }
  };

  const handleStatusUpdate = async (orderId, nextStatus) => {
    setUpdatingStatusId(orderId);
    setStatus({ message: "", isError: false });

    try {
      const result = await updateOrderStatus(orderId, nextStatus);
      await loadOrders(result.message || "Order updated successfully.");
    } catch (error) {
      setStatus({ message: error.message, isError: true });
    } finally {
      setUpdatingStatusId(null);
    }
  };

  const handleQuotationSubmit = async (event, orderId) => {
    event.preventDefault();
    setSubmittingQuoteId(orderId);
    setStatus({ message: "", isError: false });

    const formData = new FormData(event.currentTarget);
    const payload = {
      quotedAmount: String(formData.get("quoted_amount") || "").trim(),
      quotedAdvanceAmount: String(formData.get("quoted_advance_amount") || "").trim(),
      quotedCurrency: String(formData.get("quoted_currency") || "").trim(),
      estimatedDeliveryDays: String(formData.get("estimated_delivery_days") || "").trim(),
      quotationNotes: String(formData.get("quotation_notes") || "").trim()
    };

    try {
      const result = await approveOrderQuotation(orderId, payload);
      await loadOrders(result.message || "Quotation sent successfully.");
    } catch (error) {
      setStatus({ message: error.message, isError: true });
    } finally {
      setSubmittingQuoteId(null);
    }
  };

  const statusClassName = status.isError ? "form-status is-error" : "form-status";

  if (authLoading || isPageLoading) {
    return <LoadingAdminPage />;
  }

  return (
    <SiteLayout headerAction={{ label: "Dashboard", to: "/admin" }} showWebsiteLink>
      <main className="orders-page">
        <section className="section auth-section">
          <div className="container auth-layout admin-layout">
            <div className="auth-card auth-shell">
              <div className="section-heading compact-heading">
                <p className="eyebrow">Admin dashboard</p>
                <h1>Track orders, approvals, and boutique activity.</h1>
                <p className="section-text">
                  Review incoming requests, see what needs attention first, and manage every
                  customer order from one place.
                </p>
              </div>

              <section className="orders-shell">
                <div className="account-summary">
                  <strong>{user?.fullName}</strong>
                  <span>{user?.email}</span>
                  <div className="account-actions">
                    <a className="btn btn-outline" href="/">
                      View Website
                    </a>
                    <button className="btn btn-outline" type="button" onClick={handleRefresh}>
                      Refresh
                    </button>
                    <button className="btn btn-secondary" type="button" onClick={handleLogout}>
                      Sign Out
                    </button>
                  </div>
                </div>

                <div className="dashboard-grid">
                  <article className="dashboard-card dashboard-highlight">
                    <p className="eyebrow">Today at a glance</p>
                    <h2>Keep your tailoring queue moving smoothly.</h2>
                    <p className="dashboard-meta">
                      Watch pending approvals, recent requests, and custom-design demand without
                      leaving the dashboard.
                    </p>
                    <div className="dashboard-inline-meta">
                      <div>
                        <strong>{dashboardStats.pendingCount}</strong>
                        <span>Need action</span>
                      </div>
                      <div>
                        <strong>{dashboardStats.resolvedCount}</strong>
                        <span>Resolved</span>
                      </div>
                      <div>
                        <strong>
                          {new Intl.DateTimeFormat("en-IN", {
                            timeStyle: "short"
                          }).format(new Date())}
                        </strong>
                        <span>Last refresh</span>
                      </div>
                    </div>
                  </article>

                  <article className="dashboard-card">
                    <div className="dashboard-card-heading">
                      <strong>Latest request</strong>
                      <span>Newest order in your queue</span>
                    </div>
                    {!latestOrder ? (
                      <div className="orders-empty">No customer orders yet.</div>
                    ) : (
                      <div className="latest-order-preview">
                        <div className="latest-order-heading">
                          <strong>{getOrderTitle(latestOrder)}</strong>
                          <span>
                            {latestOrder.customerName} • {latestOrder.customerEmail} •{" "}
                            {formatDateTime(latestOrder.createdAt)}
                          </span>
                        </div>
                        <div className="latest-order-tags">
                          <StatusPill
                            label={formatStatus(latestOrder.status)}
                            variant={String(latestOrder.status || "pending")}
                          />
                          <StatusPill
                            label={formatOrderType(latestOrder.orderType)}
                            variant={String(latestOrder.orderType || "boutique")}
                          />
                        </div>
                        <p className="dashboard-meta">
                          {latestOrder.quotationNotes ||
                            latestOrder.designNotes ||
                            `${formatPaymentMethod(latestOrder.paymentMethod)} • ${formatMoney(
                              latestOrder.orderTotal,
                              latestOrder.currency || "INR"
                            )} • ${buildAddress(latestOrder) || "No address shared"}`}
                        </p>
                      </div>
                    )}
                  </article>
                </div>

                <section className="stat-grid" aria-label="Order overview">
                  <article className="dashboard-card stat-card">
                    <span className="metric-label">Total Orders</span>
                    <strong className="metric-value">{allOrders.length}</strong>
                    <span className="metric-caption">All customer requests</span>
                  </article>

                  <article className="dashboard-card stat-card">
                    <span className="metric-label">Pending</span>
                    <strong className="metric-value">{dashboardStats.pendingCount}</strong>
                    <span className="metric-caption">Waiting for your action</span>
                  </article>

                  <article className="dashboard-card stat-card">
                    <span className="metric-label">Approved</span>
                    <strong className="metric-value">{dashboardStats.approvedCount}</strong>
                    <span className="metric-caption">Confirmed or completed</span>
                  </article>

                  <article className="dashboard-card stat-card">
                    <span className="metric-label">Custom Designs</span>
                    <strong className="metric-value">{dashboardStats.customCount}</strong>
                    <span className="metric-caption">Personalized requests</span>
                  </article>

                  <article className="dashboard-card stat-card">
                    <span className="metric-label">Today</span>
                    <strong className="metric-value">{dashboardStats.todayCount}</strong>
                    <span className="metric-caption">Orders received today</span>
                  </article>
                </section>

                <div className="dashboard-grid dashboard-secondary-grid">
                  <article className="dashboard-card">
                    <div className="dashboard-card-heading">
                      <strong>Status breakdown</strong>
                      <span>How orders are distributed right now</span>
                    </div>
                    <div className="status-breakdown-list">
                      {STATUS_BREAKDOWN.map((entry) => {
                        const count = allOrders.filter((order) => order.status === entry.key).length;
                        const width = allOrders.length === 0 ? 0 : (count / allOrders.length) * 100;

                        return (
                          <div className="status-breakdown-row" key={entry.key}>
                            <div className="status-breakdown-head">
                              <strong>{entry.label}</strong>
                              <span>{count} orders</span>
                            </div>
                            <div className="status-track">
                              <div
                                className={`status-fill is-${entry.key}`}
                                style={{ width: `${width}%` }}
                              ></div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </article>

                  <article className="dashboard-card">
                    <div className="dashboard-card-heading">
                      <strong>Quick filters</strong>
                      <span>Focus on the orders you want to review</span>
                    </div>
                    <div className="filter-bar">
                      {[
                        { key: "all", label: "All Orders" },
                        { key: "pending", label: "Pending" },
                        { key: "approved", label: "Approved" },
                        { key: "rejected", label: "Rejected" },
                        { key: "custom", label: "Custom" }
                      ].map((filter) => (
                        <button
                          key={filter.key}
                          className={`filter-button ${activeFilter === filter.key ? "is-active" : ""}`}
                          type="button"
                          aria-pressed={activeFilter === filter.key}
                          onClick={() => setActiveFilter(filter.key)}
                        >
                          {filter.label}
                        </button>
                      ))}
                    </div>
                  </article>
                </div>

                <div className="orders-card">
                  <div className="orders-toolbar">
                    <div className="orders-heading">
                      <strong>Order management</strong>
                      <span>{ordersToolbarCopy}</span>
                    </div>
                  </div>
                  <p className={statusClassName} aria-live="polite">
                    {status.message}
                  </p>
                  {filteredOrders.length === 0 ? (
                    <div className="orders-empty">
                      {activeFilter === "all"
                        ? "No customer orders yet."
                        : "No customer orders match this filter."}
                    </div>
                  ) : (
                    <ul className="admin-orders-list">
                      {filteredOrders.map((order) => {
                        const quoteAmountValue =
                          order.quotedAmount !== null && order.quotedAmount !== undefined
                            ? Number(order.quotedAmount).toFixed(2)
                            : order.orderTotal
                              ? Number(order.orderTotal).toFixed(2)
                              : "";
                        const advanceAmountValue =
                          order.quotedAdvanceAmount !== null &&
                          order.quotedAdvanceAmount !== undefined
                            ? Number(order.quotedAdvanceAmount).toFixed(2)
                            : "";

                        return (
                          <li className="admin-order-card" key={order.id}>
                            <div className="admin-order-header">
                              <div className="admin-order-title">
                                <strong>{getOrderTitle(order)}</strong>
                                <span>
                                  {order.customerName} • {order.customerEmail} •{" "}
                                  {formatDateTime(order.createdAt)}
                                </span>
                              </div>
                              <StatusPill
                                label={formatStatus(order.status)}
                                variant={String(order.status || "pending")}
                              />
                            </div>

                            <div className="admin-order-details">
                              <DetailPair label="Order Type" value={formatOrderType(order.orderType)} />
                              <DetailPair label="Outfit Type" value={order.outfitType} />
                              <DetailPair label="Collection" value={order.collectionName} />
                              <DetailPair label="Occasion" value={order.occasion} />
                              <DetailPair label="Phone" value={order.contactPhone} />
                              <DetailPair
                                label="Payment Method"
                                value={formatPaymentMethod(order.paymentMethod)}
                              />
                              <DetailPair
                                label="Payment Status"
                                value={formatStatus(order.paymentStatus || "not_required")}
                              />
                              <DetailPair
                                label="Requested Amount"
                                value={formatMoney(order.orderTotal, order.currency || "INR")}
                              />
                              <DetailPair label="Address" value={buildAddress(order)} />
                              <DetailPair label="Measurements" value={order.sizeDetails} />
                              <DetailPair label="Design Notes" value={order.designNotes} />
                            </div>

                            <QuotationSummary order={order} />

                            {["pending", "reviewing"].includes(order.status) ? (
                              <form
                                className="admin-quote-form"
                                onSubmit={(event) => handleQuotationSubmit(event, order.id)}
                              >
                                <div className="quote-form-heading">
                                  <strong>Send quotation to customer</strong>
                                  <span>This approval email will also update the customer account.</span>
                                </div>

                                <div className="form-grid-two">
                                  <label>
                                    Quote Amount
                                    <input
                                      type="number"
                                      name="quoted_amount"
                                      min="1"
                                      step="0.01"
                                      defaultValue={quoteAmountValue}
                                      required
                                    />
                                  </label>
                                  <label>
                                    Advance Amount
                                    <input
                                      type="number"
                                      name="quoted_advance_amount"
                                      min="0"
                                      step="0.01"
                                      defaultValue={advanceAmountValue}
                                    />
                                  </label>
                                </div>

                                <div className="form-grid-two">
                                  <label>
                                    Currency
                                    <input
                                      type="text"
                                      name="quoted_currency"
                                      defaultValue={order.quotedCurrency || order.currency || "INR"}
                                      maxLength="3"
                                      required
                                    />
                                  </label>
                                  <label>
                                    Delivery Days
                                    <input
                                      type="number"
                                      name="estimated_delivery_days"
                                      min="1"
                                      max="365"
                                      defaultValue={order.estimatedDeliveryDays || 10}
                                      required
                                    />
                                  </label>
                                </div>

                                <label>
                                  Quotation Notes
                                  <textarea
                                    name="quotation_notes"
                                    rows="3"
                                    defaultValue={
                                      order.quotationNotes ||
                                      "Pricing includes stitching, finishing, and one fitting session."
                                    }
                                    placeholder="Add pricing notes, fitting details, pickup or delivery instructions..."
                                  ></textarea>
                                </label>

                                <div className="admin-order-actions">
                                  <button
                                    className="btn"
                                    type="submit"
                                    disabled={submittingQuoteId === order.id}
                                  >
                                    {submittingQuoteId === order.id
                                      ? "Sending..."
                                      : "Approve & Send Quote"}
                                  </button>
                                  <button
                                    className="btn btn-outline"
                                    type="button"
                                    disabled={updatingStatusId === order.id}
                                    onClick={() => handleStatusUpdate(order.id, "cancelled")}
                                  >
                                    {updatingStatusId === order.id ? "Updating..." : "Reject"}
                                  </button>
                                </div>
                              </form>
                            ) : ["confirmed", "completed"].includes(order.status) ? (
                              <div className="admin-order-actions">
                                <button className="btn" type="button" disabled>
                                  Approved
                                </button>
                              </div>
                            ) : order.status === "cancelled" ? (
                              <div className="admin-order-actions">
                                <button className="btn btn-outline" type="button" disabled>
                                  Rejected
                                </button>
                              </div>
                            ) : null}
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
