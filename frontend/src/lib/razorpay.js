import { verifyRazorpayPayment } from "./api";

let razorpayScriptPromise = null;

export function loadRazorpayScript() {
  if (typeof window === "undefined") {
    return Promise.reject(new Error("Payment window is unavailable right now."));
  }

  if (typeof window.Razorpay === "function") {
    return Promise.resolve(window.Razorpay);
  }

  if (razorpayScriptPromise) {
    return razorpayScriptPromise;
  }

  razorpayScriptPromise = new Promise((resolve, reject) => {
    const existingScript = document.querySelector('script[data-razorpay-checkout="true"]');

    if (existingScript) {
      existingScript.addEventListener("load", () => resolve(window.Razorpay), { once: true });
      existingScript.addEventListener(
        "error",
        () => reject(new Error("Razorpay checkout could not be loaded. Please try again.")),
        { once: true }
      );
      return;
    }

    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.async = true;
    script.dataset.razorpayCheckout = "true";
    script.onload = () => resolve(window.Razorpay);
    script.onerror = () => reject(new Error("Razorpay checkout could not be loaded. Please try again."));
    document.body.append(script);
  });

  return razorpayScriptPromise;
}

export async function openRazorpayCheckout({
  checkout,
  orderId,
  dismissMessage = "Payment window closed. Your order is saved with payment pending."
}) {
  await loadRazorpayScript();

  return new Promise((resolve, reject) => {
    if (typeof window.Razorpay !== "function") {
      reject(new Error("Razorpay checkout could not be loaded. Please try again."));
      return;
    }

    const razorpay = new window.Razorpay({
      key: checkout.keyId,
      amount: checkout.amount,
      currency: checkout.currency,
      name: checkout.merchantName,
      description: checkout.description,
      order_id: checkout.gatewayOrderId,
      prefill: {
        name: checkout.customerName,
        email: checkout.customerEmail,
        contact: checkout.customerPhone
      },
      notes: checkout.notes,
      theme: {
        color: "#a14562"
      },
      modal: {
        ondismiss: () => reject(new Error(dismissMessage))
      },
      handler: async (response) => {
        try {
          const verification = await verifyRazorpayPayment({
            orderId,
            razorpayOrderId: response.razorpay_order_id,
            razorpayPaymentId: response.razorpay_payment_id,
            razorpaySignature: response.razorpay_signature
          });

          resolve(verification);
        } catch (error) {
          reject(error);
        }
      }
    });

    razorpay.open();
  });
}
