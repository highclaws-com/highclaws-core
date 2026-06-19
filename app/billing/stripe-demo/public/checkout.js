const stripe = Stripe("__STRIPE_PUBLISHABLE_KEY__");
let checkout;

async function fetchClientSecret(checkoutType) {
  const response = await fetch("/pay/create-checkout-session", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      checkout_type: checkoutType,
      metadata_user_id: document.getElementById("metadata-user-id").value,
      email: document.getElementById("email").value,
    }),
  });
  return (await response.json()).clientSecret;
}

document.getElementById("start-checkout").onclick = async () => {
  if (checkout) checkout.destroy();
  const checkoutType = document.getElementById("one-time").checked ? "one_time" : "subscription";
  checkout = await stripe.createEmbeddedCheckoutPage({
    fetchClientSecret: () => fetchClientSecret(checkoutType),
  });
  checkout.mount("#checkout");
};
