<template>
  <section id="pricing" class="w-full max-w-7xl mx-auto px-4 py-24 text-center">
    <h2 class="text-4xl font-bold mb-4">{{ t("pricing_title") }}</h2>
    <p class="text-surface-400 mb-2 text-lg" v-html="t('pricing_desc')"></p>
    <p class="text-surface-500 mb-16 text-sm">
      * {{ t("pricing_desc_footnote") }}
    </p>

    <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 text-left">
      <Card
        v-for="card in pricingCards"
        :key="card.id"
        @click="selectPlan(card.id)"
        :class="[
          '!rounded-[1rem] flex flex-col h-full',
          'hover:-translate-y-2 transition-all duration-300',
          'relative overflow-hidden cursor-pointer',
          isDark ? 'bg-surface-800' : 'bg-surface-0',
          highlightPlan === card.id
            ? 'z-10 !ring-4 !ring-cyan-500 !ring-inset'
            : '',
        ]"
      >
        <template #title>
          <div
            v-if="card.tag"
            :class="[
              'absolute top-0 right-0',
              'bg-cyan-500 text-surface-900',
              'text-xs font-bold px-3 py-1',
              'rounded-bl-lg uppercase',
            ]"
          >
            {{ card.tag }}
          </div>
          <div
            class="text-base font-bold"
            :class="
              card.highlight
                ? 'text-[var(--p-primary-color)]'
                : isDark
                  ? 'text-surface-300'
                  : 'text-surface-600'
            "
          >
            {{ card.name }}
          </div>
          <div
            :class="[
              'text-4xl font-extrabold mt-2',
              isDark ? 'text-white' : 'text-surface-900',
            ]"
          >
            {{ card.price }}
            <span
              v-if="card.period"
              :class="[
                'text-lg font-medium ml-1',
                isDark ? 'text-surface-500' : 'text-surface-400',
              ]"
            >
              {{ card.period }}
            </span>
          </div>
        </template>
        <template #content>
          <ul
            :class="[
              'flex flex-col gap-2 mt-4 mb-8 flex-grow text-xs',
              isDark ? 'text-surface-300' : 'text-surface-700',
            ]"
          >
            <li
              v-for="feat in card.features"
              :key="feat"
              class="flex items-start gap-2"
            >
              <i
                class="pi pi-check text-[var(--p-primary-color)] mt-0.5 font-bold"
              />
              <span class="font-medium leading-snug">{{ feat }}</span>
            </li>
          </ul>
        </template>
        <template #footer>
          <Button
            :label="card.buttonLabel"
            :outlined="card.outlined"
            :severity="card.severity"
            rounded
            class="w-full mt-auto font-bold"
            :disabled="card.disabled"
            :loading="isSyncingStripe"
            @click="handleCardBtnClicked(card.id)"
          />
        </template>
      </Card>
    </div>
  </section>

  <Dialog
    v-model:visible="confirmDialog.visible"
    modal
    :header="confirmDialogTitle"
    :style="{ width: '30rem', maxWidth: '90vw' }"
  >
    <div
      class="flex flex-col gap-4"
      style="margin-top: 1rem; margin-bottom: 1.5rem"
    >
      <span
        v-if="confirmDialogPrompt"
        style="word-break: break-word; line-height: 1.6"
      >
        {{ confirmDialogPrompt }}
      </span>

      <div
        v-if="confirmDialog.intent === 'cancel'"
        class="flex items-center gap-2"
      >
        <Checkbox
          v-model="confirmDialog.checkbox"
          inputId="check_cancel_immediately"
          binary
          :disabled="confirmDialog.checkboxDisabled"
        />
        <label for="check_cancel_immediately">{{
          $t("cancel_immediately")
        }}</label>
      </div>

      <Message
        v-if="confirmDialogNote"
        size="small"
        :severity="confirmDialog.checkbox ? 'warn' : 'info'"
        :icon="
          confirmDialog.checkbox
            ? 'pi pi-exclamation-triangle'
            : 'pi pi-info-circle'
        "
        :pt="{ text: { style: 'line-height: 1; margin: 0;' } }"
      >
        <span class="text-xs"> {{ confirmDialogNote }} </span>
      </Message>

      <div v-if="confirmDialog.intent !== 'cancel'" class="flex flex-col gap-2">
        <template v-if="pricingCardFor(confirmDialog.cardId)?.requiresQuantity">
          <label class="text-sm font-semibold">{{
            t("quantity_input_title")
          }}</label>
          <Select
            v-model="confirmDialog.quantity"
            :options="quantityOptions"
            class="w-24"
          />
        </template>
      </div>

      <p v-if="confirmDialog.error" class="m-0 text-red-500 text-sm">
        {{ confirmDialog.error }}
      </p>
    </div>
    <div class="flex" style="gap: 1rem; justify-content: center">
      <Button
        type="button"
        :label="t('reconsider')"
        severity="secondary"
        @click="confirmDialog.visible = false"
        :disabled="confirmDialog.loading"
      />
      <Button
        type="button"
        :label="confirmDialogConfirmLabel"
        :loading="confirmDialog.loading"
        @click="onDialogConfirmClicked"
        autofocus
      />
    </div>
  </Dialog>
  <Toast />
</template>

<script setup>
import { computed, onMounted, ref } from "vue";
import { useTranslation } from "i18next-vue";
import i18next from "i18next";
import Button from "primevue/button";
import Card from "primevue/card";
import Dialog from "primevue/dialog";
import Select from "primevue/select";
import Toast from "primevue/toast";
import Message from "primevue/message";
import Checkbox from "primevue/checkbox";
import { useToast } from "primevue/usetoast";

/*
 * Imports & Constants.
 */

defineProps({
  isDark: {
    type: Boolean,
    required: true,
  },
});

const { t } = useTranslation();
const toast = useToast();

const LOGIN_URL = "/u/login?next=/";
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === "true";
const STRIPE_PUBLISHABLE_KEY = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY;
let stripePromise = null;

const mockPlanRows = [
  { id: 1, price_internal_key: "free_trial", price_cents: 0, recurring: false },
  { id: 2, price_internal_key: "standard", price_cents: 599, recurring: true },
  {
    id: 3,
    price_internal_key: "one_month_trial",
    price_cents: 599,
    recurring: false,
  },
  { id: 4, price_internal_key: "yearly", price_cents: 6000, recurring: true },
];

const mockSubscription = {
  plan_id: 2,
  intended_plan_id: 2,
  quantity: 1,
  paygate_status: "active",
  paygate_auto_renew: true,
};

const quantityOptions = [1, 2, 3];

const isSyncingStripe = ref(false);
const highlightPlan = ref(null);

/*
 * Core Plan Data Model
 */

const billing = ref({
  currentPlan: null,
  planRows: [],
});

const fetchBillingPlans = async () => {
  if (isLayoutDebug) {
    billing.value.planRows = mockPlanRows;
    return;
  }
  try {
    const response = await fetch("/billing/public/plans", {
      headers: {
        Accept: "application/json",
      },
    });

    if (!response.ok) {
      console.error("Failed to load billing plans", await response.text());
      return;
    }

    const data = await response.json();
    billing.value.planRows = Array.isArray(data.plans) ? data.plans : [];
  } catch (e) {
    console.error(e);
  }
};

const fetchUserSubscription = async (retries = 0) => {
  if (isLayoutDebug) {
    billing.value.currentPlan = mockSubscription;
    return;
  }
  try {
    const response = await fetch("/billing/api/v1/subscription", {
      headers: {
        Accept: "application/json",
      },
    });

    if (response.status === 401 || response.status === 403) {
      billing.value.currentPlan = null;
      return;
    }

    if (!response.ok) {
      console.error("Failed to load subscription", await response.text());
      return;
    }

    const data = await response.json();
    billing.value.currentPlan = data.subscription;
  } catch (e) {
    console.error(e);
  }

  if (retries > 0) {
    await new Promise((resolve) => setTimeout(resolve, 1000));
    await fetchUserSubscription(retries - 1);
  }
};

/*
 * Component-Level Sync and React
 */

const syncAfterStripeReturn = async () => {
  isSyncingStripe.value = true;
  document.getElementById("pricing")?.scrollIntoView({ behavior: "smooth" });

  try {
    await fetchUserSubscription(5);
  } finally {
    isSyncingStripe.value = false;
  }
};

onMounted(() => {
  fetchBillingPlans();

  const urlParams = new URLSearchParams(window.location.search);
  if (urlParams.has("from_stripe")) {
    syncAfterStripeReturn();

    const cleanupUrl = new URL(window.location.href);
    cleanupUrl.searchParams.delete("from_stripe");
    window.history.replaceState({}, "", cleanupUrl.href);
  } else {
    fetchUserSubscription();
  }
});

const selectPlan = (planName) => {
  highlightPlan.value = planName;
};

defineExpose({ selectPlan });

/*
 * Stripe confirmPayment for payments that require further actions
 */

const loadStripe = () => {
  if (!STRIPE_PUBLISHABLE_KEY) {
    return Promise.reject(new Error("stripe_publishable_key_missing"));
  }

  if (window.Stripe) {
    return Promise.resolve(window.Stripe(STRIPE_PUBLISHABLE_KEY));
  }

  if (!stripePromise) {
    stripePromise = new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "https://js.stripe.com/v3/";
      script.async = true;
      script.onload = () => resolve(window.Stripe(STRIPE_PUBLISHABLE_KEY));
      script.onerror = () => reject(new Error("stripe_js_load_failed"));
      document.head.appendChild(script);
    });
  }

  return stripePromise;
};

const confirmStripePayment = async (clientSecret) => {
  const stripe = await loadStripe();
  const currentUrl = new URL(window.location.href);
  currentUrl.searchParams.set("from_stripe", "1");

  const result = await stripe.confirmPayment({
    clientSecret,
    confirmParams: {
      return_url: currentUrl.href,
    },
    redirect: "if_required",
  });

  if (result.error) {
    throw new Error(
      result.error.message || "stripe_payment_confirmation_failed",
    );
  }

  return result.paymentIntent?.status || "processing";
};

/*
 * Important: Payment UI Logics
 */

const hasPlanAndIsActive = computed(() => {
  const activeStatuses = ["active", "trialing", "past_due"];
  return Boolean(
    billing.value.currentPlan &&
    activeStatuses.includes(billing.value.currentPlan.paygate_status),
  );
});

const billingPlanRowById = (billingPlanId) => {
  return (
    billing.value.planRows.find((plan) => Number(plan.id) === billingPlanId) ||
    null
  );
};

const billingPlanRowByInternalKey = (priceInternalKey) => {
  return (
    billing.value.planRows.find(
      (plan) => plan.price_internal_key === priceInternalKey,
    ) || null
  );
};

const pricingCardFor = (cardId) => {
  return pricingCards.value.find((card) => card.id === cardId) || null;
};

const currentPlanRow = computed(() => {
  return hasPlanAndIsActive.value
    ? billingPlanRowById(Number(billing.value.currentPlan.intended_plan_id))
    : null;
});

const currentQuantity = computed(() => {
  return Number(billing.value.currentPlan?.quantity) || 1;
});

const isCurrentActiveRecurring = (autoRenew) => {
  return (
    hasPlanAndIsActive.value &&
    billing.value.currentPlan.paygate_auto_renew === autoRenew &&
    currentPlanRow.value?.recurring === true
  );
};

const isPaidRecurring = (plan) => {
  return plan?.recurring === true && plan.price_cents > 0;
};

const isActiveFreeTrial = computed(() => {
  return (
    hasPlanAndIsActive.value &&
    billing.value.currentPlan.paygate_auto_renew === false &&
    currentPlanRow.value?.price_internal_key === "free_trial" &&
    currentPlanRow.value?.recurring === false &&
    currentPlanRow.value?.price_cents === 0
  );
});

const pricingCards = computed(() => {
  const cards = t("plans:items", { returnObjects: true });
  if (!Array.isArray(cards)) return [];
  if (billing.value.planRows.length === 0) return [];

  const activePlan = currentPlanRow.value;
  const activePlanId = activePlan?.id || null;
  const isResumable =
    isCurrentActiveRecurring(false) && isPaidRecurring(activePlan);

  return cards.map((card) => {
    const cardPlanId = billingPlanRowByInternalKey(card.id)?.id || null;
    const cardPlan = billingPlanRowById(cardPlanId);
    const isCurrent = activePlanId === cardPlanId;
    const canChangeRecurringPlan =
      isCurrentActiveRecurring(true) && isPaidRecurring(cardPlan);
    const canUpgradeFreeTrial =
      isActiveFreeTrial.value && isPaidRecurring(cardPlan);

    let disabled =
      !cardPlan ||
      (!isCurrent &&
        hasPlanAndIsActive.value &&
        !canChangeRecurringPlan &&
        !canUpgradeFreeTrial);

    const cardIsResumable = isCurrent && isResumable;
    let buttonLabel = null;
    let severity = null;
    if (isSyncingStripe.value) {
      severity = "secondary";
      buttonLabel = t("reloading");
      disabled = true;
    } else if (disabled) {
      buttonLabel = card.buttonLabel;
      severity = "secondary";
    } else if (isCurrent) {
      buttonLabel = cardIsResumable
        ? t("resume_plan_button")
        : t("cancel_plan_button");
      severity = cardIsResumable ? "success" : "danger";
    } else if (activePlanId !== null) {
      buttonLabel = card.buttonLabel;
      severity = "warn";
    } else {
      buttonLabel = card.buttonLabel;
    }

    return {
      ...card,
      cardPlan,
      isCurrent,
      disabled,
      buttonLabel,
      severity,
      isResumable: cardIsResumable,
      outlined: disabled || !card.highlight,
      requiresQuantity: (cardPlan?.price_cents || 0) !== 0,
    };
  });
});

/*
 * REST Requests
 */

const cancelCurrentSubscription = async () => {
  confirmDialog.value.loading = true;
  confirmDialog.value.error = null;

  try {
    const response = await fetch("/billing/api/v1/subscription", {
      method: "DELETE",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ immediate: confirmDialog.value.checkbox }),
    });

    if (response.status === 401 || response.status === 403) {
      window.location.href = LOGIN_URL;
      return;
    }

    if (!response.ok) {
      const data = await response.json();
      confirmDialog.value.error =
        typeof data.detail === "string"
          ? data.detail
          : t("error_request_failed");
      return;
    }

    confirmDialog.value.visible = false;
    toast.add({
      severity: "success",
      summary: t("success"),
      detail: t("cancel_plan_success"),
      life: 5000,
    });
    fetchUserSubscription();
  } catch (e) {
    console.error(e);
    confirmDialog.value.error = t("error_network");
  } finally {
    confirmDialog.value.loading = false;
  }
};

const checkoutOrChangePlan = async (
  cardId,
  quantity,
  onError = null,
  onFinally = null,
) => {
  const planId = billingPlanRowByInternalKey(cardId)?.id || null;
  if (!planId) {
    if (onFinally) onFinally();
    toast.add({
      severity: "error",
      summary: t("error"),
      detail: t("error_config_missing"),
      life: 5000,
    });
    return;
  }

  const addFromStripeParam = (urlStr) => {
    const url = new URL(urlStr);
    url.searchParams.set("from_stripe", "1");
    return url.href;
  };

  const currentUrl = new URL(window.location.href);
  const successUrl = addFromStripeParam(`${currentUrl.origin}/console`);
  const cancelUrl = currentUrl.href;

  try {
    const response = await fetch(`/billing/api/v1/plan/${planId}`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        success_url: successUrl,
        cancel_url: cancelUrl,
        quantity,
        locale: i18next.resolvedLanguage,
      }),
    });

    if (response.status === 401 || response.status === 403) {
      window.location.href = LOGIN_URL;
      return;
    }

    const data = await response.json();
    if (response.ok) {
      if (data.invoice_url) {
        window.location.href = data.invoice_url;
      } else if (data.checkout_url) {
        window.location.href = data.checkout_url;
      } else if (data.client_secret) {
        try {
          await confirmStripePayment(data.client_secret);
          confirmDialog.value.visible = false;
          toast.add({
            severity: "success",
            summary: t("success"),
            detail: t("plan_change_pending"),
            life: 5000,
          });
          fetchUserSubscription(5);
        } catch (e) {
          console.error(e);
          const detail =
            e.message === "stripe_publishable_key_missing"
              ? t("error_payment_config_missing")
              : t("error_payment_confirmation_failed");
          if (onError) onError(detail);
          toast.add({
            severity: "error",
            summary: t("error"),
            detail,
            life: 5000,
          });
        }
      } else if (data.status === "success") {
        confirmDialog.value.visible = false;
        toast.add({
          severity: "success",
          summary: t("success"),
          detail: t("plan_change_success"),
          life: 5000,
        });
        fetchUserSubscription(1);
      } else if (
        data.status === "pending" ||
        data.status === "payment_required"
      ) {
        confirmDialog.value.visible = false;
        toast.add({
          severity: "info",
          summary: t("success"),
          detail: t("plan_change_pending"),
          life: 5000,
        });
        fetchUserSubscription(1);
      }
    } else {
      let detailMsg =
        typeof data.detail === "string" ? data.detail : JSON.stringify(data);
      console.error(detailMsg);
      const translatedDetail = t(`billing_error_${detailMsg}`, {
        defaultValue: t("error_request_failed"),
      });
      if (onError) onError(translatedDetail);
      toast.add({
        severity: "error",
        summary: t("error"),
        detail: translatedDetail,
        life: 5000,
      });
    }
  } catch (e) {
    console.error(e);
    if (onError) onError(t("error_network"));
    toast.add({
      severity: "error",
      summary: t("error"),
      detail: t("error_network"),
      life: 5000,
    });
  } finally {
    if (onFinally) onFinally();
  }
};

/*
 * Dialogs
 */

const confirmDialog = ref({
  visible: false,
  loading: false,
  error: null,
  intent: null,
  cardId: null,
  quantity: 1,
  checkbox: false,
  checkboxDisabled: false,
});

const confirmDialogTitle = computed(() => {
  if (confirmDialog.value.intent === "cancel") return t("cancel_plan_title");
  const card = pricingCardFor(confirmDialog.value.cardId);
  return card ? card.name : t("subscribe_or_pay");
});

const confirmDialogPrompt = computed(() => {
  if (confirmDialog.value.intent === "cancel") return t("cancel_plan_prompt");
  return null;
});

const confirmDialogNote = computed(() => {
  if (confirmDialog.value.intent === "cancel") {
    if (confirmDialog.value.checkbox) {
      return t("cancel_plan_warn");
    } else {
      return t("cancel_plan_note");
    }
  } else {
    return null;
  }
});

const confirmDialogConfirmLabel = computed(() => {
  if (confirmDialog.value.intent === "cancel") return t("cancel_plan_confirm");
  return t("continue");
});

const handleCardBtnClicked = (cardId) => {
  const card = pricingCardFor(cardId);
  if (card.disabled) return;

  if (card.isCurrent && !card.isResumable) {
    confirmDialog.value.error = null;
    confirmDialog.value.intent = "cancel";
    confirmDialog.value.checkbox = card.cardPlan?.recurring === false;
    confirmDialog.value.checkboxDisabled = card.cardPlan?.recurring === false;
    confirmDialog.value.cardId = cardId;
    confirmDialog.value.quantity = 1;
    confirmDialog.value.visible = true;
    return;
  }

  if (!card.requiresQuantity) {
    isSyncingStripe.value = true;
    checkoutOrChangePlan(cardId, 1, null, () => {
      isSyncingStripe.value = false;
    });
    return;
  }

  confirmDialog.value.error = null;
  confirmDialog.value.intent = hasPlanAndIsActive.value ? "modify" : "checkout";
  confirmDialog.value.cardId = cardId;
  confirmDialog.value.quantity = currentQuantity.value;
  confirmDialog.value.visible = true;
};

const onDialogConfirmClicked = () => {
  if (confirmDialog.value.intent === "cancel") {
    cancelCurrentSubscription();
  } else {
    const cardId = confirmDialog.value.cardId;
    const quantity = confirmDialog.value.quantity;
    confirmDialog.value.loading = true;
    confirmDialog.value.error = null;
    checkoutOrChangePlan(
      cardId,
      quantity,
      (msg) => (confirmDialog.value.error = msg),
      () => (confirmDialog.value.loading = false),
    );
  }
};
</script>

<style scoped>
:deep(.p-card) {
  height: 100%;
  display: flex;
  flex-direction: column;
}

:deep(.p-card-body) {
  flex-grow: 1;
  display: flex;
  flex-direction: column;
}

:deep(.p-card-content) {
  flex-grow: 1;
  display: flex;
  flex-direction: column;
}

:deep(.p-card-footer) {
  margin-top: auto;
}
</style>
