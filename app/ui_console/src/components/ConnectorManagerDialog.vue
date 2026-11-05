<template>
  <Dialog v-model:visible="visible" modal :header="$t(i18nKeys.header)" :style="{ width: '48rem', maxWidth: '90vw' }">
    <div
      v-if="loading && !profiles.length"
      class="flex"
      style="min-height: 12rem; align-items: center; justify-content: center;"
    >
      <i class="pi pi-spin pi-spinner text-2xl"></i>
    </div>
    <div v-else class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
      <Message v-if="i18nKeys.description" size="small" icon="pi pi-info-circle">
        {{ $t(i18nKeys.description) }}
      </Message>
      <Carousel
        :value="profiles"
        :orientation="isNarrowScreen ? 'vertical' : 'horizontal'"
        :num-visible="carouselNumVisible"
        :num-scroll="1"
        :show-indicators="false"
        :show-navigators="profiles.length > carouselNumVisible"
        vertical-view-port-height="11rem"
      >
        <template #item="slotProps">
          <div class="profile-card">
            <Avatar
              v-bind="avatarProps(slotProps.data.display_name || $t('default_agent'))"
              shape="circle"
              size="xlarge"
              class="profile-avatar"
            />
            <div class="profile-name">{{ slotProps.data.display_name || $t('default_agent') }}</div>
            <MultiSelect
              v-model="slotProps.data.rids"
              :options="connectors"
              optionLabel="name"
              optionValue="id"
              :optionDisabled="takenByOtherProfile(slotProps.data)"
              filter
              :selectionLimit="maxRidsPerReload"
              :placeholder="$t(i18nKeys.select)"
              :emptyMessage="$t('no_available_options')"
              :emptyFilterMessage="$t('no_available_options')"
              :disabled="loading"
              showClear
              fluid
            >
              <template #value="valueProps">
                <div v-if="valueProps.value?.length" class="flex items-center gap-2">
                  <div
                    v-for="c in valueProps.value.slice(0, 3).map(getConnectorById)"
                    :key="c.id"
                    class="flex items-center"
                  >
                    <img
                      v-if="!connectorIcon(c.provider).startsWith('pi ')"
                      :src="connectorIcon(c.provider)"
                      :alt="c.provider"
                      class="mr-2 connector-provider-icon"
                    />
                    <i v-else :class="[connectorIcon(c.provider), 'mr-2', 'connector-provider-fallback']"></i>
                    <span>{{ c.name }}</span>
                  </div>
                  <span v-if="valueProps.value.length > 3">
                    ...(+{{ valueProps.value.length - 3 }})
                  </span>
                </div>
                <span v-else>{{ valueProps.placeholder }}</span>
              </template>
              <template #option="optionProps">
                <div class="flex items-center">
                  <img
                    v-if="!connectorIcon(optionProps.option.provider).startsWith('pi ')"
                    :src="connectorIcon(optionProps.option.provider)"
                    :alt="optionProps.option.provider"
                    class="mr-2 connector-provider-icon"
                  />
                  <i
                    v-else
                    :class="[connectorIcon(optionProps.option.provider), 'mr-2', 'connector-provider-fallback']"
                  ></i>
                  <div>{{ optionProps.option.name }}</div>
                </div>
              </template>
            </MultiSelect>
          </div>
        </template>
      </Carousel>
      <Message v-if="connectors.length === 0 || error" severity="error" size="small" variant="simple" class="w-full">
        <template v-if="error">{{ error }}</template>
        <template v-else>
          {{ $t(i18nKeys.none) }}<a
            href="#"
            class="text-primary-500 hover:underline"
            @click.prevent="router.push({ path: '/connectors', query: { tab: props.table } })"
          >{{ $t(i18nKeys.goTo) }}</a>
        </template>
      </Message>
    </div>
    <template #footer>
      <div class="flex" style="gap: 2rem; justify-content: center; width: 100%;">
        <Button type="button" :label="$t('cancel')" severity="secondary" @click="visible = false" :disabled="loading" />
        <Button type="button" :label="$t(i18nKeys.submit || 'confirm')" @click="save" :loading="loading" :disabled="!isValid" />
      </div>
    </template>
  </Dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import { useTranslation } from 'i18next-vue'
import Dialog from 'primevue/dialog'
import MultiSelect from 'primevue/multiselect'
import Avatar from 'primevue/avatar'
import Carousel from 'primevue/carousel'
import Button from 'primevue/button'
import Message from 'primevue/message'
import { avatarProps } from './agentAvatar.js'

const props = defineProps({
  provisionApiPrefix: String,
  connectorsApiPrefix: String,
  connectorIcon: Function,
  mockConnectors: { type: Array, default: () => [] },
  // 'Connectors' binds messaging apps; 'Passwords' binds password managers.
  table: { type: String, default: 'Connectors' }
})
const emit = defineEmits(['submitted'])
const { t, i18next } = useTranslation()
const router = useRouter()
const visible = ref(false)
const loading = ref(false)
const error = ref('')
const provisionId = ref('')
// One entry per agent profile:
// { id: 'agent-research', display_name: 'Researcher', rids: [12] }
const profiles = ref([])
const connectors = ref([])
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const tableI18nKeys = {
  Connectors: {
    header: 'connect_im', select: 'select_connector', none: 'no_connectors_available',
    goTo: 'go_to_connectors', fetchError: 'err_fetch_connectors',
    saveError: 'err_connect_im_failed',
  },
  Passwords: {
    header: 'connect_passwords', description: 'connect_passwords_description', submit: 'send_password_grant',
    select: 'select_password', none: 'no_passwords_available',
    goTo: 'go_to_connectors', fetchError: 'err_fetch_passwords',
    saveError: 'err_connect_passwords_failed',
  },
}
const i18nKeys = computed(() => tableI18nKeys[props.table])
const maxRidsPerReload = parseInt(import.meta.env.VITE_MAX_RIDS_PER_RELOAD, 10) || 7
const isNarrowScreen = ref(window.matchMedia('(max-width: 640px)').matches)
window.matchMedia('(max-width: 640px)').onchange = (e) => { isNarrowScreen.value = e.matches }
const carouselNumVisible = computed(() => (isNarrowScreen.value ? 1 : 2))
const getConnectorById = (id) => connectors.value.find(c => c.id === id)
// Connector 12 picked for profile-A is disabled for profile-B until deselected in profile-A.
// Password managers are shareable: every agent may use the same vault.
const takenByOtherProfile = (current) => (connector) => props.table === 'Connectors' && profiles.value.some(profile =>
  profile.id !== current.id && profile.rids.includes(connector.id)
)

const isValid = computed(() => (
  !loading.value &&
  profiles.value.length > 0
))

// Localize by error code, never show the backend's English message:
// { detail: { code: 'reload_too_many_targets' } } -> t('error_code_reload_too_many_targets')
const errorText = (err, fallback) => {
  const code = err.response?.data?.detail?.code
  return code && i18next.exists(`error_code_${code}`) ? t(`error_code_${code}`) : t(fallback)
}

const fetchConnectors = async () => {
  const items = []
  while (true) {
    const { data } = await axios.get(`${props.connectorsApiPrefix}${props.table.toLowerCase()}`, {
      params: { offset: items.length, sort_field: 'used_by_total', sort_order: 1 }
    })
    items.push(...data.items)
    if (items.length >= data.total_records) return items
  }
}

const fetchBoundRids = async (profileId) => (
  await axios.get(`${props.provisionApiPrefix}sandbox/reload/${provisionId.value}`, {
    params: { table: props.table, profile_id: profileId }
  })
).data.rids

// Drop bound connector row IDs that were deleted. Keep this guard.
const toProfile = (agent, boundRids) => {
  const rids = boundRids.filter(id => getConnectorById(id))
  return { id: agent.id, display_name: agent.display_name, rids }
}

const open = async (id, agents) => {
  provisionId.value = id
  visible.value = true
  loading.value = true
  error.value = ''
  profiles.value = []
  connectors.value = []
  try {
    if (isLayoutDebug) {
      connectors.value = Math.random() > 0.5 ? [...props.mockConnectors] : []
      profiles.value = agents.map(agent => toProfile(agent, []))
    } else {
      connectors.value = await fetchConnectors()
      profiles.value = await Promise.all(
        agents.map(async agent => toProfile(agent, await fetchBoundRids(agent.id)))
      )
    }
    if (profiles.value.length === 0) {
      error.value = t('err_fetch_agents')
    }
  } catch (err) {
    console.error(err)
    error.value = errorText(err, i18nKeys.value.fetchError)
  } finally {
    loading.value = false
  }
}

const save = async () => {
  if (!isValid.value) return
  loading.value = true
  error.value = ''
  try {
    const res = await axios.put(
      `${props.provisionApiPrefix}sandbox/${props.table.toLowerCase()}/${provisionId.value}`,
      profiles.value.map(profile => ({ profile_id: profile.id, rids: profile.rids }))
    )
    visible.value = false
    emit('submitted', res)
  } catch (err) {
    console.error(err)
    error.value = errorText(err, i18nKeys.value.saveError)
  } finally {
    loading.value = false
  }
}

defineExpose({ open })
</script>

<style scoped>
.profile-card {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 1rem 0.25rem 0.25rem;
  height: 100%;
}

.profile-avatar {
  align-self: center;
}

/* Fixed height, like the name InputText in AgentManagerDialog, so "默认助手" and
   "Jandy" rows are equally tall and the selects below them line up. */
.profile-name {
  height: 1.5rem;
  line-height: 1.5rem;
  font-weight: 600;
  text-align: center;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* Carousel items share the row equally; without this, a long selection such as
   "Discord Bot, Telegram Assistant, Weixin" widens its item: 319px/319px -> 571px/319px. */
:deep(.p-carousel-item) {
  min-width: 0;
}

/* A single profile spans the whole dialog; cap its select at about one
   column wide (311px with two profiles) and center it: 640px -> 320px. */
.profile-card > .p-multiselect {
  max-width: 20rem;
  align-self: center;
}

.connector-provider-icon {
  width: 18px;
  height: 18px;
  object-fit: contain;
}

.connector-provider-fallback {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 1.125rem;
  width: 18px;
  height: 18px;
}

.p-dark .connector-provider-icon {
  filter: invert(1);
}
</style>
