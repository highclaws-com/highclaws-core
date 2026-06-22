const stripe = Stripe("__STRIPE_PUBLISHABLE_KEY__");
let checkout;

async function createCheckoutSession(checkoutType, checkoutUi, autoRenew) {
  const response = await fetch("/pay/create-checkout-session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      checkout_type: checkoutType,
      checkout_ui: checkoutUi,
      auto_renew: autoRenew,
      metadata_user_id: document.getElementById("metadata-user-id").value,
      email: document.getElementById("email").value,
    }),
  });
  return response.json();
}

document.getElementById("start-checkout").onclick = async () => {
  if (checkout) checkout.destroy();
  const checkoutType = document.getElementById("one-time").checked ? "one_time" : "subscription";
  const checkoutUi = document.getElementById("managed-checkout").checked ? "managed" : "embedded";
  const autoRenew = checkoutType === "subscription" && document.getElementById("auto-renew").checked;

  if (checkoutUi === "managed") {
    location.href = (await createCheckoutSession(checkoutType, checkoutUi, autoRenew)).next_url;
    return;
  }

  checkout = await stripe.createEmbeddedCheckoutPage({
    fetchClientSecret: async () => (await createCheckoutSession(checkoutType, checkoutUi, autoRenew)).clientSecret,
  });
  checkout.mount("#checkout");
};
