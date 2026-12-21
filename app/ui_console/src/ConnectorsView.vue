<template>
  <Toast />
  <div class="connectors-view">
    <Toolbar class="connectors-toolbar" :key="`toolbar-${currentLanguage}`">
      <template #start>
        <div class="flex items-center gap-4">
          <i :class="toolbarIcon" class="toolbar-icon"></i>
          <SelectButton v-model="activeTabKey" :options="tabOptions" optionLabel="label" optionValue="value" :allowEmpty="false" @change="onTabChange" />
        </div>
      </template>
      <template #end>
        <div class="flex gap-2">
          <Button :label="tr('refresh')" icon="pi pi-refresh" severity="secondary" @click="refreshList" />
          <Button :label="tr('connect')" icon="pi pi-link" severity="primary" @click="onCreateClick" />
        </div>
      </template>
    </Toolbar>

    <div class="table-container">
      <!-- Models Table -->
      <DataTable v-if="activeTabKey === 'Models' && paginatedModels.length > 0" :key="`models-${currentLanguage}`" :value="paginatedModels" class="w-full" stripedRows>
        <Column field="name" style="min-width: 180px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('name')" style="font-weight: 700;">
              <i :class="sortIcon('name')"></i>
              <span>{{ tr('name') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <template v-if="!modelProviderIcon(slotProps.data.provider).startsWith('pi ')">
               <img :src="modelProviderIcon(slotProps.data.provider)" :alt="slotProps.data.provider" class="row-leading-icon-img" />
            </template>
            <i v-else :class="modelProviderIcon(slotProps.data.provider)" class="row-leading-icon"></i>
            <span v-if="editingId !== slotProps.data.id"
              class="editable-name"
              v-tooltip.top="tr('rename')"
              @click="startEditing(slotProps.data)"
            >
              {{ slotProps.data.name }}
            </span>
            <InputText
              v-else
              v-model="editingName"
              class="editable-input"
              v-focus
              @blur="stopEditing(slotProps.data)"
              @keydown.enter="stopEditing(slotProps.data)"
              @keydown.stop
              @click.stop
            />
          </template>
        </Column>

        <Column field="provider" style="min-width: 180px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('provider')" style="font-weight: 700;">
              <i :class="sortIcon('provider')"></i>
              <span>{{ tr('provider') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <span>{{ slotProps.data.provider }}</span>
          </template>
        </Column>

        <Column field="token" style="min-width: 160px">
          <template #header>
            <span style="font-weight: 700;">{{ tr('token') }}</span>
          </template>
          <template #body="slotProps">
            <code class="masked-token">{{ slotProps.data.redacted_token || '-' }}</code>
          </template>
        </Column>

        <Column field="created_at" style="min-width: 150px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('created_at')">
              <i :class="sortIcon('created_at')"></i>
              <span>{{ tr('created_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedCreatedAt ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedCreatedAt = !showDetailedCreatedAt"
                v-tooltip.top="tr('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!showDetailedCreatedAt">{{ formatTimeAgo(slotProps.data.created_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.data.created_at) }}</span>
          </template>
        </Column>

        <Column field="used_by" style="min-width: 140px">
          <template #header>
            <span style="font-weight: 700;">{{ tr('used_by') }}</span>
          </template>
          <template #body="slotProps">
            <div class="used-by-tags">
              <Tag
                v-for="s in slotProps.data.used_by"
                :key="usedByTagLabel(s)"
                :value="usedByTagLabel(s)"
                severity="secondary"
                rounded
              />
              <i v-if="hasMoreUsedBy(slotProps.data)" class="pi pi-ellipsis-h used-by-more"></i>
            </div>
          </template>
        </Column>

        <Column id="action" style="width: 5%; min-width: 60px">
          <template #body="slotProps">
            <div class="action-buttons">
              <Button
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                @click="openActionMenu($event, slotProps.data)"
              />
            </div>
          </template>
        </Column>
      </DataTable>

      <div v-else-if="activeTabKey === 'Models' && !isInitialDebouncing" class="placeholder-container">
        <img :src="modelsPlaceholder" :alt="tr('models')" class="placeholder-image" />
        <Button :label="$t('create_first_model')" severity="primary" @click="onCreateClick" />
      </div>

      <!-- Connectors Table -->
      <DataTable v-else-if="paginatedConnectors.length > 0" :key="`${activeTabKey}-${currentLanguage}`" :value="paginatedConnectors" class="w-full" stripedRows>
        <Column field="name" style="min-width: 180px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('name')" style="font-weight: 700;">
              <i :class="sortIcon('name')"></i>
              <span>{{ tr('name') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <template v-if="!connectorProviderIcon(slotProps.data.provider).startsWith('pi ')">
               <img :src="connectorProviderIcon(slotProps.data.provider)" :alt="slotProps.data.provider" class="row-leading-icon-img" />
            </template>
            <i v-else :class="connectorProviderIcon(slotProps.data.provider)" class="row-leading-icon"></i>
            <span v-if="editingId !== slotProps.data.id"
              class="editable-name"
              v-tooltip.top="tr('rename')"
              @click="startEditing(slotProps.data)"
            >
              {{ slotProps.data.name }}
            </span>
            <InputText
              v-else
              v-model="editingName"
              class="editable-input"
              v-focus
              @blur="stopEditing(slotProps.data)"
              @keydown.enter="stopEditing(slotProps.data)"
              @keydown.stop
              @click.stop
            />
          </template>
        </Column>

        <Column field="provider" style="min-width: 180px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('provider')" style="font-weight: 700;">
              <i :class="sortIcon('provider')"></i>
              <span>{{ tr('provider') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <template v-if="!connectorProviderIcon(slotProps.data.provider).startsWith('pi ')">
               <img :src="connectorProviderIcon(slotProps.data.provider)" :alt="slotProps.data.provider" class="row-leading-icon-img" />
            </template>
            <i v-else :class="connectorProviderIcon(slotProps.data.provider)" class="row-leading-icon"></i>
            <span>{{ providerLabel(slotProps.data.provider) }}</span>
          </template>
        </Column>

        <Column field="token" style="min-width: 160px">
          <template #header>
            <span style="font-weight: 700;">{{ tr('token') }}</span>
          </template>
          <template #body="slotProps">
            <code class="masked-token">{{ slotProps.data.redacted_token || '-' }}</code>
          </template>
        </Column>

        <Column field="created_at" style="min-width: 150px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('created_at')">
              <i :class="sortIcon('created_at')"></i>
              <span>{{ tr('created_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedCreatedAt ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedCreatedAt = !showDetailedCreatedAt"
                v-tooltip.top="tr('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!showDetailedCreatedAt">{{ formatTimeAgo(slotProps.data.created_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.data.created_at) }}</span>
          </template>
        </Column>

        <Column field="used_by" style="min-width: 140px">
          <template #header>
            <span style="font-weight: 700;">{{ tr('used_by') }}</span>
          </template>
          <template #body="slotProps">
            <div class="used-by-tags">
              <Tag
                v-for="s in slotProps.data.used_by"
                :key="usedByTagLabel(s)"
                :value="usedByTagLabel(s)"
                severity="secondary"
                rounded
              />
              <i v-if="hasMoreUsedBy(slotProps.data)" class="pi pi-ellipsis-h used-by-more"></i>
            </div>
          </template>
        </Column>

        <Column id="action" style="width: 5%; min-width: 60px">
          <template #body="slotProps">
            <div class="action-buttons">
              <Button
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                @click="openActionMenu($event, slotProps.data)"
              />
            </div>
          </template>
        </Column>
      </DataTable>

      <div v-else-if="activeTabKey === 'Passwords' && !isInitialDebouncing" class="placeholder-container">
        <img :src="passwordsPlaceholder" :alt="tr('password_managers')" class="placeholder-image" />
        <Button :label="$t('create_first_password')" severity="primary" @click="onCreateClick" />
      </div>

      <div v-else-if="!isInitialDebouncing" class="placeholder-container">
        <img :src="connectorsPlaceholder" :alt="tr('im_connectors')" class="placeholder-image" />
        <Button :label="$t('create_first_connector')" severity="primary" @click="onCreateClick" />
      </div>

      <Paginator
        v-if="activeTotalRecords > itemsPerPage"
        :rows="itemsPerPage"
        :totalRecords="activeTotalRecords"
        :first="currentPage * itemsPerPage"
        @page="onPageChange"
        :template="{ default: 'PrevPageLink PageLinks NextPageLink' }"
      />

      <ActionMenu ref="actionMenu" :model="actionItems" />

      <!-- Create Dialog -->
      <Dialog v-model:visible="createForm.visible" modal
        :header="tr(`${activeTabKey}.create.title`)"
        :style="{ width: '30rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <template v-if="activeTabKey === 'Models'">
            <div class="flex flex-col gap-1">
              <span id="model_provider">{{ tr('provider') }}</span>
              <Select
                aria-labelledby="model_provider"
                v-model="createForm.provider"
                :options="modelProviderOptions"
                optionLabel="label"
                optionValue="value"
                @change="onProviderChange"
              >
              <template #value="slotProps">
                <div v-if="slotProps.value" class="flex items-center gap-2">
                  <template v-if="!modelProviderIcon(slotProps.value).startsWith('pi ')">
                    <img :src="modelProviderIcon(slotProps.value)" class="dropdown-icon" />
                  </template>
                  <i v-else :class="modelProviderIcon(slotProps.value)" class="dropdown-icon-i"></i>
                  <span>{{ modelProviderOptions.find(o => o.value === slotProps.value)?.label }}</span>
                </div>
              </template>
              <template #option="slotProps">
                <div class="flex items-center gap-2">
                  <template v-if="!modelProviderIcon(slotProps.option.value).startsWith('pi ')">
                    <img :src="modelProviderIcon(slotProps.option.value)" class="dropdown-icon" />
                  </template>
                  <i v-else :class="modelProviderIcon(slotProps.option.value)" class="dropdown-icon-i"></i>
                  <span>{{ slotProps.option.label }}</span>
                </div>
              </template>
              </Select>
            </div>

            <template v-if="createForm.provider">
              <div v-if="createForm.modelSetup.oauth && !createForm.modelSetup.isOAuthDone" class="flex flex-col gap-1">
                <a
                  :href="createForm.modelSetup.oauth.url"
                  target="_blank"
                  rel="noopener noreferrer"
                  class="text-primary-500 hover:underline"
                >
                  {{ tr('oauth_open_login_page') }} <i class="pi pi-external-link"></i>
                </a>
                <small v-if="createForm.modelSetup.oauth.userCode" class="text-surface-500 dark:text-surface-400">
                  {{ tr('oauth_device_code_help', { code: createForm.modelSetup.oauth.userCode }) }}
                </small>
                <small v-else class="text-surface-500 dark:text-surface-400">
                  {{ tr('oauth_callback_url_help') }}
                </small>
              </div>
              <template v-for="([keyName, keyDef], index) in Object.entries(createForm.keysSchema)" :key="keyName">
                <div
                  v-if="keyName !== 'model_id' || createForm.modelSetup.isOAuthDone"
                  v-show="!collapsedKeys.includes(keyName)"
                  class="flex flex-col gap-1"
                >
                  <Button
                    v-if="keyDef.type === 'separator'"
                    :label="tr(keyName)"
                    :icon="createForm.keyValues[keyName] ? 'pi pi-chevron-down' : 'pi pi-chevron-right'"
                    text
                    severity="secondary"
                    size="small"
                    style="align-self: flex-start"
                    @click="createForm.keyValues[keyName] = !createForm.keyValues[keyName]"
                  />
                  <template v-else>
                    <label :for="`model_${keyName}`">
                      {{ tr(keyName) }}
                      <span v-if="!keyDef.required" class="text-surface-500 dark:text-surface-400">({{ tr('optional') }})</span>
                    </label>
                    <Select
                      v-if="keyName === 'model_id'"
                      :inputId="`model_${keyName}`"
                      v-model="createForm.keyValues[keyName]"
                      :options="createForm.modelSetup.modelIds"
                      editable
                      :loading="createForm.modelSetup.modelIdsLoading"
                      :invalid="createForm.errorField === keyName"
                      @focus="createForm.modelSetup.loadModelIds()"
                    />
                    <SelectButton
                      v-else-if="keyDef.type === 'select'"
                      :id="`model_${keyName}`"
                      v-model="createForm.keyValues[keyName]"
                      :options="keyDef.options"
                      optionLabel="label"
                      optionValue="value"
                      :allowEmpty="false"
                    />
                    <InputText
                      v-else
                      :id="`model_${keyName}`"
                      v-model="createForm.keyValues[keyName]"
                      autocomplete="off"
                      :placeholder="keyDef.placeholder"
                      :invalid="createForm.errorField === keyName"
                      :disabled="keyName === 'callback_url' && createForm.modelSetup.isOAuthDone"
                      :autofocus="index === 0"
                      @keydown.enter.prevent.stop="onDialogConfirmClick(createForm)"
                    />
                    <small v-if="keyName === 'model_id'" class="text-surface-500 dark:text-surface-400">
                      {{ tr('model_id_help') }}
                    </small>
                  </template>
                </div>
              </template>
            </template>
          </template>

          <template v-else>
            <Message v-if="activeTabKey === 'Connectors'" size="small" icon="pi pi-info-circle">
              <span v-html="tr('connector_tutorial_notice', { url: connectorTutorialUrl() })" />
            </Message>
            <div class="flex flex-col gap-1">
              <span id="connector_provider">{{ tr('provider') }}</span>
              <Select
                aria-labelledby="connector_provider"
                v-model="createForm.provider"
                :options="activeProviderOptions"
                optionLabel="label"
                optionValue="value"
                @change="onProviderChange"
              >
              <template #value="slotProps">
                <div v-if="slotProps.value" class="flex items-center gap-2">
                  <template v-if="!connectorProviderIcon(slotProps.value).startsWith('pi ')">
                    <img :src="connectorProviderIcon(slotProps.value)" class="dropdown-icon" />
                  </template>
                  <i v-else :class="connectorProviderIcon(slotProps.value)" class="dropdown-icon-i"></i>
                  <span>{{ activeProviderOptions.find(o => o.value === slotProps.value)?.label }}</span>
                </div>
              </template>
              <template #option="slotProps">
                <div class="flex items-center gap-2 w-full">
                  <template v-if="!connectorProviderIcon(slotProps.option.value).startsWith('pi ')">
                    <img :src="connectorProviderIcon(slotProps.option.value)" class="dropdown-icon" />
                  </template>
                  <i v-else :class="connectorProviderIcon(slotProps.option.value)" class="dropdown-icon-i"></i>
                  <span>{{ slotProps.option.label }}</span>
                  <b
                    v-if="slotProps.option.recommended"
                    class="ml-auto recommended-badge"
                  >{{ tr('recommended') }}</b>
                </div>
              </template>
              </Select>
            </div>

            <template v-if="createForm.provider === 'Weixin'">
            </template>

            <template v-else-if="createForm.provider">
              <div v-if="createForm.provider === 'Slack'" class="flex flex-col gap-1">
                <label for="slack_manifest">{{ tr('slack_manifest') }}</label>
                <div class="flex gap-2 w-full items-stretch">
                  <Textarea
                    id="slack_manifest"
                    :value="slackManifestText"
                    rows="7"
                    readonly
                    class="prompt-textarea"
                  />
                  <Button icon="pi pi-copy" severity="secondary" @click="copySlackManifest" :disabled="!slackManifestText" v-tooltip.top="tr('copy')" />
                </div>
              </div>

              <div
                v-for="([keyName, keyDef], index) in Object.entries(createForm.keysSchema)"
                :key="keyName"
                v-show="!collapsedKeys.includes(keyName)"
                class="flex flex-col gap-1"
              >
                <Button
                  v-if="keyDef.type === 'separator'"
                  :label="tr(keyName)"
                  :icon="createForm.keyValues[keyName] ? 'pi pi-chevron-down' : 'pi pi-chevron-right'"
                  text
                  severity="secondary"
                  size="small"
                  style="align-self: flex-start"
                  @click="createForm.keyValues[keyName] = !createForm.keyValues[keyName]"
                />
                <div v-else-if="keyDef.type === 'checkbox'" class="flex items-center gap-2">
                  <Checkbox
                    :inputId="`connector_${keyName}`"
                    v-model="createForm.keyValues[keyName]"
                    binary
                  />
                  <label :for="`connector_${keyName}`">{{ tr(keyName) }}</label>
                </div>
                <template v-else>
                  <label :for="`connector_${keyName}`">
                    {{ tr(keyName) }}
                    <span v-if="!keyDef.required" class="text-surface-500 dark:text-surface-400">({{ tr('optional') }})</span>
                  </label>
                  <SelectButton
                    v-if="keyDef.type === 'select'"
                    :id="`connector_${keyName}`"
                    v-model="createForm.keyValues[keyName]"
                    :options="keyDef.options"
                    optionLabel="label"
                    optionValue="value"
                    :allowEmpty="false"
                  />
                  <Password
                    v-else-if="keyDef.secret"
                    :inputId="`connector_${keyName}`"
                    v-model="createForm.keyValues[keyName]"
                    :feedback="false"
                    toggleMask
                    fluid
                    :inputProps="{ autocomplete: 'new-password' }"
                    :invalid="createForm.errorField === keyName"
                    @keydown.enter.prevent.stop="onDialogConfirmClick(createForm)"
                  />
                  <InputText
                    v-else
                    :id="`connector_${keyName}`"
                    v-model="createForm.keyValues[keyName]"
                    autocomplete="off"
                    :placeholder="keyDef.placeholder"
                    :disabled="isKeyDisabled(keyName, keyDef)"
                    :invalid="createForm.errorField === keyName"
                    :autofocus="index === 0"
                    @keydown.enter.prevent.stop="onDialogConfirmClick(createForm)"
                  />
                </template>
              </div>
            </template>
          </template>

          <Message v-if="createForm.error" size="small" severity="error" variant="simple">
            {{ createForm.error }}
          </Message>
          <Message v-else-if="createForm.modelSetup?.modelTested" size="small" severity="success" icon="pi pi-check-circle">
            {{ tr('model_test_succeeded') }}
          </Message>
          <small v-else-if="createForm.helpKey" class="text-surface-500 dark:text-surface-400" v-html="tr(createForm.helpKey)" />
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="tr('cancel')" severity="secondary" @click="createForm.visible = false" :disabled="createForm.loading"></Button>
          <Button type="button" :label="tr(createForm.modelSetup?.confirmBtnKey ?? 'connect')" @click="onDialogConfirmClick(createForm)"
            :disabled="createForm.loading || !createForm.provider" :loading="createForm.loading"></Button>
        </div>
      </Dialog>

      <!-- Weixin QR Dialog -->
      <Dialog v-model:visible="weixinDialog.visible" modal :header="tr('weixin_qr_bind')" :style="{ width: '28rem', maxWidth: '90vw' }" @hide="closeWeixinDialog">
        <div class="weixin-qr-dialog">
          <img v-if="weixinDialog.imageUrl" :src="weixinDialog.imageUrl" :alt="tr('weixin_qr_bind')" class="weixin-qr-image" />
          <i v-else class="pi pi-spin pi-spinner weixin-qr-spinner"></i>
          <Message v-if="weixinDialog.error" size="small" severity="error" variant="simple">
            {{ weixinDialog.error }}
          </Message>
          <small v-else class="text-surface-500 dark:text-surface-400">{{ tr(weixinDialog.statusKey) }}</small>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center; margin-top: 1.5rem;">
          <Button type="button" :label="tr('cancel')" severity="secondary" @click="closeWeixinDialog" :disabled="weixinDialog.loading"></Button>
        </div>
      </Dialog>

      <!-- Confirm Dialog -->
      <Dialog v-model:visible="confirmDialog.visible" modal
        :header="tr(`${activeTabKey}.delete.title`)"
        :style="{ width: '32rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <span style="word-break: break-word; line-height: 1.6;"
            v-html="tr(`${activeTabKey}.delete.prompt`, {
              subject: confirmDialog.subject
            })"></span>
          <Message v-if="confirmDialog.error" size="small" severity="error" variant="simple" class="mt-2">
            {{ confirmDialog.error }}
          </Message>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="tr('cancel')" severity="secondary" @click="confirmDialog.visible = false" :disabled="confirmDialog.loading"></Button>
          <Button type="button" :label="tr('confirm')" severity="danger" :loading="confirmDialog.loading"
                  :disabled="confirmDialog.loading" @click="onDialogConfirmClick(confirmDialog)" autofocus></Button>
        </div>
      </Dialog>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { useTranslation } from 'i18next-vue'
import { useTimeFormat } from './components/format.js'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import DataTable from 'primevue/datatable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import SelectButton from 'primevue/selectbutton'
import Select from 'primevue/select'
import Checkbox from 'primevue/checkbox'
import Tooltip from 'primevue/tooltip'
import InputText from 'primevue/inputtext'
import Textarea from 'primevue/textarea'
import Password from 'primevue/password'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import Toast from 'primevue/toast'
import Paginator from 'primevue/paginator'
import { useToast } from 'primevue/usetoast'
import { z } from 'zod'
import openaiIcon from './assets/openai.svg'
import openrouterIcon from './assets/openrouter.svg'
import nousIcon from './assets/nous.svg'
import opencodeZenIcon from './assets/opencode.ico'
import commandcodeIcon from './assets/commandcode.svg'
import weixinIcon from './assets/weixin.svg'
import naonaoIcon from './assets/naonao.png'
import larkIcon from './assets/lark.svg'
import lineIcon from './assets/line.png'
import buzzIcon from './assets/buzz.svg'
import mimoIcon from './assets/mimo.svg'
import xaiIcon from './assets/xai.svg'
import highclawsIcon from './assets/highclaws.svg'
import bitwardenIcon from './assets/bitwarden.svg'
import onepasswordIcon from './assets/onepassword.svg'
import modelsPlaceholder from './assets/models-placeholder.png'
import connectorsPlaceholder from './assets/connectors-placeholder.png'
import passwordsPlaceholder from './assets/passwords-placeholder.png'
import ActionMenu from './components/ActionMenu.vue'

const { t, i18next } = useTranslation()
const { formatTimeAgo, formatDetailedTime } = useTimeFormat()
const toast = useToast()
const route = useRoute()
const router = useRouter()
const isInitialDebouncing = ref(true)
const currentLanguage = ref(i18next.language)
const onLanguageChanged = (lng) => {
  currentLanguage.value = lng
}
const tr = (key, options) => {
  currentLanguage.value
  return t(key, options)
}
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const apiPrefix = import.meta.env.VITE_CONNECTORS_API_PREFIX

const connectorTutorialUrl = () => {
  const theme = document.documentElement.classList.contains('p-dark') ? 'dark' : 'light'
  const path = Object.keys(import.meta.glob('../tutorial/*/008-*/001-*.md')).find(
    (path) => path.startsWith(`../tutorial/${i18next.resolvedLanguage}/`)
  )
  return path
    .replace('../tutorial', import.meta.env.VITE_TUTORIAL_BASE_URL)
    .replace('.md', `.html?theme=${theme}`)
}

// --- Tab Switching ---
const tabOptions = computed(() => [
  { label: tr('im_connectors'), value: 'Connectors' },
  { label: tr('models'), value: 'Models' },
  { label: tr('password_managers'), value: 'Passwords' }
])
const activeTabKey = ref('Connectors')
if (tabOptions.value.some(option => option.value === route.query.tab)) {
  activeTabKey.value = route.query.tab
}
const toolbarIcon = computed(() => ({
  Models: 'pi pi-microchip-ai',
  Connectors: 'pi pi-comment',
  Passwords: 'pi pi-key',
}[activeTabKey.value]))

const onTabChange = () => {
  router.replace({
    query: {
      ...route.query,
      tab: activeTabKey.value,
    },
  })
  currentPage.value = 0
  sortField.value = 'created_at'
  sortOrder.value = -1
  editingId.value = null
  refreshList()
}

// --- Formatters ---
const hasMoreUsedBy = (item) => (item.used_by?.length || 0) < (item.used_by_total || 0)
const currentUserUid = ref(null)
const usedByTagLabel = (value) => (
  value.user_uid === currentUserUid.value
  ? value.name
  : `${value.user_uid}/${value.name}`
)

const modelProviderIcon = (provider) => {
  const icons = {
    openrouter: openrouterIcon,
    nous: nousIcon,
    'opencode-zen': opencodeZenIcon,
    'opencode-go': opencodeZenIcon,
    commandcode: commandcodeIcon,
    'openai-codex': openaiIcon,
    'xai-oauth': xaiIcon,
    highclaws: highclawsIcon,
    'mimo-tokenplan': mimoIcon,
  }
  return icons[provider] || openaiIcon
}

const connectorProviderIcon = (provider) => {
  const icons = {
    Discord: 'pi pi-discord',
    NaoNao: naonaoIcon,
    Weixin: weixinIcon,
    Telegram: 'pi pi-telegram',
    Slack: 'pi pi-slack',
    Feishu: larkIcon,
    Line: lineIcon,
    Photon: 'pi pi-apple',
    Buzz: buzzIcon,
    Bitwarden: bitwardenIcon,
    OnePassword: onepasswordIcon,
  }
  return icons[provider] || 'pi pi-link'
}
// Only password providers need a display label: OnePassword -> 1Password.
const providerLabel = (provider) => (
  getProviderOption(passwordProviderOptions.value, provider)?.label || provider
)

const mockPasswords = [
  {
    id: 'p1',
    name: 'Bitwarden',
    provider: 'Bitwarden',
    redacted_token: 'user.1...9a7c2e',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 2).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox A' }]
  },
  {
    id: 'p2',
    name: 'OnePassword',
    provider: 'OnePassword',
    redacted_token: 'ops_ey...Q0fX2k',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 5).toISOString(),
    used_by: []
  }
]

const mockModels = [
  {
    id: 'm1',
    name: 'gpt-4o',
    provider: 'openrouter',
    model_id: 'openai/gpt-4o',
    redacted_token: 'sk-mod...890xyz',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 14).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox A' }, { user_uid: 'u1', name: 'Sandbox C' }, { user_uid: 'u2', name: 'Sandbox G' }],
    used_by_total: 3
  },
  {
    id: 'm2',
    name: 'zen-sonnet',
    provider: 'opencode-zen',
    model_id: 'anthropic/claude-3-5-sonnet',
    redacted_token: 'sk-zen...abcdef',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox B' }]
  },
  {
    id: 'm3',
    name: 'codex-oauth',
    provider: 'openai-codex',
    model_id: 'gpt-5-codex',
    redacted_token: 'oauth-...445566',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 30).toISOString(),
    used_by: []
  },
  {
    id: 'm4',
    name: 'qwen-router',
    provider: 'openrouter',
    model_id: 'qwen/qwen3-coder',
    redacted_token: 'sk-rou...667788',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 2).toISOString(),
    used_by: [{ user_uid: 'u2', name: 'Sandbox E' }]
  },
  {
    id: 'm5',
    name: 'zen-haiku',
    provider: 'opencode-zen',
    model_id: 'anthropic/claude-3-5-haiku',
    redacted_token: 'sk-zen...bbccdd',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 4).toISOString(),
    used_by: []
  },
  {
    id: 'm6',
    name: 'mimo-tokenplan',
    provider: 'mimo-tokenplan',
    model_id: 'mimo-tokenplan/tokenplan',
    redacted_token: 'sk-mim...123456',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 1).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox F' }]
  },
  {
    id: 'm7',
    name: 'grok-oauth',
    provider: 'xai-oauth',
    model_id: 'grok-4.3',
    redacted_token: 'xai-rt...a1b2c3',
    created_at: new Date(Date.now() - 1000 * 60 * 30).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox A' }]
  },
  {
    id: 'm8',
    name: 'llama-custom',
    provider: 'custom-openai',
    model_id: 'llama-3.3-70b',
    redacted_token: 'sk-cus...9f8e7d',
    created_at: new Date(Date.now() - 1000 * 60 * 10).toISOString(),
    used_by: []
  }
]

// A subset of GET /public/schema/models for the create dialog.
const mockModelSchemas = [
  {
    provider: 'openrouter', label: 'OpenRouter', auth_method: 'token',
    fields: { model_id: { required: true } }, key: { key: { required: true } },
  },
  {
    provider: 'openai-codex', label: 'OpenAI Codex (OAuth)', auth_method: 'oauth_codex',
    fields: { model_id: { required: true } }, key: {},
  },
  {
    provider: 'xai-oauth', label: 'xAI Grok (OAuth)', auth_method: 'oauth_xai',
    fields: { model_id: { required: true, validator: '^grok-\\S+$' } }, key: {},
  },
  {
    provider: 'custom-openai', label: 'OpenAI-compatible', auth_method: 'token',
    fields: {
      custom_base_url: { required: true, validator: '^https?://\\S+$' },
      model_id: { required: true },
      advanced_options: { type: 'separator' },
      api_mode: {
        type: 'select', required: true, default: 'chat_completions',
        options: [
          { label: 'Chat Completions', value: 'chat_completions' },
          { label: 'Responses', value: 'codex_responses' },
        ],
      },
    },
    key: { key: { required: true } },
  },
]

const mockConnectorSchemas = [
  {
    provider: 'Discord', label: 'Discord',
    key: { bot_token: { required: true }, advanced_options: { type: 'separator' }, home_channel: {} },
  },
]

const mockConnectors = [
  {
    id: 'c1',
    name: 'telegram-dev',
    provider: 'Telegram',
    channel: 'dev',
    redacted_token: 'tg_112...667788',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 3).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox C' }]
  },
  {
    id: 'c2',
    name: 'Discord',
    provider: 'Discord',
    channel: 'prod',
    redacted_token: 'tok_ab...890xyz',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox A' }]
  },
  {
    id: 'c3',
    name: 'Discord',
    provider: 'Discord',
    channel: 'alerts',
    redacted_token: 'tok_98...abcdef',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 30).toISOString(),
    used_by: [{ user_uid: 'u1', name: 'Sandbox B' }, { user_uid: 'u2', name: 'Sandbox D' }, { user_uid: 'u2', name: 'Sandbox H' }],
    used_by_total: 4
  },
  {
    id: 'c4',
    name: 'Slack',
    provider: 'Slack',
    channel: 'U068MJ5PZJ8',
    redacted_token: 'xoxb-6...aHJT',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 6).toISOString(),
    used_by: []
  },
  {
    id: 'c5',
    name: 'Weixin',
    provider: 'Weixin',
    channel: 'wx_updates',
    redacted_token: 'wx_abc...123456',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 12).toISOString(),
    used_by: [{ user_uid: 'u2', name: 'Sandbox E' }]
  },
  {
    id: 'c6',
    name: 'Buzz',
    provider: 'Buzz',
    channel: 'relay',
    redacted_token: 'lzq1...7f3a',
    created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 2).toISOString(),
    used_by: [{ user_uid: 'u2', name: 'Sandbox F' }]
  }
]

const allModels = ref([])
// Holds the active tab's list: IM connectors or password managers.
const allConnectors = ref([])

// --- Sorting ---
const sortField = ref('created_at')
const sortOrder = ref(-1)

const debugSorted = (source) => {
  const items = [...source]
  items.sort((a, b) => {
    let valA = a[sortField.value]
    let valB = b[sortField.value]
    if (sortField.value === 'name' || sortField.value === 'provider') {
      valA = (valA || '').toLowerCase()
      valB = (valB || '').toLowerCase()
      return sortOrder.value * valA.localeCompare(valB)
    }
    valA = new Date(valA || 0).getTime()
    valB = new Date(valB || 0).getTime()
    return sortOrder.value * (valA - valB)
  })
  return items
}

const sortedModels = computed(() => isLayoutDebug ? debugSorted(allModels.value) : allModels.value)
const sortedConnectors = computed(() => {
  if (isLayoutDebug) {
    return debugSorted(allConnectors.value)
  } else {
    return allConnectors.value
  }
})
const totalModels = ref(0)
const totalConnectors = ref(0)

const toggleSort = (field) => {
  if (sortField.value === field) {
    sortOrder.value = sortOrder.value === 1 ? -1 : 1
  } else {
    sortField.value = field
    sortOrder.value = field === 'created_at' ? -1 : 1
  }
  currentPage.value = 0
  refreshList()
}

const sortIcon = (field) => {
  if (sortField.value !== field) return 'pi pi-sort text-surface-400'
  return sortOrder.value === 1
    ? 'pi pi-sort-amount-up-alt text-primary-500'
    : 'pi pi-sort-amount-down text-primary-500'
}

// --- Pagination ---
const itemsPerPage = ref(isLayoutDebug ? 3 : 10)
const currentPage = ref(0)

const activeTotalRecords = computed(() => {
  if (activeTabKey.value === 'Models' && isLayoutDebug) {
    return sortedModels.value.length
  } else if (activeTabKey.value === 'Models') {
    return totalModels.value
  } else if (isLayoutDebug) {
    return sortedConnectors.value.length
  } else {
    return totalConnectors.value
  }
})

const paginatedModels = computed(() => {
  if (!isLayoutDebug) return sortedModels.value
  const start = currentPage.value * itemsPerPage.value
  return sortedModels.value.slice(start, start + itemsPerPage.value)
})

const paginatedConnectors = computed(() => {
  if (!isLayoutDebug) return sortedConnectors.value
  const start = currentPage.value * itemsPerPage.value
  return sortedConnectors.value.slice(start, start + itemsPerPage.value)
})

const onPageChange = (event) => {
  currentPage.value = event.page
  refreshList()
}

// --- Tooltip ---
const vTooltip = Tooltip
const vFocus = {
  mounted: (el) => el.focus()
}

// --- Form State ---
const showDetailedCreatedAt = ref(false)
const editingId = ref(null)
const editingName = ref('')

// Providers and their create fields per tab, as accepted by the connectors
// service. Empty until fetchProviderSchemas resolves.
const providerSchemas = ref({ Models: [], Connectors: [], Passwords: [] })
const fetchProviderSchemas = async () => {
  if (isLayoutDebug) {
    providerSchemas.value = { Models: mockModelSchemas, Connectors: mockConnectorSchemas, Passwords: [] }
    return
  }
  const [models, connectors, passwords] = await Promise.all(
    ['models', 'connectors', 'passwords'].map(
      (kind) => axios.get(`/connectors/public/schema/${kind}`)
    )
  )
  providerSchemas.value = {
    Models: models.data,
    Connectors: connectors.data,
    Passwords: passwords.data
  }
}

// { disabled_when: 'allow_all_users' } -> { disabled: (v) => v.allow_all_users }
const formFields = (fields) => Object.fromEntries(
  Object.entries(fields).map(([name, { disabled_when, ...def }]) => [
    name,
    disabled_when ? { ...def, disabled: (v) => v[disabled_when] } : def
  ])
)

// A model's form fields differ from its request fields: api_token is sent as
// key.key, and callback_url to the OAuth login, which returns the whole key.
const modelProviderOptions = computed(() => providerSchemas.value.Models.map((entry) => {
  const { custom_base_url, ...fields } = entry.fields
  return {
    label: entry.label,
    value: entry.provider,
    authMethod: entry.auth_method,
    keysSchema: {
      ...(custom_base_url
        ? {
            custom_base_url: {
              ...custom_base_url,
              placeholder: 'https://api.example.com/v1'
            }
          }
        : {}),
      ...(entry.auth_method.startsWith('oauth_') ? {} : { api_token: entry.key.key }),
      ...(entry.auth_method === 'oauth_codex'
        ? {
            callback_url: {
              required: true,
              placeholder: 'http://localhost:1455/auth/callback?code=...'
            }
          }
        : {}),
      ...fields
    }
  }
}))

// A QR login provider has no fields to type in.
const keyProviderOptions = (entries) => entries.map((entry) => ({
  label: entry.label,
  value: entry.provider,
  recommended: entry.recommended,
  keysSchema: entry.qr_login ? {} : formFields(entry.key)
}))
const connectorProviderOptions = computed(
  () => keyProviderOptions(providerSchemas.value.Connectors)
)
const passwordProviderOptions = computed(
  () => keyProviderOptions(providerSchemas.value.Passwords)
)

// Each tab only offers its own providers: a messaging tab must not list Bitwarden.
const activeProviderOptions = computed(() => ({
  Models: modelProviderOptions.value,
  Connectors: connectorProviderOptions.value,
  Passwords: passwordProviderOptions.value,
}[activeTabKey.value]))

const getProviderOption = (options, value) => options.find(option => option.value === value)

const onProviderChange = () => {
  createForm.submitted = false
  createForm.error = null
  createForm.errorField = ''
  const cloneKeysSchema = {
    ...(getProviderOption(activeProviderOptions.value, createForm.provider)?.keysSchema || {})
  }
  createForm.keysSchema = cloneKeysSchema
  createForm.keyValues = {}
  for (const [keyName, keyDef] of Object.entries(createForm.keysSchema)) {
    createForm.keyValues[keyName] = keyDef.default ?? ''
  }

  createForm.modelSetup = null
  if (activeTabKey.value === 'Models') {
    if (createForm.provider) {
      createForm.modelSetup = new ModelSetup()
      if (createForm.modelSetup.isOAuth) createForm.modelSetup.startOAuth()
    }
  } else if (activeTabKey.value === 'Passwords') {
    createForm.helpKey = createForm.provider ? '' : 'create_password_help'
  } else if (activeTabKey.value === 'Connectors') {
    if (createForm.provider === 'Weixin') {
      createForm.helpKey = 'weixin_qr_help'
    } else if (createForm.provider === 'Slack') {
      fetchSlackManifest()
      createForm.helpKey = 'create_slack_connector_help'
    } else if (createForm.provider === 'Buzz') {
      createForm.helpKey = 'create_buzz_connector_help'
    } else {
      createForm.helpKey = 'create_connector_help'
    }
  }
}

const collapsedKeys = computed(() => {
  const keys = Object.keys(createForm.keysSchema)
  const index = keys.findIndex((keyName) => createForm.keysSchema[keyName].type === 'separator')
  return (index < 0 || createForm.keyValues[keys[index]]) ? [] : keys.slice(index + 1)
})

// Returns whether the field is disabled, and clears its value on the
// transition to disabled so stale input is never submitted.
const isKeyDisabled = (keyName, keyDef) => {
  if (!keyDef.disabled?.(createForm.keyValues)) return false
  const reset = keyDef.default ?? ''
  if (createForm.keyValues[keyName] !== reset) {
    createForm.keyValues[keyName] = reset
  }
  return true
}


const onCreateClick = () => {
  createForm.helpKey = ''
  createForm.provider = null
  onProviderChange()
  createForm.error = null
  createForm.errorField = ''
  createForm.loading = false
  createForm.apiParams = () => {
    if (activeTabKey.value === 'Models') {
      const providerOption = getProviderOption(modelProviderOptions.value, createForm.provider)
      const authMethod = providerOption.authMethod
      const modelId = createForm.keyValues.model_id.trim()
      const customBaseUrl = String(createForm.keyValues.custom_base_url || '').trim()
      return {
        method: 'post',
        url: `${apiPrefix}models`,
        data: {
          // The admin's (uid 1) models are shared; "_" hides a new one from users until renamed.
          name: currentUserUid.value === 1
            ? '_' + modelId.split('/').pop()
            : providerOption.value,
          provider: providerOption.value,
          model_id: modelId,
          custom_base_url: customBaseUrl || null,
          api_mode: createForm.keyValues.api_mode,
          auth_method: authMethod,
          key: createForm.modelSetup.key
        }
      }
    } else if (activeTabKey.value === 'Connectors' || activeTabKey.value === 'Passwords') {
      const channel_key = {}
      for (const [name, def] of Object.entries(createForm.keysSchema)) {
        const value = createForm.keyValues[name]
        channel_key[name] = def.type === 'checkbox' ? String(!!value) : String(value || '').trim()
      }

      return {
        method: 'post',
        url: `${apiPrefix}${activeTabKey.value.toLowerCase()}`,
        data: {
          name: createForm.provider,
          provider: createForm.provider,
          auth_method: 'token',
          key: channel_key
        }
      }
    }

    console.error('Unexpected create tab:', activeTabKey.value)
    throw new Error('Unexpected create tab')
  }
  createForm.visible = true
}

const isCreateFormValid = computed(() => {
  if (!createForm.provider) return false
  createForm.error = null
  createForm.errorField = ''
  if (activeTabKey.value === 'Connectors' && createForm.provider === 'Weixin') return true
  if (createForm.modelSetup?.isOAuth && !createForm.modelSetup.oauth) {
    if (createForm.submitted) createForm.error = tr('err_oauth_start_failed')
    return false
  }

  for (const [keyName, keyDef] of Object.entries(createForm.keysSchema)) {
    if (keyName === 'model_id' && createForm.modelSetup?.isOAuthDone === false) continue
    const value = String(createForm.keyValues[keyName] || '').trim()
    if (keyDef.required && !value) {
      if (createForm.submitted) {
        createForm.error = tr('err_field_required', { field: tr(keyName) })
        createForm.errorField = keyName
      }
      return false
    }
    if (value && !new RegExp(keyDef.validator).test(value)) {
      createForm.error = tr('err_field_invalid', { field: tr(keyName) })
      createForm.errorField = keyName
      return false
    }
  }

  return true
})

const nameSchema = z.string()
  .min(1, { message: 'err_name_required' })
  .max(128, { message: 'err_connector_name_too_long' })
  .regex(/^[\w\-/.:]+$/, { message: 'err_connector_name_invalid_format' })

const dialogErrorMessage = (error, dialogState) => {
  if (dialogState === createForm && error?.response?.status === 409) {
    return tr(`${activeTabKey.value}.create.conflict`)
  }

  return tr(`${activeTabKey.value}.${dialogState.action}.failed`)
}

const startEditing = (item) => {
  editingId.value = item.id
  editingName.value = item.name
}

const stopEditing = async (item) => {
  if (editingId.value !== item.id) return
  editingId.value = null

  const oldName = item.name
  const newName = editingName.value
  if (newName === oldName) return
  if (isLayoutDebug) return

  const result = nameSchema.safeParse(newName)
  if (!result.success) {
    toast.add({
      severity: 'error',
      summary: tr('error'),
      detail: tr(result.error.issues[0].message),
      life: 5000
    })
    return
  }

  try {
    item.name = newName
    await axios.patch(`${apiPrefix}rename/${activeTabKey.value.toLowerCase()}/${item.id}/name`, { name: newName })
  } catch (error) {
    item.name = oldName
    console.error('Rename failed:', error)
    toast.add({ severity: 'error', summary: tr('error'), detail: tr('err_rename_failed'), life: 5000 })
  }
}

// --- Action Menu ---
const actionMenu = ref()
const selectedItem = ref(null)

const actionItems = computed(() => [
  { label: tr('delete'), icon: 'pi pi-trash', danger: true, command: onDeleteClick }
])

const openActionMenu = async (event, item) => {
  const target = event.currentTarget
  selectedItem.value = item
  actionMenu.value.hide()
  await nextTick()
  actionMenu.value.show(event, target)
}

const onDeleteClick = () => {
  confirmDialog.subject = selectedItem.value.name
  confirmDialog.apiParams = {
    method: 'delete',
    url: `${apiPrefix}${activeTabKey.value.toLowerCase()}/${selectedItem.value.id}`
  }
  confirmDialog.error = null
  confirmDialog.loading = false
  confirmDialog.visible = true
}

// --- Create Dialog ---
const createForm = reactive({
  visible: false,
  helpKey: '',
  provider: null,
  keysSchema: {},
  keyValues: {},
  error: null,
  errorField: '',
  submitted: false,
  loading: false,
  apiParams: {},
  modelSetup: null,
  action: 'create'
})

const upstreamErrorDetail = (error) => (
  String(error?.response?.data?.detail || error.message)
)

class ModelSetup {
  oauth = null
  modelIds = []
  modelIdsLoading = false
  testedKeyValues = null

  get isOAuth() {
    return getProviderOption(modelProviderOptions.value, createForm.provider)
      .authMethod.startsWith('oauth_')
  }

  get modelTested() {
    return this.testedKeyValues === JSON.stringify(createForm.keyValues)
  }

  get isSharedPoolModel() {
    return currentUserUid.value === 1 && createForm.provider === 'highclaws'
  }

  get isOAuthDone() {
    return !this.isOAuth || !!this.oauth?.key
  }

  get confirmBtnKey() {
    if (!this.isOAuthDone) {
      return 'continue'
    } else if (!this.modelTested && !this.isSharedPoolModel) {
      return 'test_connect'
    } else {
      return 'connect'
    }
  }

  get key() {
    if (this.isOAuth) {
      return this.oauth.key
    } else {
      return { key: String(createForm.keyValues.api_token || '').trim() }
    }
  }

  request(path) {
    if (this.isOAuth) {
      return {
        url: `${apiPrefix}models/oauth/${path}`,
        data: { provider: createForm.provider, access_token: this.oauth.key.access_token }
      }
    } else {
      return {
        url: `${apiPrefix}models/${path}`,
        data: {
          provider: createForm.provider,
          custom_base_url: String(createForm.keyValues.custom_base_url || '').trim() || null,
          api_key: this.key.key
        }
      }
    }
  }

  async loadModelIds() {
    if (isLayoutDebug) {
      this.modelIds = ['openai/gpt-4o', 'anthropic/claude-3-5-sonnet']
      return
    }
    if (!this.isOAuthDone || (!this.isOAuth && !this.key.key)) return
    const { url, data } = this.request('ids')
    this.modelIdsLoading = true
    try {
      this.modelIds = (await axios.post(url, data)).data
    } catch (error) {
      console.error('Failed to list model IDs:', error)
      this.modelIds = []
      createForm.error = upstreamErrorDetail(error)
    } finally {
      this.modelIdsLoading = false
    }
  }

  async test() {
    createForm.loading = true
    createForm.error = null
    try {
      if (!isLayoutDebug) {
        const { url, data } = this.request('test')
        await axios.post(url, {
          ...data,
          model_id: createForm.keyValues.model_id.trim(),
          api_mode: createForm.keyValues.api_mode
        })
      }
      this.testedKeyValues = JSON.stringify(createForm.keyValues)
    } catch (error) {
      console.error('Model test failed:', error)
      createForm.error = tr('err_model_test_failed', {
        detail: upstreamErrorDetail(error),
        interpolation: { escapeValue: false }
      })
    } finally {
      createForm.loading = false
    }
  }

  async startOAuth() {
    if (isLayoutDebug) {
      this.oauth = {
        sessionId: 'mock',
        url: 'https://example.com',
        userCode: createForm.provider === 'xai-oauth' ? 'ABCD-EFGH' : null,
        key: null
      }
      return
    }
    createForm.loading = true
    try {
      const { data } = await axios.post(`${apiPrefix}models/oauth/start`, { provider: createForm.provider })
      this.oauth = {
        sessionId: data.session_id,
        url: data.url,
        userCode: data.user_code,
        key: null
      }
    } catch (error) {
      console.error('Failed to start OAuth login:', error)
      if (createForm.modelSetup === this) createForm.error = tr('err_oauth_start_failed')
    } finally {
      if (createForm.modelSetup === this) createForm.loading = false
    }
  }

  async finishOAuth() {
    createForm.loading = true
    createForm.error = null
    try {
      if (isLayoutDebug) {
        this.oauth.key = { access_token: 'mock' }
      } else {
        const { data } = await axios.post(
          `${apiPrefix}models/oauth/${this.oauth.sessionId}/finish`,
          { callback_url: createForm.keyValues.callback_url?.trim() }
        )
        if (data.status === 'pending') {
          createForm.error = tr('err_oauth_pending')
        } else {
          this.oauth.key = data.key
        }
      }
    } catch (error) {
      console.error('OAuth sign-in failed:', error)
      createForm.error = tr('err_oauth_finish_failed', {
        detail: upstreamErrorDetail(error),
        interpolation: { escapeValue: false }
      })
    } finally {
      createForm.loading = false
    }
    this.loadModelIds()
  }
}

const slackManifestText = ref('')

const copyToClipboard = async (text) => {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    await navigator.clipboard.writeText(text)
    return
  }
  const el = document.createElement('textarea')
  el.value = text
  el.style.position = 'fixed'
  el.style.opacity = '0'
  document.body.appendChild(el)
  el.focus()
  el.select()
  document.execCommand('copy')
  document.body.removeChild(el)
}

const copySlackManifest = async () => {
  if (!slackManifestText.value) return
  await copyToClipboard(slackManifestText.value)
  toast.add({ severity: 'success', summary: tr('success'), detail: tr('manifest_copied_successfully'), life: 3000 })
}

const fetchSlackManifest = async () => {
  if (slackManifestText.value) return
  try {
    const res = await fetch(`${import.meta.env.VITE_UI_BASE || ''}/slack-manifest.json`)
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const manifest = await res.json()
    slackManifestText.value = JSON.stringify(manifest, null, 2)
  } catch (error) {
    console.error('Failed to fetch Slack manifest:', error)
    toast.add({ severity: 'error', summary: tr('error'), detail: tr('err_fetch_slack_manifest'), life: 5000 })
  }
}

const weixinDialog = reactive({
  visible: false,
  loading: false,
  sessionId: '',
  imageUrl: '',
  statusKey: 'weixin_qr_starting',
  error: null,
  timer: null
})

const closeWeixinDialog = () => {
  if (weixinDialog.timer) clearTimeout(weixinDialog.timer)
  weixinDialog.visible = false
  weixinDialog.loading = false
}

const saveWeixinConnector = async () => {
  const keyResponse = await axios.get(`${apiPrefix}connectors/weixin/qr/${weixinDialog.sessionId}/key`)
  await axios.post(`${apiPrefix}connectors`, {
    name: 'Weixin',
    provider: 'Weixin',
    auth_method: 'token',
    key: keyResponse.data.key
  })
  closeWeixinDialog()
  await refreshList()
  toast.add({
    severity: 'success',
    summary: tr('success'),
    detail: tr('Connectors.create.success'),
    life: 3000
  })
}

const pollWeixinStatus = async () => {
  try {
    const response = await axios.get(`${apiPrefix}connectors/weixin/qr/${weixinDialog.sessionId}/status`)
    if (response.data.status === 'confirmed') {
      weixinDialog.statusKey = 'weixin_qr_confirmed'
      await saveWeixinConnector()
      return
    }
    weixinDialog.statusKey = response.data.status === 'scaned_but_redirect'
      ? 'weixin_qr_scanned'
      : 'weixin_qr_waiting'
    weixinDialog.timer = setTimeout(pollWeixinStatus, 1500)
  } catch (error) {
    weixinDialog.loading = false
    weixinDialog.error = error?.response?.status === 409
      ? tr('Connectors.create.conflict')
      : tr('Connectors.create.failed')
  }
}

const startWeixinBind = async () => {
  createForm.visible = false
  weixinDialog.visible = true
  weixinDialog.loading = true
  weixinDialog.sessionId = ''
  weixinDialog.imageUrl = ''
  weixinDialog.statusKey = 'weixin_qr_starting'
  weixinDialog.error = null
  if (weixinDialog.timer) clearTimeout(weixinDialog.timer)

  try {
    const response = await axios.post(`${apiPrefix}connectors/weixin/qr/start`)
    weixinDialog.sessionId = response.data.session_id
    weixinDialog.imageUrl = `${apiPrefix}connectors/weixin/qr/${weixinDialog.sessionId}.svg`
    weixinDialog.loading = false
    weixinDialog.statusKey = 'weixin_qr_waiting'
    weixinDialog.timer = setTimeout(pollWeixinStatus, 1000)
  } catch (error) {
    weixinDialog.loading = false
    weixinDialog.error = tr('Connectors.create.failed')
  }
}

// --- Confirm Delete Dialog ---
const confirmDialog = reactive({
  visible: false,
  subject: '',
  loading: false,
  error: null,
  apiParams: {},
  action: 'delete'
})

const onDialogConfirmClick = async (dialogState) => {
  if (dialogState.loading) return
  if (dialogState === createForm) createForm.submitted = true
  if (dialogState === createForm && !isCreateFormValid.value) return

  if (dialogState === createForm && activeTabKey.value === 'Connectors' && createForm.provider === 'Weixin') {
    await startWeixinBind()
    return
  }

  if (dialogState === createForm && createForm.modelSetup?.confirmBtnKey === 'continue') {
    await createForm.modelSetup.finishOAuth()
    return
  }

  if (dialogState === createForm && createForm.modelSetup?.confirmBtnKey === 'test_connect') {
    await createForm.modelSetup.test()
    return
  }

  dialogState.loading = true
  dialogState.error = null

  if (isLayoutDebug) {
    dialogState.visible = false
    dialogState.loading = false
    return
  }

  try {
    const apiParams = typeof dialogState.apiParams === 'function'
      ? dialogState.apiParams()
      : dialogState.apiParams
    await axios(apiParams)
    dialogState.visible = false
    dialogState.loading = false
    await refreshList()
    toast.add({
      severity: 'success',
      summary: tr('success'),
      detail: tr(`${activeTabKey.value}.${dialogState.action}.success`),
      life: 3000
    })
  } catch (error) {
    dialogState.loading = false
    console.error('Request failed:', error)
    dialogState.error = dialogErrorMessage(error, dialogState)
  }
}

const refreshList = async () => {
  if (isLayoutDebug) {
    // Add ?empty to the URL to preview the empty-tab placeholders.
    if (route.query.empty === undefined) {
      if (allModels.value.length === 0) allModels.value = [...mockModels]
      if (activeTabKey.value === 'Passwords') {
        allConnectors.value = [...mockPasswords]
      } else {
        allConnectors.value = [...mockConnectors]
      }
    }
    totalModels.value = allModels.value.length
    totalConnectors.value = allConnectors.value.length
    isInitialDebouncing.value = false
    return
  }

  try {
    const table = activeTabKey.value.toLowerCase()
    const response = await axios.get(`${apiPrefix}${table}`, {
      params: {
        limit: itemsPerPage.value,
        offset: currentPage.value * itemsPerPage.value,
        sort_field: sortField.value,
        sort_order: sortOrder.value
      }
    })
    currentUserUid.value = response.data.your_uid
    if (table === 'models') {
      allModels.value = response.data.items || []
      totalModels.value = response.data.total_records || allModels.value.length
    } else {
      allConnectors.value = response.data.items || []
      totalConnectors.value = response.data.total_records || allConnectors.value.length
    }
    const lastPage = Math.max(0, Math.ceil(activeTotalRecords.value / itemsPerPage.value) - 1)
    if (currentPage.value > lastPage) {
      currentPage.value = lastPage
      await refreshList()
    }
  } catch (error) {
    console.error('Refresh failed:', error)
    toast.add({ severity: 'error', summary: tr('error'), detail: tr('err_refresh_failed'), life: 5000 })
  } finally {
    isInitialDebouncing.value = false
  }
}

onMounted(() => {
  i18next.on('languageChanged', onLanguageChanged)
  fetchProviderSchemas()
  refreshList()
})
onUnmounted(() => {
  i18next.off('languageChanged', onLanguageChanged)
  if (weixinDialog.timer) clearTimeout(weixinDialog.timer)
})
</script>

<style scoped>
.connectors-view {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}


.toolbar-icon {
  font-size: 1.25rem;
  display: flex;
  align-items: center;
  justify-content: center;
}

.connectors-toolbar {
  border-radius: 0.5rem;
}

.weixin-qr-dialog {
  align-items: center;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  margin-top: 1rem;
}

.weixin-qr-image {
  background-color: white;
  border-radius: 4px;
  height: 240px;
  image-rendering: pixelated;
  padding: 8px;
  width: 240px;
}

.weixin-qr-spinner {
  font-size: 2rem;
  margin: 5rem 0;
}

.dropdown-icon {
  height: 1.2rem;
  object-fit: contain;
  width: 1.2rem;
}

.dropdown-icon-i {
  font-size: 1.2rem;
}

.table-container {
  width: 100%;
}

:root[class~="p-dark"] .dropdown-icon,
:root[class~="p-dark"] .row-leading-icon-img {
  filter: invert(0.9) brightness(1.2);
}
:root[class~="p-dark"] img[src*="opencode.ico"],
:root[class~="p-dark"] img[src*="mimo.ico"] {
  filter: none;
}

.w-full {
  width: 100%;
}

.mr-1 {
  margin-right: 0.25rem;
}

.editable-name {
  border-bottom: 1px dashed var(--p-text-muted-color);
  cursor: pointer;
  transition: border-color 0.2s, color 0.2s;
}

.editable-name:hover {
  color: var(--p-primary-color);
  border-bottom-color: var(--p-primary-color);
}

:deep(.editable-input) {
  padding: 0 0.25rem;
  width: 120px;
  border: none !important;
  border-bottom: 1px solid var(--p-primary-color) !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  outline: none !important;
  font-size: inherit;
  color: var(--p-text-color);
}

:deep(.editable-input:focus) {
  box-shadow: none !important;
  border-bottom: 2px solid var(--p-primary-color) !important;
}

.masked-token {
  font-family: monospace;
  font-size: 0.85rem;
  color: var(--p-text-muted-color);
  background: var(--p-surface-100);
  padding: 0.15rem 0.4rem;
  border-radius: 0.25rem;
}

/* "Recommended" marker at the right end of a provider dropdown option. */
.recommended-badge {
  color: var(--p-text-muted-color);
}

.used-by-tags {
  display: flex;
  gap: 0.35rem;
  align-items: center;
  flex-wrap: wrap;
}

.used-by-more {
  font-size: 0.8rem;
  color: var(--p-text-color-secondary);
  margin-left: 0.125rem;
}

.p-dark .masked-token {
  background: var(--p-surface-800);
}

.row-leading-icon,
.row-leading-icon-img {
  width: 1rem;
  height: 1rem;
  margin-right: 0.5rem;
  flex: 0 0 auto;
}

.row-leading-icon-img {
  display: inline-block;
  vertical-align: -0.125rem;
}

.row-leading-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.p-dark .row-leading-icon-img {
  filter: invert(1);
}

.action-buttons {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  width: 100%;
}

@media (max-width: 480px) {
  :deep(.p-toolbar) {
    flex-wrap: wrap;
    row-gap: 0.5rem;
  }

  :deep(.p-toolbar-start),
  :deep(.p-toolbar-end) {
    width: 100%;
    justify-content: flex-end;
  }

  .placeholder-image {
    max-width: 200px;
  }

  .placeholder-container {
    padding: 6rem 1rem;
  }
}

.placeholder-container {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4rem;
  padding: 8rem 2rem;
  background: var(--p-surface-50);
  border: 2px dashed var(--p-surface-300);
  border-radius: var(--p-border-radius);
}

.p-dark .placeholder-container {
  background: var(--p-surface-900);
  border-color: var(--p-surface-600);
}

.placeholder-image {
  max-width: 520px;
  width: 100%;
  height: auto;
  object-fit: contain;
  opacity: 0.3;
}
</style>
