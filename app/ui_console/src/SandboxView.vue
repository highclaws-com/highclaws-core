<template>
  <Toast />
  <div class="sandbox-view">
    <ExpireNotice ref="expireNotice" />
    <Toolbar class="sandbox-toolbar">
      <template #start>
        <div class="flex items-center gap-2 show-deleted-control">
          <ToggleSwitch v-model="showDeleted" @change="() => { currentPage = 0; refreshViewList(); }" />
          <label>{{ $t('show_all_records') }}</label>
        </div>
      </template>
      <template #end>
        <div class="flex gap-2">
          <Button
            :label="$t('refresh')"
            icon="pi pi-refresh"
            severity="secondary"
            @click="refreshViewList(); expireNotice.refresh()"
          />
          <Button :label="$t('create')" icon="pi pi-plus" severity="primary" @click="createSandboxDialog.open()" />
        </div>
      </template>
    </Toolbar>

    <div class="tree-container">
      <TreeTable v-if="nodes.length > 0" :value="nodes" v-model:expandedKeys="expandedKeys" class="w-full">
        <Column field="name" expander style="min-width: 320px">
          <template #header>
            <div class="cursor-pointer flex items-center gap-2" @click="toggleSort('name')" style="font-weight: 700;">
              <i :class="sortIcon('name')"></i>
              <span>{{ $t('instance') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <span
              v-if="slotProps.node.data.type === 'browser'"
              class="clickable-icon type-label"
              @click.stop="openUrl(withPreferredSettings(`${slotProps.node.data.hostUrl}/web-browser/`))"
            >
              <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
              {{ $t(slotProps.node.data.type) }}
            </span>
            <span
              v-else-if="slotProps.node.data.type === 'worktree'"
              class="clickable-icon type-label"
              @click.stop="openUrl(withPreferredSettings(`${slotProps.node.data.hostUrl}/file-browser/${slotProps.node.data.name}/${isTutorial(slotProps.node.data.name) ? '?context=tutorial' : ''}`))"
            >
              <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
              {{ $t(slotProps.node.data.type) }}
            </span>
            <span
              v-else-if="slotProps.node.data.type === 'ai_model'"
              class="clickable-icon type-label"
              @click.stop="agentManagerDialog.open(slotProps.node.data.provision_id)"
            >
              <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
              {{ $t(slotProps.node.data.type) }}
            </span>
            <template v-else>
              <span
                v-if="slotProps.node.data.type === 'sandbox' && slotProps.node.children?.length"
                class="clickable-icon type-label"
                @click.stop="expandedKeys[slotProps.node.key] = !expandedKeys[slotProps.node.key]"
              >
                <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
                {{ $t(slotProps.node.data.type) }}
              </span>
              <span
                v-else
                class="type-label"
                :class="{ 'clickable-icon': slotProps.node.data.type === 'database' }"
                @click.stop="slotProps.node.data.type === 'database' && openDatabasePrompt(slotProps.node.data)"
              >
                <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
                {{ $t(slotProps.node.data.type) }}
              </span>
            </template>
            <template v-if="slotProps.node.data.type !== 'browser' && slotProps.node.data.type !== 'ai_model' && slotProps.node.data.type !== 'orphan_storage'">
              <span v-if="slotProps.node.data.type === 'database'">
                {{ slotProps.node.data.name }}
              </span>

              <span
                v-else-if="editingNodeKey !== slotProps.node.key"
                class="editable-name"
                v-tooltip.top="$t('rename')"
                @click="startEditing(slotProps.node)"
              >
                {{ slotProps.node.data.name }}
              </span>
              <InputText
                v-else
                v-model="editingNodeName"
                class="editable-input"
                v-focus
                @blur="stopEditing(slotProps.node)"
                @keydown.enter="stopEditing(slotProps.node)"
                @keydown.stop
                @click.stop
              />
            </template>
          </template>
        </Column>
        <Column field="created_at" style="width: 18%; min-width: 180px">
          <template #header>
            <div class="cursor-pointer" style="display: flex; align-items: center; gap: 0.5rem; font-weight: 700;" @click="toggleSort('created_at')">
              <i :class="sortIcon('created_at')"></i>
              <span>{{ $t('created_at') }}</span>
              <Button
                type="button"
                :icon="showDetailedTime ? 'pi pi-calendar' : 'pi pi-clock'"
                @click.stop="showDetailedTime = !showDetailedTime"
                v-tooltip.top="$t('toggle_time_format')"
                severity="secondary"
                text
                rounded
                style="width: 2rem; height: 2rem; padding: 0;"
              />
            </div>
          </template>
          <template #body="slotProps">
            <span v-if="!slotProps.node.data.created_at">-</span>
            <span v-else-if="!showDetailedTime">{{ formatTimeAgo(slotProps.node.data.created_at) }}</span>
            <span v-else>{{ formatDetailedTime(slotProps.node.data.created_at) }}</span>
          </template>
        </Column>
        <Column field="status" style="width: 15%; min-width: 110px">
          <template #header>
            <div class="flex items-center gap-2" style="font-weight: 700;">
              <span>{{ $t('status_update') }}</span>
            </div>
          </template>
          <template #body="slotProps">
            <Tag v-if="slotProps.node.data.type === 'sandbox'"
                 :severity="statusSeverity(slotProps.node.data.status)"
                 :value="$t('status_' + slotProps.node.data.status.split(':')[0])" />
            <Tag v-else-if="slotProps.node.data.type === 'orphan_storage'"
                 :severity="statusSeverity(slotProps.node.data.status)"
                 :value="$t('storage_status_' + slotProps.node.data.status)" />
            <div v-else-if="slotProps.node.data.type === 'worktree' && slotProps.node.data.last_accessed_at" class="flex items-center gap-2" style="color: var(--p-text-color-secondary); font-size: 0.875rem;">
              <i class="pi pi-wave-pulse" :class="isActiveDisk(slotProps.node.data.last_accessed_at) ? 'text-primary-500' : 'text-surface-400'"></i>
              <span v-tooltip.top="$t('last_accessed', { time: formatTimeAgo(slotProps.node.data.last_accessed_at) })">{{ formatTimeAgo(slotProps.node.data.last_accessed_at) }}</span>
            </div>
            <div v-else-if="slotProps.node.data.type === 'browser'" class="flex items-center gap-2" style="color: var(--p-text-color-secondary); font-size: 0.875rem;">
              <i class="pi pi-clone" style="color: var(--p-surface-400);"></i>
              <span>{{ $t('opened_tabs', { count: slotProps.node.data.tabCount || 0 }) }}</span>
            </div>
            <div v-else-if="slotProps.node.data.type === 'database'" class="flex items-center gap-2" style="color: var(--p-text-color-secondary); font-size: 0.875rem;">
              <i class="pi pi-database" style="color: var(--p-surface-400);"></i>
              <span>{{ $t('database_tables', { count: slotProps.node.data.tableCount || 0 }) }}</span>
            </div>
            <div v-else-if="slotProps.node.data.type === 'ai_model'"
                 class="flex items-center gap-2"
                 style="color: var(--p-text-color-secondary); font-size: 0.875rem;">
              <i
                v-if="slotProps.node.data.model_cap_dollars != null"
                class="pi pi-gauge"
                style="color: var(--p-primary-500); font-size: 0.85rem; cursor: pointer;"
                v-tooltip.top="`${$t('custom_sandbox_quota')}: $${slotProps.node.data.model_cap_dollars}`"
                @click="sandboxUsageDialog.open(slotProps.node.data)"
              ></i>
              <i class="pi pi-chart-line" style="color: var(--p-surface-400);"></i>
              <span v-tooltip.top="tokenUsageTooltip(slotProps.node.data)">
                {{ formatBigCount(
                  slotProps.node.data.prompt_tokens_total +
                  slotProps.node.data.completion_tokens_total
                ) }}
              </span>
            </div>
          </template>
        </Column>
        <Column id="misc" style="width: 25%; min-width: 200px">
          <template #body="slotProps">
            <template v-if="slotProps.node.data.status && slotProps.node.data.status.includes(':')">
              <ProgressBar :value="progressPercentage(slotProps.node.data.status)" style="height: 1.5rem" />
            </template>
            <template
              v-else-if="slotProps.node.data.type === 'sandbox'
                && !sandboxState.isDeletionStarted(slotProps.node.data.status)"
            >
              <div class="w-full" style="display: flex; gap: 0.5rem; align-items: center; color: var(--p-text-color-secondary);">
                <a
                  v-if="slotProps.node.data.homepage === 'live'"
                  :href="withPreferredSettings(`${slotProps.node.data.hostUrl}/`)"
                  target="_blank" rel="noopener"
                  v-tooltip.top="$t('sandbox_homepage')"
                  :aria-label="$t('sandbox_homepage')"
                  style="color: inherit; font-size: 1.25rem;"
                ><i class="pi pi-home"></i></a>
                <template v-for="c in slotProps.node.data.connectors.slice(0, maxProviderIcons)" :key="`${c.profile_id}:${c.provider}`">
                  <img
                    v-if="!connectorIcon(c.provider).startsWith('pi ')"
                    :src="connectorIcon(c.provider)" :alt="c.provider"
                    v-tooltip.top="connectorTooltip(c)"
                    class="connector-provider-icon"
                  />
                  <i
                    v-else :class="connectorIcon(c.provider)"
                    v-tooltip.top="connectorTooltip(c)"
                    :aria-label="c.provider"
                    style="font-size: 1.25rem;"
                  ></i>
                </template>
                <i v-if="slotProps.node.data.connectors.length > maxProviderIcons" class="pi pi-ellipsis-h"></i>
                <Button
                  v-if="slotProps.node.data.breakingChanges?.length"
                  icon="pi pi-info-circle" text rounded severity="info" size="small"
                  style="margin-left: auto; color: var(--p-blue-500)"
                  :aria-label="$t('upgrade_info')" v-tooltip.top="$t('upgrade_info')"
                  @click.stop="openUpgradeInfoDialog(slotProps.node.data)"
                />
              </div>
            </template>
            <template v-else-if="slotProps.node.data.type === 'browser'">
              <div v-if="slotProps.node.data.favicons && slotProps.node.data.favicons.length > 0" style="display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap;">
                <div v-for="(icon, idx) in slotProps.node.data.favicons" :key="idx"
                     style="display: flex; align-items: center; justify-content: center; width: 22px; height: 22px; background: var(--p-surface-200); border-radius: 4px; box-shadow: 0 1px 2px rgba(0,0,0,0.1);">
                  <a
                    :href="withPreferredSettings(`${slotProps.node.data.hostUrl}/web-browser/?targetId=${slotProps.node.data.tabIds[idx]}`)"
                    target="_blank"
                    style="display: flex; color: var(--p-surface-800); text-decoration: none;"
                  >
                    <img v-if="icon" :src="icon" style="width: 14px; height: 14px; border-radius: 2px;" />
                    <i v-else class="pi pi-globe" style="font-size: 14px;"></i>
                  </a>
                </div>
                <i v-if="slotProps.node.data.favicons.length < slotProps.node.data.tabCount" class="pi pi-ellipsis-h" style="font-size: 0.8rem; color: var(--p-text-color-secondary); margin-left: 0.125rem;"></i>
              </div>
            </template>
            <template v-else-if="slotProps.node.data.type === 'ai_model'">
              <div class="flex items-center gap-2">
                <img
                  v-for="agent in slotProps.node.data.agents.slice(0, maxProviderIcons)"
                  :key="agent.id"
                  :src="modelProviderIcon(agent.model.provider)"
                  :alt="agent.model.provider"
                  class="model-provider-icon"
                  v-tooltip.top="agentModelTooltip(agent)"
                />
                <i v-if="slotProps.node.data.agents.length > maxProviderIcons" class="pi pi-ellipsis-h"></i>
              </div>
            </template>
            <template v-else-if="slotProps.node.data.type === 'worktree'">
              <MeterGroup
                v-if="slotProps.node.data.planCapacity > 0"
                :value="getDiskUsageMeters(slotProps.node.data)"
                :max="slotProps.node.data.planCapacity"
                class="disk-meter"
                v-tooltip.top="diskTooltip(slotProps.node.data)"
              >
                <template #label="{ value }">
                  <div class="p-metergroup-label-list p-metergroup-label-list-horizontal">
                    <span
                      v-for="item in value.filter((item) => item.label && item.value > 0)"
                      :key="item.label"
                    >
                      <span :style="{ color: item.color }" aria-hidden="true">●</span> {{ item.label }}
                      <span class="disk-meter-detail">({{ formatBytes(item.labelValue ?? item.value) }})</span>
                    </span>
                  </div>
                </template>
              </MeterGroup>
            </template>
            <template v-else-if="slotProps.node.data.type === 'database'">
              <div style="display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap;">
                <Tag
                  v-for="table in slotProps.node.data.tables.slice(0, 8)"
                  :key="table"
                  :value="table"
                  severity="secondary"
                  rounded
                ></Tag>
                <i
                  v-if="slotProps.node.data.tables.length > 8"
                  class="pi pi-ellipsis-h"
                  style="font-size: 0.8rem; color: var(--p-text-color-secondary); margin-left: 0.125rem;"
                ></i>
              </div>
            </template>
          </template>
        </Column>
        <Column id="action" style="width: 60px; min-width: 60px">
          <template #body="slotProps">
            <div class="action-buttons" v-if="hasActionMenu(slotProps.node)">
              <OverlayBadge
                v-if="sandboxTodoCount(slotProps.node) > 0"
                :value="badgeCapped(sandboxTodoCount(slotProps.node), 10)"
                severity="danger"
                class="sandbox-action-badge"
              >
                <Button
                  type="button"
                  icon="pi pi-ellipsis-v"
                  severity="secondary"
                  text
                  rounded
                  @click="openActionMenu($event, slotProps.node)"
                />
              </OverlayBadge>
              <Button
                v-else
                type="button"
                icon="pi pi-ellipsis-v"
                severity="secondary"
                text
                rounded
                @click="openActionMenu($event, slotProps.node)"
              />
            </div>
          </template>
        </Column>
      </TreeTable>

      <div v-else-if="!isInitialDebouncing" class="placeholder-container">
        <img :src="sandboxPlaceholder" :alt="$t('sandbox')" class="placeholder-image" />
        <Button :label="$t('create_first_sandbox')" severity="primary" @click="createSandboxDialog.open()" />
      </div>

      <Paginator
        v-if="totalProvisions > itemsPerPage"
        :rows="itemsPerPage"
        :totalRecords="totalProvisions"
        :first="currentPage * itemsPerPage"
        @page="onPageChange"
        :template="{ default: 'PrevPageLink PageLinks NextPageLink' }"
      ></Paginator>

      <ActionMenu ref="actionMenu" :model="activeActionItems" />

      <AgentManagerDialog
        ref="agentManagerDialog"
        :provision-api-prefix="provisionApiPrefix"
        :connectors-api-prefix="connectorsApiPrefix"
        :name-pattern="NAME_PATTERN"
        :model-provider-icon="modelProviderIcon"
        :model-option-tooltip="modelOptionTooltip"
        :mock-models="mockModels"
        @submitted="reloadJobToast({
          pendingKey: 'update_agents_pending',
          successKey: 'success_save_agents',
          errorKey: 'err_save_agents'
        })($event)"
      />

      <ConnectorManagerDialog
        ref="connectorManagerDialog"
        :provision-api-prefix="provisionApiPrefix"
        :connectors-api-prefix="connectorsApiPrefix"
        :connector-icon="connectorIcon"
        :mock-connectors="mockConnectors"
        @submitted="reloadJobToast({
          successKey: 'success_reload_connector',
          errorKey: 'err_connect_im_failed'
        })($event)"
      />

      <ConnectorManagerDialog
        ref="passwordManagerDialog"
        table="Passwords"
        :provision-api-prefix="provisionApiPrefix"
        :connectors-api-prefix="connectorsApiPrefix"
        :connector-icon="connectorIcon"
        :mock-connectors="mockPasswords"
        @submitted="reloadJobToast({
          successKey: 'success_reload_passwords',
          errorKey: 'err_connect_passwords_failed'
        })($event)"
      />

      <CreateSandboxDialog
        ref="createSandboxDialog"
        :provision-api-prefix="provisionApiPrefix"
        :connectors-api-prefix="connectorsApiPrefix"
        :layout-debug="isLayoutDebug"
        :mock-models="mockModels"
        @submitted="refreshViewList"
      />

      <!-- Resource Usage Dialog -->
      <Dialog v-model:visible="usageDialog.visible" modal :header="$t('resource_usage')" :style="{ width: '48rem', maxWidth: '92vw' }">
        <div style="display: flex; justify-content: space-between; align-items: center; gap: 0.5rem; margin-bottom: 1rem;">
          <Button
            type="button"
            class="usage-node-id"
            :label="usageDialog.nodeId"
            icon="pi pi-copy"
            icon-pos="right"
            severity="secondary"
            text
            size="small"
            v-tooltip.top="$t('copy')"
            @click="
              copyToClipboardWithToast(
                usageDialog.nodeId,
                'sandbox_id_copied_successfully'
              )
            "
          />
          <SelectButton
            style="flex-shrink: 0;"
            v-model="usageDialog.minutes"
            :options="usageRanges"
            option-label="label"
            option-value="value"
            :allow-empty="false"
            @change="loadSandboxUsage"
          />
          <Button
            type="button"
            icon="pi pi-refresh"
            severity="secondary"
            text
            rounded
            :disabled="usageDialog.loading"
            v-tooltip.top="$t('refresh')"
            @click="loadSandboxUsage"
          />
        </div>
        <div v-if="usageDialog.loading" style="display: flex; align-items: center; justify-content: center; min-height: 20rem;">
          <i class="pi pi-spin pi-spinner text-2xl"></i>
        </div>
        <Message v-else-if="usageDialog.error" severity="error">{{ usageDialog.error }}</Message>
        <UsageChart
          v-else
          :cpu-points="usageDialog.cpu"
          :memory-points="usageDialog.memory"
          :memory-bytes-points="usageDialog.memoryBytes"
          :cpu-cores="usageDialog.cpuCores"
          :memory-total-bytes="usageDialog.memoryTotalBytes"
        />
      </Dialog>

      <SandboxUsageDialog ref="sandboxUsageDialog" />

      <!-- Create Dialog -->
      <Dialog v-model:visible="createForm.visible" modal :header="$t(createForm.headerKey)" :style="{ width: '28rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <div class="flex flex-col gap-1">
            <label for="sandbox_name">{{ $t('name') }}</label>
            <InputText id="sandbox_name" v-model="createForm.name" autocomplete="off"
                      :invalid="!!createForm.error" @update:modelValue="validateName"
                      autofocus @keydown.enter.prevent.stop="onDialogConfirmClick(createForm)"/>
            <small class="text-surface-500 dark:text-surface-400">{{ $t(`enter_${createForm.subject}_name`) }}</small>
          </div>
          <Message
            v-if="i18next.exists(createForm.warningKey)"
            severity="warn" size="small" icon="pi pi-exclamation-triangle"
          >
            {{ $t(createForm.warningKey) }}
          </Message>
          <Message v-if="createForm.error" size="small" severity="error" variant="simple">
            <TranslationComponent :translation="createForm.error">
              <template #pricing-link>
                <a href="/pricing" class="text-primary-500 hover:underline">{{ $t('view_plans') }}</a>
              </template>
            </TranslationComponent>
          </Message>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="$t('cancel')" severity="secondary" @click="createForm.visible = false" :disabled="createForm.loading"></Button>
          <Button type="button" :label="$t('create')" @click="onDialogConfirmClick(createForm)"
            :disabled="isCreateFormInvalid()" :loading="createForm.loading"></Button>
        </div>
      </Dialog>

      <!-- Persona Prompt Dialog -->
      <Dialog v-model:visible="personaDialog.visible" modal :header="$t('persona_prompt')" :style="{ width: '42rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4">
          <div class="flex flex-col gap-1">
            <label for="persona_agent">{{ $t('select_assistant') }}</label>
            <Select
              id="persona_agent"
              v-model="personaDialog.selectedProfile"
              :options="personaDialog.agents"
              :optionLabel="agent => agent.display_name || $t('default_agent')"
              optionValue="id"
              fluid
              :disabled="personaDialog.loading"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="persona_prompt_preset">{{ $t('preset_persona_prompts') }}</label>
            <Select
              id="persona_prompt_preset"
              v-model="personaDialog.selectedPreset"
              :options="personaDialog.presets"
              filter
              optionLabel="label"
              :placeholder="$t('select_persona_prompt_preset')"
              :overlayStyle="{ width: 0 }"
              fluid
              :disabled="personaDialog.loading"
              @update:modelValue="(val) => personaPrompt = val.prompt"
            >
              <!-- The list is pinned to the select's width (PrimeVue's min-width wins
                   over width 0); long prompts end with "..." at that width. -->
              <template #option="{ option }">
                <span style="overflow: hidden; text-overflow: ellipsis;">{{ option.label }}</span>
              </template>
            </Select>
          </div>
          <div class="flex flex-col gap-1">
            <label for="persona_prompt_text">{{ $t('persona_prompt_label') }}</label>
            <Textarea
              id="persona_prompt_text"
              v-model="personaPrompt"
              rows="12"
              :invalid="!!personaDialog.error || personaPromptStats.overLimit"
              :disabled="personaDialog.loading"
              fluid
              autofocus
            />
            <div class="flex justify-between items-start gap-3 w-full">
              <div style="flex: 1; min-width: 0;">
                <Message v-if="personaShownError" size="small" severity="error" variant="simple">
                  {{ personaShownError }}
                </Message>
              </div>
              <small :class="{ 'text-red-500': personaPromptStats.overLimit }" style="white-space: nowrap;">
                {{ $t('persona_prompt_word_count', { count: personaPromptStats.count, limit: personaDialog.wordLimit }) }}
              </small>
            </div>
          </div>
          <div class="flex items-center gap-2">
            <Checkbox v-model="personaDialog.savePromptChecked" inputId="persona_prompt_save" binary :disabled="personaDialog.loading" />
            <label for="persona_prompt_save">{{ $t('save_persona_prompt') }}</label>
          </div>
        </div>
        <template #footer>
          <div class="flex justify-center gap-4">
            <Button type="button" :label="$t('cancel')" severity="secondary" @click="personaDialog.visible = false" :disabled="personaDialog.loading"></Button>
            <Button type="button" :label="$t('confirm')" @click="onDialogConfirmClick(personaDialog)"
              :disabled="isPersonaPromptInvalid" :loading="personaDialog.loading"></Button>
          </div>
        </template>
      </Dialog>

      <!-- Timezone Dialog -->
      <Dialog v-model:visible="timezoneDialog.visible" modal :header="$t('set_timezone')" :style="{ width: '28rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <div class="flex flex-col gap-1">
            <label for="sandbox_timezone_update">{{ $t('timezone') }}</label>
            <small class="text-surface-400 dark:text-surface-500 text-xs">{{ $t('timezone_note') }}</small>
            <Select
              id="sandbox_timezone_update"
              v-model="timezoneDialog.timezone"
              :options="supportedTimezones"
              :placeholder="$t('select_timezone')"
              filter
              class="w-full"
              :disabled="timezoneDialog.loading"
            />
          </div>
          <Message v-if="timezoneDialog.error" size="small" severity="error" variant="simple">
            {{ timezoneDialog.error }}
          </Message>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="$t('cancel')" severity="secondary" @click="timezoneDialog.visible = false" :disabled="timezoneDialog.loading"></Button>
          <Button type="button" :label="$t('confirm')" @click="onDialogConfirmClick(timezoneDialog)"
            :disabled="isTimezoneInvalid" :loading="timezoneDialog.loading"></Button>
        </div>
      </Dialog>

      <!-- Browser Egress Proxy Dialog -->
      <Dialog v-model:visible="browserEgressDialog.visible" modal :header="$t('egress_proxy')" :style="{ width: '32rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem;">
          <Message size="small" icon="pi pi-info-circle">
            {{ $t('egress_proxy_description') }}
          </Message>
          <div class="flex flex-col gap-2 w-full">
            <label for="browser_egress_endpoint">{{ $t('wireguard_endpoint') }}</label>
            <div class="flex gap-2 w-full">
              <InputText
                id="browser_egress_endpoint"
                :value="browserEgressDialog.endpoint"
                autocomplete="off"
                disabled
                style="flex: 1; min-width: 0;"
              />
              <Button
                icon="pi pi-copy"
                @click="
                  copyToClipboardWithToast(
                    browserEgressDialog.endpoint,
                    'address_copied_successfully'
                  )
                "
                v-tooltip.top="$t('copy')"
              />
            </div>
          </div>
          <div class="flex flex-col gap-2 w-full">
            <label for="browser_egress_public_key">{{ $t('sandbox_wireguard_public_key') }}</label>
            <div class="flex gap-2 w-full">
              <InputText id="browser_egress_public_key" :value="browserEgressDialog.connection.wg_local_public_key || '-'" autocomplete="off" disabled style="flex: 1; min-width: 0;" />
              <Button
                icon="pi pi-copy"
                @click="
                  copyToClipboardWithToast(
                    browserEgressDialog.connection.wg_local_public_key,
                    'wireguard_public_key_copied_successfully'
                  )
                "
                :disabled="!browserEgressDialog.connection.wg_local_public_key"
                v-tooltip.top="$t('copy')"
              />
            </div>
          </div>
          <div class="flex flex-col gap-2 w-full">
            <label for="browser_egress_client_public_key">{{ $t('client_wireguard_public_key') }}</label>
            <InputText
              id="browser_egress_client_public_key"
              v-model="browserEgressDialog.clientPublicKey"
              autocomplete="off"
              :disabled="browserEgressDialog.loading"
              fluid
            />
          </div>
          <div class="flex items-center" style="gap: 0.75rem;">
            <label for="browser_egress_switch">{{ $t('egress_switch_status') }}</label>
            <ToggleSwitch
              inputId="browser_egress_switch"
              v-model="browserEgressDialog.switch.enabled"
              :disabled="
                browserEgressDialog.loading ||
                !browserEgressDialog.clientPublicKey.trim()
              "
              @change="toggleBrowserEgress"
            />
            <Tag
              style="margin-left: auto;"
              :severity="browserEgressStatus.severity"
              :icon="browserEgressStatus.icon"
              :value="$t(browserEgressStatus.label)"
            />
          </div>
          <Message v-if="browserEgressDialog.error" size="small" severity="error" icon="pi pi-times-circle" variant="simple">
            {{ browserEgressDialog.error }}
          </Message>
          <Button
            :label="$t('advanced_options')"
            :icon="browserEgressDialog.advanced ? 'pi pi-chevron-down' : 'pi pi-chevron-right'"
            text
            severity="secondary"
            size="small"
            style="align-self: flex-start"
            @click="browserEgressDialog.advanced = !browserEgressDialog.advanced"
          />
          <div v-if="browserEgressDialog.advanced" class="flex flex-col gap-2 w-full">
            <label for="browser_egress_preshared_key">
              {{ $t('wireguard_preshared_key') }}
              <span class="text-surface-500 dark:text-surface-400">({{ $t('optional') }})</span>
            </label>
            <InputText
              id="browser_egress_preshared_key"
              v-model.trim="browserEgressDialog.presharedKey"
              type="password"
              autocomplete="new-password"
              :disabled="browserEgressDialog.loading"
              fluid
            />
          </div>
        </div>
      </Dialog>

      <!-- A Dedicated Dialog for Specific-Profile Backup -->
      <Dialog
        v-model:visible="backup.dialog.visible" modal :header="$t(backup.dialog.headerKey)"
        :style="{ width: '32rem', maxWidth: '90vw' }"
      >
        <div style="margin-top: 1.5rem;">
          <Message size="small" icon="pi pi-info-circle" class="mb-4">
            {{ $t(`backup_${backup.dialog.kind}_note`) }}
          </Message>
          <BackupBlock
            v-if="backup.dialog.visible"
            v-slot="{ triggerBackup, triggering }"
            :host-url="backup.dialog.hostUrl" :kind="backup.dialog.kind"
            :file-browser-url="withPreferredSettings(`${backup.dialog.hostUrl}/file-browser/`)"
          >
            <div class="flex flex-col gap-4 mt-6">
              <div v-if="backup.dialog.hasAutoSwitch" class="flex items-center gap-2">
                <Checkbox
                  inputId="auto_backup_checkbox"
                  binary
                  :model-value="backup.dialog.settings?.enabled"
                  :disabled="!backup.dialog.settings || backup.dialog.settingsLoading"
                  @update:model-value="backup.requestSettings({ enabled: $event })"
                />
                <label for="auto_backup_checkbox">{{ $t('auto_backup') }}</label>
              </div>
              <Button
                :label="$t('advanced_options')"
                :icon="backup.dialog.advanced ? 'pi pi-chevron-down' : 'pi pi-chevron-right'"
                text
                severity="secondary"
                size="small"
                style="align-self: flex-start"
                @click="backup.dialog.advanced = !backup.dialog.advanced"
              />
              <div
                v-for="field in backup.dialog.fields"
                v-show="backup.dialog.advanced"
                :key="field.name"
                class="flex flex-col gap-1"
              >
                <label :for="`backup_${field.name}`">{{ $t(`backup_${field.name}`, { min: field.min, max: field.max }) }}</label>
                <InputNumber
                  :inputId="`backup_${field.name}`"
                  :model-value="backup.dialog.settings?.[field.name]"
                  :min="field.min" :max="field.max" :step="field.step"
                  :maxFractionDigits="field.fractionDigits"
                  :allowEmpty="false"
                  :disabled="backup.dialog.settingsDisabled"
                  :readonly="backup.dialog.settingsLoading"
                  showButtons
                  fluid
                  @update:model-value="$event !== null && $event !== backup.dialog.settings[field.name]
                    && backup.requestSettings({ [field.name]: $event })"
                />
              </div>
            </div>
            <div class="backup-actions flex flex-wrap items-center gap-2 mt-6">
              <Button
                :label="$t('trigger_backup')"
                icon="pi pi-save"
                class="ml-auto"
                :loading="triggering"
                @click="triggerBackup"
              />
            </div>
          </BackupBlock>
        </div>
      </Dialog>

      <!-- Confirm Dialogs -->
      <Dialog v-model:visible="upgradeInfoDialog.visible" modal :header="$t('upgrade_info')"
              :style="{ width: '36rem', maxWidth: '90vw' }">
        <p>{{ $t('upgrade_info_impact') }}</p>
        <Textarea :model-value="breakingChangeText" readonly disabled fluid rows="6"
                  style="color: var(--p-text-muted-color)"
                  :aria-label="$t('upgrade_info')" />
        <p>
          <TranslationComponent :translation="$t('upgrade_info_recreate')">
            <template #name>
              <strong>{{ upgradeInfoDialog.name }}</strong>
            </template>
          </TranslationComponent>
        </p>
        <template #footer>
          <Button :label="$t('confirm')" @click="upgradeInfoDialog.visible = false" />
        </template>
      </Dialog>

      <Dialog v-model:visible="confirmDialog.visible" modal :header="$t(confirmDialog.headerKey)" :style="{ width: '36rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem;">
          <span style="word-break: break-word; line-height: 1.6;" v-html="$t(confirmDialog.promptKey, { subject: confirmDialog.subject })"></span>
          <div v-if="confirmDialog.headerKey === 'restart_sandbox'" class="flex items-center gap-2">
            <Checkbox v-model="confirmDialog.checkbox" inputId="confirm_checkbox" binary />
            <label for="confirm_checkbox" class="cursor-pointer">{{ $t('force_restart') }}</label>
          </div>
          <Message
            v-if="i18next.exists(confirmWarningKey)"
            severity="warn" size="small" icon="pi pi-exclamation-triangle"
          >
            {{ $t(confirmWarningKey) }}
          </Message>
          <div v-if="confirmDialog.showPreserveStorageCheckbox" class="flex items-center gap-2 mt-2">
            <Checkbox
              v-model="confirmDialog.preserveStorage"
              inputId="preserve_storage" name="preserve_storage" :binary="true"
            />
            <label for="preserve_storage" class="cursor-pointer">{{ $t('preserve_storage') }}</label>
          </div>
          <div
            v-if="confirmDialog.visible && confirmDialog.showPreserveStorageCheckbox"
            v-show="confirmDialog.preserveStorage"
            class="flex flex-col"
          >
            <Stepper v-model:value="confirmDialog.backupStep" linear class="backup-stepper">
              <StepList>
                <Step
                  v-for="(step, index) in backup.steps"
                  :key="step.kind" :value="String(index + 1)"
                >{{ $t(step.labelKey) }}</Step>
              </StepList>
              <StepPanels>
                <StepPanel
                  v-for="(step, index) in backup.steps"
                  v-slot="{ activateCallback }"
                  :key="step.kind" :value="String(index + 1)"
                >
                  <BackupBlock
                    v-if="confirmDialog.backupStep === String(index + 1)"
                    v-slot="{ triggerBackup, triggering, backupBusy, canProceed }"
                    :host-url="confirmDialog.hostUrl"
                    :kind="step.kind"
                    :file-browser-url="withPreferredSettings(`${confirmDialog.hostUrl}/file-browser/`)"
                    @latest="backup.latest[step.kind] = $event"
                  >
                    <template v-if="step.kind === 'jfs'">
                      <Message
                        v-if="backupBusy"
                        severity="info" size="small" icon="pi pi-info-circle"
                      >
                        {{ $t('jfs_backup_running_note', { file_backup: $t('orphan_storage') }) }}
                      </Message>
                      <Message
                        v-else-if="backup.latest.jfs != null && !backup.covered"
                        severity="warn" size="small" icon="pi pi-exclamation-triangle"
                      >
                        {{ $t('jfs_backup_blocking_warn', {
                          file_backup: $t('orphan_storage'),
                          trigger_backup: $t('trigger_backup')
                        }) }}
                      </Message>
                      <Message
                        v-else-if="backup.latest.jfs != null"
                        severity="info" size="small" icon="pi pi-info-circle"
                      >
                        {{ $t('jfs_backup_note', { file_backup: $t('orphan_storage') }) }}
                      </Message>
                    </template>
                    <div class="backup-step-actions flex flex-wrap items-center gap-2 mt-6">
                      <div style="flex: 1;">
                        <Button
                          v-if="index > 0"
                          :label="$t('get_started.back')"
                          icon="pi pi-arrow-left" severity="secondary"
                          style="width: 100%;"
                          :disabled="triggering || confirmDialog.loading"
                          @click="activateCallback(String(index))"
                        />
                      </div>
                      <Button
                        :label="$t('trigger_backup')"
                        icon="pi pi-save"
                        severity="secondary"
                        class="backup-step-trigger"
                        :loading="triggering" :disabled="confirmDialog.loading"
                        @click="triggerBackup"
                      />
                      <div style="flex: 1; text-align: right;">
                        <Button
                          v-if="index < backup.steps.length - 1"
                          :label="$t('get_started.next')"
                          icon="pi pi-arrow-right" iconPos="right"
                          style="width: 100%;"
                          :disabled="!canProceed || confirmDialog.loading"
                          @click="activateCallback(String(index + 2))"
                        />
                        <Button
                          v-else
                          :label="$t('confirm')"
                          severity="danger"
                          style="width: 100%;"
                          :loading="confirmDialog.loading"
                          :disabled="!canProceed || confirmDialog.loading || !backup.covered"
                          @click="onDialogConfirmClick(confirmDialog)"
                        />
                      </div>
                    </div>
                  </BackupBlock>
                </StepPanel>
              </StepPanels>
            </Stepper>
          </div>
          <Message v-if="confirmDialog.error" size="small" severity="error" variant="simple" class="mt-2">
            {{ confirmDialog.error }}
          </Message>
        </div>
        <div
          v-if="!confirmDialog.showPreserveStorageCheckbox || !confirmDialog.preserveStorage"
          class="flex" style="gap: 2rem; justify-content: center; margin-top: 2.5rem;"
        >
          <Button type="button" :label="$t('cancel')" severity="secondary" @click="confirmDialog.visible = false" :disabled="confirmDialog.loading"></Button>
          <Button
            type="button"
            :label="$t('confirm')"
            severity="danger"
            :loading="confirmDialog.loading"
            @click="onDialogConfirmClick(confirmDialog)"
            autofocus
          />
        </div>
      </Dialog>

      <!-- File Access Dialog -->
      <Dialog v-model:visible="fileAccessDialog.visible" modal :header="$t(fileAccessDialog.titleKey)" :style="{ width: '38rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 0.5rem; margin-bottom: 1rem;">
          <div class="file-access-mode-selector">
            <SelectButton v-model="fileAccessDialog.mode" :options="fileAccessModeOptions" optionLabel="label" optionValue="value" :allowEmpty="false" aria-labelledby="file_access_mode" />
          </div>
          <Message size="small" icon="pi pi-info-circle">
            {{ $t(currentFileAccessMode.descriptionKey) }}
          </Message>

          <span style="word-break: break-word; line-height: 1.5;">{{ $t('sync_information_description') }}</span>

          <div class="flex flex-col gap-2 w-full" v-if="currentFileAccessMode.type === 'webdav'">
            <label for="file_access_address" class="text-sm">{{ $t('webdav_address') }}</label>
            <div class="flex gap-2 w-full">
              <InputText id="file_access_address" :value="currentFileAccessMode.accessAddress" autocomplete="off" disabled style="flex: 1; min-width: 0;" />
              <Button
                icon="pi pi-copy"
                @click="
                  copyToClipboardWithToast(
                    currentFileAccessMode.accessAddress,
                    'address_copied_successfully'
                  )
                "
                :disabled="!currentFileAccessMode.accessAddress"
                v-tooltip.top="$t('copy')"
              />
            </div>
          </div>
          <div class="flex flex-col gap-2 w-full">
            <label for="file_access_secret" class="text-sm">{{ $t(currentFileAccessMode.secretLabelKey) }}</label>
            <div class="flex gap-2 w-full">
              <InputText id="file_access_secret" :value="fileAccessDialog.secret" autocomplete="off" disabled style="flex: 1; min-width: 0;" />
              <ButtonGroup>
                <Button icon="pi pi-refresh" severity="danger" @click="rotateFileAccessSecret" :loading="fileAccessDialog.loading" v-tooltip.top="$t('rotate_token')"/>
                <Button
                  icon="pi pi-copy"
                  @click="
                    copyToClipboardWithToast(
                      fileAccessDialog.secret,
                      currentFileAccessMode.copiedKey
                    )
                  "
                  :disabled="!fileAccessDialog.secret"
                  v-tooltip.top="$t('copy')"
                  autofocus
                />
              </ButtonGroup>
            </div>
          </div>

          <div class="flex flex-col gap-1 w-full" v-if="currentFileAccessMode.type === 'rsync'">
             <span class="text-sm font-semibold">{{ $t('rsync_example_command') }}</span>
             <div class="flex gap-2 w-full items-stretch">
               <div class="cmd-block font-mono">
                  <div v-for="(line, index) in getRsyncCommandLines()" :key="index" class="cmd-line" data-prefix="$">
                    <span class="cmd-text">{{ line }}</span>
                  </div>
                </div>
                <Button
                  icon="pi pi-copy"
                  @click="
                    copyToClipboardWithToast(
                      getRsyncCommandLines().join('\n'),
                      'command_copied_successfully'
                    )
                  "
                  v-tooltip.top="$t('copy')"
                />
             </div>
           </div>

          <Message v-if="fileAccessDialog.error" size="small" severity="error" variant="simple">
            {{ $t(fileAccessDialog.errorKey) }}
          </Message>
        </div>
      </Dialog>

      <SafeConnectDialog ref="safeConnectDialog" :copy="copyToClipboardWithToast" />

      <!-- DatabaseInfo Dialog -->
      <Dialog v-model:visible="dbInfoDialog.visible" modal :header="$t('database_details')" :style="{ width: '38rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <span style="word-break: break-word; line-height: 1.5;" v-html="$t('db_info_description', { dbName: dbInfoDialog.dbName })"></span>
          <Textarea :value="getDbInfoPromptText()"
                    rows="7" readonly disabled class="prompt-textarea" />
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Select
            v-model="dbInfoDialog.promptLang"
            :options="dbPromptLangs"
            optionLabel="name"
            optionValue="code"
            style="flex: 0 0 20%; max-width: 14rem;"
          />
          <Button
            :label="$t('copy')"
            icon="pi pi-copy"
            @click="
              copyToClipboardWithToast(
                getDbInfoPromptText(),
                'prompt_copied_successfully'
              )
            "
            style="flex: 0 0 20%; max-width: 14rem; justify-content: center;"
            autofocus
          />
        </div>
      </Dialog>

      <!-- Remote Desktop Dialog -->
      <Dialog v-model:visible="remoteDesktopDialog.visible" modal :header="$t('remote_desktop')" :style="{ width: '34rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4 mt-4">
          <Message size="small" icon="pi pi-info-circle">
            {{ $t('remote_desktop_description') }}
          </Message>

          <div class="remote-desktop-actions flex items-center gap-4">
            <div class="flex items-center gap-4">
              <label for="remote_desktop_switch">{{ $t('remote_desktop_service') }}</label>
              <ToggleSwitch
                inputId="remote_desktop_switch"
                class="shrink-0"
                v-model="remoteDesktopDialog.enabled"
                :disabled="remoteDesktopDialog.loading"
                @change="toggleRemoteDesktop"
              />
            </div>
            <Button
              v-if="remoteDesktopDialog.enabled && !remoteDesktopDialog.loading"
              :label="$t('remote_desktop_panel')"
              icon="pi pi-external-link"
              size="small"
              class="ml-auto shrink-0"
              :loading="!remoteDesktopDialog.panelReady"
              @click="openUrl(withPreferredSettings(`${remoteDesktopDialog.hostUrl}/desktop/`))"
            />
            <i
              v-else-if="remoteDesktopDialog.loading"
              class="pi pi-spin pi-spinner ml-auto"
            />
          </div>

          <div
            v-if="remoteDesktopDialog.enabled && !remoteDesktopDialog.loading"
            class="flex flex-col gap-2 w-full pt-4"
          >
            <label for="remote_desktop_prompt">{{ $t('remote_desktop_prompt_label') }}</label>
            <div class="flex gap-2 w-full items-stretch">
              <Textarea
                id="remote_desktop_prompt"
                :value="$t('remote_desktop_prompt')"
                rows="3"
                readonly
                disabled
                class="prompt-textarea"
              />
              <Button
                icon="pi pi-copy"
                @click="copyToClipboardWithToast($t('remote_desktop_prompt'), 'prompt_copied_successfully')"
                :disabled="!$t('remote_desktop_prompt')"
                v-tooltip.top="$t('copy')"
              />
            </div>
          </div>

          <Message v-if="remoteDesktopDialog.error" size="small" severity="error" icon="pi pi-times-circle" variant="simple">
            {{ remoteDesktopDialog.error }}
          </Message>
        </div>
      </Dialog>

    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import dayjs from 'dayjs'
import breakingChanges from './breakingChanges.json'
import { TranslationComponent, useTranslation } from 'i18next-vue'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import ButtonGroup from 'primevue/buttongroup'
import TreeTable from 'primevue/treetable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import ToggleSwitch from 'primevue/toggleswitch'
import ProgressBar from 'primevue/progressbar'
import MeterGroup from 'primevue/metergroup'
import Tooltip from 'primevue/tooltip'
import InputText from 'primevue/inputtext'
import Textarea from 'primevue/textarea'
import Select from 'primevue/select'
import SelectButton from 'primevue/selectbutton'
import Checkbox from 'primevue/checkbox'
import InputNumber from 'primevue/inputnumber'
import Dialog from 'primevue/dialog'
import Stepper from 'primevue/stepper'
import StepList from 'primevue/steplist'
import Step from 'primevue/step'
import StepPanels from 'primevue/steppanels'
import StepPanel from 'primevue/steppanel'
import Message from 'primevue/message'
import Toast from 'primevue/toast'
import Paginator from 'primevue/paginator'
import OverlayBadge from 'primevue/overlaybadge'
import { useToast } from 'primevue/usetoast'
import { z } from 'zod'
import ActionMenu from './components/ActionMenu.vue'
import BackupBlock from './components/BackupBlock.vue'
import AgentManagerDialog from './components/AgentManagerDialog.vue'
import ConnectorManagerDialog from './components/ConnectorManagerDialog.vue'
import CreateSandboxDialog from './components/CreateSandboxDialog.vue'
import SafeConnectDialog from './components/SafeConnectDialog.vue'
import ExpireNotice from './components/ExpireNotice.vue'
import UsageChart from './components/UsageChart.vue'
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
import bitwardenIcon from './assets/bitwarden.svg'
import onepasswordIcon from './assets/onepassword.svg'
import mimoIcon from './assets/mimo.svg'
import xaiIcon from './assets/xai.svg'
import highclawsIcon from './assets/highclaws.svg'
import sandboxPlaceholder from './assets/sandbox-placeholder.png'

import SandboxUsageDialog from './components/SandboxUsageDialog.vue'
import { formatBigCount, formatBytes, useTimeFormat } from './components/format.js'

const provisionApiPrefix = import.meta.env.VITE_PROVISION_API_PREFIX
const connectorsApiPrefix = import.meta.env.VITE_CONNECTORS_API_PREFIX
const personaPromptWordPattern = /[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]|[A-Za-z0-9_]+(?:[-'][A-Za-z0-9_]+)*/g
const supportedTimezones = Intl.supportedValuesOf ? Intl.supportedValuesOf('timeZone') : []

const { t, i18next } = useTranslation()
const { formatTimeAgo, formatDetailedTime } = useTimeFormat()
const toast = useToast()
const router = useRouter()
const createSandboxDialog = ref()
const expireNotice = ref()
const isInitialDebouncing = ref(true)
const expandedKeys = ref({})

const openUrl = (url) => { window.open(url, '_blank') }

const withPreferredSettings = (url) => {
  const lang = i18next.resolvedLanguage || i18next.language || ''
  const parsedUrl = new URL(url, window.location.origin)

  if (lang) parsedUrl.searchParams.set('lang', lang)
  parsedUrl.searchParams.set('theme', document.documentElement.classList.contains('p-dark') ? 'dark' : 'light')

  return parsedUrl.toString()
}

const isTutorial = (name) => {
  return i18next.languages.some((lng) => i18next.t('tutorial:name', { lng }) === name)
}

const getDiskUsageMeters = (nodeData) => {
  const { currentWorktreeUsage, otherWorktreeUsage, backupUsage, systemUsage, planCapacity } = nodeData

  return [
    {
      label: t('worktrees'),
      labelValue: currentWorktreeUsage + otherWorktreeUsage,
      color: 'var(--p-primary-color)',
      value: Math.max(planCapacity / 100, currentWorktreeUsage)
    },
    { color: 'var(--p-primary-300)', value: otherWorktreeUsage },
    { label: t('backups'), color: 'var(--p-orange-400)', value: backupUsage },
    { label: t('system_usage'), color: 'var(--p-purple-400)', value: systemUsage }
  ]
}

const diskTooltip = (nodeData) => {
  return t('storage_tooltip', {
    current: formatBytes(nodeData.currentWorktreeUsage),
    other: formatBytes(nodeData.otherWorktreeUsage),
    backups: formatBytes(nodeData.backupUsage),
    system: formatBytes(nodeData.systemUsage),
    total: formatBytes(nodeData.planCapacity),
    free: formatBytes(nodeData.freeSpace)
  })
}

// --- Computed Nodes ---
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const rawProvisions = ref([])
const provisionDetails = ref({})

const mockNodes = [
  {
    key: '0',
    data: {
      type: 'sandbox', name: 'very-long-sandbox-name-up-to-32c', status: 'ready',
      node_id: '3f9c2b7e-20261018-142233',
      homepage: 'live',
      breakingChanges: ['2026-11-30T04:48:20Z', '2026-11-17T20:47:37Z'],
      hostUrl: 'https://example.com', scheduledUnreadCount: 3,
      created_at: new Date(Date.now() - 1000 * 60 * 5).toISOString(),
      connectors: [
        {
          provider: 'Discord', profile_id: 'default',
          profile_display_name: 'alice', redacted_key: 'mock…0001'
        },
        {
          provider: 'Discord', profile_id: 'agent-research',
          profile_display_name: 'bob', redacted_key: 'mock…0002'
        }
      ],
      remoteDesktopStatus: 'ok',
      upstream_ip: '203.0.113.10', mapped_ports: { reverse_ssh: { server: '203.0.113.10', destination: '10.20.0.2' } }
    },
    children: [
      { key: '0-ai-model', data: { model_cap_dollars: 10, prompt_tokens_total: 2909005, completion_tokens_total: 40227,
        type: 'ai_model', name: 'ai_model', status: 'ready', provision_id: 'mock-provision-0', hostUrl: 'https://example.com', agents: [{ id: 'default', display_name: 'Default Assistant', model_rid: 1, model: { provider: 'openrouter', model_id: 'openai/gpt-4o' } }, { id: 'agent-research', display_name: 'Researcher', model_rid: 2, model: { provider: 'opencode-zen', model_id: 'anthropic/claude-3-5-sonnet' } }], allAgents: [{ id: 'default', display_name: 'Default Assistant', model_rid: 1, model: { provider: 'openrouter', model_id: 'openai/gpt-4o' } }, { id: 'agent-research', display_name: 'Researcher', model_rid: 2, model: { provider: 'opencode-zen', model_id: 'anthropic/claude-3-5-sonnet' } }] }, children: [] },
      { key: '0-0-browser', data: { type: 'browser', name: 'web_browser', status: 'ok', hostUrl: 'https://example.com', upstream_ip: '203.0.113.10', mapped_ports: { wireguard: 10127 }, tabCount: 2, favicons: ['https://www.google.com/favicon.ico', 'https://github.githubassets.com/favicons/favicon.svg'], tabIds: ['mock-google', 'mock-github'] } },
      { key: '0-1-disk', data: { type: 'worktree', name: 'thirty-two-chars-long-worktree-1', status: 'ready', hostUrl: 'https://example.com', upstream_ip: '34.95.32.131', mapped_ports: { webdav: 10080, rsync: 10073 }, created_at: new Date(Date.now() - 1000 * 60 * 60 * 2).toISOString(), last_accessed_at: new Date(Date.now() - 1000 * 10).toISOString(), currentWorktreeUsage: 1024 * 1024 * 150, otherWorktreeUsage: 1024 * 1024 * 250, backupUsage: 1024 * 1024 * 100, systemUsage: 1024 * 1024 * 100, freeSpace: 1024 * 1024 * 200, planCapacity: 1024 * 1024 * 800 } },
      { key: '0-2-db', data: { type: 'database', name: 'foo', status: 'ready', hostUrl: 'https://example.com', tableCount: 2, tables: ['users', 'sessions'], created_at: new Date(Date.now() - 1000 * 60 * 60).toISOString(), username: 'user_e3f2', password: 'mockpassword123', db_host: 'db', db_port: 5432 } }
    ]
  },
  {
    key: '1',
    data: { type: 'sandbox', name: 'B', status: 'ready', node_id: '8b1e5d0c-20261017-091504',
      breakingChanges: ['2026-11-30T03:52:38Z', '2026-11-28T10:06:43Z'],
      hostUrl: 'https://example.com', scheduledUnreadCount: 23, created_at: new Date(Date.now() - 1000 * 60 * 10).toISOString(), connectors: ['Discord', 'Telegram', 'Slack', 'Weixin', 'Feishu', 'LINE', 'Buzz'].map(provider => ({
      provider, profile_id: 'default', profile_display_name: 'Primary'
    })), remoteDesktopStatus: 'stopped', upstream_ip: '203.0.113.11', mapped_ports: { reverse_ssh: { server: '203.0.113.11', destination: '10.20.0.3' } } },
    children: [
      { key: '1-ai-model', data: { prompt_tokens_total: 305000, completion_tokens_total: 12000,
        type: 'ai_model', name: 'ai_model', status: 'ready', provision_id: 'mock-provision-1', hostUrl: 'https://example.com', agents: Array.from({ length: 7 }, (_, id) => ({ id: `preview-${id}`, display_name: 'Primary', model_rid: 7, model: { provider: 'highclaws', model_id: 'highclaws/qwen3-235b' } })), allAgents: [{ id: 'default', display_name: 'Primary', model_rid: 7, model: { provider: 'highclaws', model_id: 'highclaws/qwen3-235b' } }, { id: 'agent-writer', display_name: 'Writer', model_rid: null, model: null }] }, children: [] },
      { key: '1-0-browser', data: { type: 'browser', name: 'web_browser', status: 'ok', hostUrl: 'https://example.com', upstream_ip: '203.0.113.11', mapped_ports: { wireguard: 10128 }, tabCount: 1, favicons: [''], tabIds: ['mock-b'] } },
      {
        key: '1-1-disk',
        data: {
          type: 'worktree', name: 'empty-worktree', status: 'ready', hostUrl: 'https://example.com',
          upstream_ip: '203.0.113.11', mapped_ports: { webdav: 10081, rsync: 10074 },
          created_at: new Date(Date.now() - 1000 * 60 * 3).toISOString(),
          last_accessed_at: new Date(Date.now() - 1000 * 60 * 3).toISOString(),
          currentWorktreeUsage: 0, otherWorktreeUsage: 0, backupUsage: 0, systemUsage: 0,
          freeSpace: 1024 * 1024 * 800, planCapacity: 1024 * 1024 * 800
        }
      }
    ]
  },
  {
    key: '2',
    data: { type: 'sandbox', name: 'Deleted Sandbox', status: 'deleted', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 365 * 3).toISOString(), connectors: [] },
    children: [
      { key: '2-orphan-storage', data: { type: 'orphan_storage', status: 'claimed', provision_id: 'mock-provision-2', created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 2).toISOString() } }
    ]
  },
  {
    key: '3',
    data: { type: 'sandbox', name: 'Backed Up Sandbox', status: 'deleted', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 20).toISOString(), connectors: [] },
    children: [
      { key: '3-orphan-storage', data: { type: 'orphan_storage', status: 'success', provision_id: 'mock-provision-3', created_at: new Date(Date.now() - 1000 * 60 * 60 * 3).toISOString() } }
    ]
  },
  {
    key: '4',
    data: { type: 'sandbox', name: 'C', status: 'provisioning', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString(), connectors: [] },
    children: []
  },
  {
    key: '5',
    data: { type: 'sandbox', name: 'D', status: 'failure', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(), connectors: [] },
    children: []
  }
]

const mockConnectors = [
  { id: 'c1', name: 'Discord', provider: 'Discord' },
  { id: 'c2', name: 'Telegram', provider: 'Telegram' },
  { id: 'c4', name: 'Weixin', provider: 'Weixin' },
]

const mockPasswords = [
  { id: 'p1', name: 'Bitwarden', provider: 'Bitwarden' },
  { id: 'p2', name: 'OnePassword', provider: 'OnePassword' },
]

const mockAgents = [
  { id: 'default', display_name: 'Default Assistant' },
  { id: 'agent-research', display_name: 'Researcher' }
]

// Persona prompts of the mock agents, shaped like GET /mgr/api/v1/prompt/persona.
const mockPersonas = {
  word_limit: 500,
  items: [
    {
      profile_id: 'default',
      prompt: 'You are a friendly general-purpose assistant.'
    },
    {
      profile_id: 'agent-research',
      prompt: 'You are a careful researcher who cites sources.'
    }
  ]
}

// Saved persona presets, shaped like the items of GET prompts/persona.
const mockPersonaPresets = [
  { prompt: 'You are a concise assistant who answers in short bullet points.' }
]

const mockModels = [
  { id: 1, name: 'gpt-4o', provider: 'openrouter', isFree: false, used_by_total: 4 },
  { id: 2, name: 'claude-3-5-sonnet', provider: 'opencode-zen', isFree: false, used_by_total: 2 },
  { id: 3, name: 'gpt-5-codex', provider: 'openai-codex', isFree: false, used_by_total: 0 },
  { id: 4, name: 'mimo-tokenplan', provider: 'mimo-tokenplan', isFree: false, used_by_total: 1 },
  { id: 5, name: 'gemini-2.0-flash', provider: 'openrouter', isFree: false, used_by_total: 5 },
  { id: 6, name: 'deepseek-r1', provider: 'openrouter', isFree: true, used_by_total: 3 },
  { id: 7, name: 'llama-3-8b', provider: 'openrouter', isFree: true, used_by_total: 1 },
  { id: 8, name: 'qwen3-235b', provider: 'highclaws', isFree: false, used_by_total: 0 },
]
//const mockConnectors = [
//  { id: 'c1', name: 'Discord', provider: 'Discord' },
//  { id: 'c2', name: 'Telegram', provider: 'Telegram' },
//  { id: 'c4', name: 'Weixin', provider: 'Weixin' },
//]

const maxProviderIcons = 6

const upgradeInfoDialog = reactive({
  visible: false,
  name: '',
  breakingChanges: []
})

const openUpgradeInfoDialog = (sandbox) => {
  upgradeInfoDialog.name = sandbox.name
  upgradeInfoDialog.breakingChanges = sandbox.breakingChanges
  upgradeInfoDialog.visible = true
}

const breakingChangeText = computed(() => upgradeInfoDialog.breakingChanges.map(date =>
  t('dated_breaking_change', {
    time: formatTimeAgo(date),
    change: t(`breakingChanges.${date}`, { nsSeparator: false }),
    interpolation: { escapeValue: false }
  })
).join('\n'))

// versions: {
//   sandbox_mgr: { created: '2026-11-27' },
//   sandbox_env: { created: '2026-12-01' }
// }
// breakingChanges: {
//   '2026-11-30': { affected: ['sandbox_mgr'] }, -> show, 11-27 < 11-30
//   '2026-11-29': { affected: ['sandbox_env'] }, -> hide, 12-01 > 11-29
//   '2026-11-28': { affected: ['jfs_mount'] }    -> hide, sandbox created 12-01 > 11-28
// }
function applicableBreakingChanges(versions, createdAt) {
  return Object.keys(breakingChanges).filter(date =>
    breakingChanges[date].affected.some(service =>
      Date.parse(versions?.[service]?.created ?? createdAt) < Date.parse(date)
    )
  )
}

const nodes = computed(() => {
  if (isLayoutDebug) {
    if (showDeleted.value) {
      return mockNodes
    } else {
      return mockNodes.filter(node => node.data.status !== 'deleted')
    }
  }
  return rawProvisions.value.map(item => {
    const details = provisionDetails.value[item.provision_id] || { status: 'started', hostUrl: null, scheduledUnreadCount: 0 }
    return {
      key: item.provision_id,
      data: {
        type: 'sandbox',
        name: item.name,
        status: details.status,
        hostUrl: details.hostUrl,
        scheduledUnreadCount: details.scheduledUnreadCount,
        created_at: item.init_timestamp,
        connectors: details.connectors || [],
        homepage: details.homepage,
        breakingChanges: details.breakingChanges,
        provision_id: item.provision_id,
        node_id: item.node_id,
        rid: item.id,
        remoteDesktopStatus: details.remoteDesktopStatus,
        upstream_ip: details.upstream_ip,
        mapped_ports: details.mapped_ports
      },
      children: details.children || []
    }
  })
})

const fetchRemoteOverview = async (hostUrl, provision, upstreamIp, mappedPorts) => {
  const provision_id = provision.provision_id
  const ov = await axios.get(`${hostUrl}/mgr/api/v1/overview`, {
    headers: { 'Accept': 'application/json' },
    timeout: 5000,
    withCredentials: true
  })

  const children = []
  const connectorData = ov.data.connectors || {}
  let connectors
  if (connectorData.items != null) {
    connectors = connectorData.items
  } else {
    // Compatibility with older sandboxes that return only grouped provider names.
    connectors = (connectorData.providers || []).map(provider => ({ provider }))
  }

  // Add one AI model row for all agents with configured models.
  const agents = ov.data.agents?.items || []
  const modelAgents = agents.filter(agent => agent.model)
  if (modelAgents.length) {
    children.push({
      key: `${provision_id}-ai-model`,
      data: {
        type: 'ai_model',
        name: 'ai_model',
        status: 'ready',
        agents: modelAgents,
        allAgents: agents,
        provision_id,
        hostUrl,
        prompt_tokens_total: ov.data.modelproxy?.prompt_tokens_total ?? 0,
        completion_tokens_total: ov.data.modelproxy?.completion_tokens_total ?? 0,
        model_cap_dollars: provision.model_cap_dollars
      },
      children: []
    })
  }

  // Add browser item
  if (ov.data.browser?.status === 'ok') {
    const top_tabs = ov.data.browser.top_tabs || []
    const favicons = top_tabs.map(t => {
      if (t.faviconUrl.startsWith('cache:')) {
        const url = encodeURIComponent(t.faviconUrl.slice(6))
        return `${hostUrl}/web-browser/api/favicon?url=${url}`
      } else {
        return t.faviconUrl
      }
    })
    const tabIds = top_tabs.map(t => t.id)

    children.push({
      key: `${provision_id}-0-browser`,
      data: {
        type: 'browser',
        name: 'web_browser', // Use translation key
        status: ov.data.browser.status,
        hostUrl: hostUrl,
        upstream_ip: upstreamIp,
        mapped_ports: mappedPorts,
        tabCount: ov.data.browser.tab_count,
        favicons: favicons,
        tabIds: tabIds
      },
      children: []
    })
  }

  // Add worktrees (disks)
  if (ov.data.disks && ov.data.disks.status === 'ready') {
    const disks = ov.data.disks.disks || []

    // Calculate total usage for "other disks"
    let totalWorktreeUsage = 0;
    for (const disk of disks) {
      totalWorktreeUsage += disk.usage_bytes || 0;
    }
    // Older sandboxes omit root_files_bytes, free_bytes and system_bytes.
    const backupUsage = ov.data.disks.root_files_bytes ?? 0
    const freeSpace = ov.data.disks.free_bytes
      ?? ov.data.disks.capacity_bytes - totalWorktreeUsage
    const systemUsage = ov.data.disks.system_bytes ?? 0

    for (const disk of disks) {
      children.push({
        key: `${provision_id}-1-disk-${disk.name}`,
        data: {
          type: 'worktree',
          name: disk.name,
          status: 'ready',
          hostUrl: hostUrl,
          created_at: disk.created_at,
          last_accessed_at: disk.last_accessed_at,
          currentWorktreeUsage: disk.usage_bytes || 0,
          otherWorktreeUsage: totalWorktreeUsage - (disk.usage_bytes || 0),
          planCapacity: totalWorktreeUsage + backupUsage + systemUsage + freeSpace,
          backupUsage,
          systemUsage,
          freeSpace,
          upstream_ip: upstreamIp,
          mapped_ports: mappedPorts
        },
        children: []
      })
    }
  }

  // Add databases
  if (ov.data.db && ov.data.db.status === 'ok') {
    if (ov.data.db.items) {
      for (const db of ov.data.db.items) {
        // The backend returns db_name like 'db_test', we extract the 'test' part
        const dbName = db.db_name.startsWith('db_') ? db.db_name.substring(3) : db.db_name
        children.push({
          key: `${provision_id}-2-db-${dbName}`,
          data: {
            type: 'database',
            name: dbName,
            status: 'ready',
            hostUrl: hostUrl,
            tableCount: db.tables ? db.tables.length : 0,
            tables: db.tables || [],
            created_at: db.created_at,
            db_host: db.db_host,
            db_port: db.db_port,
            username: db.username,
            password: db.password
          },
          children: []
        })
      }
    }
  }

  const initializationStatus = ov.data.initialization?.status
  const scheduledUnreadCount = Number(ov.data.crons?.total_unread || 0)
  const remoteDesktopStatus = ov.data.guacamole?.status
  return {
    children, agents, connectors, initializationStatus,
    scheduledUnreadCount, remoteDesktopStatus,
    homepage: ov.data.homepage,
    breakingChanges: applicableBreakingChanges(ov.data.versions, provision.init_timestamp),
    upstream_ip: upstreamIp,
    mapped_ports: mappedPorts
  }
}

const fetchSandboxProgress = async (provisionId) => {
  const progressRes = await axios.get(`${provisionApiPrefix}progress/${provisionId}`, {
    headers: { 'Accept': 'application/json' },
    timeout: 5000,
  })
  const stage1 = parseInt(progressRes.data.stage1)
  const stage2 = parseInt(progressRes.data.stage2)
  const total = Math.max(10, stage1 + stage2)
  // progress estimate
  return `${total}/${52 + 33}`
}

const fetchSandboxStatus = async (provision) => {
  let status = 'started'
  let hostUrl = null
  let overview = {
    children: [],
    agents: [],
    connectors: [],
    scheduledUnreadCount: 0
  }

  if (provision.status === 'deleted' || provision.status === 'deleting') {
    status = provision.status
    if (['success', 'claimed'].includes(provision.ProvisionBkt_status)) {
      overview.children.push({
        key: `${provision.provision_id}-orphan-storage`,
        data: {
          type: 'orphan_storage',
          status: provision.ProvisionBkt_status,
          created_at: provision.last_timestamp,
          provision_id: provision.provision_id
        }
      })
    }
    return { status, hostUrl, ...overview }
  }

  // Step 0: Storage/Bucket Check
  if (provision.ProvisionBkt_status === 'failure') {
    status = 'failure'
    return { status, hostUrl, ...overview }
  }

  // Step 1: VPS Check
  if (provision.ProvisionVPS_status !== 'success') {
    if (provision.ProvisionVPS_status === 'failure') {
      status = 'failure'
      if (provisionDetails.value[provision.provision_id]?.status !== 'failure') {
        toast.add({
          severity: 'error',
          summary: t('error'),
          detail: t('error_code_host_capacity_unavailable'),
          life: 7000
        })
      }
      return { status, hostUrl, ...overview }
    }
    if (!provision.ProvisionVPS_job_id) {
      status = 'provisioning'
      return { status, hostUrl, ...overview }
    }

    try {
      const res = await axios.get(`${provisionApiPrefix}job/${provision.ProvisionVPS_job_id}`)
      status = res.data.status === 'failed' ? 'failure' : `provisioning:${res.data.progress}`
    } catch (e) {
      status = 'provisioning'
    }
    return { status, hostUrl, ...overview }
  }

  // Step 2: Proxy Check (VPS is success)
  if (provision.ProvisionProxy_status !== 'success') {
      if (provision.ProvisionProxy_status === 'failure') {
        status = 'failure'
        return { status, hostUrl, ...overview }
      }
      if (
        provision.ProvisionProxy_status === null &&
        provision.ProvisionProxy_job_id === null &&
        provision.ProvisionProxy_result === null
      ) {
        // Proxy is disabled for this sandbox, treat as ready
        status = 'ready'
        return { status, hostUrl, ...overview }
      }
      status = 'provisioning'
      return { status, hostUrl, ...overview }
  }

  // Step 3 & 4: Sandbox Ready Check
  let upstreamIp = null
  const mappedPorts = provision.mapped_ports

  if (provision.ProvisionProxy_result) {
    try {
      const resObj = typeof provision.ProvisionProxy_result === 'string'
        ? JSON.parse(provision.ProvisionProxy_result)
        : provision.ProvisionProxy_result
      if (resObj && resObj.host) hostUrl = `https://${resObj.host}`
      if (resObj && resObj.upstream_ip) upstreamIp = resObj.upstream_ip
    } catch (e) {
      // ignore
    }
  }

  if (hostUrl) {
    try {
      // A ready sandbox can be briefly slow to answer, e.g. during a browser
      // restart. Retry so a transient failure is not reported as "Unreachable".
      const fetchRemoteOverviewWithRetries = (retriesLeft) => fetchRemoteOverview(
        hostUrl, provision, upstreamIp, mappedPorts
      ).catch(async (e) => {
        if (!retriesLeft) throw e
        await new Promise(resolve => setTimeout(resolve, 1000))
        return fetchRemoteOverviewWithRetries(retriesLeft - 1)
      })
      overview = await fetchRemoteOverviewWithRetries(provision.ever_ready ? 2 : 0)

      // Keep polling while the sandbox finishes its provision callback.
      if (overview.initializationStatus === 'in_progress') {
        status = 'reloading'
      } else {
        status = 'ready'
      }
    } catch (e) {
      if (provision.ever_ready) {
        status = 'unreachable'
      } else {
        try {
          const progress = await fetchSandboxProgress(provision.provision_id)
          status = `sandbox_installing:${progress}`
        } catch (ee) {
          status = 'sandbox_installing'
        }
      }
    }
  } else {
    status = 'failure'
  }

  return { status, hostUrl, ...overview }
}

let pollTimer = null
const refreshViewList = async () => {
  if (pollTimer) clearTimeout(pollTimer)

  if (isLayoutDebug) {
    totalProvisions.value = mockNodes.length
    isInitialDebouncing.value = false
    return
  }

  try {
    const response = await axios.get(`${provisionApiPrefix}provisions`, {
      params: {
        show_deleted: showDeleted.value ? 'true' : 'false',
        limit: itemsPerPage.value,
        page: currentPage.value,
        sort_field: sortField.value,
        sort_order: sortOrder.value
      }
    })

    rawProvisions.value = response.data.items
    totalProvisions.value = response.data.total_records

    let hasActiveProvisioning = false

    await Promise.all(rawProvisions.value.map(async (provision) => {
      const details = await fetchSandboxStatus(provision)
      if (!sandboxState.isSettled(details?.status)) {
        hasActiveProvisioning = true
      }
      provisionDetails.value[provision.provision_id] = details
    }))

    if (hasActiveProvisioning) {
      pollTimer = setTimeout(refreshViewList, 4000)
    }
    const lastPage = Math.max(0, Math.ceil(totalProvisions.value / itemsPerPage.value) - 1)
    if (currentPage.value > lastPage) {
      currentPage.value = lastPage
      await refreshViewList()
    }

  } catch (error) {
    console.error("Failed to load provisions:", error)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('err_load_provisions_failed'),
      life: 5000
    })
  } finally {
    isInitialDebouncing.value = false
  }
}

onMounted(() => {
  refreshViewList()
})

onUnmounted(() => {
  if (pollTimer) clearTimeout(pollTimer)
})

// --- Tooltip (v-tooltip and v-focus) ---
const vTooltip = Tooltip
const vFocus = {
  mounted: (el) => el.focus()
}

// --- Table Options ---
const showDetailedTime = ref(false)
const showDeleted = ref(false)

// --- Inline Editing ---
const editingNodeKey = ref(null)
const editingNodeName = ref('')

const NAME_PATTERN = /^[\p{L}\p{N}_-]+$/u

const nameSchema = z.string()
  .min(1, { message: 'err_name_required' })
  .max(20, { message: 'err_name_too_long' })
  .regex(NAME_PATTERN, { message: 'err_name_invalid_format' })

const startEditing = (node) => {
  editingNodeKey.value = node.key
  editingNodeName.value = node.data.name
}

const stopEditing = async (node) => {
  /* execution guard */
  if (editingNodeKey.value !== node.key) return
  editingNodeKey.value = null

  const oldName = node.data.name
  const newName = editingNodeName.value
  if (newName === oldName) return

  const result = nameSchema.safeParse(newName)
  if (!result.success) {
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t(result.error.issues[0].message),
      life: 5000
    })
    return
  }

  // Vue redraws only when a watched object changes. A worktree's node.data is
  // watched, but a sandbox's node.data is a plain copy made by `nodes`, so
  // for a sandbox we change its rawProvisions entry instead.
  const owner = node.data.type === 'sandbox'
    ? rawProvisions.value.find(p => p.provision_id === node.data.provision_id)
    : node.data

  try {
    owner.name = newName
    if (node.data.type === 'worktree') {
      await axios.post(`${node.data.hostUrl}/mgr/api/v1/rename/${oldName}/${newName}`, null, {
        headers: { 'Accept': 'application/json' },
        timeout: 5000,
        withCredentials: true
      })
    } else {
      await axios.post(`${provisionApiPrefix}sandbox/rename/${node.data.provision_id}/${newName}`)
    }
    setTimeout(() => {
      refreshViewList()
    }, 1000)

  } catch (error) {
    owner.name = oldName
    console.error("Rename failed:", error)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t(error?.response?.status === 409
        ? 'err_rename_conflict'
        : 'err_rename_failed'),
      life: 5000
    })
  }
}

// --- States and Progress ---
const sandboxState = {
  base: (status) => status.split(':')[0],
  isSettled: (status) => ['ready', 'failure', 'deleted'].includes(status),
  isDeletionStarted: (status) => ['deleting', 'deleted'].includes(status),
  menu: (status) => ({
    ready: 'full',
    unreachable: 'recovery',
    reloading: 'delete_only',
    sandbox_installing: 'delete_only',
    failure: 'delete_only',
    deleting: 'delete_only'
  })[sandboxState.base(status)]
}

const getNodeIcon = (node) => {
  if (node.data.type === 'sandbox') return 'pi pi-fw pi-box'
  if (node.data.type === 'orphan_storage') return 'pi pi-fw pi-save'
  if (node.data.type === 'worktree') return 'pi pi-fw pi-folder-open'
  if (node.data.type === 'browser') return 'pi pi-fw pi-globe'
  if (node.data.type === 'ai_model') return 'pi pi-fw pi-microchip-ai'
  if (node.data.type === 'database') return 'pi pi-fw pi-database'
  return 'pi pi-fw pi-file'
}

const isActiveDisk = (date) => {
  if (!date) return false
  return dayjs().diff(dayjs(date), 'minute') < 1
}

const hasActionMenu = (node) => {
  if (node.data.type === 'sandbox') {
    return sandboxState.menu(node.data.status) !== undefined
  } else {
    return true
  }
}

const connectorIcon = (c) => {
  c = (c || '').toLowerCase()
  const icons = {
    telegram: 'pi pi-telegram',
    discord: 'pi pi-discord',
    slack: 'pi pi-slack',
    weixin: weixinIcon,
    naonao: naonaoIcon,
    feishu: larkIcon,
    line: lineIcon,
    photon: 'pi pi-apple',
    buzz: buzzIcon,
    bitwarden: bitwardenIcon,
    onepassword: onepasswordIcon,
  }
  return icons[c] || 'pi pi-link'
}

const connectorTooltip = (connector) => {
  if (connector.profile_display_name) {
    return `${connector.provider}: ${connector.profile_display_name}`
  } else {
    return connector.provider
  }
}

const tokenUsageTooltip = (data) => {
  const prompt = t('prompt_tokens', { count: formatBigCount(data.prompt_tokens_total) })
  const completion = t('completion_tokens', { count: formatBigCount(data.completion_tokens_total) })
  return `${prompt}\n${completion}`
}

const agentModelTooltip = (agent) => {
  return `${agent.display_name || t('default_agent')} · ${agent.model.model_id}`
}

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

const modelOptionTooltip = (model) => t('model_option_tooltip', {
  name: model.name,
  free: model.isFree ? t('yes') : t('no'),
  count: model.used_by_total || 0
})

const sandboxNeedsAiModel = (node) => (
  node.data?.type === 'sandbox' &&
  node.data.status === 'ready' &&
  !(node.children || []).some(child => child.data?.type === 'ai_model')
)

const sandboxNeedsImConnector = (node) => (
  node.data?.type === 'sandbox' &&
  node.data.status === 'ready' &&
  (node.data.connectors || []).length === 0
)

const sandboxAgents = (node) => {
  if (isLayoutDebug) {
    return node.children.find(child => child.data.type === 'ai_model').data.agents
  } else {
    return provisionDetails.value[node.key].agents
  }
}

const sandboxTodoCount = (node) => {
  if (node.data.type !== 'sandbox') return 0
  return Number(sandboxNeedsAiModel(node)) + Number(sandboxNeedsImConnector(node)) + node.data.scheduledUnreadCount
}

const badgeCapped = (count, cap) => count > cap ? `${cap}+` : count

const statusSeverity = (s) => {
  s = s.split(':')[0]
  const severities = {
    // 0. Base states
    started: 'info',
    deleting: 'warn',
    deleted: 'secondary',
    failure: 'danger',
    success: 'success',
    claimed: 'warn',

    // 1. VPS Provisioning & 2. Proxy Setup
    provisioning: 'warn',

    // 3. Sandbox Installing
    sandbox_installing: 'info',

    // 3.5. Reloading initial resources
    reloading: 'info',

    // 4. Ready
    ready: 'success',

    // 5. Unreachable (was ready, now unresponsive)
    unreachable: 'danger'
  }
  return severities[s] || 'secondary'
}

const progressPercentage = (s) => {
  if (!s || !s.includes(':')) return 0
  const progressStr = s.split(':')[1]
  const parts = progressStr.split('/')
  if (parts.length === 2) {
    const num = parseFloat(parts[0])
    const den = parseFloat(parts[1])
    if (den > 0) {
      const percentage = Math.round((num / den) * 100)
      return Math.min(percentage, 99)
    }
  }
  return 0
}

// --- Action Menu ---
const actionMenu = ref()
const safeConnectDialog = ref()
const sandboxUsageDialog = ref()
const selectedActionNode = ref(null)
const agentManagerDialog = ref()
const connectorManagerDialog = ref()
const passwordManagerDialog = ref()
const usageRanges = computed(() => [
  { label: t('range_10m'), value: 10 },
  { label: t('range_1h'), value: 60 },
  { label: t('range_24h'), value: 1440 },
  { label: t('range_3d'), value: 4320 }
])

const usageDialog = reactive({
  visible: false,
  loading: false,
  error: '',
  minutes: 10,
  provisionId: '',
  nodeId: '',
  cpu: [],
  memory: [],
  memoryBytes: [],
  cpuCores: null,
  memoryTotalBytes: null
})

const usageMockPoints = (base, amplitude) => {
  const end = Math.floor(Date.now() / 1000)
  const step = usageDialog.minutes * 60 / 119
  return Array.from({ length: 120 }, (_, index) => ({
    timestamp: end - (119 - index) * step,
    value: Math.max(0, Math.min(
      100,
      base + Math.sin(index / 8) * amplitude + Math.sin(index / 2.7) * amplitude / 3
    ))
  }))
}

const loadSandboxUsage = async () => {
  usageDialog.loading = true
  usageDialog.error = ''
  if (isLayoutDebug) {
    usageDialog.cpu = usageMockPoints(28, 18)
    usageDialog.memory = usageMockPoints(54, 9)
    // Mock a 9 GiB VM, e.g. 54% -> 4.86 GiB.
    usageDialog.memoryBytes = usageDialog.memory.map(point => ({
      timestamp: point.timestamp,
      value: point.value / 100 * 9 * 1024 ** 3
    }))
    usageDialog.cpuCores = 2
    usageDialog.memoryTotalBytes = 9 * 1024 ** 3
    usageDialog.loading = false
    return
  }
  try {
    const response = await axios.get(
      `${provisionApiPrefix}sandbox/usage/${usageDialog.provisionId}`,
      { params: { minutes: usageDialog.minutes, samples: 120 } }
    )
    usageDialog.cpu = response.data.cpu_percent
    usageDialog.memory = response.data.memory_percent
    usageDialog.memoryBytes = response.data.memory_used_bytes
    usageDialog.cpuCores = response.data.cpu_cores
    usageDialog.memoryTotalBytes = response.data.memory_total_bytes
  } catch (e) {
    console.error(e)
    usageDialog.error = t('err_load_usage_failed')
  } finally {
    usageDialog.loading = false
  }
}

const parseErrorDetail = (err, fallbackKey) => {
  const detail = err?.response?.data?.detail || err?.detail
  const code =
    detail?.code ||                      // FastAPI HTTP error
    err?.response?.data?.error_code ||   // Alternative HTTP error shape
    err?.data?.error_code ||             // Axios Response wrapper around job
    err?.error_code                      // Raw job dict

  if (code && i18next.exists(`error_code_${code}`)) {
    return t(`error_code_${code}`)
  }

  return t(fallbackKey || 'error')
}

const activeActionItems = computed(() => {
  const node = selectedActionNode.value
  if (!node) return []
  if (node.data.type === 'orphan_storage') {
    return [{
      key: 'delete_orphan_storage',
      label: t('delete'),
      icon: 'pi pi-trash',
      danger: true,
      disabled: node.data.status === 'claimed',
      command: () => {
        const parentNode = rawProvisions.value.find(p => p.provision_id === node.data.provision_id)
        openConfirmDialog({
          subject: parentNode.name,
          headerKey: 'delete',
          promptKey: 'confirm_delete_orphan_storage_prompt',
          warningKey: 'confirm_delete_orphan_storage_prompt_warning',
          apiParams: () => ({
            method: 'delete',
            url: `${provisionApiPrefix}orphan-bkt/${node.data.provision_id}`
          }),
          errorKey: 'err_delete_bkt_failed',
          click_off_toast: reloadJobToast({
            pendingKey: 'delete_job_pending',
            successKey: 'success_delete_bkt',
            errorKey: 'err_delete_bkt_failed'
          })
        })
      }
    }]
  }

  if (node.data.type === 'sandbox') {
    const restartAction = {
      key: 'restart_sandbox',
      label: t('restart_sandbox'),
      icon: 'pi pi-refresh',
      command: () => {
        openConfirmDialog({
          subject: node.data.name,
          headerKey: 'restart_sandbox',
          promptKey: 'confirm_restart_prompt',
          warningKey: () => confirmDialog.checkbox ? 'confirm_restart_prompt_warning' : null,
          apiParams: () => ({
            method: 'post',
            url: `${provisionApiPrefix}sandbox/restart/${node.key}`,
            params: confirmDialog.checkbox ? { force: true } : {}
          }),
          errorKey: 'reload_job_failed',
          click_off_toast: (res) => reloadJobToast({
            pendingKey: confirmDialog.checkbox ? 'force_restart_pending' : 'reload_job_pending',
            errorKey: 'reload_job_failed'
          })(res)
        })
      }
    }

    const deleteAction = {
      key: 'delete_sandbox',
      label: t('delete_sandbox'),
      icon: 'pi pi-trash',
      danger: true,
      command: () => {
        openConfirmDialog({
          subject: node.data.name,
          headerKey: 'delete_sandbox',
          promptKey: 'confirm_delete_prompt',
          showPreserveStorageCheckbox: !!node.data.hostUrl,
          preserveStorage: !!node.data.hostUrl,
          hasDatabases: (node.children || []).some(child => child.data.type === 'database'),
          hostUrl: node.data.hostUrl,
          apiParams: () => ({
            method: 'delete',
            url: `${provisionApiPrefix}provision/${node.key}`,
            params: confirmDialog.preserveStorage ? { preserve_bkt: true } : {},
            data: { backups: backup.latest }
          }),
          errorKey: 'err_delete_sandbox_failed',
          click_off_toast: reloadJobToast({
            pendingKey: 'delete_job_pending',
            successKey: 'success_delete_sandbox',
            errorKey: 'err_delete_sandbox_failed'
          })
        })
      }
    }

    if (sandboxState.menu(node.data.status) === 'recovery') {
      return [
        {
          key: 'resource_usage',
          label: t('resource_usage'),
          icon: 'pi pi-chart-line',
          command: () => {
            usageDialog.provisionId = node.key
            usageDialog.nodeId = node.data.node_id
            usageDialog.minutes = 10
            usageDialog.visible = true
            loadSandboxUsage()
          }
        },
        { key: 'sep', separator: true },
        restartAction,
        deleteAction
      ]
    } else if (sandboxState.menu(node.data.status) === 'delete_only') {
      return [deleteAction]
    } else {
      const browser = (node.children || []).find(
        child => child.data?.type === 'browser'
      )
      return [
        {
          key: 'connect_im',
          label: t('connect_to_im'),
          icon: 'pi pi-comments',
          todo: sandboxNeedsImConnector(node),
          command: () => connectorManagerDialog.value.open(node.key, sandboxAgents(node))
        },
        {
          key: 'configure_agents',
          label: t('configure_agents'),
          icon: 'pi pi-users',
          todo: sandboxNeedsAiModel(node),
          command: () => agentManagerDialog.value.open(node.key)
        },
        {
          key: 'connect_passwords',
          label: t('connect_passwords'),
          icon: 'pi pi-key',
          command: () => passwordManagerDialog.value.open(node.key, sandboxAgents(node))
        },
        {
          key: 'scheduled_tasks',
          label: t('scheduled_tasks'),
          icon: 'pi pi-calendar',
          todo: node.data.scheduledUnreadCount,
          items: [
            {
              key: 'view_and_manage',
              label: t('view_and_manage'),
              icon: 'pi pi-list',
              command: () => { openUrl(withPreferredSettings(`${node.data.hostUrl}/scheduled`)) }
            },
            {
              key: 'timezone',
              label: t('set_timezone'),
              icon: 'pi pi-clock',
              command: async () => {
                timezoneDialog.hostUrl = node.data.hostUrl
                timezoneDialog.timezone = null
                timezoneDialog.remoteTimezone = null
                timezoneDialog.error = null
                timezoneDialog.loading = true
                timezoneDialog.visible = true
                timezoneDialog.apiParams = () => ({
                  method: 'post',
                  url: `${provisionApiPrefix}sandbox/timezone/${node.key}`,
                  data: { timezone: timezoneDialog.timezone }
                })
                timezoneDialog.click_off_toast = reloadJobToast({
                  successKey: 'success_timezone_updated',
                  errorKey: 'err_update_timezone_failed'
                })

                try {
                  const res = await axios.get(`${node.data.hostUrl}/mgr/api/v1/timezone`, {
                    headers: { 'Accept': 'application/json' },
                    timeout: 5000,
                    withCredentials: true
                  })
                  timezoneDialog.timezone = res.data.timezone || null
                  timezoneDialog.remoteTimezone = res.data.timezone || null
                } catch (e) {
                  console.error(e)
                  timezoneDialog.error = parseErrorDetail(e, 'err_fetch_timezone')
                } finally {
                  timezoneDialog.loading = false
                }
              }
            }
          ]
        },
        {
          key: 'data_space',
          label: t('data_space'),
          icon: 'pi pi-plus',
          items: [
            {
              key: 'new_empty_worktree',
              label: t('create_worktree'),
              icon: 'pi pi-folder',
              command: () => openCreateForm('worktree', 'create_worktree', () => ({
                method: 'post',
                url: `${node.data.hostUrl}/mgr/api/v1/disk/${createForm.name}`,
                headers: { 'Accept': 'application/json' },
                timeout: 5000,
                withCredentials: true
              }))
            },
            {
              key: 'new_database',
              label: t('create_database'),
              icon: 'pi pi-database',
              command: () => openCreateForm('database', 'create_database', () => ({
                method: 'post',
                url: `${node.data.hostUrl}/mgr/api/v1/db/${createForm.name}`,
                headers: { 'Accept': 'application/json' },
                timeout: 5000,
                withCredentials: true
              }))
            }
          ]
        },
        {
          key: 'connect_local',
          label: t('connect_local'),
          icon: 'pi pi-sitemap',
          items: [
            {
              key: 'connect_computer',
              label: t('connect_computer'),
              icon: 'pi pi-arrow-right-arrow-left',
              command: () => {
                safeConnectDialog.value.open(node)
              }
            },
            {
              key: 'remote_desktop',
              label: t('remote_desktop'),
              icon: 'pi pi-desktop',
              command: () => {
                Object.assign(remoteDesktopDialog, {
                  visible: true,
                  hostUrl: node.data.hostUrl,
                  enabled: node.data.remoteDesktopStatus === 'ok',
                  panelReady: node.data.remoteDesktopStatus === 'ok',
                  loading: false,
                  error: null
                })
              }
            }
          ]
        },
        {
          key: 'resource_usage',
          label: t('resource_usage'),
          icon: 'pi pi-chart-line',
          command: () => {
            usageDialog.provisionId = node.key
            usageDialog.nodeId = node.data.node_id
            usageDialog.minutes = 10
            usageDialog.visible = true
            loadSandboxUsage()
          }
        },
        { key: 'sep', separator: true },
        {
          key: 'toggle_browser',
          label: t(browser?.data.status !== 'ok'
            ? 'start_browser'
            : 'close_browser'),
          icon: 'pi pi-globe',
          command: async () => {
            if (browser?.data.status !== 'ok') {
              toast.add({
                severity: 'info',
                summary: t('info'),
                detail: t('success_browser_starting'),
                life: 3000
              })
              try {
                await axios.put(`${node.data.hostUrl}/mgr/api/v1/browser`, null, {
                  headers: { 'Accept': 'application/json' },
                  timeout: 60000,
                  withCredentials: true
                })
                /* PUT /mgr/browser returns once containers restart, but the
                   CDP endpoint may not be ready yet, so refetch until the
                   browser row shows up (deadline 12s). */
                const browserDeadline = Date.now() + 12000
                ;(function refetchUntilBrowserUp() {
                  setTimeout(async () => {
                    await refreshViewList()
                    const details = provisionDetails.value[node.data.provision_id]
                    if (details?.children?.some(child => child.data.type === 'browser')) {
                      toast.add({
                        severity: 'success',
                        summary: t('success'),
                        detail: t('success_browser_started'),
                        life: 3000
                      })
                      return
                    }
                    if (Date.now() > browserDeadline) {
                      return
                    }
                    refetchUntilBrowserUp()
                  }, 2000)
                })()
              } catch (error) {
                console.error('Failed to start browser:', error)
                toast.add({
                  severity: 'error',
                  summary: t('error'),
                  detail: parseErrorDetail(error, 'err_start_browser_failed'),
                  life: 5000
                })
              }
            } else {
              openConfirmDialog({
                subject: t('web_browser'),
                headerKey: 'close_browser',
                promptKey: 'confirm_close_browser_prompt',
                apiParams: {
                  method: 'delete',
                  url: `${node.data.hostUrl}/mgr/api/v1/browser`,
                  headers: { 'Accept': 'application/json' },
                  timeout: 60000,
                  withCredentials: true
                },
                errorKey: 'err_close_browser_failed',
                click_off_toast: () => toast.add({
                  severity: 'success',
                  summary: t('success'),
                  detail: t('success_close_browser'),
                  life: 3000
                })
              })
            }
          }
        },
        restartAction,
        deleteAction
      ]
    }
  } else if (node.data.type === 'ai_model') {
    return [
      {
        key: 'persona_prompt',
        label: t('persona_prompt'),
        icon: 'pi pi-user-edit',
        command: async () => {
          personaDialog.hostUrl = node.data.hostUrl
          personaDialog.selectedProfile = null
          personaDialog.agents = []
          personaDialog.prompts = {}
          personaDialog.presets = []
          personaDialog.selectedPreset = null
          personaDialog.savePromptChecked = true
          personaDialog.error = null
          personaDialog.loading = true
          personaDialog.visible = true
          personaDialog.editedProfiles = new Set()
          personaDialog.apiParams = () => ({
            method: 'put',
            url: `${provisionApiPrefix}sandbox/persona/${node.data.provision_id}`,
            params: { save_prompt: personaDialog.savePromptChecked },
            data: Array.from(personaDialog.editedProfiles, profileId => ({
              profile_id: profileId,
              prompt: personaDialog.prompts[profileId]
            }))
          })
          personaDialog.click_off_toast = reloadJobToast({
            successKey: 'success_persona_prompt_updated',
            errorKey: 'err_update_persona_prompt_failed'
          })

          try {
            let agents
            if (isLayoutDebug) {
              agents = [...mockAgents]
            } else {
              agents = provisionDetails.value[node.data.provision_id].agents
            }
            if (agents.length === 0) {
              personaDialog.error = t('err_fetch_agents')
            } else {
              const [personas, presetItems] = await Promise.all([
                fetchPersonaPrompts(),
                fetchPersonaPresets()
              ])
              agents.forEach(agent => {
                personaDialog.prompts[agent.id] = personas.items.find(
                  item => item.profile_id === agent.id
                ).prompt
              })
              personaDialog.agents = agents
              personaDialog.selectedProfile = agents[0].id
              personaDialog.wordLimit = personas.word_limit
              const draftPromptOption = {
                label: t('draft_persona_prompt'),
                prompt: personaPrompt.value,
                isDraft: true
              }
              personaDialog.presets = [
                draftPromptOption,
                ...presetItems.map(item => ({
                  ...item,
                  label: item.prompt
                }))
              ]
              personaDialog.selectedPreset = draftPromptOption
            }
          } catch (e) {
            console.error(e)
            personaDialog.error = parseErrorDetail(e, 'err_fetch_persona_prompt')
          } finally {
            personaDialog.loading = false
          }
        }
      },
      {
        key: 'sandbox_usage',
        label: t('sandbox_usage'),
        icon: 'pi pi-chart-bar',
        command: () => sandboxUsageDialog.value.open(node.data)
      },
      {
        key: 'backup_agents',
        label: t('backup_agents'),
        icon: 'pi pi-save',
        command: () => backup.openDialog('agents', node.data.hostUrl)
      },
      { key: 'sep', separator: true },
      {
        key: 'disconnect_ai_model',
        label: t('disconnect_ai_model'),
        icon: 'pi pi-times-circle',
        danger: true,
        command: () => {
          openConfirmDialog({
            headerKey: 'disconnect_ai_model',
            promptKey: 'confirm_disconnect_ai_model_prompt',
            apiParams: {
              method: 'put',
              url: `${provisionApiPrefix}sandbox/agents/${node.data.provision_id}`,
              data: {
                agents: node.data.allAgents.map(agent => ({
                  id: agent.id,
                  display_name: agent.display_name,
                  model_rid: null
                }))
              }
            },
            errorKey: 'err_disconnect_ai_model_failed',
            click_off_toast: reloadJobToast({
              successKey: 'success_disconnect_ai_model',
              errorKey: 'err_disconnect_ai_model_failed'
            })
          })
        }
      }
    ]
  } else if (node.data.type === 'database') {
    return [
      {
        key: 'database_details',
        label: t('prompt'),
        icon: 'pi pi-info-circle',
        command: () => openDatabasePrompt(node.data)
      },
      {
        key: 'backup_databases',
        label: t('backup_databases'),
        icon: 'pi pi-save',
        command: () => backup.openDialog('databases', node.data.hostUrl)
      },
      { key: 'sep', separator: true },
      {
        key: 'delete_database',
        label: t('delete_database'),
        icon: 'pi pi-trash',
        danger: true,
        command: () => {
          openConfirmDialog({
            subject: node.data.name,
            headerKey: 'delete_database',
            promptKey: 'confirm_delete_database_prompt',
            warningKey: 'confirm_delete_database_prompt_warning',
            apiParams: {
              method: 'delete',
              url: `${node.data.hostUrl}/mgr/api/v1/db/${node.data.name}`,
              headers: { 'Accept': 'application/json' },
              timeout: 5000,
              withCredentials: true
            },
            errorKey: 'err_delete_database_failed'
          })
        }
      }
    ]
  } else if (node.data.type === 'browser') {
    return [
      {
        key: 'open_browser',
        label: t('open'),
        icon: 'pi pi-external-link',
        command: () => { openUrl(withPreferredSettings(`${node.data.hostUrl}/web-browser/`)) }
      },
      {
        key: 'egress_proxy',
        label: t('egress_proxy'),
        icon: 'pi pi-reply',
        command: () => openBrowserEgressDialog(node)
      },
      {
        key: 'raw_stream',
        label: t('raw_stream'),
        icon: 'pi pi-video',
        command: () => {
          openUrl(`${node.data.hostUrl}/web-browser-webrtc/?usr=admin&pwd=admin&cast=1&mute_chat=1`)
        }
      },
      {
        key: 'backup_browser',
        label: t('backup_browser'),
        icon: 'pi pi-save',
        command: () => backup.openDialog('browser', node.data.hostUrl)
      },
      { key: 'sep', separator: true },
      {
        key: 'clear_up_tabs',
        label: t('clear_up_tabs'),
        icon: 'pi pi-trash',
        danger: true,
        command: () => {
          openConfirmDialog({
            subject: t(node.data.name),
            headerKey: 'clear_up_tabs',
            promptKey: 'confirm_clear_tabs_prompt',
            apiParams: {
              method: 'delete',
              url: `${node.data.hostUrl}/mgr/api/v1/browser/tabs`,
              headers: { 'Accept': 'application/json' },
              timeout: 5000,
              withCredentials: true
            },
            errorKey: 'err_clear_tabs_failed'
          })
        }
      }
    ]
  } else {
    return [
      {
        key: 'open_worktree',
        label: t('open'),
        icon: 'pi pi-external-link',
        command: () => { openUrl(withPreferredSettings(`${node.data.hostUrl}/file-browser/${node.data.name}/${isTutorial(node.data.name) ? '?context=tutorial' : ''}`)) }
      },
      {
        key: 'sync',
        label: t('sync'),
        icon: 'pi pi-sync',
        command: () => {
          openFileAccessDialog({
            hostUrl: node.data.hostUrl,
            titleKey: 'file_sync',
            fetchErrorKey: 'err_fetch_sync_credential',
            rotateErrorKey: 'err_rotate_sync_credential',
            defaultMode: 'easy',
            modes: {
              easy: {
                type: 'webdav',
                accessAddress: `${node.data.hostUrl}/webdav/${node.data.name}`,
                descriptionKey: 'sync_easy_description',
                secretLabelKey: 'basic_auth_password',
                copiedKey: 'password_copied_successfully'
              },
              convenient: {
                type: 'webdav',
                accessAddress: `http://${node.data.upstream_ip}:${node.data.mapped_ports.webdav}/webdav/${node.data.name}`,
                descriptionKey: 'sync_convenient_description',
                secretLabelKey: 'basic_auth_password',
                copiedKey: 'password_copied_successfully'
              },
              advanced: {
                type: 'rsync',
                accessAddress: `${node.data.upstream_ip}:${node.data.mapped_ports.rsync}`,
                disk_name: node.data.name,
                descriptionKey: 'sync_advanced_description',
                secretLabelKey: 'rsync_token',
                copiedKey: 'token_copied_successfully'
              }
            }
          })
        }
      },
      {
        key: 'snapshot',
        label: t('snapshot'),
        icon: 'pi pi-copy',
        command: () => openCreateForm('worktree', 'snapshot', () => ({
          method: 'post',
          url: `${node.data.hostUrl}/mgr/api/v1/clone/${node.data.name}/${createForm.name}`,
          headers: { 'Accept': 'application/json' },
          timeout: 15000,
          withCredentials: true
        }))
      },
      {
        key: 'backup_jfs',
        label: t('backup_jfs'),
        icon: 'pi pi-save',
        command: () => backup.openDialog('jfs', node.data.hostUrl)
      },
      { key: 'sep', separator: true },
      {
        key: 'remove',
        label: t('delete_worktree'),
        icon: 'pi pi-trash',
        danger: true,
        command: () => {
          openConfirmDialog({
            subject: node.data.name,
            headerKey: 'delete_worktree',
            promptKey: 'confirm_remove_prompt',
            warningKey: 'confirm_remove_prompt_warning',
            apiParams: {
              method: 'delete',
              url: `${node.data.hostUrl}/mgr/api/v1/disk/${node.data.name}`,
              headers: { 'Accept': 'application/json' },
              timeout: 5000,
              withCredentials: true
            },
            errorKey: 'err_remove_worktree_failed'
          })
        }
      }
    ]
  }
})

const openActionMenu = async (event, node) => {
  const target = event.currentTarget
  selectedActionNode.value = node
  actionMenu.value.hide()
  await nextTick()
  actionMenu.value.show(event, target)
}


// --- Dialogs ---
const createForm = reactive({
  visible: false,
  subject: '',
  headerKey: 'create',
  apiParams: {},
  name: '',
  error: null,
  loading: false,
  click_off_toast: null,
  get errorKey() { return `err_create_${this.subject}_failed` },
  get conflictKey() { return `err_create_${this.subject}_conflict` },
  get warningKey() { return `enter_${this.subject}_name_warning` }
})

const openCreateForm = (subject, headerKey, apiParams) => {
  Object.assign(createForm, {
    subject,
    headerKey,
    apiParams,
    name: '',
    error: null,
    loading: false,
    visible: true,
    click_off_toast: null
  })
}

const validateName = () => {
  const result = nameSchema.safeParse(createForm.name)
  if (!result.success) {
    createForm.error = t(result.error.issues[0].message)
    return false
  } else {
    createForm.error = null
    return true
  }
}

const isCreateFormInvalid = () => {
  if (createForm.error) return true
  return !createForm.name
}

const initialConfirmDialogState = {
  visible: false,
  checkbox: false,
  subject: '',
  loading: false,
  error: null,
  headerKey: 'delete_sandbox',
  promptKey: 'confirm_delete_prompt',
  warningKey: null,
  apiParams: null,
  errorKey: null,
  showPreserveStorageCheckbox: false,
  preserveStorage: false,
  hasDatabases: false,
  backupStep: '1',
  hostUrl: '',
  click_off_toast: null
}

const confirmDialog = reactive({ ...initialConfirmDialogState })
const confirmWarningKey = computed(() => (
  typeof confirmDialog.warningKey === 'function'
    ? confirmDialog.warningKey()
    : confirmDialog.warningKey
))
const backup = reactive({
  steps: computed(() => [
    { kind: 'agents', labelKey: 'ai_model' },
    { kind: 'browser', labelKey: 'browser_logins' },
    ...(confirmDialog.hasDatabases ? [{ kind: 'databases', labelKey: 'database' }] : []),
    { kind: 'jfs', labelKey: 'orphan_storage' }
  ]),
  latest: {},
  covered: computed(() => (
    (backup.latest.jfs ?? -Infinity) >= Math.max(
      backup.latest.agents ?? -Infinity,
      backup.latest.browser ?? -Infinity,
      backup.latest.databases ?? -Infinity
    )
  )),
  dialog: {
    visible: false, kind: 'agents', hostUrl: '', headerKey: 'backup_agents',
    // Backup settings of the kind, e.g. { enabled, interval_hours, retention }; null while loading.
    settings: null,
    settingsLoading: false,
    advanced: false,
    hasAutoSwitch: computed(() => ['agents', 'databases'].includes(backup.dialog.kind)),
    fields: computed(() => [
      { name: 'interval_hours', min: 1, max: 170, step: 0.5, fractionDigits: 2, kinds: ['agents', 'databases', 'jfs'] },
      { name: 'retention', min: 1, max: 5, step: 1, fractionDigits: 0, kinds: ['agents', 'browser', 'databases'] }
    ].filter(({ kinds }) => kinds.includes(backup.dialog.kind))),
    settingsDisabled: computed(() => (
      !backup.dialog.settings ||
      (backup.dialog.hasAutoSwitch && !backup.dialog.settings.enabled)
    ))
  },
  openDialog(kind, hostUrl) {
    Object.assign(backup.dialog, {
      kind,
      hostUrl,
      headerKey: `backup_${kind}`,
      settings: null,
      advanced: false,
      visible: true
    })
    backup.requestSettings(null)
  },
  // requestSettings(null) reads the settings; requestSettings({ retention: 5 }) changes one.
  async requestSettings(change) {
    backup.dialog.settingsLoading = true
    try {
      const settings = change && { ...backup.dialog.settings, ...change }
      if (isLayoutDebug) {
        backup.dialog.settings = settings ?? { enabled: true, interval_hours: 6, retention: 3 }
      } else {
        const res = await axios({
          method: change ? 'put' : 'get',
          url: backup.dialog.kind === 'jfs'
            ? `${backup.dialog.hostUrl}/backup/api/v1/auto-backup`
            : `${backup.dialog.hostUrl}/mgr/api/v1/${backup.dialog.kind}/auto-backup`,
          data: settings,
          withCredentials: true
        })
        backup.dialog.settings = res.data
      }
    } catch (e) {
      console.error('Auto backup request failed:', e)
      toast.add({
        severity: 'error', summary: t('error'), detail: t('err_auto_backup'), life: 5000
      })
    } finally {
      backup.dialog.settingsLoading = false
    }
  }
})

const openConfirmDialog = (options) => {
  // Reset backup.latest for each dialog opening. Object.assign is shallow, so
  // putting these timestamps in a nested initial-state object would retain them.
  backup.latest = {}
  Object.assign(confirmDialog, initialConfirmDialogState, options, {
    visible: true
  })
}

const personaDialog = reactive({
  visible: false,
  hostUrl: '',
  selectedProfile: null,
  agents: [],
  // Edited prompts per profile: { default: 'You are...', 'agent-research': '...' }
  prompts: {},
  presets: [],
  selectedPreset: null,
  savePromptChecked: true,
  wordLimit: 0,
  apiParams: {},
  loading: false,
  error: null,
  errorKey: 'err_update_persona_prompt_failed',
  click_off_toast: null
})

const fetchPersonaPrompts = async () => {
  if (isLayoutDebug) {
    return mockPersonas
  } else {
    const res = await axios.get(`${personaDialog.hostUrl}/mgr/api/v1/prompt/persona`, {
      headers: { 'Accept': 'application/json' },
      timeout: 5000,
      withCredentials: true
    })
    return res.data
  }
}

const fetchPersonaPresets = async () => {
  if (isLayoutDebug) {
    return mockPersonaPresets
  } else {
    const res = await axios.get(`${connectorsApiPrefix}prompts/persona`, {
      params: { limit: 10 }
    })
    return res.data.items || []
  }
}

// Prompt of the profile selected in the dialog; switching profiles keeps other profiles' edits.
const personaPrompt = computed({
  get: () => personaDialog.prompts[personaDialog.selectedProfile] ?? '',
  set: (prompt) => {
    personaDialog.prompts[personaDialog.selectedProfile] = prompt
    personaDialog.editedProfiles.add(personaDialog.selectedProfile)
  }
})

watch(personaPrompt, (newPrompt) => {
  const draftPromptOption = personaDialog.presets[0]
  if (!draftPromptOption) return

  if (personaDialog.selectedPreset && !personaDialog.selectedPreset.isDraft) {
    // If we're on a preset but the text changed, switch to draft and save it
    if (newPrompt.trim() !== personaDialog.selectedPreset.prompt.trim()) {
      draftPromptOption.prompt = newPrompt
      personaDialog.selectedPreset = draftPromptOption
    }
  } else {
    // If we're already on draft, just keep it synced with any typing
    draftPromptOption.prompt = newPrompt
  }
})

const personaPromptWordCount = (prompt) => (prompt.match(personaPromptWordPattern)?.length || 0)

const personaPromptStats = computed(() => {
  const count = personaPromptWordCount(personaPrompt.value)
  return { count, overLimit: count > personaDialog.wordLimit }
})

const personaValidationError = computed(() => {
  for (const agent of personaDialog.agents) {
    const prompt = personaDialog.prompts[agent.id]
    const name = agent.display_name || t('default_agent')
    if (!prompt.trim()) {
      return t('err_persona_prompt_empty', { name })
    }
    if (personaPromptWordCount(prompt) > personaDialog.wordLimit) {
      return t('err_persona_prompt_over_limit', { name, limit: personaDialog.wordLimit })
    }
  }
  return ''
})

const personaShownError = computed(() => personaDialog.error || personaValidationError.value)

const isPersonaPromptInvalid = computed(() => (
  personaDialog.loading ||
  !!personaShownError.value ||
  personaDialog.editedProfiles.size === 0
))

const timezoneDialog = reactive({
  visible: false,
  hostUrl: '',
  timezone: null,
  remoteTimezone: null,
  apiParams: {},
  loading: false,
  error: null,
  errorKey: 'err_update_timezone_failed',
  click_off_toast: null
})

const isTimezoneInvalid = computed(() => (
  timezoneDialog.loading ||
  timezoneDialog.error ||
  !timezoneDialog.timezone ||
  timezoneDialog.timezone === timezoneDialog.remoteTimezone
))

let browserEgressDialog
if (isLayoutDebug) {
  browserEgressDialog = reactive({
    visible: false,
    node: {
      hostUrl: 'https://example.com',
      upstream_ip: '203.0.113.10',
      mapped_ports: { wireguard: 10127 }
    },
    endpoint: '203.0.113.10:10127',
    connection: {
      wg_local_public_key: 'B+5FWhPCzyIhOnEgUSGbJZvy9g0LpjcDkFFTCruW/0A=',
      wg_remote_public_key: '8lMxCT1VcHYsGsaRV1cOMYur+5+AkRYM99/FU/Sjjg4=',
      healthy: true
    },
    switch: { enabled: true },
    clientPublicKey: '8lMxCT1VcHYsGsaRV1cOMYur+5+AkRYM99/FU/Sjjg4=',
    advanced: false,
    presharedKey: undefined,
    loading: false,
    error: null
  })
} else {
  browserEgressDialog = reactive({
    visible: false,
    node: {},
    endpoint: '',
    connection: {},
    switch: {},
    clientPublicKey: '',
    advanced: false,
    presharedKey: undefined,
    loading: false,
    error: null
  })
}

const browserEgressStatus = computed(() => {
  if (browserEgressDialog.loading) {
    return { severity: 'secondary', icon: 'pi pi-spin pi-spinner', label: 'status_reloading' }
  }
  if (browserEgressDialog.connection.healthy && browserEgressDialog.switch.enabled) {
    return { severity: 'success', icon: 'pi pi-check-circle', label: 'egress_status_connected' }
  }
  if (browserEgressDialog.connection.healthy) {
    return { severity: 'info', icon: 'pi pi-circle-fill', label: 'egress_status_ready' }
  }
  return { severity: 'secondary', icon: 'pi pi-minus-circle', label: 'egress_status_disconnected' }
})

const browserEgressRequest = (method, action, data) => axios({
  method,
  url: `${browserEgressDialog.node.hostUrl}/mgr/api/v1/browser/${action}`,
  data,
  headers: { 'Accept': 'application/json' },
  timeout: method === 'get' ? 5000 : 15000,
  withCredentials: true
})

const openBrowserEgressDialog = async (node) => {
  if (isLayoutDebug) {
    Object.assign(browserEgressDialog, {
      visible: true,
      advanced: false,
      presharedKey: undefined
    })
    return
  }
  Object.assign(browserEgressDialog, {
    visible: true,
    node: node.data,
    endpoint: `${node.data.upstream_ip}:${node.data.mapped_ports.wireguard}`,
    connection: {},
    switch: {},
    clientPublicKey: '',
    advanced: false,
    presharedKey: undefined,
    loading: true,
    error: null
  })

  try {
    const [connection, switchState] = await Promise.all([
      browserEgressRequest('get', 'egress-connect'),
      browserEgressRequest('get', 'egress-switch')
    ])
    browserEgressDialog.connection = connection.data
    browserEgressDialog.switch = switchState.data
    browserEgressDialog.clientPublicKey = connection.data.wg_remote_public_key || ''
  } catch (error) {
    console.error('Failed to fetch browser egress status:', error)
    browserEgressDialog.error = parseErrorDetail(error, 'err_fetch_egress_status')
  } finally {
    browserEgressDialog.loading = false
  }
}

const toggleBrowserEgress = async () => {
  const enabled = browserEgressDialog.switch.enabled
  const publicKey = browserEgressDialog.clientPublicKey.trim()

  browserEgressDialog.loading = true
  browserEgressDialog.error = null
  let errorKey = 'err_connect_egress_proxy'
  try {
    if (enabled) {
      browserEgressDialog.connection = (
        await browserEgressRequest('post', 'egress-connect', {
          public_key: publicKey,
          preshared_key: browserEgressDialog.advanced ? browserEgressDialog.presharedKey : undefined
        })
      ).data
      if (!browserEgressDialog.connection.healthy) {
        browserEgressDialog.switch.enabled = false
        browserEgressDialog.error = t('err_connect_egress_proxy')
        return
      }
    }

    errorKey = 'err_update_egress_switch'
    browserEgressDialog.switch = (
      await browserEgressRequest(enabled ? 'put' : 'delete', 'egress-switch')
    ).data
  } catch (error) {
    console.error('Failed to update browser egress switch:', error)
    browserEgressDialog.switch.enabled = false
    browserEgressDialog.error = parseErrorDetail(error, errorKey)
  } finally {
    browserEgressDialog.loading = false
  }
}

const reloadJobToast = (toastConfig) => (res) => {
  const jobIds = [
    res.data?.reload_job_id,
    res.data?.delete_job_id
  ].filter(Boolean)

  if (jobIds.length === 0) {
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t(toastConfig.errorKey || 'reload_job_failed'),
      life: 7000
    })
    refreshViewList()
    return
  }

  toast.add({
    severity: 'info',
    summary: t('info'),
    detail: t(toastConfig.pendingKey || 'reload_job_pending'),
    life: 3000
  })

  const poll = async (index = 0) => {
    const jobId = jobIds[index]
    try {
      const jobRes = await axios.get(`${provisionApiPrefix}job/${jobId}`)
      const status = jobRes.data.status

      if (status === 'finished') {
        if (index < jobIds.length - 1) {
          setTimeout(() => poll(index + 1), 1000)
          return
        }
        toast.add({
          severity: 'success',
          summary: t('success'),
          detail: t(toastConfig.successKey || 'reload_job_success'),
          life: 5000
        })
        refreshViewList()
        return
      } else if (['queued', 'started', 'deferred'].includes(status)) {
        setTimeout(() => poll(index), 1000)
        return
      } else {
        toast.add({
          severity: 'error',
          summary: t('error'),
          detail: parseErrorDetail(
            jobRes.data,
            toastConfig.errorKey
          ),
          life: 7000
        })
        refreshViewList()
      }

    } catch (error) {
      console.error(`Failed to poll job ${jobId}:`, error)
      toast.add({
        severity: 'error',
        summary: t('error'),
        detail: parseErrorDetail(
          error,
          toastConfig.errorKey
        ),
        life: 7000
      })
    }
  }

  setTimeout(() => poll(), 1000)
}

const onDialogConfirmClick = async (dialogState) => {
  if (dialogState.loading) return
  if (
    dialogState === createForm &&
    createForm.subject === 'worktree' &&
    !validateName()
  ) {
    return
  }

  dialogState.loading = true
  dialogState.error = null

  const apiParams = (
    typeof dialogState.apiParams === 'function'
      ? dialogState.apiParams()
      : dialogState.apiParams
  )

  try {
    const res = await axios(apiParams)

    setTimeout(() => {
      dialogState.visible = false
      dialogState.loading = false

      if (dialogState.click_off_toast) {
        dialogState.click_off_toast(res)
      }
      refreshViewList()
      dialogState.click_off_toast = null
    }, 1000)

  } catch (error) {
    dialogState.loading = false
    console.error(`Request failed [${apiParams.method?.toUpperCase()} ${apiParams.url}]:`, error)
    dialogState.error = dialogState === createForm && error.response?.status === 409
      ? t(createForm.conflictKey)
      : parseErrorDetail(error, dialogState.errorKey)
  }
}

const fileAccessDialog = reactive({
  hostUrl: '',
  accessAddress: '',
  disk_name: '',
  titleKey: '',
  descriptionKey: '',
  secretLabelKey: '',
  fetchErrorKey: '',
  rotateErrorKey: '',
  copiedKey: '',
  mode: 'easy',
  modes: {},
  visible: false,
  secret: '',
  loading: false,
  error: false,
  errorKey: ''
})

const fileAccessModeOptions = computed(() => [
  { label: t('sync_mode_easy'), value: 'easy' },
  { label: t('sync_mode_convenient'), value: 'convenient' },
  { label: t('sync_mode_advanced'), value: 'advanced' }
])

const currentFileAccessMode = computed(() => fileAccessDialog.modes[fileAccessDialog.mode])

const dbInfoDialog = reactive({
  visible: false,
  dbName: '',
  username: '',
  password: '',
  promptLang: 'en-US'
})

const openDatabasePrompt = (database) => {
  dbInfoDialog.dbName = database.name
  dbInfoDialog.username = database.username
  dbInfoDialog.password = database.password
  dbInfoDialog.promptLang = i18next.language || 'en-US'
  dbInfoDialog.visible = true
}

const dbPromptLangs = ref([
  { name: 'English', code: 'en-US' },
  { name: 'Deutsch', code: 'de-DE' },
  { name: 'Français', code: 'fr-FR' },
  { name: '简体中文', code: 'zh-CN' },
  { name: '繁體中文', code: 'zh-TW' },
  { name: '日本語', code: 'ja-JP' },
  { name: '한국어', code: 'ko-KR' },
  { name: 'Español', code: 'es-ES' },
  { name: 'Português', code: 'pt-BR' }
])

const getDbInfoPromptText = () => {
  return i18next.t('db_info_prompt', {
    lng: dbInfoDialog.promptLang,
    dbName: dbInfoDialog.dbName,
    username: dbInfoDialog.username,
    password: dbInfoDialog.password
  });
}

const remoteDesktopDialog = reactive({
  visible: false,
  hostUrl: '',
  enabled: false,
  panelReady: false,
  loading: false,
  error: null
})

/* The Guacamole web UI trails the service toggle: /desktop/ keeps erroring
   while the Java app boots. Poll until it answers instead of probing once, so
   the panel button does not stay stuck. */
const probeRemoteDesktopPanel = async () => {
  remoteDesktopDialog.panelReady = false
  for (let attempt = 0; attempt < 15; attempt++) {
    if (!remoteDesktopDialog.enabled) return
    try {
      await axios.get(`${remoteDesktopDialog.hostUrl}/desktop/`, {
        timeout: 5000,
        withCredentials: true
      })
      remoteDesktopDialog.panelReady = true
      return
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 500))
    }
  }
}

const toggleRemoteDesktop = async () => {
  const enabled = remoteDesktopDialog.enabled
  remoteDesktopDialog.loading = true
  remoteDesktopDialog.panelReady = false
  remoteDesktopDialog.error = null
  try {
    if (enabled) {
      await axios.put(`${remoteDesktopDialog.hostUrl}/mgr/api/v1/guacamole`, null, {
        headers: { 'Accept': 'application/json' },
        timeout: 15000,
        withCredentials: true
      })
    } else {
      await axios.delete(`${remoteDesktopDialog.hostUrl}/mgr/api/v1/guacamole`, {
        headers: { 'Accept': 'application/json' },
        timeout: 15000,
        withCredentials: true
      })
    }
    await refreshViewList()
  } catch (error) {
    console.error('Failed to toggle remote desktop:', error)
    remoteDesktopDialog.enabled = !enabled
    remoteDesktopDialog.error = parseErrorDetail(error, 'err_toggle_remote_desktop_failed')
  } finally {
    remoteDesktopDialog.loading = false
  }
  if (remoteDesktopDialog.enabled) probeRemoteDesktopPanel()
}

const openFileAccessDialog = (options) => {
  Object.assign(fileAccessDialog, {
    hostUrl: options.hostUrl,
    accessAddress: options.accessAddress || '',
    disk_name: options.disk_name || '',
    titleKey: options.titleKey,
    descriptionKey: options.descriptionKey,
    secretLabelKey: options.secretLabelKey,
    fetchErrorKey: options.fetchErrorKey,
    rotateErrorKey: options.rotateErrorKey,
    copiedKey: options.copiedKey,
    mode: options.defaultMode || 'easy',
    modes: options.modes || {},
    visible: true,
    secret: '',
    loading: false,
    error: false,
    errorKey: ''
  })
  fetchFileAccessSecret()
}

const fetchFileAccessSecret = async () => {
  fileAccessDialog.loading = true
  fileAccessDialog.error = false
  fileAccessDialog.secret = ''
  try {
    const res = await axios.get(`${fileAccessDialog.hostUrl}/mgr/api/v1/rsync/token`, {
      headers: { 'Accept': 'application/json' },
      timeout: 5000,
      withCredentials: true
    })
    fileAccessDialog.secret = res.data.token
  } catch (e) {
    fileAccessDialog.error = true
    fileAccessDialog.errorKey = fileAccessDialog.fetchErrorKey
  } finally {
    fileAccessDialog.loading = false
  }
}

const writeToClipboard = async (text) => {
  if (navigator.clipboard && navigator.clipboard.writeText) {
    await navigator.clipboard.writeText(text);
    return;
  }
  // Fallback for non-secure contexts
  const el = document.createElement('textarea');
  el.value = text;
  el.style.position = 'fixed';
  el.style.opacity = '0';
  document.body.appendChild(el);
  try {
    el.focus();
    el.select();
    if (!document.execCommand('copy')) {
      throw new Error('Clipboard copy command failed');
    }
  } finally {
    document.body.removeChild(el);
  }
}

const copyToClipboardWithToast = async (text, successMessageKey) => {
  try {
    await writeToClipboard(text)
    toast.add({
      severity: 'success',
      summary: t('success'),
      detail: t(successMessageKey),
      life: 3000
    })
  } catch (err) {
    console.error('Failed to copy to clipboard:', err)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('copy_to_clipboard_failed'),
      life: 5000
    })
  }
}

const getRsyncCommandLines = () => {
  const mode = currentFileAccessMode.value
  if (!mode.accessAddress || !mode.disk_name) return [];
  return [
    `export RSYNC_PASSWORD=${fileAccessDialog.secret || ''}`,
    `rsync rsync://rsync@${mode.accessAddress}/data/${mode.disk_name}`
  ];
}

const rotateFileAccessSecret = async () => {
  fileAccessDialog.loading = true
  fileAccessDialog.error = false
  try {
    const res = await axios.post(`${fileAccessDialog.hostUrl}/mgr/api/v1/rsync/token`, null, {
      headers: { 'Accept': 'application/json' },
      timeout: 15000,
      withCredentials: true
    })
    fileAccessDialog.secret = res.data.token
    toast.add({
      severity: 'success',
      summary: t('success'),
      detail: t('file_access_secret_rotated_successfully'),
      life: 3000
    })
  } catch (e) {
    fileAccessDialog.error = true
    fileAccessDialog.errorKey = fileAccessDialog.rotateErrorKey
  } finally {
    fileAccessDialog.loading = false
  }
}

// --- Pagination ---
const defaultItemsPerPage = isLayoutDebug ? 2 : 10
const itemsPerPage = ref(defaultItemsPerPage)
const currentPage = ref(0)
const totalProvisions = ref(0)

const sortField = ref('created_at')
const sortOrder = ref(-1)

const toggleSort = (field) => {
  if (sortField.value === field) {
    /* toggle the same field */
    sortOrder.value = sortOrder.value === 1 ? -1 : 1
  } else {
    /* sort by a new field */
    sortField.value = field
    sortOrder.value = field === 'created_at' ? -1 : 1
  }
  currentPage.value = 0
  refreshViewList()
}

const sortIcon = (field) => {
  if (sortField.value !== field) {
    /* this is not a sorting column */
    return 'pi pi-sort text-surface-400'
  } else {
    /* this is the sorting column */
    return (sortOrder.value === 1 ?
    'pi pi-sort-amount-up-alt text-primary-500'
    :'pi pi-sort-amount-down text-primary-500')
  }
}

const onPageChange = (event) => {
  currentPage.value = event.page
  refreshViewList()
}
</script>

<style scoped>
:deep(.p-progressbar) {
  position: relative;
  overflow: hidden;
  background-color: var(--p-surface-200);
  border-radius: 0.25rem;
  display: block;
  width: 100%;
}

:deep(.p-progressbar-value) {
  background-color: var(--p-primary-color);
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  margin: 0;
}

:deep(.p-progressbar-label) {
  color: var(--p-primary-contrast-color);
  font-size: 0.75rem;
  font-weight: bold;
}

.p-dark :deep(.p-progressbar) {
  background-color: var(--p-surface-700);
}

.sandbox-view {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 1rem;
}

.sandbox-toolbar {
  border-radius: 0.5rem;
}

.tree-container {
  width: 100%;
}

.type-label {
  white-space: nowrap;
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

.backup-actions,
.backup-step-actions,
.remote-desktop-actions {
  row-gap: 1.5rem;
}

@media (max-width: 480px) {
  .show-deleted-control {
    display: none;
  }

  .placeholder-image {
    max-width: 200px;
  }

  .placeholder-container {
    padding: 6rem 1rem;
  }

  .backup-actions,
  .remote-desktop-actions {
    flex-direction: column;
  }

  .backup-actions .ml-auto,
  .remote-desktop-actions .ml-auto {
    margin-left: 0;
  }

  .backup-step-trigger {
    order: -1;
    flex-basis: 100%;
  }
}

.w-full {
  width: 100%;
}

.mr-2 {
  margin-right: 0.5rem;
}

.model-provider-icon {
  width: 18px;
  height: 18px;
  object-fit: contain;
}

.p-dark .model-provider-icon {
  filter: invert(1);
}

.connector-provider-icon {
  width: 1.25rem;
  height: 1.25rem;
  object-fit: contain;
}

.p-dark .connector-provider-icon {
  filter: invert(1);
}

.editable-name {
  border-bottom: 1px dashed var(--p-text-muted-color);
  cursor: pointer;
  transition: border-color 0.2s, color 0.2s;
  margin-left: 0.25rem;
}

.clickable-icon {
  cursor: pointer;
  transition: color 0.2s;
}

.clickable-icon:hover {
  color: var(--p-primary-color);
}

.editable-name:hover {
  color: var(--p-primary-color);
  border-bottom-color: var(--p-primary-color);
}

:deep(.editable-input) {
  margin-left: 0.25rem;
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

.action-buttons {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  width: 100%;
}

/* Sandbox node ID button in the resource usage toolbar, i.e. the
   <node_id> in <node_id>.domain.com; a narrow dialog cuts it,
   e.g. "3f9c2b7e-20261018-142233" -> "3f9c2b7e-2026…". */
.usage-node-id {
  min-width: 0;
}

.usage-node-id :deep(.p-button-label) {
  font-family: monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-access-mode-selector {
  display: flex;
  justify-content: center;
  width: 100%;
}

.file-access-mode-selector :deep(.p-selectbutton) {
  width: fit-content;
  margin: 0 auto;
}

:deep(.sandbox-action-badge > .p-badge) {
  font-size: 0.6rem !important;
  height: 0.9rem !important;
  line-height: 0.9rem !important;
  min-width: 0.9rem !important;
  padding: 0 0.1875rem !important;
}

.cmd-block {
  flex: 1;
  min-width: 0;
  border-radius: var(--p-border-radius);
  background-color: var(--p-surface-900);
  color: var(--p-surface-50);
  padding: 0.6rem 0.75rem;
  font-size: 0.82rem;
  line-height: 1.5;
}

.p-dark .cmd-block {
  background-color: #000;
}

.cmd-line {
  display: flex;
  position: relative;
  padding-left: 1.25rem;
}

.cmd-line::before {
  content: attr(data-prefix);
  position: absolute;
  left: 0;
  top: 0;
  color: var(--p-surface-400);
  user-select: none;
  -webkit-user-select: none;
}

.cmd-text {
  word-break: break-all;
  user-select: text;
  -webkit-user-select: text;
}

:deep(.disk-meter) {
  width: 100%;
  --p-meter-bar-height: 0.35rem;
  font-size: 0.7rem;
}

.disk-meter-detail {
  display: none;
}

@media (max-width: 640px) {
  .disk-meter .p-metergroup-label-list {
    flex-direction: column;
    gap: var(--p-metergroup-label-list-vertical-gap);
  }

  .disk-meter-detail {
    display: inline;
  }
}

.backup-stepper :deep(.p-steplist) {
  scrollbar-width: thin;
  scrollbar-color: var(--p-content-border-color) transparent;
}

</style>
