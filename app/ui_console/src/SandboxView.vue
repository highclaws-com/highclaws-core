<template>
  <Toast />
  <div class="sandbox-view">
    <Toolbar class="sandbox-toolbar">
      <template #start>
        <div class="flex items-center gap-2 show-deleted-control">
          <ToggleSwitch v-model="showDeleted" @change="() => { currentPage = 0; refreshViewList(); }" />
          <label>{{ $t('show_all_records') }}</label>
        </div>
      </template>
      <template #end>
        <div class="flex gap-2">
          <Button :label="$t('refresh')" icon="pi pi-refresh" severity="secondary" @click="refreshViewList" />
          <Button :label="$t('create')" icon="pi pi-plus" severity="primary" @click="createSandbox" />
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
              class="clickable-icon"
              @click.stop="openUrl(withPreferredSettings(`${slotProps.node.data.hostUrl}/web-browser/`))"
            >
              <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
              {{ $t(slotProps.node.data.type) }}
            </span>
            <span
              v-else-if="slotProps.node.data.type === 'worktree'"
              class="clickable-icon"
              @click.stop="openUrl(withPreferredSettings(`${slotProps.node.data.hostUrl}/file-browser/${slotProps.node.data.name}${isTutorial(slotProps.node.data.name) ? '?context=tutorial' : ''}`))"
            >
              <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
              {{ $t(slotProps.node.data.type) }}
            </span>
            <span
              v-else-if="slotProps.node.data.type === 'ai_model'"
              class="clickable-icon"
              @click.stop="agentManagerDialog.open(slotProps.node.data.provision_id)"
            >
              <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
              {{ $t(slotProps.node.data.type) }}
            </span>
            <template v-else>
              <span
                v-if="slotProps.node.data.type === 'sandbox' && slotProps.node.children?.length"
                class="clickable-icon"
                @click.stop="expandedKeys[slotProps.node.key] = !expandedKeys[slotProps.node.key]"
              >
                <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
                {{ $t(slotProps.node.data.type) }}
              </span>
              <template v-else>
                <i :class="getNodeIcon(slotProps.node)" style="margin-right: 0.5rem;"></i>
                {{ $t(slotProps.node.data.type) }}
              </template>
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
            <div v-else-if="slotProps.node.data.type === 'ai_model'" class="flex items-center gap-2" style="color: var(--p-text-color-secondary); font-size: 0.875rem;">
              <i class="pi pi-chart-line" style="color: var(--p-surface-400);"></i>
              <span
                v-tooltip.top="tokenUsageTooltip(slotProps.node.data)"
                style="white-space: pre-line;"
              >{{ formatBigCount(slotProps.node.data.total_tokens_used || 0) }}</span>
            </div>
          </template>
        </Column>
        <Column id="misc" style="width: 25%; min-width: 200px">
          <template #body="slotProps">
            <template v-if="slotProps.node.data.status && slotProps.node.data.status.includes(':')">
              <ProgressBar :value="progressPercentage(slotProps.node.data.status)" style="height: 1.5rem" />
            </template>
            <template v-else-if="slotProps.node.data.type === 'sandbox' && isAliveSandbox(slotProps.node.data.status)">
              <div style="display: flex; gap: 0.5rem; align-items: center; color: var(--p-text-color-secondary);">
                <template v-for="c in slotProps.node.data.connectorProviderNames" :key="c">
                  <img v-if="!connectorIcon(c).startsWith('pi ')" :src="connectorIcon(c)" :alt="c" v-tooltip.top="c" class="connector-provider-icon" />
                  <i v-else :class="connectorIcon(c)" v-tooltip.top="c" style="font-size: 1.25rem;"></i>
                </template>
              </div>
            </template>
            <template v-else-if="slotProps.node.data.type === 'browser'">
              <div v-if="slotProps.node.data.favicons && slotProps.node.data.favicons.length > 0" style="display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap;">
                <div v-for="(icon, idx) in slotProps.node.data.favicons" :key="idx"
                     style="display: flex; align-items: center; justify-content: center; width: 22px; height: 22px; background: var(--p-surface-200); border-radius: 4px; box-shadow: 0 1px 2px rgba(0,0,0,0.1);">
                  <a
                    :href="withPreferredSettings(`${slotProps.node.data.hostUrl}/web-browser/?targetId=${slotProps.node.data.tabIds[idx]}`)"
                    target="_blank"
                    style="text-decoration: none;"
                  >
                    <img :src="icon" style="width: 14px; height: 14px; border-radius: 2px;" />
                  </a>
                </div>
                <i v-if="slotProps.node.data.favicons.length < slotProps.node.data.tabCount" class="pi pi-ellipsis-h" style="font-size: 0.8rem; color: var(--p-text-color-secondary); margin-left: 0.125rem;"></i>
              </div>
            </template>
            <template v-else-if="slotProps.node.data.type === 'ai_model'">
              <div class="flex items-center gap-2">
                <img
                  v-for="agent in slotProps.node.data.agents"
                  :key="agent.id"
                  :src="modelProviderIcon(agent.model.provider)"
                  :alt="agent.model.provider"
                  class="model-provider-icon"
                  v-tooltip.top="agentModelTooltip(agent)"
                />
              </div>
            </template>
            <template v-else-if="slotProps.node.data.type === 'worktree'">
              <MeterGroup
                :value="getDiskUsageMeters(slotProps.node.data)"
                class="disk-meter"
                v-tooltip.top="diskTooltip(slotProps.node.data)"
              />
            </template>
            <template v-else-if="slotProps.node.data.type === 'database'">
              <div style="display: flex; gap: 0.35rem; align-items: center; flex-wrap: wrap;">
                <Tag v-for="table in slotProps.node.data.tables" :key="table" :value="table" severity="secondary" rounded></Tag>
                <i v-if="slotProps.node.data.tables.length < slotProps.node.data.tableCount" class="pi pi-ellipsis-h" style="font-size: 0.8rem; color: var(--p-text-color-secondary); margin-left: 0.125rem;"></i>
              </div>
            </template>
          </template>
        </Column>
        <Column id="action" style="width: 60px; min-width: 60px">
          <template #body="slotProps">
            <div class="action-buttons" v-if="isAliveSandbox(slotProps.node.data.status) || slotProps.node.data.type === 'orphan_storage'">
              <template v-if="slotProps.node.data.status === 'ready' || isSandboxRemoteState(slotProps.node.data.status) || isActionableNodeType(slotProps.node.data.type)">
                <OverlayBadge v-if="sandboxTodoCount(slotProps.node) > 0" :value="badgeCapped(sandboxTodoCount(slotProps.node), 10)" severity="danger" class="sandbox-action-badge">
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
              </template>
            </div>
          </template>
        </Column>
      </TreeTable>

      <div v-else-if="!isInitialDebouncing" class="placeholder-container">
        <img :src="sandboxPlaceholder" :alt="$t('sandbox')" class="placeholder-image" />
        <Button :label="$t('create_first_sandbox')" severity="primary" @click="createSandbox" />
      </div>

      <Paginator
        v-if="totalProvisions > itemsPerPage"
        :rows="itemsPerPage"
        :totalRecords="totalProvisions"
        :first="currentPage * itemsPerPage"
        @page="onPageChange"
        :template="{ default: 'PrevPageLink PageLinks NextPageLink' }"
      ></Paginator>

      <!-- Action Popover -->
      <Popover ref="actionPopover">
        <div class="popover-menu">
          <template v-for="item in activeActionItems" :key="item.key">
            <div v-if="item.separator" class="popover-separator" />
            <div
              v-else
              class="popover-menu-item"
              :class="{ disabled: item.disabled, danger: item.danger }"
              @click="!item.disabled && (item.command(), actionPopover.hide())"
            >
              <OverlayBadge v-if="item.todo" :value="item.todo === true ? '' : badgeCapped(item.todo, 10)" severity="danger" :class="['action-todo-badge', { 'action-count-badge': item.todo !== true }]">
                <i :class="item.icon" />
              </OverlayBadge>
              <i v-else :class="item.icon" />
              <span>{{ item.label }}</span>
            </div>
          </template>
        </div>
      </Popover>

      <AgentManagerDialog
        ref="agentManagerDialog"
        :provision-api-prefix="provisionApiPrefix"
        :connectors-api-prefix="connectorsApiPrefix"
        :name-pattern="NAME_PATTERN"
        :model-provider-icon="modelProviderIcon"
        :model-option-tooltip="modelOptionTooltip"
        :mock-models="mockModels"
        @submitted="reloadJobToast({
          successKey: 'success_save_agents',
          errorKey: 'err_save_agents'
        })($event)"
      />

      <!-- Resource Usage Dialog -->
      <Dialog v-model:visible="usageDialog.visible" modal :header="$t('resource_usage')" :style="{ width: '48rem', maxWidth: '92vw' }">
        <div style="display: flex; justify-content: flex-end; align-items: center; gap: 0.5rem; margin-bottom: 1rem;">
          <SelectButton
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
        <UsageChart v-else :cpu-points="usageDialog.cpu" :memory-points="usageDialog.memory" />
      </Dialog>

      <!-- Model Usage History Dialog -->
      <Dialog v-model:visible="modelHistoryDialog.visible" modal :header="$t('sandbox_token_usage_history')" :style="{ width: '24rem', maxWidth: '90vw' }">
        <div class="model-history-content">
          <section class="model-history-section">
            <div class="model-history-heading">
              <span>{{ $t('input_tokens') }}</span>
              <span>{{ formatBigCount(modelHistoryStats.inputTotal) }}</span>
            </div>
          </section>

          <section class="model-history-section">
            <div class="model-history-heading">
              <span>{{ $t('output_tokens') }}</span>
              <span>{{ formatBigCount(modelHistoryStats.outputTotal) }}</span>
            </div>
          </section>
        </div>
      </Dialog>

      <!-- Create Dialog -->
      <Dialog v-model:visible="createForm.visible" modal :header="$t(createForm.headerKey)" :style="{ width: '28rem', maxWidth: '90vw' }">
        <div
          v-if="createForm.subject === 'connect_im' && createForm.initializing"
          class="flex"
          style="min-height: 12rem; align-items: center; justify-content: center;"
        >
          <i class="pi pi-spin pi-spinner text-2xl"></i>
        </div>
        <div v-else class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <template v-if="createForm.subject === 'sandbox'">
            <div class="flex flex-col gap-1">
              <label for="sandbox_name">{{ $t('name') }}</label>
              <IconField>
                <InputText id="sandbox_name" v-model="createForm.name" autocomplete="off"
                          :invalid="!!createForm.error" @update:modelValue="validateName"
                          :placeholder="$t('enter_sandbox_name')" fluid
                          autofocus @keydown.enter.prevent.stop="onDialogConfirmClick(createForm)"/>
                <InputIcon v-if="createForm.name" class="pi pi-times" style="cursor: pointer;"
                           @click="createForm.name = ''; validateName()" />
              </IconField>
            </div>
            <div class="flex flex-col gap-1">
              <label for="free_model_select">{{ $t('select_initial_model') }}</label>
              <Select id="free_model_select" v-model="createForm.selectedInitialModel" :options="createForm.initialAvailableModels" optionLabel="name" :placeholder="$t('select_initial_model_note')" :emptyMessage="$t('no_available_options')" class="w-full">
                <template #value="slotProps">
                  <div v-if="slotProps.value" class="flex items-center">
                    <template v-if="!modelProviderIcon(slotProps.value.provider).startsWith('pi ')">
                      <img :src="modelProviderIcon(slotProps.value.provider)" :alt="slotProps.value.provider" class="mr-2 model-provider-icon" />
                    </template>
                    <i v-else :class="[modelProviderIcon(slotProps.value.provider), 'mr-2']" style="display: inline-flex; align-items: center; justify-content: center; font-size: 1.125rem; width: 18px; height: 18px;"></i>
                    <div>{{ slotProps.value.name }}</div>
                  </div>
                  <span v-else>
                    {{ slotProps.placeholder }}
                  </span>
                </template>
                <template #option="slotProps">
                  <div class="model-option-row" v-tooltip.top="modelOptionTooltip(slotProps.option)">
                    <div class="model-option-main">
                      <template v-if="!modelProviderIcon(slotProps.option.provider).startsWith('pi ')">
                        <img :src="modelProviderIcon(slotProps.option.provider)" :alt="slotProps.option.provider" class="mr-2 model-provider-icon" />
                      </template>
                      <i v-else :class="[modelProviderIcon(slotProps.option.provider), 'mr-2']" style="display: inline-flex; align-items: center; justify-content: center; font-size: 1.125rem; width: 18px; height: 18px;"></i>
                      <div>{{ slotProps.option.name }}</div>
                      <i v-if="slotProps.option.isFree" class="pi pi-gift model-gift-icon"></i>
                    </div>
                    <div class="model-option-meta">
                      <span class="model-usage-indicator">
                        <i class="pi pi-box"></i>
                        <span>&times; {{ slotProps.option.used_by_total || 0 }}</span>
                      </span>
                    </div>
                  </div>
                </template>
              </Select>
              <small v-if="createForm.selectedInitialModel?.isFree" class="text-surface-500 dark:text-surface-400">{{ $t('free_model_notice') }}</small>
            </div>
            <div v-if="createForm.orphanBkts.length > 0" class="flex flex-col gap-1">
              <label for="orphan_bkt_select">{{ $t('attach_orphan_bkt') }}</label>
              <Select
                id="orphan_bkt_select"
                v-model="createForm.orphanBktProvisionId"
                :options="createForm.orphanBkts"
                optionLabel="name"
                optionValue="provision_id"
                :placeholder="$t('select_orphan_bkt')"
                class="w-full"
                showClear
              />
            </div>
            <div class="flex flex-col gap-1">
              <label for="sandbox_timezone">{{ $t('timezone') }}</label>
              <small class="text-surface-400 dark:text-surface-500 text-xs">{{ $t('timezone_note') }}</small>
              <Select
                id="sandbox_timezone"
                v-model="createForm.timezone"
                :options="supportedTimezones"
                filter
                class="w-full"
              />
            </div>
          </template>
          <template v-else-if="createForm.subject === 'connect_im'">
            <div class="flex flex-col gap-1">
              <label for="connect_im_profile_select">{{ $t('select_assistant') }}</label>
              <Select
                id="connect_im_profile_select"
                v-model="createForm.selectedProfile"
                :options="createForm.agents"
                :optionLabel="agent => agent.display_name || $t('default_agent')"
                optionValue="id"
                class="w-full"
                @change="loadProfileConnectorBindings"
              />
            </div>
            <div class="flex flex-col gap-1">
              <label for="connect_im_select">{{ $t('select_connector') }}</label>
              <MultiSelect
                id="connect_im_select"
                v-model="createForm.selectedConnectors"
                :options="createForm.availableConnectors"
                filter
                optionLabel="name"
                :selectionLimit="maxRidsPerReload"
                :placeholder="$t('select_connector')"
                :emptyMessage="$t('no_available_options')"
                :emptyFilterMessage="$t('no_available_options')"
                class="w-full"
              >
                <template #value="slotProps">
                  <div v-if="slotProps.value && slotProps.value.length > 0" class="flex items-center gap-2 flex-wrap">
                    <div v-for="c in slotProps.value.slice(0, 3)" :key="c.id" class="flex items-center" style="gap: 0.25rem;">
                      <img v-if="!connectorIcon(c.provider).startsWith('pi ')" :src="connectorIcon(c.provider)" :alt="c.provider" class="connector-provider-icon" style="width: 14px; height: 14px;" />
                      <i v-else :class="connectorIcon(c.provider)" style="width: 14px; font-size: 0.85rem"></i>
                      <span style="font-size: 0.85rem">{{ c.name }}</span>
                    </div>
                    <span v-if="slotProps.value.length > 3" style="font-size: 0.85rem">...(+{{ slotProps.value.length - 3 }})</span>
                  </div>
                  <span v-else>
                    {{ slotProps.placeholder }}
                  </span>
                </template>
                <template #option="slotProps">
                  <div class="flex items-center">
                    <img v-if="!connectorIcon(slotProps.option.provider).startsWith('pi ')" :src="connectorIcon(slotProps.option.provider)" :alt="slotProps.option.provider" class="mr-2 connector-provider-icon" style="width: 18px; height: 18px;" />
                    <i v-else :class="connectorIcon(slotProps.option.provider)" class="mr-2" style="width: 18px"></i>
                    <div>{{ slotProps.option.name }}</div>
                  </div>
                </template>
              </MultiSelect>
              <small v-if="createForm.availableConnectors.length === 0">
                {{ $t('no_connectors_available') }}<a
                  href="#"
                  class="text-primary-500 hover:underline"
                  @click.prevent="router.push({ path: '/connectors', query: { tab: 'connectors' } })"
                >{{ $t('go_to_connectors') }}</a>
              </small>
            </div>
          </template>
          <template v-else>
            <div class="flex flex-col gap-1">
              <label for="sandbox_name">{{ $t('name') }}</label>
              <InputText id="sandbox_name" v-model="createForm.name" autocomplete="off"
                        :invalid="!!createForm.error" @update:modelValue="validateName"
                        autofocus @keydown.enter.prevent.stop="onDialogConfirmClick(createForm)"/>
              <small class="text-surface-500 dark:text-surface-400">{{ $t(`enter_${createForm.subject}_name`) }}</small>
            </div>
          </template>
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
          <Button type="button" :label="connectImButtonLabel" @click="onDialogConfirmClick(createForm)"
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
              @change="loadPersonaPrompt"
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
              :emptyMessage="$t('no_available_options')"
              :emptyFilterMessage="$t('no_available_options')"
              fluid
              :disabled="personaDialog.loading"
              @update:modelValue="(val) => personaDialog.prompt = val.prompt"
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="persona_prompt_text">{{ $t('persona_prompt_label') }}</label>
            <Textarea
              id="persona_prompt_text"
              v-model="personaDialog.prompt"
              rows="12"
              :invalid="!!personaDialog.error || personaPromptStats.overLimit"
              :disabled="personaDialog.loading"
              fluid
              autofocus
            />
            <div class="flex justify-between items-start gap-3 w-full">
              <div style="flex: 1; min-width: 0;">
                <Message v-if="personaDialog.error" size="small" severity="error" variant="simple">
                  {{ personaDialog.error }}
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
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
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
        </div>
      </Dialog>

      <!-- Confirm Dialog -->
      <Dialog v-model:visible="confirmDialog.visible" modal :header="$t(confirmDialog.headerKey)" :style="{ width: '32rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <span style="word-break: break-word; line-height: 1.6;" v-html="$t(confirmDialog.promptKey, { subject: confirmDialog.subject })"></span>
          <div v-if="confirmDialog.showPreserveStorageCheckbox" class="flex items-center gap-2 mt-2">
            <Checkbox v-model="confirmDialog.preserveStorage" inputId="preserve_storage" name="preserve_storage" :binary="true" />
            <label for="preserve_storage" class="cursor-pointer">{{ $t('preserve_storage') }}</label>
          </div>
          <Message
            v-if="confirmDialog.preserveStorage"
            size="small"
            :icon="!confirmDialog.backupLastTime ? 'pi pi-spin pi-spinner' : 'pi pi-info-circle'"
          >
            <div v-if="!confirmDialog.backupLastTime">{{ $t('status_reloading') }}</div>
            <div v-else>
              <a class="text-primary-500 hover:underline" :href="withPreferredSettings(`${confirmDialog.hostUrl}/file-browser/?location=bkup`)"
                 target="_blank" rel="noopener noreferrer">{{ $t('preserve_storage_click') }}</a>
              <span>
                {{ $t('preserve_storage_preview_state_text', { timeText: getBackupTimeText() }) }}
              </span>
              <a href="#" class="text-primary-500 hover:underline trigger-link" @click.prevent="handleBackupTriggerClick">
                {{ $t('preserve_storage_click') }}
              </a>
              <span>
                {{ $t('preserve_storage_trigger_again_text') }}
              </span>
            </div>
          </Message>
          <Message
            v-if="confirmDialog.preserveStorage && confirmDialog.backupLastTime?.quota_exceeded"
            severity="warn"
            size="small"
          >
            {{ $t('backup_quota_exceeded') }}
          </Message>
          <Message v-if="confirmDialog.error" size="small" severity="error" variant="simple" class="mt-2">
            {{ confirmDialog.error }}
          </Message>
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Button type="button" :label="$t('cancel')" severity="secondary" @click="confirmDialog.visible = false" :disabled="confirmDialog.loading"></Button>
          <Button type="button" :label="$t('confirm')" severity="danger" :loading="confirmDialog.loading"
                  @click="onDialogConfirmClick(confirmDialog)" autofocus></Button>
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

      <!-- DatabaseInfo Dialog -->
      <Dialog v-model:visible="dbInfoDialog.visible" modal :header="$t('database_details')" :style="{ width: '38rem', maxWidth: '90vw' }">
        <div class="flex flex-col gap-4" style="margin-top: 1.5rem; margin-bottom: 2.5rem;">
          <span style="word-break: break-word; line-height: 1.5;" v-html="$t('db_info_description', { dbName: dbInfoDialog.dbName })"></span>
          <Textarea :value="getDbInfoPromptText()"
                    rows="7" readonly disabled style="width: 100%; resize: none; font-size: 0.85rem; word-break: break-word; background: var(--p-textarea-background);" />
        </div>
        <div class="flex" style="gap: 2rem; justify-content: center;">
          <Select v-model="dbInfoDialog.promptLang" :options="dbPromptLangs" optionLabel="name" optionValue="code" :emptyMessage="$t('no_available_options')" style="flex: 0 0 20%; max-width: 14rem;" />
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

    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, nextTick, onMounted, onUnmounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import axios from 'axios'
import dayjs from 'dayjs'
import { TranslationComponent, useTranslation } from 'i18next-vue'
import { adjectives, names, uniqueNamesGenerator } from 'unique-names-generator'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import ButtonGroup from 'primevue/buttongroup'
import TreeTable from 'primevue/treetable'
import Column from 'primevue/column'
import Tag from 'primevue/tag'
import ToggleSwitch from 'primevue/toggleswitch'
import ProgressBar from 'primevue/progressbar'
import MeterGroup from 'primevue/metergroup'
import Popover from 'primevue/popover'
import Tooltip from 'primevue/tooltip'
import InputText from 'primevue/inputtext'
import IconField from 'primevue/iconfield'
import InputIcon from 'primevue/inputicon'
import Textarea from 'primevue/textarea'
import Select from 'primevue/select'
import SelectButton from 'primevue/selectbutton'
import MultiSelect from 'primevue/multiselect'
import Checkbox from 'primevue/checkbox'
import Dialog from 'primevue/dialog'
import Message from 'primevue/message'
import Toast from 'primevue/toast'
import Paginator from 'primevue/paginator'
import OverlayBadge from 'primevue/overlaybadge'
import { useToast } from 'primevue/usetoast'
import { z } from 'zod'
import AgentManagerDialog from './components/AgentManagerDialog.vue'
import UsageChart from './components/UsageChart.vue'
import openaiIcon from './assets/openai.svg'
import openrouterIcon from './assets/openrouter.svg'
import nousIcon from './assets/nous.svg'
import opencodeZenIcon from './assets/opencode.ico'
import weixinIcon from './assets/weixin.svg'
import larkIcon from './assets/lark.svg'
import lineIcon from './assets/line.png'
import mimoIcon from './assets/mimo.svg'
import highclawsIcon from './assets/highclaws.svg'
import sandboxPlaceholder from './assets/sandbox-placeholder.png'

const provisionApiPrefix = import.meta.env.VITE_PROVISION_API_PREFIX
const connectorsApiPrefix = import.meta.env.VITE_CONNECTORS_API_PREFIX
const maxRidsPerReload = parseInt(import.meta.env.VITE_MAX_RIDS_PER_RELOAD, 10) || 7

const personaPromptWordPattern = /[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uac00-\ud7af]|[A-Za-z0-9_]+(?:[-'][A-Za-z0-9_]+)*/g
const supportedTimezones = Intl.supportedValuesOf ? Intl.supportedValuesOf('timeZone') : []

const { t, i18next } = useTranslation()
const toast = useToast()
const router = useRouter()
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

const formatTimeAgo = (date) => {
  if (!date) return ''
  // Accessing i18next.language triggers reactivity on language change
  const _lang = i18next.language
  return dayjs(date).fromNow()
}

const formatDetailedTime = (date) => {
  if (!date) return ''
  return new Date(date).toLocaleString(i18next.language)
}

const formatBigCount = (value) => {
  const tokens = Number(value || 0)
  if (tokens <= 0) return '0'
  const units = ['', 'K', 'M', 'B', 'T']
  const i = Math.min(Math.floor(Math.log(tokens) / Math.log(1000)), units.length - 1)
  const compact = parseFloat((tokens / Math.pow(1000, i)).toFixed(1))
  return `${compact}${units[i]}`
}

const getDiskUsageMeters = (nodeData) => {
  const currentUsage = nodeData.usage_bytes || 0
  const otherUsage = nodeData.usage_others || 0
  const quota = nodeData.capacity_bytes || 1
  const currentPct = Math.min(currentUsage / quota, 1) * 100
  const otherPct = Math.min(otherUsage / quota, 1) * 100

  return [
    { label: t('disk_used'), color: 'var(--p-primary-color)', value: currentPct.toFixed(2) },
    { label: t('other_disks'), color: 'var(--p-primary-300)', value: otherPct.toFixed(2) }
  ]
}

const diskTooltip = (nodeData) => {
  const currentUsage = nodeData.usage_bytes || 0
  const quota = nodeData.capacity_bytes || 1

  const currentGiB = (currentUsage / (1024 * 1024 * 1024)).toFixed(1)
  const quotaGiB = (quota / (1024 * 1024 * 1024)).toFixed(1)

  return `${currentGiB} GiB / ${quotaGiB} GiB`
}

// --- Computed Nodes ---
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const rawProvisions = ref([])
const provisionDetails = ref({})
const pendingProvisionJobIds = ref({})

const SANDBOX_REMOTE_STATES = ['sandbox_installing', 'reloading', 'failure', 'unreachable']
const isSandboxRemoteState = (status) => {
  if (!status) return false
  return SANDBOX_REMOTE_STATES.includes(status) || status.startsWith('sandbox_installing:')
}

const mockNodes = [
  {
    key: '0',
    data: { type: 'sandbox', name: 'very-long-sandbox-name-up-to-32c', status: 'ready', hostUrl: 'https://example.com', scheduledUnreadCount: 3, created_at: new Date(Date.now() - 1000 * 60 * 5).toISOString(), connectorProviderNames: [] },
    children: [
      { key: '0-ai-model', data: { type: 'ai_model', name: 'ai_model', status: 'ready', provision_id: 'mock-provision-0', hostUrl: 'https://example.com', agents: [{ id: 'default', display_name: 'Default Assistant', model_rid: 1, model: { provider: 'openrouter', model_id: 'openai/gpt-4o' } }, { id: 'agent-research', display_name: 'Researcher', model_rid: 2, model: { provider: 'opencode-zen', model_id: 'anthropic/claude-3-5-sonnet' } }], allAgents: [{ id: 'default', display_name: 'Default Assistant', model_rid: 1, model: { provider: 'openrouter', model_id: 'openai/gpt-4o' } }, { id: 'agent-research', display_name: 'Researcher', model_rid: 2, model: { provider: 'opencode-zen', model_id: 'anthropic/claude-3-5-sonnet' } }], prompt_tokens_total: 2909005, completion_tokens_total: 40227, total_tokens_used: 2949232, historical_usage: { input_tokens: 2909005, output_tokens: 40227 } }, children: [] },
      { key: '0-0-browser', data: { type: 'browser', name: 'web_browser', status: 'ok', hostUrl: 'https://example.com', upstream_ip: '203.0.113.10', mapped_ports: { wireguard: 10127 }, tabCount: 2, favicons: ['https://www.google.com/favicon.ico', 'https://github.githubassets.com/favicons/favicon.svg'], tabIds: ['mock-google', 'mock-github'] } },
      { key: '0-1-disk', data: { type: 'worktree', name: 'thirty-two-chars-long-worktree-1', status: 'ready', hostUrl: 'https://example.com', upstream_ip: '34.95.32.131', mapped_ports: { webdav: 10080, rsync: 10073 }, created_at: new Date(Date.now() - 1000 * 60 * 60 * 2).toISOString(), last_accessed_at: new Date(Date.now() - 1000 * 10).toISOString(), usage_bytes: 1024 * 1024 * 150, usage_others: 1024 * 1024 * 250 } },
      { key: '0-2-db', data: { type: 'database', name: 'foo', status: 'ready', hostUrl: 'https://example.com', tableCount: 2, tables: ['users', 'sessions'], created_at: new Date(Date.now() - 1000 * 60 * 60).toISOString(), username: 'user_e3f2', password: 'mockpassword123', db_host: 'db', db_port: 5432 } }
    ]
  },
  {
    key: '1',
    data: { type: 'sandbox', name: 'B', status: 'ready', hostUrl: 'https://example.com', scheduledUnreadCount: 23, created_at: new Date(Date.now() - 1000 * 60 * 10).toISOString(), connectorProviderNames: [] },
    children: [
      { key: '1-ai-model', data: { type: 'ai_model', name: 'ai_model', status: 'ready', provision_id: 'mock-provision-1', hostUrl: 'https://example.com', agents: [{ id: 'default', display_name: 'Primary', model_rid: 7, model: { provider: 'highclaws', model_id: 'highclaws/qwen3-235b' } }], allAgents: [{ id: 'default', display_name: 'Primary', model_rid: 7, model: { provider: 'highclaws', model_id: 'highclaws/qwen3-235b' } }, { id: 'agent-writer', display_name: 'Writer', model_rid: null, model: null }], prompt_tokens_total: 305000, completion_tokens_total: 12000, total_tokens_used: 317000, historical_usage: { input_tokens: 305000, output_tokens: 12000 } }, children: [] },
      { key: '1-0-browser', data: { type: 'browser', name: 'web_browser', status: 'ok', hostUrl: 'https://example.com', upstream_ip: '203.0.113.11', mapped_ports: { wireguard: 10128 }, tabCount: 1, favicons: [], tabIds: ['mock-b'] } }
    ]
  },
  {
    key: '2',
    data: { type: 'sandbox', name: 'Deleted Sandbox', status: 'deleted', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 365 * 3).toISOString(), connectorProviderNames: [] },
    children: []
  },
  {
    key: '3',
    data: { type: 'sandbox', name: 'C', status: 'provisioning', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24).toISOString(), connectorProviderNames: [] },
    children: []
  },
  {
    key: '4',
    data: { type: 'sandbox', name: 'D', status: 'failure', scheduledUnreadCount: 0, created_at: new Date(Date.now() - 1000 * 60 * 60 * 24 * 7).toISOString(), connectorProviderNames: [] },
    children: []
  }
]

const mockConnectors = [
  { id: 'c1', name: 'Discord', provider: 'Discord' },
  { id: 'c2', name: 'Telegram', provider: 'Telegram' },
  { id: 'c4', name: 'Weixin', provider: 'Weixin' },
]

const mockAgents = [
  { id: 'default', display_name: 'Default Assistant' },
  { id: 'agent-research', display_name: 'Researcher' }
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
        connectorProviderNames: details.connectorProviderNames || [],
        modelProxyStats: details.modelProxyStats || {},
        provision_id: item.provision_id,
        rid: item.id
      },
      children: details.children || []
    }
  })
})

const fetchRemoteOverview = async (hostUrl, provision_id, upstreamIp, mappedPorts) => {
  const ov = await axios.get(`${hostUrl}/mgr/api/v1/overview`, {
    headers: { 'Accept': 'application/json' },
    timeout: 5000,
    withCredentials: true
  })

  const children = []

  const connectorProviderNames = ov.data.connectors?.providers || []

  // Add one AI model row for all agents with configured models.
  const agents = ov.data.agents?.items || []
  const modelAgents = agents.filter(agent => agent.model)
  if (modelAgents.length) {
    const promptTokens = ov.data.modelproxy?.prompt_tokens_total || 0
    const completionTokens = ov.data.modelproxy?.completion_tokens_total || 0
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
        requests_total: ov.data.modelproxy?.requests_total || 0,
        prompt_tokens_total: promptTokens,
        completion_tokens_total: completionTokens,
        total_tokens_used: promptTokens + completionTokens,
        historical_usage: ov.data.modelproxy?.history || {}
      },
      children: []
    })
  }

  // Add browser item
  if (ov.data.browser?.status === 'ok') {
    const top_tabs = ov.data.browser.top_tabs || []
    const favicons = top_tabs.map(t => t.faviconUrl)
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
    let total_usage = 0;
    for (const disk of disks) {
      total_usage += disk.usage_bytes || 0;
    }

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
          usage_bytes: disk.usage_bytes || 0,
          usage_others: total_usage - (disk.usage_bytes || 0),
          capacity_bytes: ov.data.disks.capacity_bytes || 1,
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
  const modelProxyStats = ov.data.modelproxy || {}
  const scheduledUnreadCount = Number(ov.data.crons?.total_unread || 0)
  return {
    children, agents, connectorProviderNames, initializationStatus,
    modelProxyStats, scheduledUnreadCount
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
  return `${total}/${48 + 30}`
}

const fetchSandboxStatus = async (provision) => {
  let status = 'started'
  let hostUrl = null
  let overview = {
    children: [],
    agents: [],
    connectorProviderNames: [],
    modelProxyStats: {},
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
      overview = await fetchRemoteOverview(
        hostUrl, provision.provision_id, upstreamIp, mappedPorts
      )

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

const hasPendingProvisionJob = async (provisionId) => {
  const jobId = pendingProvisionJobIds.value[provisionId]
  if (!jobId) return false

  try {
    const res = await axios.get(`${provisionApiPrefix}job/${jobId}`)
    if (['queued', 'started', 'deferred'].includes(res.data.status)) {
      return true
    }
  } catch (e) {
    // If the best-effort job cannot be checked, do not poll forever.
  }

  /* extract and remove this finished job */
  const { [provisionId]: _doneJobId, ...rest } = pendingProvisionJobIds.value
  pendingProvisionJobIds.value = rest
  return false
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
      const hasPendingJob = await hasPendingProvisionJob(provision.provision_id)
      if (!TERMINATE_STATES.includes(details?.status) || hasPendingJob) {
        hasActiveProvisioning = true
      }
      provisionDetails.value[provision.provision_id] = details
    }))

    if (hasActiveProvisioning) {
      pollTimer = setTimeout(refreshViewList, 4000)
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
  .max(32, { message: 'err_name_too_long' })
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

  try {
    node.data.name = newName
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
    node.data.name = oldName
    console.error("Rename failed:", error)
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('err_rename_failed'),
      life: 5000
    })
  }
}

// --- States and Progress ---
const TERMINATE_STATES = ['ready', 'failure', 'deleted']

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

const isAliveSandbox = (s) => s !== 'deleted' && s !== 'deleting'

const isActionableNodeType = (type) => ['ai_model', 'worktree', 'browser', 'database', 'orphan_storage'].includes(type)

const connectorIcon = (c) => {
  c = (c || '').toLowerCase()
  const icons = {
    telegram: 'pi pi-telegram',
    discord: 'pi pi-discord',
    slack: 'pi pi-slack',
    weixin: weixinIcon,
    feishu: larkIcon,
    line: lineIcon,
  }
  return icons[c] || 'pi pi-link'
}

const tokenUsageTooltip = (data) => {
  const prompt = t('prompt_tokens', { count: formatBigCount(data.prompt_tokens_total || 0) })
  const completion = t('completion_tokens', { count: formatBigCount(data.completion_tokens_total || 0) })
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
    'openai-codex': openaiIcon,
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
  (node.data.connectorProviderNames || []).length === 0
)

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

// --- Action Popover ---
const actionPopover = ref()
const selectedActionNode = ref(null)
const agentManagerDialog = ref()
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
  minutes: 1440,
  provisionId: '',
  cpu: [],
  memory: []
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
          hostUrl: node.data.hostUrl,
          apiParams: () => ({
            method: 'delete',
            url: `${provisionApiPrefix}provision/${node.key}`,
            params: confirmDialog.preserveStorage ? { preserve_bkt: true } : {}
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

    if (node.data.status === 'unreachable') {
      return [
        {
          key: 'resource_usage',
          label: t('resource_usage'),
          icon: 'pi pi-chart-line',
          command: () => {
            usageDialog.provisionId = node.key
            usageDialog.minutes = 1440
            usageDialog.visible = true
            loadSandboxUsage()
          }
        },
        { key: 'sep', separator: true },
        deleteAction
      ]
    } else if (isSandboxRemoteState(node.data.status)) {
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
          command: async () => {
            createForm.subject = 'connect_im'
            createForm.headerKey = 'connect_im'
            createForm.name = 'connect_im'
            createForm.selectedProfile = null
            createForm.agents = []
            createForm.selectedConnectors = []
            createForm.availableConnectors = []
            createForm.initialConnectorIds = new Set()
            createForm.error = null
            createForm.errorKey = 'err_connect_im_failed'
            createForm.initializing = true
            createForm.loading = true
            createForm.visible = true
            createForm.click_off_toast = reloadJobToast({
              successKey: 'success_reload_connector',
              errorKey: 'err_connect_im_failed'
            })
            createForm.apiParams = () => {
              const params = new URLSearchParams(createForm.selectedConnectors.map(c => ['rids', c.id]))
              if (createForm.selectedProfile) params.append('profile_id', createForm.selectedProfile)
              return {
                method: 'post',
                url: `${provisionApiPrefix}sandbox/connectors/${node.key}?${params}`
              }
            }

            if (isLayoutDebug) {
              createForm.availableConnectors = Math.random() > 0.5 ? [...mockConnectors] : []
              createForm.selectedConnectors = createForm.availableConnectors.filter(c =>
                (node.data.connectorProviderNames || []).includes(c.provider)
              )
              createForm.agents = [...mockAgents]
            } else {
              try {
                createForm.agents = provisionDetails.value[node.key].agents
                createForm.availableConnectors = await fetchConnectors()
              } catch (e) {
                console.error(e)
                toast.add({ severity: 'error', summary: t('error'), detail: t('err_fetch_connectors'), life: 5000 })
                createForm.visible = false
                createForm.initializing = false
                createForm.loading = false
                return
              }
            }

            if (createForm.agents.length === 0) {
              createForm.error = 'err_fetch_agents'
            } else {
              createForm.selectedProfile = createForm.agents[0].id
              // Load bindings for the initially selected profile.
              await loadProfileConnectorBindings()
            }
            createForm.initializing = false
            createForm.loading = false
          }
        },
        {
          key: 'configure_agents',
          label: t('configure_agents'),
          icon: 'pi pi-users',
          todo: sandboxNeedsAiModel(node),
          command: () => agentManagerDialog.value.open(node.key)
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
        },
        {
          key: 'scheduled_tasks',
          label: t('scheduled_tasks'),
          icon: 'pi pi-calendar',
          todo: node.data.scheduledUnreadCount,
          command: () => { openUrl(withPreferredSettings(`${node.data.hostUrl}/scheduled`)) }
        },
        {
          key: 'new_empty_worktree',
          label: t('new_empty_worktree'),
          icon: 'pi pi-plus',
          command: () => {
            createForm.subject = 'worktree'
            createForm.headerKey = 'create'
            createForm.name = ''
            createForm.apiParams = () => ({
              method: 'post',
              url: `${node.data.hostUrl}/mgr/api/v1/disk/${createForm.name}`,
              headers: { 'Accept': 'application/json' },
              timeout: 5000,
              withCredentials: true
            })
            createForm.error = null
            createForm.errorKey = 'err_create_worktree_failed'
            createForm.loading = false
            createForm.visible = true
            createForm.click_off_toast = null
          }
        },
        {
          key: 'new_database',
          label: t('new_database'),
          icon: 'pi pi-database',
          command: () => {
            createForm.subject = 'database'
            createForm.headerKey = 'create_database'
            createForm.name = ''
            createForm.apiParams = () => ({
              method: 'post',
              url: `${node.data.hostUrl}/mgr/api/v1/db/${createForm.name}`,
              headers: { 'Accept': 'application/json' },
              timeout: 5000,
              withCredentials: true
            })
            createForm.error = null
            createForm.errorKey = 'err_create_database_failed'
            createForm.loading = false
            createForm.visible = true
            createForm.click_off_toast = null
          }
        },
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
                  timeout: 15000,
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
                  timeout: 15000,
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
        {
          key: 'resource_usage',
          label: t('resource_usage'),
          icon: 'pi pi-chart-line',
          command: () => {
            usageDialog.provisionId = node.key
            usageDialog.minutes = 1440
            usageDialog.visible = true
            loadSandboxUsage()
          }
        },
        { key: 'sep', separator: true },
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
          personaDialog.prompt = ''
          personaDialog.remotePrompt = ''
          personaDialog.presets = []
          personaDialog.selectedPreset = null
          personaDialog.savePromptChecked = true
          personaDialog.error = null
          personaDialog.loading = true
          personaDialog.visible = true
          personaDialog.apiParams = () => ({
            method: 'post',
            url: `${provisionApiPrefix}sandbox/persona/${node.data.provision_id}`,
            params: { profile: personaDialog.selectedProfile },
            data: { prompt: personaDialog.prompt, save_prompt: personaDialog.savePromptChecked }
          })
          personaDialog.click_off_toast = reloadJobToast({
            successKey: 'success_persona_prompt_updated',
            errorKey: 'err_update_persona_prompt_failed'
          })

          try {
            if (isLayoutDebug) {
              personaDialog.agents = [...mockAgents]
            } else {
              personaDialog.agents = provisionDetails.value[node.data.provision_id].agents
            }
            if (personaDialog.agents.length === 0) {
              personaDialog.error = t('err_fetch_agents')
            } else {
              personaDialog.selectedProfile = personaDialog.agents[0].id
            }

            const [persona, presetRes] = await Promise.all([
              fetchPersonaPrompt(),
              axios.get(`${connectorsApiPrefix}prompts/persona`, {
                params: { limit: 3 }
              })
            ])
            applyPersonaPrompt(persona)
            const draftPromptOption = {
              label: t('draft_persona_prompt'),
              prompt: personaDialog.prompt,
              isDraft: true
            }
            personaDialog.presets = [
              draftPromptOption,
              ...(presetRes.data.items || []).map(item => ({
                ...item,
                label: personaPromptOptionOneliner(item.prompt)
              }))
            ]
            personaDialog.selectedPreset = draftPromptOption
          } catch (e) {
            console.error(e)
            personaDialog.error = parseErrorDetail(e, 'err_fetch_persona_prompt')
          } finally {
            personaDialog.loading = false
          }
        }
      },
      {
        key: 'model_usage_history',
        label: t('model_usage_history'),
        icon: 'pi pi-chart-bar',
        command: () => {
          modelHistoryDialog.usage = node.data.historical_usage || {}
          modelHistoryDialog.visible = true
        }
      },
      { key: 'sep', separator: true },
      {
        key: 'disconnect_ai_model',
        label: t('disconnect_ai_model'),
        icon: 'pi pi-times-circle',
        danger: true,
        command: () => {
          openConfirmDialog({
            subject: t('ai_model'),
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
        command: () => {
          dbInfoDialog.dbName = node.data.name
          dbInfoDialog.username = node.data.username
          dbInfoDialog.password = node.data.password

          let defaultLang = 'en-US'
          if (i18next.language) {
            defaultLang = i18next.language
          }
          dbInfoDialog.promptLang = defaultLang
          dbInfoDialog.visible = true
        }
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
        command: () => { openUrl(withPreferredSettings(`${node.data.hostUrl}/file-browser/${node.data.name}${isTutorial(node.data.name) ? '?context=tutorial' : ''}`)) }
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
        command: () => {
          createForm.subject = 'worktree';
          createForm.headerKey = 'create';
          createForm.name = '';
          createForm.apiParams = () => ({
            method: 'post',
            url: `${node.data.hostUrl}/mgr/api/v1/clone/${node.data.name}/${createForm.name}`,
            headers: { 'Accept': 'application/json' },
            timeout: 15000,
            withCredentials: true
          });
          createForm.error = null;
          createForm.errorKey = 'err_create_worktree_failed';
          createForm.click_off_toast = null;
          createForm.loading = false;
          createForm.visible = true;
        }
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
  actionPopover.value.hide()
  await nextTick()
  actionPopover.value.show(event, target)
}


// --- Dialogs ---
const modelHistoryDialog = reactive({
  visible: false,
  usage: {}
})

const modelHistoryStats = computed(() => ({
  inputTotal: Number(modelHistoryDialog.usage.input_tokens || 0),
  outputTotal: Number(modelHistoryDialog.usage.output_tokens || 0)
}))

const createForm = reactive({
  visible: false,
  subject: 'sandbox',
  headerKey: 'create',
  apiParams: {},
  name: '',
  timezone: null,
  orphanBktProvisionId: null,
  orphanBkts: [],
  selectedInitialModel: null,
  initialAvailableModels: [],
  selectedProfile: null,
  agents: [],
  selectedConnectors: [],
  initialConnectorIds: new Set(),
  availableConnectors: [],
  initializing: false,
  error: null,
  loading: false,
  click_off_toast: null
})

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
  if (createForm.subject === 'connect_im') {
    if (!createForm.selectedProfile) return true
    if (createForm.availableConnectors.length === 0) return true
    // Allow submit if selection differs from initial state (connect new or unbind existing).
    // Disable if nothing changed to avoid a no-op reload.
    const currentIds = new Set(createForm.selectedConnectors.map(c => c.id))
    if (currentIds.size !== createForm.initialConnectorIds.size) return false
    for (const id of currentIds) {
      if (!createForm.initialConnectorIds.has(id)) return false
    }
    return true
  }
  if (createForm.error) return true
  return !createForm.name
}

const connectImButtonLabel = computed(() => {
  if (createForm.subject === 'connect_im') {
    if (createForm.selectedConnectors.length === 0 && createForm.initialConnectorIds.size > 0) return t('unbind')
    return t('connect')
  }
  return t('create')
})

const fetchAttachableModels = async ({ userLimit }) => {
  const [userRes, freeRes] = await Promise.all([
    axios.get(`${connectorsApiPrefix}models`, {
      params: { limit: userLimit, sort_field: 'used_by_total', sort_order: 1 }
    }),
    axios.get(`${connectorsApiPrefix}free_models`)
  ])

  const userModels = (userRes.data.items || []).map(m => ({ ...m, isFree: false }))
  const freeModels = (freeRes.data.items || []).map(m => ({ ...m, isFree: true }))
  return [...userModels, ...freeModels]
}

const fetchConnectors = async () => {
  const connectors = []
  while (true) {
    const { data } = await axios.get(`${connectorsApiPrefix}connectors`, {
      params: { offset: connectors.length, sort_field: 'used_by_total', sort_order: 1 }
    })
    connectors.push(...data.items)
    if (connectors.length >= data.total_records) return connectors
  }
}

const loadProfileConnectorBindings = async () => {
  if (isLayoutDebug || !selectedActionNode.value || !createForm.selectedProfile) return
  try {
    const refsRes = await axios.get(`${provisionApiPrefix}sandbox/reload/${selectedActionNode.value.key}`, {
      params: { table: 'Connectors', profile_id: createForm.selectedProfile }
    })
    const attachedIds = new Set(refsRes.data.rids)
    createForm.selectedConnectors = createForm.availableConnectors.filter(c => attachedIds.has(c.id))
    createForm.initialConnectorIds = new Set(createForm.selectedConnectors.map(c => c.id))
  } catch (e) {
    console.error(e)
  }
}

const createSandbox = async () => {
  createForm.subject = 'sandbox'
  createForm.headerKey = 'create'
  createForm.name = uniqueNamesGenerator({
    dictionaries: [adjectives, names],
    separator: '-'
  })
  createForm.timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || null
  createForm.selectedInitialModel = null
  createForm.orphanBktProvisionId = null
  createForm.orphanBkts = []

  try {
    const res = await axios.get(`${provisionApiPrefix}orphan-bkt`, {
      params: { include_claimed: false }
    })
    createForm.orphanBkts = res.data.items || []
  } catch (e) {
    createForm.orphanBkts = []
    toast.add({ severity: 'error', summary: t('error'), detail: t('err_fetch_orphan_bkts'), life: 5000 })
    console.error(e)
  }

  createForm.apiParams = () => {
    const url = `${provisionApiPrefix}job/sandbox_low_tier1/${createForm.name}`
    const params = new URLSearchParams()
    if (createForm.timezone) {
      params.append('timezone', createForm.timezone)
    }
    if (i18next.language) {
      params.append('locale', i18next.language)
    }
    if (createForm.orphanBktProvisionId) {
      params.append('recover_provision_id', createForm.orphanBktProvisionId)
    }
    const queryString = params.toString() ? `?${params.toString()}` : ''
    return {
      method: 'post',
      url: `${url}${queryString}`,
      data: {
        init_agents: [{
          id: 'default',
          display_name: null,
          model_rid: createForm.selectedInitialModel?.id ?? null
        }]
      }
    }
  }
  createForm.error = null
  createForm.errorKey = 'err_create_sandbox_failed'
  createForm.loading = false
  createForm.visible = true
  createForm.click_off_toast = (res) => {
    if (res.data?.provision_id && res.data?.touch_disk_job_id) {
      pendingProvisionJobIds.value = {
        ...pendingProvisionJobIds.value,
        [res.data.provision_id]: res.data.touch_disk_job_id
      }
    }
    immediateToast(t('patient_wait_sandbox_ready'))()
  }

  if (isLayoutDebug) {
    createForm.initialAvailableModels = [...mockModels]
  } else {
    try {
      createForm.initialAvailableModels = await fetchAttachableModels({
        userLimit: 5
      })
    } catch (e) {
      console.error('Failed to fetch models:', e)
      createForm.initialAvailableModels = []
    }
  }
}

const initialConfirmDialogState = {
  visible: false,
  subject: '',
  loading: false,
  error: null,
  headerKey: 'delete_sandbox',
  promptKey: 'confirm_delete_prompt',
  apiParams: null,
  errorKey: null,
  showPreserveStorageCheckbox: false,
  preserveStorage: false,
  hostUrl: '',
  backupLastTime: null,
  click_off_toast: null
}

const confirmDialog = reactive({ ...initialConfirmDialogState })

const openConfirmDialog = (options) => {
  Object.assign(confirmDialog, initialConfirmDialogState, options, {
    visible: true
  })
  if (confirmDialog.showPreserveStorageCheckbox) {
    fetchBackupLastTime()
  }
}

const fetchBackupLastTime = () => {
  confirmDialog.backupLastTime = null
  axios.get(`${confirmDialog.hostUrl}/backup/api/v1/last_time`, { withCredentials: true })
    .then(res => confirmDialog.backupLastTime = res.data)
    .catch(() => confirmDialog.backupLastTime = { start_time: null, end_time: null })
}

const handleBackupTriggerClick = (e) => {
  if (e.target.tagName === 'A') {
    e.preventDefault()
    confirmDialog.backupLastTime = null
    axios.post(`${confirmDialog.hostUrl}/backup/api/v1/trigger`, {}, { withCredentials: true })
      .then(() => toast.add({ severity: 'success', summary: t('success'), detail: t('success_trigger_backup'), life: 3000 }))
      .catch(() => toast.add({ severity: 'error', summary: t('error'), detail: t('err_trigger_backup'), life: 3000 }))
      .finally(() => setTimeout(fetchBackupLastTime, 2000))
  }
}

const getBackupTimeText = () => {
  const tInfo = confirmDialog.backupLastTime
  if (!tInfo || (!tInfo.start_time && !tInfo.end_time)) return '-'

  const start = tInfo.start_time ? dayjs(tInfo.start_time) : null
  const end = tInfo.end_time ? dayjs(tInfo.end_time) : null

  if (start && (!end || start.isAfter(end))) {
    return t('backup_started_at', { time: start.fromNow() })
  }
  return end ? t('backup_finished_at', { time: end.fromNow() }) : '-'
}

const personaDialog = reactive({
  visible: false,
  hostUrl: '',
  selectedProfile: null,
  agents: [],
  prompt: '',
  remotePrompt: '',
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

const fetchPersonaPrompt = async () => (
  await axios.get(`${personaDialog.hostUrl}/mgr/api/v1/prompt/persona`, {
    params: { profile: personaDialog.selectedProfile },
    headers: { 'Accept': 'application/json' },
    timeout: 5000,
    withCredentials: true
  })
).data

const applyPersonaPrompt = (data) => {
  personaDialog.prompt = data.prompt || ''
  personaDialog.remotePrompt = personaDialog.prompt
  personaDialog.wordLimit = data.word_limit
  if (personaDialog.presets[0]?.isDraft) {
    personaDialog.presets[0].prompt = personaDialog.prompt
    personaDialog.selectedPreset = personaDialog.presets[0]
  }
}

const loadPersonaPrompt = async () => {
  personaDialog.loading = true
  personaDialog.error = null
  try {
    applyPersonaPrompt(await fetchPersonaPrompt())
  } catch (e) {
    console.error(e)
    personaDialog.error = parseErrorDetail(e, 'err_fetch_persona_prompt')
  } finally {
    personaDialog.loading = false
  }
}

const personaPromptOptionOneliner = (prompt) => {
  const max_length = 16
  const text = (prompt || '').replace(/\s+/g, ' ').trim()
  return text.length > max_length ? `${text.slice(0, max_length)}...` : text
}

watch(() => personaDialog.prompt, (newPrompt) => {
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

const personaPromptStats = computed(() => {
  const count = (personaDialog.prompt || '').match(personaPromptWordPattern)?.length || 0
  return { count, overLimit: count > personaDialog.wordLimit }
})

const isPersonaPromptInvalid = computed(() => (
  personaDialog.loading ||
  personaDialog.error ||
  !personaDialog.prompt.trim() ||
  personaPromptStats.value.overLimit ||
  personaDialog.prompt.trim() === personaDialog.remotePrompt.trim()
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
  Object.assign(browserEgressDialog, {
    visible: true,
    node: node.data,
    endpoint: `${node.data.upstream_ip}:${node.data.mapped_ports.wireguard}`,
    connection: {},
    switch: {},
    clientPublicKey: '',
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
        await browserEgressRequest('post', 'egress-connect', { public_key: publicKey })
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
    res.data?.clear_job_id,
    res.data?.reload_job_id,
    res.data?.ref_job_id,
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

const immediateToast = (detail) => () => {
  toast.add({
    severity: 'info',
    summary: t('info'),
    detail,
    life: 5000
  })
}

const onDialogConfirmClick = async (dialogState) => {
  if (dialogState.loading) return
  if (
    dialogState === createForm &&
    ['sandbox', 'worktree'].includes(createForm.subject) &&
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
    dialogState.error = parseErrorDetail(error, dialogState.errorKey)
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

.model-usage-indicator {
  align-items: center;
  color: var(--p-text-color-secondary);
  display: inline-flex;
  font-size: 0.8rem;
  gap: 0.25rem;
  white-space: nowrap;
}

.model-option-row {
  align-items: center;
  display: flex;
  width: 100%;
}

.model-option-main {
  align-items: center;
  display: inline-flex;
  gap: 0.375rem;
  min-width: 0;
}

.model-gift-icon {
  color: var(--p-red-500);
}

.model-option-meta {
  align-items: center;
  display: inline-flex;
  gap: 0.625rem;
  margin-left: auto;
  padding-left: 0.75rem;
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

/* Popover menu styles */
.popover-menu {
  display: flex;
  flex-direction: column;
  min-width: 10rem;
  gap: 0.125rem;
}

.popover-menu-item {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  padding: 0.5rem 0.75rem;
  border-radius: 0.375rem;
  cursor: pointer;
  font-size: 0.875rem;
  color: var(--p-text-color);
  transition: background 0.15s;
}

.popover-menu-item:hover:not(.disabled) {
  background: var(--p-surface-100);
}

.p-dark .popover-menu-item:hover:not(.disabled) {
  background: var(--p-surface-700);
}

.popover-menu-item.disabled {
  opacity: 0.4;
  cursor: default;
}

.popover-menu-item.danger {
  color: var(--p-red-500);
}

.popover-separator {
  height: 1px;
  background: var(--p-surface-200);
  margin: 0.25rem 0;
}

.p-dark .popover-separator {
  background: var(--p-surface-700);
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

.model-history-content {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 0.25rem 0 0.5rem;
}

.model-history-section {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
}

.model-history-heading {
  display: flex;
  justify-content: space-between;
  font-weight: 600;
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

:deep(.sandbox-action-badge > .p-badge),
:deep(.action-count-badge > .p-badge) {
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
  --p-meter-bar-height: 0.35rem;
  font-size: 0.7rem;
}

</style>
