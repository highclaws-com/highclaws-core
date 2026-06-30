<template>
  <div class="app-container">
    <!-- Toolbar -->
    <Toolbar
      :class="[
        'fixed-toolbar backdrop-blur-md transition-all duration-300',
        isScrolled ? 'header-scrolled' : 'header-transparent'
      ]"
    >
      <template #start>
        <div class="title-block flex items-center gap-3">
          <img :src="projectLogo" alt="Logo" class="w-6 h-6 object-contain" />
          <div v-if="currentSectionKey === 'hero_title'" class="flex items-center">
            <span class="text-xl text-[var(--p-primary-color)]">High</span>
            <span class="font-black text-xl ml-0 text-orange-600">Claws</span>
            <sup class="text-[0.65rem] font-bold text-surface-400 ml-1 uppercase tracking-wider">Beta</sup>
          </div>
          <span v-else class="reflected-section-title font-bold text-xl text-orange-600">{{ t(currentSectionKey) }}</span>
        </div>
      </template>
      <template #center>
        <div class="hidden md:flex items-center gap-8 absolute left-1/2 -translate-x-1/2">
          <a
            :href="CONSOLE_URL"
            :class="[
              'transition-colors font-medium whitespace-nowrap hover:text-[var(--p-primary-color)]',
              isDark ? 'text-white' : 'text-surface-900'
            ]"
          >{{ t('login_register') }}</a>
          <a href="#features" @click.prevent="scrollToSection('features')" :class="['transition-colors font-medium whitespace-nowrap hover:text-[var(--p-primary-color)]', isDark ? 'text-white' : 'text-surface-900']">{{ t('nav_features') }}</a>
          <a href="#" @click.prevent="scrollToSection('pricing')" :class="['transition-colors font-medium whitespace-nowrap hover:text-[var(--p-primary-color)]', isDark ? 'text-white' : 'text-surface-900']">{{ t('nav_pricing') }}</a>
          <a href="#" @click.prevent="scrollToSection('qa')" :class="['transition-colors font-medium whitespace-nowrap hover:text-[var(--p-primary-color)]', isDark ? 'text-white' : 'text-surface-900']">{{ t('nav_qa') }}</a>
        </div>
      </template>
      <template #end>
        <div class="actions-group flex items-center gap-2">
          <!-- Theme Toggle -->
          <Button
            :icon="isDark ? 'pi pi-sun' : 'pi pi-moon'"
            text
            rounded
            aria-label="Toggle Theme"
            @click="toggleTheme"
          />
          <!-- Language Selector -->
          <Button icon="pi pi-language" text rounded aria-label="Language" @click="onLangClick" />
          <Menu ref="langMenu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="main-content pt-32 w-full">
      <!-- Hero Section -->
      <section id="hero" class="flex flex-col items-center justify-center text-center px-4 py-20 min-h-[60vh]">
        <h1 class="text-5xl md:text-7xl font-extrabold tracking-tight mb-6 max-w-4xl">
          {{ t('hero_title_prefix') }}<span class="text-[var(--p-primary-color)]">{{ t('hero_title_highlight') }}</span>{{ t('hero_title_suffix') }}
        </h1>
        <p class="text-xl md:text-2xl text-surface-400 mb-10 max-w-2xl whitespace-pre-line">
          {{ t('hero_desc') }}
        </p>
        <div class="flex items-center justify-center gap-4 z-20">
          <Button :label="t('start_free')" size="large" class="text-lg px-8 py-4 shadow-lg" @click="scrollToFreePlan" @mouseenter="isHoveringStart = true" @mouseleave="isHoveringStart = false" />
          <Button
            as="a"
            :href="CONSOLE_URL"
            :label="t('login_register')"
            severity="secondary"
            outlined
            size="large"
            class="text-lg px-8 py-4 shadow-lg no-underline"

          />
        </div>
        <img :src="(isScrolled || isHoveringStart) ? landingImg2 : landingImg1" alt="Landing Graphic" class="h-64 md:h-80 w-auto object-contain mt-8 mb-8 transition-all duration-300" />
      </section>

      <!-- Interleaving Scroll Sections -->
      <section id="features" class="w-full max-w-7xl mx-auto px-4 py-20 flex flex-col gap-32">

        <!-- Section 1: Ultimate Cost-Effectiveness -->
        <div class="flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
          <div class="relative z-20 w-full md:w-2/5">
            <div class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8">
              <Fieldset>
                <template #legend>
                  <div class="flex items-center gap-2 px-2">
                    <i class="pi pi-crown text-[var(--p-primary-color)] text-2xl" />
                    <span class="font-bold text-xl">{{ t('value_title') }}</span>
                  </div>
                </template>
                <ul class="m-0 pl-6 text-surface-400 text-lg text-left list-disc flex flex-col gap-3">
                  <li v-for="(item, index) in t('value_desc', { returnObjects: true })" :key="index">
                    {{ item }}
                  </li>
                </ul>
              </Fieldset>
            </div>
          </div>
          <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('cost_comparison_title') }}
              </div>
              <div class="w-full aspect-[8/5] pt-8 pb-4 px-4 bg-surface-0 dark:bg-surface-800 rounded-xl border border-surface-200 dark:border-surface-700 shadow-sm">
                <Chart type="bar" :data="chartData" :options="chartOptions" class="h-full w-full" />
              </div>
            </div>

            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('sandbox_features_title') }}
              </div>
              <!-- Mac-style Window Frame -->
              <div class="rounded-xl overflow-hidden border shadow-2xl" :class="isDark ? 'border-surface-700 bg-surface-900' : 'border-surface-300 bg-surface-100'">
                <!-- Title Bar -->
                <div class="flex items-center gap-2 px-4 py-3 border-b" :class="isDark ? 'bg-surface-800/80 border-surface-700' : 'bg-surface-200/80 border-surface-300'">
                  <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
                </div>
                <!-- Screen Content -->
                <div class="flex justify-center bg-[#18181b] p-4 md:p-6">
                  <img :src="sandboxConsoleImg" class="w-full object-cover rounded-sm" alt="Sandbox Console" loading="lazy" />
                </div>
              </div>
            </div>

            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('free_models_title') }}
              </div>
              <!-- Mac-style Window Frame -->
              <div class="rounded-xl overflow-hidden border shadow-2xl" :class="isDark ? 'border-surface-700 bg-surface-900' : 'border-surface-300 bg-surface-100'">
                <!-- Title Bar -->
                <div class="flex items-center gap-2 px-4 py-3 border-b" :class="isDark ? 'bg-surface-800/80 border-surface-700' : 'bg-surface-200/80 border-surface-300'">
                  <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
                </div>
                <!-- Screen Content -->
                <div class="flex justify-center bg-[#18181b] p-4 md:p-6">
                  <img :src="freeModelsImg" class="w-full aspect-[8/5] object-contain rounded-sm" alt="Free Models" loading="lazy" />
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Section 2: Browser -->
        <div class="flex flex-col md:flex-row gap-10 xl:gap-20">
          <div class="relative z-20 w-full md:w-2/5">
            <div class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8">
              <Fieldset>
                <template #legend>
                  <div class="flex items-center gap-2 px-2">
                    <i class="pi pi-globe text-[var(--p-primary-color)] text-2xl" />
                    <span class="font-bold text-xl">{{ t('browser_title') }}</span>
                  </div>
                </template>
                <ul class="m-0 pl-6 text-surface-400 text-lg text-left list-disc flex flex-col gap-3">
                  <li v-for="(item, index) in t('browser_desc', { returnObjects: true })" :key="index" v-html="item"></li>
                </ul>
              </Fieldset>
            </div>
          </div>
          <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('browser_img_title') }}
              </div>
              <!-- Mac-style Window Frame -->
              <div class="rounded-xl overflow-hidden border shadow-2xl" :class="isDark ? 'border-surface-700 bg-surface-900' : 'border-surface-300 bg-surface-100'">
                <!-- Title Bar -->
                <div class="flex items-center gap-2 px-4 py-3 border-b" :class="isDark ? 'bg-surface-800/80 border-surface-700' : 'bg-surface-200/80 border-surface-300'">
                  <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
                </div>
                <!-- Screen Content -->
                <div class="flex justify-center bg-[#18181b] p-4 md:p-6">
                  <img :src="webBrowserImg" class="w-full object-cover rounded-sm" alt="Web Browser" loading="lazy" />
                </div>
              </div>
            </div>

            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('file_browser_img_title') }}
              </div>
              <!-- Mac-style Window Frame -->
              <div class="rounded-xl overflow-hidden border shadow-2xl" :class="isDark ? 'border-surface-700 bg-surface-900' : 'border-surface-300 bg-surface-100'">
                <!-- Title Bar -->
                <div class="flex items-center gap-2 px-4 py-3 border-b" :class="isDark ? 'bg-surface-800/80 border-surface-700' : 'bg-surface-200/80 border-surface-300'">
                  <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
                </div>
                <!-- Screen Content -->
                <div class="flex justify-center bg-[#18181b] p-4 md:p-6">
                  <img :src="fileBrowserImg" class="w-full object-cover rounded-sm" alt="File Browser" loading="lazy" />
                </div>
              </div>
            </div>

            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('file_viewer_img_title') }}
              </div>
              <!-- Mac-style Window Frame -->
              <div class="rounded-xl overflow-hidden border shadow-2xl" :class="isDark ? 'border-surface-700 bg-surface-900' : 'border-surface-300 bg-surface-100'">
                <!-- Title Bar -->
                <div class="flex items-center gap-2 px-4 py-3 border-b" :class="isDark ? 'bg-surface-800/80 border-surface-700' : 'bg-surface-200/80 border-surface-300'">
                  <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
                </div>
                <!-- Screen Content -->
                <div class="flex justify-center bg-[#18181b] p-4 md:p-6">
                  <img :src="fileViewerImg" class="w-full object-cover rounded-sm" alt="File Viewer" loading="lazy" />
                </div>
              </div>
            </div>

            <div class="relative w-full mt-6 group">
              <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
                {{ t('cronjob_list_img_title') }}
              </div>
              <!-- Mac-style Window Frame -->
              <div class="rounded-xl overflow-hidden border shadow-2xl" :class="isDark ? 'border-surface-700 bg-surface-900' : 'border-surface-300 bg-surface-100'">
                <!-- Title Bar -->
                <div class="flex items-center gap-2 px-4 py-3 border-b" :class="isDark ? 'bg-surface-800/80 border-surface-700' : 'bg-surface-200/80 border-surface-300'">
                  <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
                  <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
                </div>
                <!-- Screen Content -->
                <div class="flex justify-center bg-[#18181b] w-full">
                  <Carousel :value="cronjobImages" :numVisible="1" :numScroll="1" circular :autoplayInterval="3000" class="w-full">
                    <template #item="slotProps">
                      <div class="flex justify-center w-full">
                        <img :src="slotProps.data" class="w-full aspect-[8/5] object-contain rounded-sm" alt="Cronjob Screenshot" loading="lazy" />
                      </div>
                    </template>
                  </Carousel>
                </div>
              </div>
            </div>
          </div>
        </div>

        <!-- Section 3: Efficiency -->
        <div class="flex flex-col md:flex-row items-center gap-8 md:gap-12 pt-16">
          <div class="w-full md:w-1/3 flex flex-col gap-6">
            <div class="prose dark:prose-invert max-w-none">
              <Fieldset>
                <template #legend>
                  <div class="flex items-center gap-2 px-2">
                    <i class="pi pi-face-smile text-[var(--p-primary-color)] text-2xl" />
                    <span class="font-bold text-xl">{{ t('efficiency_title') }}</span>
                  </div>
                </template>
                <ul class="m-0 p-0 pl-4 list-disc text-surface-600 dark:text-surface-300 leading-relaxed space-y-2">
                  <li v-for="(item, index) in Array.isArray(t('efficiency_desc', { returnObjects: true })) ? t('efficiency_desc', { returnObjects: true }) : []" :key="index">
                    {{ item }}
                  </li>
                </ul>
              </Fieldset>
            </div>
          </div>

          <div class="relative w-full md:w-1/3 mt-6 md:mt-0 group z-10">
            <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
              {{ t('scheduled_backup_img_title') }}
            </div>
            <div class="w-full">
              <img :src="scheduledBackupImg" class="w-full h-auto border border-surface-200 dark:border-surface-700 shadow-[0_8px_30px_rgb(0,0,0,0.12)] dark:shadow-[0_8px_30px_rgb(0,0,0,0.4)] rounded-sm" alt="Scheduled Backup" loading="lazy" />
            </div>
          </div>

          <div class="relative w-full md:w-1/3 mt-6 md:mt-0 group z-10">
            <div class="absolute -top-3 -right-4 md:-right-8 z-20 bg-yellow-200 text-yellow-900 dark:bg-yellow-600 dark:text-yellow-50 px-3 py-1 shadow-md transform rotate-[8deg] font-bold text-sm opacity-90 group-hover:opacity-100 transition-opacity pointer-events-none">
              {{ t('supporting_im_img_title') }}
            </div>
            <div class="w-full">
              <img :src="supportingImImg" class="w-full h-auto border border-surface-200 dark:border-surface-700 shadow-[0_8px_30px_rgb(0,0,0,0.12)] dark:shadow-[0_8px_30px_rgb(0,0,0,0.4)] rounded-sm" alt="Supported IMs" loading="lazy" />
            </div>
          </div>
        </div>

      </section>

      <!-- Pricing Section -->
      <section id="pricing" class="w-full max-w-7xl mx-auto px-4 py-24 text-center">
        <h2 class="text-4xl font-bold mb-4">{{ t('pricing_title') }}</h2>
        <p class="text-surface-400 mb-2 text-lg" v-html="t('pricing_desc')"></p>
        <p class="text-surface-500 mb-16 text-sm">* {{ t('pricing_desc_footnote') }}</p>

        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 text-left">
          <Card v-for="card in pricingCards" :key="card.id" @click="selectPlan(card.id)"
            :class="[
              '!rounded-[1rem] flex flex-col h-full hover:-translate-y-2 transition-all duration-300 relative overflow-hidden cursor-pointer',
              isDark ? 'bg-surface-800' : 'bg-surface-0',
              highlightPlan === card.id ? 'z-10 !ring-4 !ring-cyan-500 !ring-inset' : ''
            ]"
          >
            <template #title>
              <div v-if="card.tag" class="absolute top-0 right-0 bg-cyan-500 text-surface-900 text-xs font-bold px-3 py-1 rounded-bl-lg uppercase">{{ card.tag }}</div>
              <div class="text-base font-bold" :class="card.highlight ? 'text-[var(--p-primary-color)]' : (isDark ? 'text-surface-300' : 'text-surface-600')">{{ card.name }}</div>
              <div :class="['text-4xl font-extrabold mt-2', isDark ? 'text-white' : 'text-surface-900']">
                {{ card.price }}<span v-if="card.period" :class="['text-lg font-medium ml-1', isDark ? 'text-surface-500' : 'text-surface-400']">{{ card.period }}</span>
              </div>
            </template>
            <template #content>
              <ul :class="['flex flex-col gap-2 mt-4 mb-8 flex-grow text-xs', isDark ? 'text-surface-300' : 'text-surface-700']">
                <li v-for="feat in card.features" :key="feat" class="flex items-start gap-2">
                  <i class="pi pi-check text-[var(--p-primary-color)] mt-0.5 font-bold" />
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

      <!-- Q&A Section -->
      <section id="qa" class="py-20 max-w-5xl mx-auto px-4">
        <h2 class="text-3xl md:text-4xl font-black text-center tracking-tight text-surface-900 dark:text-surface-0 mb-12">{{ t('qa_title') }}</h2>
        <div class="card">
          <Accordion multiple :value="[]">
            <AccordionPanel v-for="(item, index) in Array.isArray(t('qa_items', { returnObjects: true })) ? t('qa_items', { returnObjects: true }) : []" :key="index" :value="index.toString()">
              <AccordionHeader>
                <div class="flex items-start gap-3">
                  <span class="flex items-center justify-center w-7 h-7 rounded-md bg-[var(--p-primary-color)] text-white font-black text-sm flex-shrink-0 mt-0.5 shadow-sm">Q</span>
                  <span class="font-bold text-lg">{{ item.q }}</span>
                </div>
              </AccordionHeader>
              <AccordionContent>
                <div class="flex items-start gap-3">
                  <span class="flex items-center justify-center w-7 h-7 rounded-md bg-orange-600 text-white font-black text-sm flex-shrink-0 mt-0.5 shadow-sm">A</span>
                  <p class="m-0 text-surface-400 dark:text-surface-500 leading-relaxed text-sm font-normal whitespace-pre-wrap flex-1" v-html="item.a"></p>
                </div>
              </AccordionContent>
            </AccordionPanel>
          </Accordion>
        </div>
      </section>

      <!-- Footer -->
      <footer class="w-full py-12 border-t border-surface-800 mt-20 text-center">
        <div class="flex items-center justify-center gap-3">
          <img :src="projectLogo" alt="Logo" class="w-6 h-6 object-contain" />
          <span class="font-bold">{{ t('app_title') }}</span>
        </div>
      </footer>

      <!-- confirmDialog -->
      <Dialog
        v-model:visible="confirmDialog.visible"
        modal
        :header="confirmDialogTitle"
        :style="{ width: '30rem', maxWidth: '90vw' }"
      >
        <div
          class="flex flex-col gap-4"
          style="margin-top: 1rem; margin-bottom: 1.5rem;"
        >
          <span v-if="confirmDialogPrompt" style="word-break: break-word; line-height: 1.6;">
            {{ confirmDialogPrompt }}
          </span>

          <div v-if="confirmDialog.intent === 'cancel'" class="flex items-center gap-2">
            <Checkbox v-model="confirmDialog.checkbox" inputId="check_cancel_immediately" binary :disabled="confirmDialog.checkboxDisabled"/>
            <label for="check_cancel_immediately">{{ $t('cancel_immediately') }}</label>
          </div>

          <Message v-if="confirmDialogNote" size="small" :severity="confirmDialog.checkbox ? 'warn' : 'info'"
            :icon="confirmDialog.checkbox ? 'pi pi-exclamation-triangle' : 'pi pi-info-circle'"
            :pt="{ text: { style: 'line-height: 1; margin: 0;' } }">
            <span class="text-xs"> {{ confirmDialogNote }} </span>
          </Message>

          <div v-if="confirmDialog.intent !== 'cancel'" class="flex flex-col gap-2">
            <template v-if="pricingCardFor(confirmDialog.cardId)?.requiresQuantity">
              <label class="text-sm font-semibold">{{ t('quantity_input_title') }}</label>
              <Select
                v-model="confirmDialog.quantity"
                :options="quantityOptions"
                class="w-24"
              />
            </template>
          </div>

          <p v-if="confirmDialog.error" class="m-0 text-red-500 text-sm">{{ confirmDialog.error }}</p>
        </div>
        <div class="flex" style="gap: 1rem; justify-content: center;">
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
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watchEffect, watch } from 'vue'
import { useTranslation } from 'i18next-vue'
import i18next from 'i18next'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Menu from 'primevue/menu'
import Fieldset from 'primevue/fieldset'
import Chart from 'primevue/chart'
import Carousel from 'primevue/carousel'
import Accordion from 'primevue/accordion'
import AccordionPanel from 'primevue/accordionpanel'
import AccordionHeader from 'primevue/accordionheader'
import AccordionContent from 'primevue/accordioncontent'
import Dialog from 'primevue/dialog'
import Select from 'primevue/select'
import Toast from 'primevue/toast'
import Message from 'primevue/message'
import Checkbox from 'primevue/checkbox'
import { useToast } from 'primevue/usetoast'
import { usePrimeVue } from 'primevue/config'

import projectLogo from '@/assets/highclaws-icon.png'
import landingImg1 from '@/assets/landing-1.png'
import landingImg2 from '@/assets/landing-2.png'
import sandboxConsoleImg from '@/assets/screenshot-sandbox-console.png'
import freeModelsImg from '@/assets/screenshot-free-models.png'
import webBrowserImg from '@/assets/screenshot-web-browser.png'
import fileBrowserImg from '@/assets/screenshot-file-browser.png'
import fileViewerImg from '@/assets/screenshot-file-viewer.png'
import cronjobListImg from '@/assets/screenshot-cronjob-list.png'
import cronjobLogImg from '@/assets/screenshot-cronjob-log.png'
import scheduledBackupImg from '@/assets/picture-scheduled-backup.png'
import supportingImImg from '@/assets/picture-supporting-many-im.png'

const { t } = useTranslation()
const toast = useToast()
const primevue = usePrimeVue()

const LOGIN_URL = '/u/login?next=/'
const CONSOLE_URL = '/console'
const isLayoutDebug = import.meta.env.VITE_UI_LAYOUT_DEBUG === 'true'
const STRIPE_PUBLISHABLE_KEY = import.meta.env.VITE_STRIPE_PUBLISHABLE_KEY
let stripePromise = null

watchEffect(() => {
  const prefix = t('hero_title_prefix') || ''
  const highlight = t('hero_title_highlight') || ''
  const suffix = t('hero_title_suffix') || ''
  if (prefix || highlight || suffix) {
    document.title = 'HighClaws - ' + prefix + highlight + suffix
  }
})

watch(() => i18next.language, () => {
  if (i18next.exists('primevue', { returnObjects: true })) {
    const pvLocale = t('primevue', { returnObjects: true })
    if (pvLocale && typeof pvLocale === 'object') {
      primevue.config.locale = {
        ...primevue.config.locale,
        ...pvLocale,
        aria: {
          ...primevue.config.locale?.aria,
          ...pvLocale.aria
        }
      }
    }
  }
}, { immediate: true })

/* --------------------------------------------------------------------------
 * Media / charts
 * -------------------------------------------------------------------------- */

const cronjobImages = ref([
  cronjobListImg,
  cronjobLogImg
])

const chartData = computed(() => {
  return {
    labels: ['Daytona', 'Dedalus Machines', 'ClawSimple', 'Amazon Quick', 'Clawly', 'MyClaw', 'MiniMax', 'KimiClaw', 'GenSpark', 'MiMo Claw', 'HighClaws'],
    datasets: [
      {
        label: '$',
        data: [72.5, 65.32, 25, 20, 19, 16.6, 16, 15, 9.99, 6, 5.99],
        backgroundColor: [
          '#ea580c', // Competitors
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#ea580c',
          '#0ea5e9'  // HighClaws
        ],
        borderWidth: 0,
        borderRadius: 4
      }
    ]
  }
})

const chartOptions = computed(() => {
  const textColor = isDark.value ? '#ffffff' : '#000000'
  const gridColor = isDark.value ? '#334155' : '#e2e8f0'

  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: false
      },
      tooltip: {
        callbacks: {
          label: (context) => {
            return `$ ${context.parsed.y}`
          }
        }
      }
    },
    scales: {
      y: {
        beginAtZero: true,
        grid: {
          color: gridColor
        },
        ticks: {
          color: textColor
        }
      },
      x: {
        grid: {
          display: false
        },
        ticks: {
          color: textColor
        }
      }
    }
  }
})

const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') },
]

/* --------------------------------------------------------------------------
 * Billing / pricing
 * -------------------------------------------------------------------------- */

const mockPlanRows = [
  { id: 1, price_cents: 0, recurring: false },
  { id: 2, price_cents: 599, recurring: true },
  { id: 3, price_cents: 599, recurring: false },
  { id: 4, price_cents: 6000, recurring: true }
]

const mockSubscription = {
  plan_id: 2,
  intended_plan_id: 2,
  quantity: 1,
  paygate_status: 'active',
  paygate_auto_renew: true
}

const billingPlanIdForCard = isLayoutDebug
  ? (cardId) => ({ 'free-trial': 1, 'standard': 2, 'one-month-trial': 3, 'yearly': 4 }[cardId])
  : (cardId) => Number({
    'free-trial': import.meta.env.VITE_PLAN_ID_FREE_TRIAL,
    'standard': import.meta.env.VITE_PLAN_ID_STANDARD,
    'one-month-trial': import.meta.env.VITE_PLAN_ID_ONE_MONTH_TRIAL,
    'yearly': import.meta.env.VITE_PLAN_ID_YEARLY
  }[cardId])

const quantityOptions = [1, 2, 3]

const billing = ref({
  currentPlan: null,
  planRows: []
})

const fetchBillingPlans = async () => {
  if (isLayoutDebug) {
    billing.value.planRows = mockPlanRows
    return
  }
  try {
    const response = await fetch('/billing/public/plans', {
      headers: {
        "Accept": "application/json"
      }
    })

    if (!response.ok) {
      console.error('Failed to load billing plans', await response.text())
      return
    }

    const data = await response.json()
    billing.value.planRows = Array.isArray(data.plans) ? data.plans : []
  } catch (e) {
    console.error(e)
  }
}

const fetchUserSubscription = async (retries = 0) => {
  if (isLayoutDebug) {
    billing.value.currentPlan = mockSubscription
    return
  }
  try {
    const response = await fetch('/billing/api/v1/subscription', {
      headers: {
        "Accept": "application/json"
      }
    })

    if (response.status === 401 || response.status === 403) {
      // Do not redirect to LOGIN_URL here; this runs onMounted and would block
      // unauthenticated visitors from viewing the public landing page.
      // The actual redirect is deferred until they click a pricing card (handleCardBtnClicked).
      billing.value.currentPlan = null
      return
    }

    if (!response.ok) {
      console.error('Failed to load subscription', await response.text())
      return
    }

    const data = await response.json()
    billing.value.currentPlan = data.subscription
  } catch (e) {
    console.error(e)
  }

  if (retries > 0) {
    await new Promise(resolve => setTimeout(resolve, 1000))
    await fetchUserSubscription(retries - 1)
  }
}

const hasPlanAndIsActive = computed(() => {
  const activeStatuses = ['active', 'trialing', 'past_due']
  return billing.value.currentPlan && activeStatuses.includes(billing.value.currentPlan.paygate_status)
})

const billingPlanRowById = (billingPlanId) => {
  return billing.value.planRows.find((plan) => Number(plan.id) === billingPlanId) || null
}

const pricingCardFor = (cardId) => {
  return pricingCards.value.find((card) => card.id === cardId) || null
}

const loadStripe = () => {
  if (!STRIPE_PUBLISHABLE_KEY) {
    return Promise.reject(new Error('stripe_publishable_key_missing'))
  }

  if (window.Stripe) {
    return Promise.resolve(window.Stripe(STRIPE_PUBLISHABLE_KEY))
  }

  if (!stripePromise) {
    stripePromise = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = 'https://js.stripe.com/v3/'
      script.async = true
      script.onload = () => resolve(window.Stripe(STRIPE_PUBLISHABLE_KEY))
      script.onerror = () => reject(new Error('stripe_js_load_failed'))
      document.head.appendChild(script)
    })
  }

  return stripePromise
}

const confirmStripePayment = async (clientSecret) => {
  const stripe = await loadStripe()
  const currentUrl = new URL(window.location.href)
  currentUrl.searchParams.set('from_stripe', '1')

  const result = await stripe.confirmPayment({
    clientSecret,
    confirmParams: {
      return_url: currentUrl.href
    },
    redirect: 'if_required'
  })

  if (result.error) {
    throw new Error(result.error.message || 'stripe_payment_confirmation_failed')
  }

  return result.paymentIntent?.status || 'processing'
}

const currentBillingPlanId = computed(() => {
  return hasPlanAndIsActive.value
    ? Number(billing.value.currentPlan.intended_plan_id)
    : null
})

const currentBillingPlan = computed(() => {
  return currentBillingPlanId.value
    ? billingPlanRowById(currentBillingPlanId.value)
    : null
})

const currentBillingQuantity = computed(() => {
  return Number(billing.value.currentPlan?.quantity) || 1
})

const hasActivePaidPlan = computed(() => {
  return hasPlanAndIsActive.value && (currentBillingPlan.value?.price_cents || 0) > 0
})

const pricingCards = computed(() => {
  const cards = t('plans:items', { returnObjects: true })
  if (!Array.isArray(cards)) return []
  if (billing.value.planRows.length === 0) return []

  const activePlanId = currentBillingPlanId.value
  const activePlan = currentBillingPlan.value
  const isResumable = (
    hasPlanAndIsActive.value && /* current plan is valid */
    !billing.value.currentPlan.paygate_auto_renew && /* is not auto renew */
    activePlan?.recurring === true /* but it is a recurring plan */
  )

  return cards.map((card) => {
    const cardPlanId = billingPlanIdForCard(card.id)
    const cardPlan = billingPlanRowById(cardPlanId)
    const isCurrent = activePlanId === cardPlanId
    const canChangeRecurringPlan = (
      hasActivePaidPlan.value &&
      activePlan?.recurring === true &&
      billing.value.currentPlan.paygate_auto_renew &&
      cardPlan?.recurring === true
    )
    let disabled = !cardPlan || (
      !isCurrent &&
      hasActivePaidPlan.value &&
      !canChangeRecurringPlan
    )

    const cardIsResumable = isCurrent && isResumable
    let buttonLabel = null
    let severity = null
    if (isSyncingStripe.value) {
      severity = 'secondary'
      buttonLabel = t('reloading')
      disabled = true
    } else if (disabled) {
      buttonLabel = card.buttonLabel
      severity = 'secondary'
    } else if (isCurrent) {
      buttonLabel = cardIsResumable ? t('resume_plan_button') : t('cancel_plan_button')
      severity = cardIsResumable ? 'success' : 'danger'
    } else if (activePlanId !== null) {
      buttonLabel = card.buttonLabel
      severity = 'warn'
    } else {
      buttonLabel = card.buttonLabel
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
      requiresQuantity: (cardPlan?.price_cents || 0) !== 0
    }
  })
})

const confirmDialog = ref({
  visible: false,
  loading: false,
  error: null,
  intent: null,
  cardId: null,
  quantity: 1,
  checkbox: false,
  checkboxDisabled: false
})

const confirmDialogTitle = computed(() => {
  if (confirmDialog.value.intent === 'cancel') return t('cancel_plan_title')
  const card = pricingCardFor(confirmDialog.value.cardId)
  return card ? card.name : t('subscribe_or_pay')
})

const confirmDialogPrompt = computed(() => {
  if (confirmDialog.value.intent === 'cancel') return t('cancel_plan_prompt')
  return null
})

const confirmDialogNote = computed(() => {
  if (confirmDialog.value.intent === 'cancel') {
    if (confirmDialog.value.checkbox) {
      return t('cancel_plan_warn')
    } else {
      return t('cancel_plan_note')
    }
  } else {
    return null
  }
})

const confirmDialogConfirmLabel = computed(() => {
  if (confirmDialog.value.intent === 'cancel') return t('cancel_plan_confirm')
  return t('continue')
})

const handleCardBtnClicked = (cardId) => {
  const card = pricingCardFor(cardId)
  if (card.disabled) return

  if (card.isCurrent && !card.isResumable) {
    confirmDialog.value.error = null
    confirmDialog.value.intent = 'cancel'
    confirmDialog.value.checkbox = card.cardPlan?.recurring === false
    confirmDialog.value.checkboxDisabled = card.cardPlan?.recurring === false
    confirmDialog.value.cardId = cardId
    confirmDialog.value.quantity = 1
    confirmDialog.value.visible = true
    return

  } else {
    if (!card.requiresQuantity) {
      isSyncingStripe.value = true
      checkoutOrChangePlan(
        cardId, 1,
        null, // No need for onError, the toast is shown automatically
        () => { isSyncingStripe.value = false }
      )
      return
    }

    confirmDialog.value.error = null
    confirmDialog.value.intent = hasPlanAndIsActive.value ? 'modify' : 'checkout'
    confirmDialog.value.cardId = cardId
    confirmDialog.value.quantity = hasActivePaidPlan.value ? currentBillingQuantity.value : 1
    confirmDialog.value.visible = true
  }
}

const cancelCurrentSubscription = async () => {
  confirmDialog.value.loading = true
  confirmDialog.value.error = null

  try {
    const response = await fetch('/billing/api/v1/subscription', {
      method: 'DELETE',
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ immediate: confirmDialog.value.checkbox })
    })

    if (response.status === 401 || response.status === 403) {
      window.location.href = LOGIN_URL
      return
    }

    if (!response.ok) {
      const data = await response.json()
      confirmDialog.value.error = typeof data.detail === 'string' ? data.detail : t('error_request_failed')
      return
    }

    confirmDialog.value.visible = false
    toast.add({
      severity: 'success',
      summary: t('success'),
      detail: t('cancel_plan_success'),
      life: 5000
    })
    fetchUserSubscription()
  } catch (e) {
    console.error(e)
    confirmDialog.value.error = t('error_network')
  } finally {
    confirmDialog.value.loading = false
  }
}

const onDialogConfirmClicked = () => {
  if (confirmDialog.value.intent === 'cancel') {
    cancelCurrentSubscription()
  } else {
    const cardId = confirmDialog.value.cardId
    const quantity = confirmDialog.value.quantity
    confirmDialog.value.loading = true
    confirmDialog.value.error = null
    checkoutOrChangePlan(
      cardId, quantity,
      (msg) => confirmDialog.value.error = msg,
      () => confirmDialog.value.loading = false
    )
  }
}

const checkoutOrChangePlan = async (
  cardId,
  quantity,
  onError = null,
  onFinally = null
) => {
  const planId = billingPlanIdForCard(cardId)
  if (!planId) {
    if (onFinally) onFinally()
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('error_config_missing'),
      life: 5000
    })
    return
  }

  const addFromStripeParam = (urlStr) => {
    const url = new URL(urlStr)
    url.searchParams.set('from_stripe', '1')
    return url.href
  }

  const currentUrl = new URL(window.location.href)
  const successUrl = addFromStripeParam(`${currentUrl.origin}/console`)
  const cancelUrl = currentUrl.href

  try {
    const response = await fetch(`/billing/api/v1/plan/${planId}`, {
      method: "POST",
      headers: {
        "Accept": "application/json",
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        success_url: successUrl,
        cancel_url: cancelUrl,
        quantity,
        locale: i18next.resolvedLanguage
      })
    })

    if (response.status === 401 || response.status === 403) {
      window.location.href = LOGIN_URL
      return
    }

    const data = await response.json()
    if (response.ok) {
      if (data.invoice_url) {
        window.location.href = data.invoice_url
      } else if (data.checkout_url) {
        window.location.href = data.checkout_url
      } else if (data.client_secret) {
        try {
          await confirmStripePayment(data.client_secret)
          confirmDialog.value.visible = false
          toast.add({
            severity: 'success',
            summary: t('success'),
            detail: t('plan_change_pending'),
            life: 5000
          })
          fetchUserSubscription(5)
        } catch (e) {
          console.error(e)
          const detail = e.message === 'stripe_publishable_key_missing'
            ? t('error_payment_config_missing')
            : t('error_payment_confirmation_failed')
          if (onError) onError(detail)
          toast.add({
            severity: 'error',
            summary: t('error'),
            detail,
            life: 5000
          })
        }
      } else if (data.status === 'success') {
        confirmDialog.value.visible = false
        toast.add({
          severity: 'success',
          summary: t('success'),
          detail: t('plan_change_success'),
          life: 5000
        })
        fetchUserSubscription(1)
      } else if (data.status === 'pending' || data.status === 'payment_required') {
        confirmDialog.value.visible = false
        toast.add({
          severity: 'info',
          summary: t('success'),
          detail: t('plan_change_pending'),
          life: 5000
        })
        fetchUserSubscription(1)
      }
    } else {
      let detailMsg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data)
      console.error(detailMsg)
      const translatedDetail = t(`billing_error_${detailMsg}`, { defaultValue: t('error_request_failed') })
      if (onError) onError(translatedDetail)
      toast.add({
        severity: 'error',
        summary: t('error'),
        detail: translatedDetail,
        life: 5000
      })
    }
  } catch (e) {
    console.error(e)
    if (onError) onError(t('error_network'))
    toast.add({
      severity: 'error',
      summary: t('error'),
      detail: t('error_network'),
      life: 5000
    })
  } finally {
    if (onFinally) onFinally()
  }
}

/* --------------------------------------------------------------------------
 * Navigation / theme
 * -------------------------------------------------------------------------- */

const isScrolled = ref(false)
const isDark = ref(true)
const isSyncingStripe = ref(false)
const langMenu = ref()
const highlightPlan = ref(null)
const currentSectionKey = ref('hero_title')
const isHoveringStart = ref(false)
let observer = null

const scrollToSection = (id, behavior = 'smooth') => {
  const el = document.getElementById(id)
  const toolbarHeight = document.querySelector('.fixed-toolbar').offsetHeight
  const top = el.getBoundingClientRect().top + window.scrollY - toolbarHeight
  window.scrollTo({ top, behavior })
}

const scrollToFreePlan = () => {
  selectPlan('free-trial')
  scrollToSection('pricing')
}

const selectPlan = (planName) => {
  highlightPlan.value = planName
}

const onLangClick = (event) => {
  langMenu.value.toggle(event)
}

const applyTheme = (dark) => {
  document.documentElement.classList.toggle('p-dark', dark)
}

const toggleTheme = () => {
  isDark.value = !isDark.value
  applyTheme(isDark.value)
  localStorage.setItem('theme', isDark.value ? 'dark' : 'light')
}

const setIsScrolled = () => {
  isScrolled.value = window.scrollY > 50
}

const syncAfterStripeReturn = async () => {
  isSyncingStripe.value = true
  scrollToSection('pricing')

  try {
    await fetchUserSubscription(5)
  } finally {
    isSyncingStripe.value = false
  }
}

onMounted(async () => {
  window.addEventListener('scroll', setIsScrolled)
  fetchBillingPlans()

  const urlParams = new URLSearchParams(window.location.search)
  if (urlParams.has('from_stripe')) {
    syncAfterStripeReturn()

    // Remove the param from the URL so it doesn't trigger again on reload
    const cleanupUrl = new URL(window.location.href)
    cleanupUrl.searchParams.delete('from_stripe')
    window.history.replaceState({}, '', cleanupUrl.href)

  } else {
    fetchUserSubscription()
  }

  // Set up section observer
  observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        if (entry.target.id === 'hero') currentSectionKey.value = 'hero_title'
        else if (entry.target.id === 'features') currentSectionKey.value = 'nav_features'
        else if (entry.target.id === 'qa') currentSectionKey.value = 'nav_qa'
        else if (entry.target.id === 'pricing') currentSectionKey.value = 'nav_pricing'
      }
    })
  }, { rootMargin: '-40% 0px -40% 0px' })

  document.querySelectorAll('section[id]').forEach(sec => observer.observe(sec))

  // Initialize theme
  const savedTheme = localStorage.getItem('theme')
  isDark.value = savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)
  applyTheme(isDark.value)
})

onUnmounted(() => {
  window.removeEventListener('scroll', setIsScrolled)
  if (observer) observer.disconnect()
})
</script>

<style scoped>
.app-container {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.fixed-toolbar {
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  z-index: 1000;
  padding: 1rem 2rem;
  border: none !important;
}

.header-scrolled {
  background: color-mix(in srgb, var(--p-surface-0) 60%, transparent) !important;
  border: none !important;
  box-shadow: 0 10px 15px -3px rgb(0 0 0 / 0.1), 0 4px 6px -4px rgb(0 0 0 / 0.1) !important;
}

.p-dark .header-scrolled {
  background: color-mix(in srgb, var(--p-surface-900) 60%, transparent) !important;
  border: none !important;
}

.header-transparent {
  background: transparent !important;
  border: none !important;
  backdrop-filter: blur(12px);
}

.reflected-section-title {
  color: #ea580c;
  letter-spacing: 0.01em;
  padding: 0 0.08em;
  background: linear-gradient(to top, rgb(234 88 12 / 0.16) 0 42%, transparent 42% 100%);
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}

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
