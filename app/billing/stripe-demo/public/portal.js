const params = new URLSearchParams(location.search);
const customerInput = document.getElementById("customer-id");
const result = document.getElementById("customer-result");

if (params.has("session_id")) init();

async function init() {
  const session = await (await fetch(`/pay/session-status?session_id=${params.get("session_id")}`)).json();
  customerInput.value = session.customer;
  document.getElementById("customer-email").textContent = session.customer_email;
  alert(session.mode === "subscription" ? "Thank you for subscribing!" : "Thank you for your payment!");
  render(session.customer_info);
  history.replaceState({}, "", "/pay/portal.html");
}

document.getElementById("customer-form").onsubmit = async (event) => {
  event.preventDefault();
  render(await (await fetch(`/pay/customer-info?customer_id=${encodeURIComponent(customerInput.value.trim())}`)).json());
};

function render(data) {
  result.textContent = JSON.stringify(data, null, 2);
}
