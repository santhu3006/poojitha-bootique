export function formatStatus(status) {
  return String(status || "pending")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

export function formatMoney(amount, currency = "INR") {
  if (amount === null || amount === undefined || amount === "") {
    return "Not set";
  }

  return `${currency} ${Number(amount).toFixed(2)}`;
}

export function formatDateTime(value) {
  if (!value) {
    return "Just now";
  }

  return new Intl.DateTimeFormat("en-IN", {
    dateStyle: "medium",
    timeStyle: "short"
  }).format(new Date(value));
}

export function isSameLocalDay(value, referenceDate = new Date()) {
  if (!value) {
    return false;
  }

  const date = new Date(value);

  return (
    date.getFullYear() === referenceDate.getFullYear() &&
    date.getMonth() === referenceDate.getMonth() &&
    date.getDate() === referenceDate.getDate()
  );
}

export function formatOrderType(orderType) {
  return orderType === "custom" ? "Custom Design" : "Boutique Design";
}

export function formatPaymentMethod(paymentMethod) {
  return paymentMethod === "razorpay" ? "Razorpay" : "Pay Later";
}

export function buildAddress(order) {
  return [
    order.addressLine1,
    order.addressLine2,
    order.city,
    order.stateName,
    order.postalCode,
    order.country
  ]
    .filter(Boolean)
    .join(", ");
}

export function getOrderTitle(order) {
  if (order.orderType === "custom") {
    return order.designTitle || "Custom design request";
  }

  return `${order.collectionName || "Boutique collection"}${
    order.outfitType ? ` - ${order.outfitType}` : ""
  }`;
}
