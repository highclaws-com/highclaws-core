<template>
  <section
    id="pricing"
    :class="[
      'w-full max-w-7xl mx-auto px-4 text-center',
      pricingSectionLayoutClass,
    ]"
  >
    <h2 class="section-title !mb-6">
      {{ t("pricing_title") }}
    </h2>
    <p class="text-surface-400 mb-16 text-lg" v-html="t('pricing_desc')"></p>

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
                'text-lg font-medium ml-1 whitespace-nowrap',
                isDark ? 'text-surface-500' : 'text-surface-400',
              ]"
            >
              {{ card.period }}
            </span>
          </div>
          <!-- min-h: the Free card has no unit, but its features still line up -->
          <div
            :class="[
              'text-sm font-medium mt-1 min-h-[1.25rem]',
              isDark ? 'text-surface-500' : 'text-surface-400',
            ]"
          >
            {{ card.unit }}<sup v-if="card.unit" class="note-mark">**</sup>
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
              v-for="feat in card.featureItems"
              :key="feat.label"
              class="flex items-start gap-2"
            >
              <i
                :class="[
                  'pi mt-0.5 font-bold',
                  feat.warn
                    ? 'pi-exclamation-circle text-[var(--p-text-muted-color)]'
                    : 'pi-check text-[var(--p-primary-color)]',
                ]"
              />
              <span class="font-medium leading-snug">{{ feat.label }}</span>
            </li>
          </ul>
        </template>
        <template #footer>
          <a
            v-if="card.canChangeQuantity"
            href="#"
            class="block mb-2 text-center text-sm text-[var(--p-primary-color)] hover:underline"
            @click.prevent="openChangeQuantityDialog(card.id)"
          >
            {{ t("change_quantity") }}
          </a>
          <span v-tooltip.top="card.btnTooltip" class="block w-full">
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
          </span>
        </template>
      </Card>
    </div>

    <div class="mt-8 text-xs text-surface-500">
      <p><sup class="note-mark">*</sup> {{ t("pricing_desc_footnote") }}</p>
      <p><sup class="note-mark">**</sup> {{ t("compute_unit_note") }}</p>
    </div>

    <div
      v-if="hasUnlistedActivePlan"
      class="mt-14 flex justify-center"
    >
      <Button
        :label="t('cancel_old_subscription')"
        severity="danger"
        size="large"
        class="min-w-56 font-bold"
        @click="openCancelDialog()"
      />
    </div>

    <div
      v-if="
        admission &&
        !inviteCodeFromUrl &&
        (admission.on_waitlist || admission.general_avail === 0)
      "
      class="mt-14 flex justify-center"
    >
      <Button
        :label="t(admission?.on_waitlist ? 'leave_waitlist' : 'join_waitlist')"
        :iconPos="admission?.on_waitlist ? 'left' : 'right'"
        size="large"
        class="min-w-56 font-bold"
        @click="admission?.on_waitlist ? updateWaitlist() : openWaitlistDialog()"
      >
        <template #icon="iconProps">
          <component
            :is="admission?.on_waitlist ? SignOut : ChevronRight"
            v-bind="iconProps"
          />
        </template>
      </Button>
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

      <Message
        v-if="confirmDialog.intent === 'free_trial_checkout'"
        size="small"
        icon="pi pi-info-circle"
      >
        {{
          t("free_trial_note", {
            hours: pricingCardFor(confirmDialog.cardId).cardPlan.monthly_quota__trial_hours,
          })
        }}
      </Message>

      <template
        v-if="
          ['checkout', 'modify', 'change_quantity'].includes(confirmDialog.intent) &&
          pricingCardFor(confirmDialog.cardId)?.requiresQuantity
        "
      >
        <div class="flex flex-col gap-2">
          <label for="quantity">{{ t("quantity_label") }}</label>
          <div class="flex items-center justify-center gap-6">
            <Select
              id="quantity"
              v-model="confirmDialog.quantity"
              :options="quantityOptions"
              class="w-24"
            />
            <span v-if="quantitySpecs" class="text-surface-500">{{ quantitySpecs }}</span>
          </div>
        </div>
        <Message size="small" icon="pi pi-info-circle">
          {{ t("quantity_input_title") }}
        </Message>
      </template>

      <template v-if="confirmDialog.intent === 'waitlist_join'">
        <div class="flex flex-col gap-2">
          <label for="waitlist_email">
            {{ t("waitlist_email_label") }}
          </label>
          <Select
            id="waitlist_email"
            v-model="confirmDialog.email"
            :options="confirmDialog.emails"
            :disabled="confirmDialog.loading"
            class="w-full"
          />
        </div>

      </template>

      <template
        v-if="['free_trial_checkout', 'waitlist_join'].includes(confirmDialog.intent)"
      >
        <div class="flex items-center gap-2">
          <Checkbox
            v-model="confirmDialog.showInviteCode"
            inputId="checkbox_invite_code"
            binary
          />
          <label for="checkbox_invite_code">{{ t("has_invite_code") }}</label>
        </div>
      </template>

      <div
        v-if="
          confirmDialog.showInviteCode &&
          ['free_trial_checkout', 'waitlist_join'].includes(confirmDialog.intent)
        "
        class="flex flex-col gap-2"
      >
        <label for="invite_code">
          {{ t("invite_code_label") }}
        </label>
        <InputOtp
          id="invite_code"
          v-model="confirmDialog.inviteCode"
          :length="8"
          size="small"
          :pt="{ pcInputText: { root: { class: 'uppercase' } } }"
          autofocus
          @change="validateDialogInviteCode"
        />
      </div>

      <template
        v-if="
          confirmDialog.showInviteCode &&
          ['free_trial_checkout', 'waitlist_join'].includes(confirmDialog.intent)
        "
      >
        <Message
          v-if="confirmDialog.inviteCodeValid"
          size="small"
          severity="success"
          variant="simple"
          icon="pi pi-check-circle"
        >
          {{ t("invite_code_valid") }}
        </Message>
        <Message
          v-else-if="confirmDialog.inviteCodeErrorKey"
          size="small"
          severity="error"
          variant="simple"
          icon="pi pi-exclamation-circle"
        >
          {{ t(confirmDialog.inviteCodeErrorKey) }}
        </Message>
      </template>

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
        :severity="confirmDialogNoteSeverity"
        :icon="confirmDialogNoteIcon"
        :pt="{ text: { style: 'line-height: 1; margin: 0;' } }"
      >
        <span class="text-xs"> {{ confirmDialogNote }} </span>
      </Message>

      <p v-if="confirmDialog.error" class="m-0 text-red-500 text-sm">
        {{ confirmDialog.error }}
      </p>
    </div>
    <div class="flex" style="gap: 1rem; justify-content: center">
      <Button
        v-if="!['free_trial_checkout', 'waitlist_join'].includes(confirmDialog.intent)"
        type="button"
        :label="t('reconsider')"
        severity="secondary"
        @click="confirmDialog.visible = false"
        :disabled="confirmDialog.loading"
      />
      <Button
        type="button"
        :label="confirmDialogBtnLabel"
        :disabled="isConfirmDisabled"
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
import ChevronRight from "@primeicons/vue/chevron-right";
import SignOut from "@primeicons/vue/sign-out";
import Button from "primevue/button";
import Card from "primevue/card";
import Dialog from "primevue/dialog";
import Select from "primevue/select";
import InputOtp from "primevue/inputotp";
import Toast from "primevue/toast";
import Message from "primevue/message";
import Checkbox from "primevue/checkbox";
import { useToast } from "primevue/usetoast";

/*
 * Imports & Constants.
 */

const props = defineProps({
  isDark: {
    type: Boolean,
    required: true,
  },
  standalone: {
    type: Boolean,
    default: false,
  },
});

const { t } = useTranslation();
const toast = useToast();

const pricingSectionLayoutClass = computed(() => {
  if (props.standalone) {
    return "min-h-[calc(100svh-5rem)] flex flex-col justify-center py-8";
  } else {
    return "py-12 md:py-20";
  }
});

const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === "true";
const inviteCodeFromUrl =
  new URLSearchParams(window.location.search).get("invite_code")?.trim() || "";

const redirectToLogin = () => {
  const next = `${window.location.pathname}${window.location.search}${window.location.hash}`;
  window.location.href = `/u/login?next=${encodeURIComponent(next)}`;
};

const mockPlanRows = [
  { id: 1, price_internal_key: "free_trial", price_cents: 0, recurring: false },
  { id: 2, price_internal_key: "standard", price_cents: 12300, recurring: true },
  {
    id: 3,
    price_internal_key: "one_month_trial",
    price_cents: 12300,
    recurring: false,
  },
  { id: 4, price_internal_key: "yearly", price_cents: 32100, recurring: true },
];

const mockSubscription = {
  plan_id: 2,
  intended_plan_id: 2,
  quantity: 1,
  paygate_status: "active",
  paygate_auto_renew: true,
};

const quantityOptions = Array.from(
  { length: Number(import.meta.env.VITE_MAX_COMPUTE_UNITS) },
  (_, i) => i + 1,
);

const isSyncingStripe = ref(false);
const highlightPlan = ref(null);

/*
 * Core Plan Data Model
 */

const billing = ref({
  currentPlan: null,
  planRows: [],
  verifiedEmail: null,
});

const admission = ref(null);

const fetchAdmissionState = async () => {
  if (isLayoutDebug) {
    admission.value = { general_avail: 1, on_waitlist: false };
    return;
  }

  try {
    const response = await fetch("/admission/api/v1/general_availability", {
      headers: { Accept: "application/json" },
    });
    if (response.status === 401 || response.status === 403) {
      admission.value = null;
      return;
    }
    if (!response.ok) {
      console.error("Failed to load admission availability", await response.text());
      return;
    }

    admission.value = await response.json();
  } catch (error) {
    console.error(error);
  }
};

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
    billing.value.verifiedEmail = "ada@example.com";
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
      billing.value.verifiedEmail = null;
      return;
    }

    if (!response.ok) {
      console.error("Failed to load subscription", await response.text());
      return;
    }

    const data = await response.json();
    billing.value.currentPlan = data.subscription;
    billing.value.verifiedEmail = data.verified_email || null;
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

// Sandbox sizes, as in ui_console's CreateSandboxDialog, e.g. { tier, units, vcpus, memory, storage }
const tiers = ref([]);

const fetchTiers = async () => {
  if (isLayoutDebug) {
    tiers.value = [{ units: 1, vcpus: 2, memory: 5, storage: 8 }];
    return;
  }
  try {
    const response = await fetch("/provision/public/tiers");
    if (response.ok) tiers.value = await response.json();
  } catch (e) {
    console.error(e);
  }
};

// Specs of the chosen quantity, scaled from the one-unit tier
const quantitySpecs = computed(() => {
  const unit = tiers.value.find((tier) => tier.units === 1);
  if (!unit) return null;
  const quantity = confirmDialog.value.quantity;
  return t("quantity_specs", {
    vcpus: unit.vcpus * quantity,
    memory: unit.memory * quantity,
    storage: unit.storage * quantity,
  });
});

onMounted(() => {
  fetchBillingPlans();
  fetchAdmissionState();
  fetchTiers();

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

const openInviteCodeFlow = async () => {
  await Promise.all([
    fetchBillingPlans(),
    fetchAdmissionState(),
    fetchUserSubscription(),
  ]);
  if (!admission.value) {
    redirectToLogin();
  } else if (hasPlanAndIsActive.value) {
    window.location.href = "/console/account";
  } else {
    if (admission.value.general_avail === 0) {
      openWaitlistDialog();
    } else {
      handleCardBtnClicked("free_trial");
    }
    confirmDialog.value.inviteCode = "";
    confirmDialog.value.showInviteCode = true;
    validateDialogInviteCode();
  }
};

defineExpose({ selectPlan, openInviteCodeFlow });

/*
 * Important: Payment UI Logics
 */

const billingPlanRowById = (billingPlanId) => {
  return (
    billing.value.planRows.find((plan) => Number(plan.id) === billingPlanId) ||
    null
  );
};

const billingPlanRowByInternalKey = (priceInternalKey) => {
  return (
    billing.value.planRows.find((plan) => plan.price_internal_key === priceInternalKey) ||
    null
  );
};

const hasPlanAndIsActive = computed(() => {
  const activeStatuses = ["active", "trialing", "past_due"];
  return Boolean(
    billing.value.currentPlan &&
    activeStatuses.includes(billing.value.currentPlan.paygate_status),
  );
});

const currentPlanRow = computed(() => {
  return hasPlanAndIsActive.value
    ? billingPlanRowById(Number(billing.value.currentPlan.intended_plan_id))
    : null;
});

const isCurrentActiveRecurring = (isAutoRenew) => {
  return (
    hasPlanAndIsActive.value &&
    currentPlanRow.value?.recurring === true &&
    billing.value.currentPlan.paygate_auto_renew === isAutoRenew
  );
};

const isPaidRecurring = (plan) => {
  return plan?.recurring === true && plan.price_cents > 0;
};

const isPaidOneTime = (plan) => {
  return plan?.recurring === false && plan.price_cents > 0;
};

const isActiveFreeTrial = computed(() => {
  return (
    hasPlanAndIsActive.value &&
    billing.value.currentPlan.paygate_auto_renew === false &&
    currentPlanRow.value?.recurring === false &&
    currentPlanRow.value?.price_cents === 0
  );
});

const canSelectPaidRecurringPlan = (cardPlan, activePlan) => {
  if (!isPaidRecurring(cardPlan)) return false;
  // Check free-trial upgrade before rejecting non-paid active plans.
  if (isActiveFreeTrial.value) return true;
  if (!isPaidRecurring(activePlan)) return false;
  return isCurrentActiveRecurring(true) || isCurrentActiveRecurring(false);
};

const formatPlanPrice = (plan) => {
  const fractionDigits = plan.price_cents % 100 === 0 ? 0 : 2;
  return new Intl.NumberFormat(i18next.language, {
    style: "currency",
    currency: "USD",
    currencyDisplay: "narrowSymbol",
    minimumFractionDigits: fractionDigits,
    maximumFractionDigits: fractionDigits,
  }).format(plan.price_cents / 100);
};

const hasUnlistedActivePlan = computed(() => {
  const cards = t("plans:items", { returnObjects: true });
  return (
    hasPlanAndIsActive.value &&
    !cards.some((card) => card.id === currentPlanRow.value?.price_internal_key)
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
    const cardPlan = billingPlanRowByInternalKey(card.id);
    const isCurrent = activePlanId === cardPlan.id;
    const featureItems = [
      ...card.features.map((label) => ({ label, warn: false })),
      ...(card.warnings ?? []).map((label) => ({ label, warn: true })),
    ];

    const slotAvailable =
      isCurrent ||
      admission.value?.general_avail !== 0 ||
      !!inviteCodeFromUrl;
    const canSelectCard =
      isCurrent ||
      !hasPlanAndIsActive.value ||
      canSelectPaidRecurringPlan(cardPlan, activePlan);
    const enabled = !hasUnlistedActivePlan.value &&
      cardPlan &&
      slotAvailable &&
      canSelectCard;
    let disabled = !enabled;

    const cardIsResumable = isCurrent && isResumable;
    let buttonLabel = null;
    let severity = null;
    if (isSyncingStripe.value) {
      severity = "secondary";
      buttonLabel = t("reloading");
      disabled = true;
    } else if (!slotAvailable) {
      buttonLabel = t("admission_unavailable");
      severity = "secondary";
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

    let btnTooltip = null;
    if (isSyncingStripe.value) {
      btnTooltip = null;
    } else if (!slotAvailable) {
      btnTooltip = t("billing_error_admission_capacity_unavailable");
    } else if (disabled) {
      btnTooltip = t("disabled_plan_switch_tooltip");
    }

    return {
      ...card,
      price: formatPlanPrice(cardPlan),
      cardPlan,
      featureItems,
      isCurrent,
      disabled,
      buttonLabel,
      severity,
      btnTooltip,
      isResumable: cardIsResumable,
      canChangeQuantity:
        isCurrent && !disabled && !cardIsResumable && isPaidRecurring(cardPlan),
      outlined: disabled || !card.highlight,
      requiresQuantity: (cardPlan?.price_cents || 0) !== 0,
    };
  });
});

const readJsonResponse = async (response) => {
  try {
    return await response.json();
  } catch {
    return {};
  }
};

const billingErrorMessage = (data) => {
  const detailMsg =
    typeof data.detail === "string"
      ? data.detail
      : JSON.stringify(data) || "error_request_failed";
  console.error(detailMsg);
  return t(`billing_error_${detailMsg}`, {
    defaultValue: t("error_request_failed"),
  });
};

const showErrorToast = (detail) => {
  toast.add({
    severity: "error",
    summary: t("error"),
    detail,
    life: 5000,
  });
};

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
      redirectToLogin();
      return;
    }

    if (!response.ok) {
      const detail = billingErrorMessage(await readJsonResponse(response));
      confirmDialog.value.error = detail;
      showErrorToast(detail);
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
    const detail = t("error_network");
    confirmDialog.value.error = detail;
    showErrorToast(detail);
  } finally {
    confirmDialog.value.loading = false;
  }
};

const checkoutOrChangePlan = async (
  cardId,
  quantity,
  inviteCode = null,
  onError = null,
  onFinally = null,
) => {
  const planId = billingPlanRowByInternalKey(cardId).id;

  const addFromStripeParam = (urlStr) => {
    const url = new URL(urlStr);
    url.searchParams.set("from_stripe", "1");
    return url.href;
  };

  const currentUrl = new URL(window.location.href);
  const successUrl = addFromStripeParam(`${currentUrl.origin}/console`);
  const cancelUrl = currentUrl.href;
  const returnUrl = addFromStripeParam(currentUrl.href);
  const payload = {
    success_url: successUrl,
    cancel_url: cancelUrl,
    return_url: returnUrl,
    quantity,
    email: billing.value.verifiedEmail,
    locale: i18next.resolvedLanguage,
  };
  const normalizedInviteCode = inviteCode?.trim();
  if (normalizedInviteCode) {
    payload.invite_code = normalizedInviteCode;
  }

  try {
    const response = await fetch(`/billing/api/v1/plan/${planId}`, {
      method: "POST",
      headers: {
        Accept: "application/json",
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });

    if (response.status === 401 || response.status === 403) {
      redirectToLogin();
      return;
    }

    const data = await readJsonResponse(response);

    if (response.ok) {
      if (data.portal_url) {
        window.location.href = data.portal_url;
        return;
      } else if (data.checkout_url) {
        window.location.href = data.checkout_url;
        return;
      } else if (data.status === "success") {
        confirmDialog.value.visible = false;
        toast.add({
          severity: "success",
          summary: t("success"),
          detail: t("plan_change_success"),
          life: 5000,
        });
        fetchUserSubscription(1);
      } else {
        const detail = t("error_request_failed");
        if (onError) onError(detail);
        showErrorToast(detail);
      }
    } else {
      const translatedDetail = billingErrorMessage(data);
      if (onError) onError(translatedDetail);
      showErrorToast(translatedDetail);
    }
  } catch (e) {
    console.error(e);
    const detail = t("error_network");
    if (onError) onError(detail);
    showErrorToast(detail);
  } finally {
    if (onFinally) onFinally();
  }
};

const openWaitlistDialog = async () => {
  confirmDialog.value = newConfirmDialog();
  confirmDialog.value.visible = true;
  confirmDialog.value.loading = true;
  confirmDialog.value.intent = "waitlist_join";
  confirmDialog.value.inviteCode = inviteCodeFromUrl;
  confirmDialog.value.showInviteCode = Boolean(inviteCodeFromUrl);
  validateDialogInviteCode();

  try {
    const response = await fetch("/admission/api/v1/waitlist/emails", {
      headers: { Accept: "application/json" },
    });
    if (response.status === 401 || response.status === 403) {
      redirectToLogin();
      return;
    }
    if (!response.ok) {
      console.error("Failed to load waitlist emails", await response.text());
      confirmDialog.value.visible = false;
      showErrorToast(t("error_request_failed"));
      return;
    }

    const { emails = [] } = await response.json();
    confirmDialog.value.emails = emails;
    confirmDialog.value.email = emails[0];

  } catch (error) {
    console.error(error);
    confirmDialog.value.visible = false;
    showErrorToast(t("error_network"));
  } finally {
    confirmDialog.value.loading = false;
  }
};

const updateWaitlist = async (email = null) => {
  const joining = email !== null;
  confirmDialog.value.loading = true;
  confirmDialog.value.error = null;

  try {
    const response = await fetch("/admission/api/v1/waitlist", {
      method: joining ? "PUT" : "DELETE",
      headers: { "Content-Type": "application/json" },
      body: joining ? JSON.stringify({
        email,
        invite_code: dialogInviteCode.value || undefined,
      }) : undefined,
    });

    if (response.status === 401 || response.status === 403) {
      redirectToLogin();
      return;
    }

    if (!response.ok) {
      const { detail } = await response.json().catch(() => ({}));
      const message = t(`admission_error_${detail}`, { defaultValue: t("error_request_failed") });
      confirmDialog.value.error = message;
      showErrorToast(message);
      return;
    }

    await fetchAdmissionState();
    if (joining) confirmDialog.value.visible = false;

    toast.add({
      severity: "success",
      summary: t("success"),
      detail: t(joining ? "waitlist_join_success" : "waitlist_leave_success"),
      life: 5000,
    });
  } catch (error) {
    console.error(error);
    const message = t("error_network");
    confirmDialog.value.error = message;
    showErrorToast(message);
  } finally {
    confirmDialog.value.loading = false;
  }
};

/*
 * Dialogs
 */

const newConfirmDialog = () => ({
  visible: false,
  loading: false,
  error: null,
  intent: null,
  cardId: null,
  quantity: 1,
  inviteCode: "",
  showInviteCode: false,
  inviteCodeValid: null,
  inviteCodeErrorKey: null,
  email: null,
  emails: [],
  checkbox: false,
  checkboxDisabled: false,
});
const confirmDialog = ref(newConfirmDialog());

const dialogInviteCode = computed(() => {
  // Hiding the input does not clear its model; omit the retained code when the user opts out.
  if (!confirmDialog.value.showInviteCode) return null;
  return confirmDialog.value.inviteCode.trim() || null;
});

const validateInviteCode = async (code) => {
  confirmDialog.value.loading = true;
  try {
    const response = await fetch(
      `/admission/api/v1/code/validate/${encodeURIComponent(code)}`,
      { headers: { Accept: "application/json" } },
    );
    if (response.status === 401 || response.status === 403) {
      redirectToLogin();
      return;
    }
    if (!response.ok) {
      confirmDialog.value.inviteCodeValid = false;
      confirmDialog.value.inviteCodeErrorKey = "error_request_failed";
      return;
    }

    const { valid } = await response.json();
    confirmDialog.value.inviteCodeValid = valid === true;
    confirmDialog.value.inviteCodeErrorKey = confirmDialog.value.inviteCodeValid
      ? null
      : "admission_error_invalid_code";
  } catch (error) {
    console.error("Failed to validate invite code", error);
    confirmDialog.value.inviteCodeValid = false;
    confirmDialog.value.inviteCodeErrorKey = "error_network";
  } finally {
    confirmDialog.value.loading = false;
  }
};

const validateDialogInviteCode = () => {
  confirmDialog.value.inviteCodeValid = null;
  confirmDialog.value.inviteCodeErrorKey = null;

  if (dialogInviteCode.value?.length === 8) {
    void validateInviteCode(dialogInviteCode.value);
  }
};

const pricingCardFor = (cardId) => {
  return pricingCards.value.find((card) => card.id === cardId) || null;
};

const confirmDialogTitle = computed(() => {
  if (confirmDialog.value.intent === "cancel") return t("cancel_plan_title");
  if (confirmDialog.value.intent === "waitlist_join") return t("waitlist_join_title");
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
  } else if (
    Number(billing.value.currentPlan?.paygate_balance_cents || 0) < 0 &&
    isPaidOneTime(pricingCardFor(confirmDialog.value.cardId)?.cardPlan)
  ) {
    return t("one_time_payment_cannot_use_credits");
  } else {
    return null;
  }
});

const confirmDialogNoteSeverity = computed(() => {
  return confirmDialog.value.checkbox || confirmDialog.value.intent !== "cancel"
    ? "warn"
    : "info";
});

const confirmDialogNoteIcon = computed(() => {
  return confirmDialogNoteSeverity.value === "warn"
    ? "pi pi-exclamation-triangle"
    : "pi pi-info-circle";
});

const confirmDialogBtnLabel = computed(() => {
  if (confirmDialog.value.intent === "cancel") return t("cancel_plan_confirm");
  if (confirmDialog.value.intent === "waitlist_join") return t("join_waitlist");
  return t("continue");
});

const isConfirmDisabled = computed(() => {
  if (confirmDialog.value.loading) return true;

  const inviteCodeInvalid = () =>
    confirmDialog.value.showInviteCode &&
    confirmDialog.value.inviteCodeValid !== true;

  const validators = {
    waitlist_join: inviteCodeInvalid,
    free_trial_checkout: inviteCodeInvalid,
    change_quantity: () =>
      confirmDialog.value.quantity === Number(billing.value.currentPlan.quantity),
  };

  const validator = validators[confirmDialog.value.intent];
  return validator ? validator() : false;
});

const openCancelDialog = (cardId = null) => {
  const plan = cardId
    ? pricingCardFor(cardId).cardPlan
    : currentPlanRow.value;
  confirmDialog.value = newConfirmDialog();
  confirmDialog.value.intent = "cancel";
  confirmDialog.value.checkbox = plan.recurring === false;
  confirmDialog.value.checkboxDisabled = plan.recurring === false;
  confirmDialog.value.cardId = cardId;
  confirmDialog.value.visible = true;
};

const openChangeQuantityDialog = (cardId) => {
  confirmDialog.value = newConfirmDialog();
  confirmDialog.value.intent = "change_quantity";
  confirmDialog.value.cardId = cardId;
  confirmDialog.value.quantity = Number(billing.value.currentPlan.quantity);
  confirmDialog.value.visible = true;
};

const handleCardBtnClicked = (cardId) => {
  const card = pricingCardFor(cardId);
  if (!admission.value) {
    redirectToLogin();
    return;
  }
  if (card.disabled) return;

  if (card.isCurrent && !card.isResumable) {
    openCancelDialog(cardId);
    return;
  }

  confirmDialog.value = newConfirmDialog();
  if (!card.requiresQuantity) {
    confirmDialog.value.intent = "free_trial_checkout";
  } else if (hasPlanAndIsActive.value) {
    confirmDialog.value.intent = "modify";
  } else {
    confirmDialog.value.intent = "checkout";
  }
  confirmDialog.value.cardId = cardId;
  confirmDialog.value.quantity = Number(billing.value.currentPlan?.quantity) || 1;
  confirmDialog.value.inviteCode = inviteCodeFromUrl;
  confirmDialog.value.showInviteCode = Boolean(inviteCodeFromUrl);
  validateDialogInviteCode();
  confirmDialog.value.visible = true;

};

const onDialogConfirmClicked = () => {
  if (confirmDialog.value.intent === "cancel") {
    cancelCurrentSubscription();
  } else if (confirmDialog.value.intent === "waitlist_join") {
    updateWaitlist(confirmDialog.value.email);
  } else {
    const cardId = confirmDialog.value.cardId;
    const quantity = confirmDialog.value.quantity;
    confirmDialog.value.loading = true;
    confirmDialog.value.error = null;
    checkoutOrChangePlan(
      cardId,
      quantity,
      dialogInviteCode.value,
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
