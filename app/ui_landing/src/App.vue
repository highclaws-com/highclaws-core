<template>
  <div class="app-container">
    <!-- Toolbar -->
    <Toolbar
      :class="[
        'fixed-toolbar backdrop-blur-md transition-all duration-300',
        isPricingRoute || isScrolled ? 'header-scrolled' : 'header-transparent',
      ]"
    >
      <template #start>
        <Button
          v-if="isPricingRoute"
          :label="t('back_to_console')"
          icon="pi pi-arrow-left"
          size="small"
          as="a"
          :href="CONSOLE_URL"
        />
        <div v-else class="title-block flex items-center gap-3">
          <img
            :src="projectLogo"
            :alt="LANDING_NAME"
            class="w-6 h-6 object-contain"
          />
          <div
            v-if="currentSectionKey === 'hero_title'"
            class="flex items-center"
          >
            <span
              v-for="(word, index) in landingNameWords"
              :key="word"
              :class="[
                'text-xl',
                index === 0
                  ? 'text-[var(--p-primary-color)]'
                  : 'font-black ml-0 text-orange-600',
              ]"
              >{{ word }}</span
            >
            <sup
              class="text-[0.65rem] font-bold text-surface-400 ml-1 uppercase tracking-wider"
              >Beta</sup
            >
          </div>
          <span
            v-else
            class="reflected-section-title font-bold text-xl text-orange-600"
            >{{ t(currentSectionKey) }}</span
          >
        </div>
      </template>
      <template #center>
        <div
          v-if="!isPricingRoute"
          class="hidden md:flex items-center gap-8 absolute left-1/2 -translate-x-1/2"
        >
          <a :href="LOGIN_URL" :class="navLinkClass">{{ t("login_register") }}</a>
          <a href="#features" @click.prevent="scrollToSection('features')" :class="navLinkClass">{{ t("nav_features") }}</a>
          <a href="#" @click.prevent="scrollToSection('pricing')" :class="navLinkClass">{{ t("nav_pricing") }}</a>
          <a href="#" @click.prevent="scrollToSection('qa')" :class="navLinkClass">{{ t("nav_qa") }}</a>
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
          <Button
            icon="pi pi-language"
            text
            rounded
            aria-label="Language"
            @click="onLangClick"
          />
          <Menu ref="langMenu" :model="langItems" :popup="true" />
        </div>
      </template>
    </Toolbar>

    <main class="main-content w-full">
      <div v-if="isPricingRoute" class="cloud-band pricing-band pt-20">
        <PricingSection :is-dark="isDark" standalone />
      </div>
      <template v-else>
        <!-- Hero Section -->
        <!-- height: one full screen that scrolls away, while the sky inside stays pinned -->
        <section id="hero" class="h-[100svh]">
          <div class="hero-sky" :style="{ '--hero-scroll': heroScroll }">
            <div ref="heroCloud" class="hero-cloud" aria-hidden="true"></div>
            <svg
              v-for="(puff, index) in puffs"
              :key="puff.left"
              class="hero-puff"
              :style="{
                left: puff.left,
                top: puff.top,
                '--size': puff.size,
                animationDelay: `${index * -7}s`,
              }"
              viewBox="0 0 64 36"
              aria-hidden="true"
            >
              <circle cx="14" cy="22" r="12" />
              <circle cx="32" cy="16" r="16" />
              <circle cx="50" cy="22" r="12" />
            </svg>
            <div class="hero-content">
              <h1 class="hero-title font-extrabold max-w-4xl">
                {{ t("hero_title_prefix")
                }}<span class="hero-title-accent">{{
                  t("hero_title_highlight")
                }}</span
                >{{ t("hero_title_suffix") }}
              </h1>
              <p class="hero-description">
                <span
                  v-for="(line, index) in t('hero_desc', { returnObjects: true })"
                  :key="index"
                  class="block"
                >{{ line }}</span>
              </p>
              <div class="flex flex-col items-center gap-4">
                <div class="flex items-center justify-center gap-4">
                  <Button
                    :label="t('start_free')"
                    size="large"
                    class="text-lg px-8 py-4 shadow-lg"
                    @click="scrollToFreePlan"
                    @mouseenter="isHoveringStart = true"
                    @mouseleave="isHoveringStart = false"
                  />
                  <Button
                    as="a"
                    :href="LOGIN_URL"
                    :label="t('login_register')"
                    severity="secondary"
                    size="large"
                    class="text-lg px-8 py-4 shadow-lg no-underline"
                  />
                </div>
                <p class="text-sm text-[var(--p-text-muted-color)]">
                  {{ t('invite_trial_intro') }}<a
                    href="#pricing"
                    class="text-[var(--p-primary-color)] hover:underline"
                    @click.prevent="pricingSection?.openInviteCodeFlow()"
                  >{{ t('use_invite_code') }}</a>{{ t('invite_trial_more') }}<a
                    href="https://discord.gg/PqVmGkjsqA"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="inline-flex items-baseline gap-1 text-[var(--p-primary-color)] hover:underline"
                    @mouseenter="isHoveringStart = true"
                    @mouseleave="isHoveringStart = false"
                  ><i class="pi pi-discord self-center" aria-hidden="true" /><span>{{ t('discord_trial') }}</span></a>
                </p>
              </div>
            </div>
          </div>
        </section>

        <!-- Cloud band: features, local connection and pricing -->
        <div class="cloud-band">
        <div class="cloud-edge">
          <img
            v-show="!isScrolledOrHoveringStart"
            :src="landingImg1"
            alt="Landing Graphic"
            class="cloud-lobster"
          />
          <img
            v-show="isScrolledOrHoveringStart"
            :src="landingImg2"
            alt="Landing Graphic"
            class="cloud-lobster"
          />
        </div>
        <!-- Sky decorations: pixel clouds and claws down the band's two sides, see skyDecor -->
        <span v-for="(decor, index) in skyDecor" :key="index" v-bind="decor" aria-hidden="true"></span>
        <!-- Interleaving Scroll Sections -->
        <section
          id="features"
          class="w-full max-w-7xl mx-auto px-4 py-12 md:py-20 flex flex-col gap-32"
        >
          <h2 class="section-title pop">{{ t("nav_features") }}</h2>

          <!-- Section 1: Ultimate Cost-Effectiveness -->
          <div class="[--card-fill:var(--p-yellow-300)] flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
            <div class="relative z-20 w-full md:w-2/5">
              <div
                class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8"
              >
                <div class="cloud-card">
                  <h3 class="cloud-card-title">
                    <i class="pi pi-crown" />{{ t("value_title") }}
                  </h3>
                  <ul class="cloud-card-list">
                    <li
                      v-for="(item, index) in t('value_desc', {
                        returnObjects: true,
                      })"
                      :key="index"
                    >
                      {{ item }}
                    </li>
                  </ul>
                </div>
              </div>
            </div>
            <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
              <div class="media-card pop w-full mt-6">
                <div>
                  <div
                    class="media-chart w-full aspect-[8/5] p-4 pt-8 bg-surface-0 dark:bg-surface-800 border border-surface-200 dark:border-surface-700 rounded-xl"
                  >
                    <Chart
                      type="bar"
                      :data="chartData"
                      :options="chartOptions"
                      class="h-full w-full"
                    />
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("cost_comparison_title") }}
                </h3>
              </div>

              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center">
                    <img
                      :src="sandboxConsoleImg"
                      class="w-auto h-auto max-w-full rounded-xl"
                      alt="Sandbox Console"
                      loading="lazy"
                    />
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("sandbox_features_title") }}
                </h3>
              </div>

              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center">
                    <img
                      :src="freeModelsImg"
                      class="w-full max-w-lg h-auto rounded-xl"
                      alt="Free Models"
                      loading="lazy"
                    />
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("free_models_title") }}
                </h3>
              </div>
            </div>
          </div>

          <!-- Section 2: Browser -->
          <div class="[--card-fill:var(--p-orange-400)] flex flex-col md:flex-row gap-10 xl:gap-20">
            <div class="relative z-20 w-full md:w-2/5">
              <div
                class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8"
              >
                <div class="cloud-card">
                  <h3 class="cloud-card-title">
                    <i class="pi pi-globe" />{{ t("browser_title") }}
                  </h3>
                  <ul class="cloud-card-list">
                    <li
                      v-for="(item, index) in t('browser_desc', {
                        returnObjects: true,
                      })"
                      :key="index"
                      v-html="item"
                    ></li>
                  </ul>
                </div>
              </div>
            </div>
            <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center">
                    <img
                      :src="webBrowserImg"
                      class="w-auto h-auto max-w-full rounded-xl"
                      alt="Web Browser"
                      loading="lazy"
                    />
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("browser_img_title") }}
                </h3>
              </div>

              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center">
                    <img
                      :src="fileBrowserImg"
                      class="w-auto h-auto max-w-full rounded-xl"
                      alt="File Browser"
                      loading="lazy"
                    />
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("file_browser_img_title") }}
                </h3>
              </div>

              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center">
                    <img
                      :src="fileViewerImg"
                      class="w-auto h-auto max-w-full rounded-xl"
                      alt="File Viewer"
                      loading="lazy"
                    />
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("file_viewer_img_title") }}
                </h3>
              </div>

              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center w-full">
                    <Carousel
                      :value="cronjobImages"
                      :numVisible="1"
                      :numScroll="1"
                      circular
                      :autoplayInterval="3000"
                      class="w-full"
                    >
                      <template #item="slotProps">
                        <div class="flex items-center justify-center w-full h-full">
                          <img
                            :src="slotProps.data"
                            class="w-auto h-auto max-w-full rounded-xl"
                            alt="Cronjob Screenshot"
                            loading="lazy"
                          />
                        </div>
                      </template>
                    </Carousel>
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("cronjob_list_img_title") }}
                </h3>
              </div>
            </div>
          </div>

          <!-- Section 3: Sandbox Home Page -->
          <div class="[--card-fill:var(--p-emerald-400)] flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
            <div class="relative z-20 w-full md:w-2/5">
              <div
                class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8"
              >
                <div class="cloud-card">
                  <h3 class="cloud-card-title">
                    <i class="pi pi-home" />{{ t("homepage_title") }}
                  </h3>
                  <ul class="cloud-card-list">
                    <li
                      v-for="(item, index) in t('homepage_desc', {
                        returnObjects: true,
                      })"
                      :key="index"
                    >
                      {{ item }}
                    </li>
                  </ul>
                </div>
              </div>
            </div>
            <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
              <div class="media-card pop w-full mt-6">
                <div>
                  <div class="flex justify-center w-full">
                    <Carousel
                      :value="homepageImages"
                      :numVisible="1"
                      :numScroll="1"
                      circular
                      :autoplayInterval="3000"
                      class="w-full"
                    >
                      <template #item="slotProps">
                        <div class="flex items-center justify-center w-full h-full">
                          <img
                            :src="slotProps.data"
                            class="w-auto h-auto max-w-full rounded-xl"
                            alt="Sandbox Home Page"
                            loading="lazy"
                          />
                        </div>
                      </template>
                    </Carousel>
                  </div>
                </div>
                <h3 class="media-card-title">
                  {{ t("homepage_img_title") }}
                </h3>
              </div>
            </div>
          </div>

          <!-- Section 4: Efficiency -->
          <div
            class="[--card-fill:var(--p-fuchsia-300)] flex flex-col md:flex-row items-center gap-8 md:gap-12 pt-16"
          >
            <div class="w-full md:w-1/3 flex flex-col gap-6">
              <div class="prose dark:prose-invert max-w-none">
                <div class="cloud-card">
                  <h3 class="cloud-card-title">
                    <i class="pi pi-face-smile" />{{ t("efficiency_title") }}
                  </h3>
                  <ul class="cloud-card-list">
                    <li
                      v-for="(item, index) in Array.isArray(
                        t('efficiency_desc', { returnObjects: true }),
                      )
                        ? t('efficiency_desc', { returnObjects: true })
                        : []"
                      :key="index"
                    >
                      {{ item }}
                    </li>
                  </ul>
                </div>
              </div>
            </div>

            <div class="cloud-frame pop relative w-full md:w-1/3 mt-6 md:mt-0 z-10">
              <div class="w-full">
                  <img
                    :src="scheduledBackupImg"
                    class="w-full h-auto rounded-xl"
                    alt="Scheduled Backup"
                    loading="lazy"
                  />
              </div>
              <h3 class="media-card-title">
                {{ t("scheduled_backup_img_title") }}
              </h3>
            </div>

            <div class="cloud-frame pop relative w-full md:w-1/3 mt-6 md:mt-0 z-10">
              <div class="w-full">
                  <img
                    :src="supportingImImg"
                    class="w-full h-auto rounded-xl"
                    alt="Supported IMs"
                    loading="lazy"
                  />
              </div>
              <h3 class="media-card-title">
                {{ t("supporting_im_img_title") }}
              </h3>
            </div>
          </div>
        </section>

        <!-- Local Connection Section: a local monitor joined to a cloud by a private tunnel -->
        <section
          id="local-connection"
          class="w-full max-w-6xl mx-auto px-4 py-12 md:py-20"
        >
          <h2 id="connection-title" class="section-title !mb-6">
            {{ t("local_connection_title") }}
          </h2>
          <p class="text-surface-400 mb-16 whitespace-pre-line text-center text-lg">
            {{ t('local_connection_capabilities') }}
          </p>
          <!-- Scene: cloud and monitor. Mobile stacks them top-down;
               desktop lays them out reversed: monitor low on the left, cloud high on the right -->
          <div ref="localScene" class="local-scene">
          <!-- Tunnel: a dashed line from the screen's center to the moving cloud's center, redrawn every frame
               by swayCloud. It comes first, so the cloud and the monitor draw over its ends. -->
          <svg class="local-tunnel-line" aria-hidden="true">
            <line ref="tunnelLine" />
          </svg>
          <!-- The hero puff, outlined: stroked circles underneath, plain fills on top hide the inner overlaps -->
          <svg ref="localCloud" class="local-cloud" viewBox="-2 -2 68 40" aria-hidden="true">
            <g class="local-cloud-outline">
              <circle cx="14" cy="22" r="12" />
              <circle cx="32" cy="16" r="16" />
              <circle cx="50" cy="22" r="12" />
            </g>
            <circle cx="14" cy="22" r="12" />
            <circle cx="32" cy="16" r="16" />
            <circle cx="50" cy="22" r="12" />
          </svg>
          <div class="local-monitor">
            <SelectButton :modelValue="connectionView === 'CLI' ? 'CLI' : 'GUI'" :options="['GUI', 'CLI']"
              :allowEmpty="false" aria-labelledby="connection-title" class="mb-4"
              @update:modelValue="connectionView = $event" />
          <div ref="localScreen" class="local-monitor-screen">
            <div v-if="connectionView !== 'CLI'" class="gui-screen bg-slate-900 text-sm text-white">
              <div class="my-auto flex flex-col gap-5 p-5">
                <div class="gui-downloads grid grid-cols-3 gap-1 font-semibold max-sm:text-xs">
                  <div v-for="platform in guiDownloads" :key="platform.name">
                    <i v-if="platform.icon" :class="['pi', platform.icon, '!text-3xl']" aria-hidden="true" />
                    <span v-else class="text-3xl" aria-hidden="true">🐧</span>
                    <ul :aria-label="platform.name">
                      <li v-for="download in platform.downloads" :key="download.file">
                        <a :href="`${CLI_REPO_URL}/releases/download/latest/${download.file}`">
                          <i class="pi pi-download" aria-hidden="true" />{{ download.label }}
                        </a>
                      </li>
                    </ul>
                  </div>
                </div>
                <template v-if="connectionView === 'GUI-instructions'">
                  <p><strong>Windows:</strong> {{ t('gui_windows') }}</p>
                  <p><strong>macOS:</strong> {{ t('gui_mac') }}
                    <br />
                    <a
                      :href="appleSupportUrl"
                      target="_blank"
                      rel="noopener noreferrer"
                    >{{ t('gui_mac_support') }} ↗</a>
                  </p>
                </template>
                <template v-else>
                  <p class="whitespace-pre-line text-center text-xs leading-5 text-slate-300">
                    <TranslationComponent :translation="t('gui_provenance')">
                      <template #warning>
                        <i class="pi pi-exclamation-triangle inline! align-middle text-amber-300" aria-hidden="true" />
                      </template>
                      <template #source><a :href="CLI_REPO_URL">{{ t('gui_open_source') }}</a></template>
                      <template #workflow><a :href="`${CLI_REPO_URL}/actions/workflows/build-deploy-binaries.yml`">GitHub Actions</a></template>
                    </TranslationComponent>
                  </p>
                  <Button
                    :label="t('gui_show_instructions')"
                    icon="pi pi-eye"
                    size="small"
                    class="self-center"
                    @click="connectionView = 'GUI-instructions'"
                  />
                </template>
              </div>
            </div>
            <!-- Terminal Content -->
            <div v-else class="bg-[var(--p-zinc-900)] font-mono text-sm">
              <div class="my-auto flex flex-col gap-4 p-5">
                <p class="m-0 text-slate-300">
                  {{ t("agent_prompt_instruction") }}
                </p>
                <code class="flex gap-2 text-green-400 break-all">
                  <span class="text-slate-500 select-none">&gt;</span>
                  <a
                    :href="CLI_REPO_URL"
                    target="_blank"
                    rel="noopener noreferrer"
                    class="hover:underline"
                    >{{ CLI_REPO_URL }}</a
                  >
                </code>
                <Button
                  :label="
                    isAgentPromptCopied
                      ? t('agent_prompt_copied')
                      : t('agent_prompt_copy')
                  "
                  :icon="isAgentPromptCopied ? 'pi pi-check' : 'pi pi-copy'"
                  size="small"
                  class="self-center"
                  @click="copyAgentPrompt"
                />
              </div>
            </div>
          </div>
            <div class="local-monitor-neck"></div>
            <div class="local-monitor-base"></div>
          </div>
          <!-- Lock and closed eye, positioned along the tunnel by swayCloud -->
          <span ref="tunnelBadge" class="local-tunnel-badge" aria-hidden="true">
            <i class="pi pi-lock" /><i class="pi pi-eye-slash" />
          </span>
          </div>
        </section>

        <!-- Pricing Section -->
        <PricingSection ref="pricingSection" :is-dark="isDark" />

        </div>

        <!-- Cloud band: Q&A and footer -->
        <div class="cloud-band">
        <div class="cloud-edge"></div>
        <!-- Q&A Section -->
        <section id="qa" class="py-12 md:py-20 max-w-5xl mx-auto px-4">
          <h2 class="section-title !mb-12">
            {{ t("qa_title") }}
          </h2>
          <div class="card">
            <Accordion multiple :value="[]">
              <AccordionPanel
                v-for="(item, index) in Array.isArray(
                  t('qa_items', { returnObjects: true }),
                )
                  ? t('qa_items', { returnObjects: true })
                  : []"
                :key="index"
                :value="index.toString()"
              >
                <AccordionHeader>
                  <div class="flex items-start gap-3">
                    <span
                    :class="[
                      'flex items-center justify-center w-7 h-7 rounded-md',
                      'bg-[var(--p-primary-color)] text-white font-black text-sm',
                      'flex-shrink-0 mt-0.5 shadow-sm',
                    ]"
                      >Q</span
                    >
                    <span class="font-bold text-lg">{{ item.q }}</span>
                  </div>
                </AccordionHeader>
                <AccordionContent>
                  <div class="flex items-start gap-3">
                    <span
                    :class="[
                      'flex items-center justify-center w-7 h-7 rounded-md',
                      'bg-orange-600 text-white font-black text-sm',
                      'flex-shrink-0 mt-0.5 shadow-sm',
                    ]"
                      >A</span
                    >
                    <p
                    :class="[
                      'm-0 text-surface-400 dark:text-surface-500',
                      'leading-relaxed text-sm font-normal',
                      'whitespace-pre-wrap flex-1',
                    ]"
                      v-html="item.a"
                    ></p>
                  </div>
                </AccordionContent>
              </AccordionPanel>
            </Accordion>
          </div>
        </section>

        <!-- Footer -->
        <footer
          id="site-footer"
          :class="['site-footer mt-20 w-full', { 'site-footer-hills': !use3DFooter }]"
        >
          <BeachScene v-if="use3DFooter" :is-dark="isDark" @fail="use3DFooter = false" />
          <img
            v-if="use3DFooter && !isDark"
            :src="clawImg"
            alt=""
            class="beach-claw"
            aria-hidden="true"
          />
          <div
            class="relative mx-auto flex max-w-6xl flex-col gap-3 px-6 py-3 sm:px-8 md:flex-row md:items-center md:justify-between"
          >
            <div class="flex items-center gap-3">
              <img
                :src="projectLogo"
                :alt="LANDING_NAME"
                class="h-6 w-6 object-contain"
              />
              <div>
                <div
                  class="site-footer-brand text-[11px] leading-tight"
                >
                  {{ LANDING_NAME }} © {{ currentYear }}
                </div>
                <div
                  class="site-footer-copy text-[11px] leading-tight"
                >
                  Every sandbox believes it is the real world. 🪐👁️
                </div>
              </div>
            </div>

            <nav
              class="flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px]"
              :aria-label="t('legal_links')"
            >
              <a
                :href="LEGAL_TERMS_URL"
                target="_blank"
                rel="noopener noreferrer"
                class="site-footer-link inline-flex items-center gap-1.5 hover:underline"
              >
                {{ t("terms_of_service") }}
                <i
                  class="pi pi-arrow-up-right text-[0.55rem]"
                  aria-hidden="true"
                ></i>
              </a>
              <a
                :href="LEGAL_PRIVACY_URL"
                target="_blank"
                rel="noopener noreferrer"
                class="site-footer-link inline-flex items-center gap-1.5 hover:underline"
              >
                {{ t("privacy_policy") }}
                <i
                  class="pi pi-arrow-up-right text-[0.55rem]"
                  aria-hidden="true"
                ></i>
              </a>
              <button
                type="button"
                data-cc="show-preferencesModal"
                class="site-footer-link inline-flex items-center gap-1.5 hover:underline"
              >
                {{ t("cookie_settings") }}
              </button>
            </nav>
          </div>
        </footer>
        </div>
      </template>
    </main>
  </div>
</template>

<script setup>
import {
  computed,
  defineAsyncComponent,
  onMounted,
  onUnmounted,
  ref,
  watch,
} from "vue";
import { TranslationComponent, useTranslation } from "i18next-vue";
import i18next from "i18next";
import Toolbar from "primevue/toolbar";
import Button from "primevue/button";
import SelectButton from "primevue/selectbutton";
import Menu from "primevue/menu";
import Chart from "primevue/chart";
import Carousel from "primevue/carousel";
import Accordion from "primevue/accordion";
import AccordionPanel from "primevue/accordionpanel";
import AccordionHeader from "primevue/accordionheader";
import AccordionContent from "primevue/accordioncontent";
import { usePrimeVue } from "primevue/config";
import PricingSection from "./components/PricingSection.vue";
// Its own chunk, and three.js inside loads only once the footer is near the viewport
const BeachScene = defineAsyncComponent(
  () => import("./components/BeachScene.vue"),
);

import projectLogo from "@/assets/highclaws-icon.png";
import landingImg1 from "@/assets/landing-1-resized.png";
import landingImg2 from "@/assets/landing-2-resized.png";
import sandboxConsoleImg from "@/assets/screenshot-sandbox-console.png";
import freeModelsImg from "@/assets/screenshot-free-models.png";
import webBrowserImg from "@/assets/screenshot-web-browser.png";
import fileBrowserImg from "@/assets/screenshot-file-browser.png";
import fileViewerImg from "@/assets/screenshot-file-viewer.png";
import cronjobListImg from "@/assets/screenshot-cronjob-list.png";
import cronjobLogImg from "@/assets/screenshot-cronjob-log.png";
import homepageRoomImg from "@/assets/screenshot-homepage1.png";
import homepagePortalImg from "@/assets/screenshot-homepage2.png";
import homepageAgentsImg from "@/assets/screenshot-homepage3.png";
import homepageAgentConfigImg from "@/assets/screenshot-homepage4.png";
import scheduledBackupImg from "@/assets/picture-scheduled-backup.jpg";
import supportingImImg from "@/assets/picture-supporting-many-im.jpg";
import clawImg from "@/assets/claw-in-sandbox-tiny.png";

const { t, i18next: reactiveI18next } = useTranslation();

const appleSupportUrl = computed(() => {
  const locale = reactiveI18next.resolvedLanguage.toLowerCase();
  return `https://support.apple.com/${locale}/102445#openanyway`;
});
const primevue = usePrimeVue();
const currentYear = new Date().getFullYear();
const LANDING_NAME = String(import.meta.env.VITE_LANDING_NAME || "").trim();
const landingNameWords = computed(() =>
  LANDING_NAME.split(/(?=[A-Z])/).filter(Boolean),
);

const CONSOLE_URL = "/console";
const LOGIN_URL = `/u/login?next=${encodeURIComponent(CONSOLE_URL)}`;
const CLI_REPO_URL = import.meta.env.VITE_CLI_REPO_URL;
const guiDownloads = [
  {
    name: 'Windows',
    icon: 'pi-microsoft',
    downloads: [
      { label: 'Windows (x64)', file: 'hc-win.zip' },
    ],
  },
  {
    name: 'macOS',
    icon: 'pi-apple',
    downloads: [
      { label: 'Apple silicon', file: 'hc-mac-arm64.zip' },
      { label: 'Intel (x64)', file: 'hc-mac-x64.zip' },
    ],
  },
  {
    name: 'Linux',
    downloads: [
      { label: 'Linux x64', file: 'hc-linux-x64.tar.gz' },
      { label: 'Linux arm64', file: 'hc-linux-arm64.tar.gz' },
    ],
  },
];
const connectionView = ref('GUI');
const LEGAL_BASE_URL = `${(import.meta.env.VITE_LEGAL_BASE_URL || "/").replace(/\/+$/, "")}/`;
const LEGAL_TERMS_URL = `${LEGAL_BASE_URL}terms/`;
const LEGAL_PRIVACY_URL = `${LEGAL_BASE_URL}privacy/`;
const normalizedPath = window.location.pathname.replace(/\/+$/, "");
const isPricingRoute = normalizedPath === "/pricing";

watch(
  () => i18next.language,
  () => {
    if (i18next.exists("primevue", { returnObjects: true })) {
      const pvLocale = t("primevue", { returnObjects: true });
      if (pvLocale && typeof pvLocale === "object") {
        primevue.config.locale = {
          ...primevue.config.locale,
          ...pvLocale,
          aria: {
            ...primevue.config.locale?.aria,
            ...pvLocale.aria,
          },
        };
      }
    }
  },
  { immediate: true },
);

/* --------------------------------------------------------------------------
 * Media / charts
 * -------------------------------------------------------------------------- */

const cronjobImages = ref([cronjobListImg, cronjobLogImg]);
const homepageImages = ref([
  homepageRoomImg,
  homepagePortalImg,
  homepageAgentsImg,
  homepageAgentConfigImg,
]);

const chartData = computed(() => {
  return {
    labels: [
      "E2B Cloud",
      "Daytona",
      "Dedalus Machines",
      "Clawly",
      "Kimi Claw",
      "Grok Bot",
      "MyClaw",
      "ClawSimple",
      "MaxClaw",
      "ChatGPT Work",
      "Hermes Cloud",
      "Meta Muse",
      "HighClaws",
    ],
    datasets: [
      {
        label: "$",
        data: [
          119.23,
          72.5,
          65.32,
          39,
          31,
          30,
          29,
          25,
          25,
          20,
          20,
          20,
          11.99,
        ],
        backgroundColor: [
          "#ea580c", // Competitors
          "#ea580c",
          "#ea580c",
          "#ea580c",
          "#ea580c",
          "#ea580c", // Grok Bot
          "#ea580c",
          "#ea580c",
          "#ea580c",
          "#ea580c",
          "#ea580c",
          "#ea580c",
          "#0ea5e9", // HighClaws
        ],
        borderWidth: 0,
        borderRadius: 4,
      },
    ],
  };
});

const chartOptions = computed(() => {
  const textColor = isDark.value ? "#ffffff" : "#000000";
  const gridColor = isDark.value ? "#334155" : "#e2e8f0";

  return {
    responsive: true,
    maintainAspectRatio: false,
    plugins: {
      legend: {
        display: false,
      },
      title: {
        display: true,
        text: t("cost_comparison_chart_title", { returnObjects: true }),
        color: textColor,
      },
      tooltip: {
        callbacks: {
          label: (context) => {
            return `$ ${context.parsed.y}`;
          },
        },
      },
    },
    scales: {
      y: {
        beginAtZero: true,
        grid: {
          color: gridColor,
        },
        ticks: {
          color: textColor,
        },
      },
      x: {
        grid: {
          display: false,
        },
        ticks: {
          color: textColor,
        },
      },
    },
  };
});

const langItems = [
  { label: "English", command: () => i18next.changeLanguage("en-US") },
  { label: "Deutsch", command: () => i18next.changeLanguage("de-DE") },
  { label: "Français", command: () => i18next.changeLanguage("fr-FR") },
  { label: "简体中文", command: () => i18next.changeLanguage("zh-CN") },
  { label: "繁體中文", command: () => i18next.changeLanguage("zh-TW") },
  { label: "日本語", command: () => i18next.changeLanguage("ja-JP") },
  { label: "한국어", command: () => i18next.changeLanguage("ko-KR") },
  { label: "Español", command: () => i18next.changeLanguage("es-ES") },
  { label: "Português", command: () => i18next.changeLanguage("pt-BR") },
];

/* --------------------------------------------------------------------------
 * Navigation / theme
 * -------------------------------------------------------------------------- */

const isScrolled = ref(false);
// How far the hero has scrolled away: 0 at the page top, 1 after one full screen
const heroScroll = ref(0);
// Small sky clouds: randomized positions and sizes within five areas of the pinned sky.
const puffs = [
  { left: 7, top: 24 },
  { left: 32, top: 13 },
  { left: 78, top: 31 },
  { left: 13, top: 67 },
  { left: 84, top: 76 },
].map((puff) => ({
  left: `${puff.left + Math.random() * 8}%`,
  top: `${puff.top + Math.random() * 8}%`,
  size: `${2 + Math.random() * 2}rem`,
}));
// Sky decorations: eight clouds and eight claws down the first cloud band, near its left and right
// edge by turns, two clouds then two claws, each at a random height within its own sixteenth.
// --size is a cloud's width, a claw being 0.6 times as wide; --tilt only turns claws.
const skyDecor = Array.from({ length: 16 }, (_, index) => ({
  class: index % 4 < 2 ? "sky-cloud" : "sky-claw",
  style: {
    left: index % 2 ? "96%" : "4%",
    top: `${2 + (index + Math.random()) * 6}%`,
    "--size": `${4 + Math.random() * 2}rem`,
    "--tilt": `${Math.random() * 36 - 18}deg`,
  },
}));
const isDark = ref(true);
// Footer shows the three.js beach; falls back to the CSS hills without WebGL
const use3DFooter = ref(true);
const langMenu = ref();
const pricingSection = ref(null);
const currentSectionKey = ref("hero_title");
const isHoveringStart = ref(false);
const isAgentPromptCopied = ref(false);
let observer = null;
let popObserver = null;
let mediaResizeObserver = null;
let mediaCards = [];
let agentPromptCopiedTimeout = null;

const isScrolledOrHoveringStart = computed(
  () => isScrolled.value || isHoveringStart.value,
);

let scrollTimeout = null;

const scrollToSection = (id, behavior = "smooth") => {
  const el = document.getElementById(id);
  if (!el) return;

  if (scrollTimeout) clearTimeout(scrollTimeout);

  const doScroll = (startTime = Date.now(), lastTargetScrollY = null) => {
    if (Date.now() - startTime > 5000) return;

    const toolbarHeight =
      document.querySelector(".fixed-toolbar")?.offsetHeight || 0;

    // Calculate the absolute document Y coordinate we want to scroll to
    const newTargetScrollY =
      el.getBoundingClientRect().top + window.scrollY - toolbarHeight;

    // If it's the first run, or if lazy-loaded images shifted the target's absolute position
    if (lastTargetScrollY === null || Math.abs(newTargetScrollY - lastTargetScrollY) > 1) {
      window.scrollTo({ top: newTargetScrollY, behavior });
      lastTargetScrollY = newTargetScrollY;
    }

    scrollTimeout = setTimeout(() => doScroll(startTime, lastTargetScrollY), 100);
  };

  doScroll();
};

const scrollToFreePlan = () => {
  pricingSection.value?.selectPlan("free_trial");
  scrollToSection("pricing");
};

const copyAgentPrompt = async () => {
  try {
    await navigator.clipboard.writeText(CLI_REPO_URL);
  } catch {
    return;
  }

  isAgentPromptCopied.value = true;
  if (agentPromptCopiedTimeout) clearTimeout(agentPromptCopiedTimeout);
  agentPromptCopiedTimeout = setTimeout(() => {
    isAgentPromptCopied.value = false;
  }, 2000);
};

const onLangClick = (event) => {
  langMenu.value.toggle(event);
};

const applyTheme = (dark) => {
  document.documentElement.classList.toggle("p-dark", dark);
  document.documentElement.classList.toggle("cc--darkmode", dark);
};

const toggleTheme = () => {
  isDark.value = !isDark.value;
  applyTheme(isDark.value);
  localStorage.setItem("theme", isDark.value ? "dark" : "light");
};

const navLinkClass = computed(() => [
  'transition-colors font-medium whitespace-nowrap hover:text-[var(--p-primary-color)]',
  isDark.value ? 'text-white' : 'text-surface-900',
])

// Hero cloud motion: an idle sway, plus an offset that eases toward the mouse.
// The local connection cloud copies the same motion at a quarter of the distance, so it stays near the tunnel end.
// mouse: where the mouse is on the screen, from -0.5 (left or top edge) to 0.5 (right or bottom edge)
const heroCloud = ref(null);
const localCloud = ref(null);
const localScene = ref(null);
const localScreen = ref(null);
const tunnelLine = ref(null);
const tunnelBadge = ref(null);

// Tunnel: join the screen's center to the moving cloud's center, in scene coordinates,
// and keep the badge on the line as the cloud moves
const drawTunnel = () => {
  const scene = localScene.value.getBoundingClientRect();
  const screen = localScreen.value.getBoundingClientRect();
  const cloud = localCloud.value.getBoundingClientRect();
  const x1 = screen.left + screen.width / 2 - scene.left;
  const y1 = screen.top + screen.height / 2 - scene.top;
  const x2 = cloud.left + cloud.width / 2 - scene.left;
  const y2 = cloud.top + cloud.height / 2 - scene.top;
  const line = tunnelLine.value;
  line.setAttribute("x1", x1);
  line.setAttribute("y1", y1);
  line.setAttribute("x2", x2);
  line.setAttribute("y2", y2);
  let badgeFraction = 0.58;
  if (window.matchMedia('(max-width: 767px)').matches) {
    const monitor = localScreen.value.parentElement.getBoundingClientRect();
    const badgeY = (cloud.bottom + monitor.top) / 2 - scene.top;
    badgeFraction = (badgeY - y1) / (y2 - y1);
  }
  tunnelBadge.value.style.left = `${x1 + (x2 - x1) * badgeFraction}px`;
  tunnelBadge.value.style.top = `${y1 + (y2 - y1) * badgeFraction}px`;
};
const mouse = { x: 0, y: 0 };
const cloudOffset = { x: 0, y: 0 };
let swayTime = 0;
let swayFrame = null;

const followMouse = (event) => {
  mouse.x = event.clientX / window.innerWidth - 0.5;
  mouse.y = event.clientY / window.innerHeight - 0.5;
};

const swayCloud = () => {
  swayTime += 0.015;
  cloudOffset.x += (mouse.x * 320 - cloudOffset.x) * 0.06;
  cloudOffset.y += (mouse.y * 200 - cloudOffset.y) * 0.06;
  const x = Math.sin(swayTime * 1.3) * 45 + cloudOffset.x;
  const y =
    Math.cos(swayTime * 0.9) * 27 + cloudOffset.y - heroScroll.value * 160;
  const rotate = Math.sin(swayTime * 0.7) * 3;
  const scale = 1 + Math.sin(swayTime * 0.5) * 0.03 + heroScroll.value * 0.4;
  heroCloud.value.style.transform =
    `translate(${x}px, ${y}px) rotate(${rotate}deg) scale(${scale})`;
  const localX = Math.sin(swayTime * 1.3) * 45 + cloudOffset.x;
  const localY = Math.cos(swayTime * 0.9) * 27 + cloudOffset.y;
  localCloud.value.style.transform =
    `translate(${localX / 4}px, ${localY / 4}px) rotate(${rotate}deg)`;
  drawTunnel();
  swayFrame = requestAnimationFrame(swayCloud);
};

const updateMediaTitles = () => {
  mediaCards.forEach((card) => {
    const next = card.nextElementSibling;
    const covered = next?.classList.contains("media-card") &&
      next.getBoundingClientRect().top < card.getBoundingClientRect().bottom;
    card.classList.toggle("media-covered", Boolean(covered));
  });
};

const onScroll = () => {
  isScrolled.value = window.scrollY > 50;
  heroScroll.value = Math.min(window.scrollY / window.innerHeight, 1);
  updateMediaTitles();
};

onMounted(() => {
  window.addEventListener("scroll", onScroll);

  // Set up section observer
  observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          if (entry.target.id === "hero")
            currentSectionKey.value = "hero_title";
          else if (entry.target.id === "features")
            currentSectionKey.value = "nav_features";
          else if (entry.target.id === "local-connection")
            currentSectionKey.value = "local_connection_title";
          else if (entry.target.id === "qa") currentSectionKey.value = "nav_qa";
          else if (entry.target.id === "pricing")
            currentSectionKey.value = "nav_pricing";
        }
      });
    },
    { rootMargin: "-40% 0px -40% 0px" },
  );

  document
    .querySelectorAll("section[id]")
    .forEach((sec) => observer.observe(sec));

  // Pop-in: elements marked .pop spring into place the first time they scroll into view
  popObserver = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("pop-in");
          popObserver.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.2 },
  );
  document.querySelectorAll(".pop").forEach((el) => popObserver.observe(el));

  mediaCards = [...document.querySelectorAll(".media-card")];
  mediaResizeObserver = new ResizeObserver(updateMediaTitles);
  mediaCards.forEach((card) => {
    mediaResizeObserver.observe(card);
    card.addEventListener("transitionend", updateMediaTitles);
  });
  window.addEventListener("resize", updateMediaTitles);
  updateMediaTitles();

  if (!isPricingRoute) {
    window.addEventListener("mousemove", followMouse);
    swayCloud();
  }

  // Initialize theme
  const savedTheme = localStorage.getItem("theme");
  isDark.value =
    savedTheme === "dark" ||
    (!savedTheme && window.matchMedia("(prefers-color-scheme: dark)").matches);
  applyTheme(isDark.value);
});

onUnmounted(() => {
  window.removeEventListener("scroll", onScroll);
  if (observer) observer.disconnect();
  popObserver.disconnect();
  mediaResizeObserver.disconnect();
  mediaCards.forEach((card) => {
    card.removeEventListener("transitionend", updateMediaTitles);
  });
  window.removeEventListener("resize", updateMediaTitles);
  window.removeEventListener("mousemove", followMouse);
  cancelAnimationFrame(swayFrame);
  if (agentPromptCopiedTimeout) clearTimeout(agentPromptCopiedTimeout);
});
</script>

<style scoped>
.app-container {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.hero-title {
  margin: 0;
  font-size: clamp(2.75rem, 6.5vw, 5.25rem);
  line-height: 1.15;
  letter-spacing: -0.035em;
  text-wrap: balance;
}

.hero-title-accent {
  color: var(--hero-accent);
  padding: 0 0.06em;
  background: linear-gradient(
    to top,
    color-mix(in srgb, var(--hero-accent) 30%, transparent) 0 24%,
    transparent 24% 100%
  );
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}

/* Cloud band sizes: every scallop measure is a multiple of --cloud-unit.
   The sky and cloud colors (--landing-*) are global, in style.css */
.main-content {
  /* Swaying decorations (the local cloud follows the mouse) must not widen the page.
     clip, unlike hidden, makes no scroll container, so the fixed sky is unaffected */
  overflow-x: clip;
  --cloud-unit: 0.6rem;
  /* Dots of the sky decorations: white by day, paler at night like the hero puffs */
  --decor-dot: color-mix(in srgb, var(--p-surface-0) 60%, transparent);
}

@media (min-width: 768px) {
  .main-content {
    --cloud-unit: 1rem;
  }
}

.p-dark .main-content {
  --decor-dot: color-mix(in srgb, var(--p-surface-0) 22%, transparent);
}

/* Pinned sky: stays behind the page while the cloud bands scroll up over it */
.hero-sky {
  --p-text-muted-color: var(--p-sky-950);
  --p-primary-color: var(--p-cyan-900);
  --hero-accent: var(--p-orange-600);
  position: fixed;
  top: 0;
  left: 0;
  width: 100%;
  height: 100svh;
  overflow: hidden;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  padding: 6rem 1rem calc(var(--cloud-unit) * 7 + 2rem);
  background: linear-gradient(var(--p-sky-400), var(--p-sky-300));
}

.p-dark .hero-sky {
  --p-text-muted-color: var(--p-sky-100);
  --p-primary-color: var(--p-cyan-300);
  --hero-accent: var(--p-orange-400);
  background: none;
}

/* Hero text shrinks and fades into the sky as the page scrolls */
.hero-content {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 2rem;
  opacity: calc(1 - var(--hero-scroll) * 1.5);
  transform: translateY(calc(var(--hero-scroll) * -6rem))
    scale(calc(1 - var(--hero-scroll) * 0.15));
}

/* Small sky clouds drift slowly sideways; scrolling down moves them up at different depths. */
.hero-puff {
  position: absolute;
  width: var(--size);
  fill: var(--p-surface-0);
  transform: translateY(calc(var(--hero-scroll) * var(--size) * -3));
  animation: puff-drift 30s ease-in-out infinite alternate;
}

@keyframes puff-drift {
  to {
    translate: 1.5rem 0;
  }
}

.p-dark .hero-puff {
  opacity: 0.25;
}

/* Big pastel cloud behind the hero text: rises in on load,
   then sways on its own and follows the mouse (transform set by swayCloud) */
.hero-cloud {
  position: absolute;
  inset-inline: max(8%, calc(50% - 26rem));
  top: 10%;
  height: 42%;
  pointer-events: none;
  filter: blur(1rem);
  background:
    radial-gradient(
      ellipse 30% 34% at 50% 58%,
      var(--p-surface-0) 85%,
      transparent
    ),
    radial-gradient(
      ellipse 22% 28% at 28% 66%,
      var(--p-surface-0) 85%,
      transparent
    ),
    radial-gradient(
      ellipse 22% 26% at 72% 64%,
      var(--p-surface-0) 85%,
      transparent
    );
  animation: hero-cloud-rise 3s cubic-bezier(0.2, 0.8, 0.2, 1) backwards;
}

@keyframes hero-cloud-rise {
  from {
    translate: 0 40%;
  }
}

.p-dark .hero-cloud {
  opacity: 0.45;
}

/* Cloud band: an opaque page section whose scalloped top edge covers whatever is above it.
   Its top is cloud colored and fades into the sky; --sky-end is the sky color at its bottom */
.cloud-band {
  --sky-end: var(--landing-sky-fill);
  position: relative;
  z-index: 1;
  /* Pixel dots: a 3px checker over the sky */
  --dots: repeating-conic-gradient(
      color-mix(in srgb, var(--landing-cloud-fill) 25%, transparent) 0 25%,
      transparent 0 50%
    )
    0 0 / 6px 6px;
  background: var(--dots), linear-gradient(
    to bottom,
    var(--landing-cloud-fill),
    var(--landing-sky-fill) 5rem,
    var(--sky-end)
  );
}

/* /pricing has no cloud edge: dots only, over the body's sky */
.pricing-band {
  background: var(--dots);
}

/* The first band leaves room for the next band's cloud edge, which rises over its bottom */
#hero + .cloud-band {
  padding-bottom: calc(var(--cloud-unit) * 5);
}

/* The last band's sky pales toward the beach */
.cloud-band + .cloud-band {
  --sky-end: var(--landing-sky-low);
}

/* The last band, from the FAQ down, is plain sky: no dots */
.cloud-band + .cloud-band {
  background: linear-gradient(
    to bottom,
    var(--landing-cloud-fill),
    var(--landing-sky-fill) 5rem,
    var(--sky-end)
  );
}

/* Sky decorations: small clouds and claws down the two sides of the first band (skyDecor).
   Each is centered on its left and top, behind the content, which covers it where the screen has no side room.
   Both are drawn by the sky's own pixel dots, brighter inside the shape, so they read as one motif */
.sky-cloud,
.sky-claw {
  position: absolute;
  z-index: -1;
  translate: -50% -50%;
  background: repeating-conic-gradient(var(--decor-dot) 0 25%, transparent 0 50%) 0 0 / 6px 6px;
}

/* Cloud: the hero's small cloud; --size is its width */
.sky-cloud {
  width: var(--size);
  aspect-ratio: 64 / 36;
  mask: url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 36'><circle cx='14' cy='22' r='12'/><circle cx='32' cy='16' r='16'/><circle cx='50' cy='22' r='12'/></svg>")
    center / contain no-repeat;
}

/* Claw: the logo claw (highclaws.svg) on its 19×24 grid, 0.6 times as wide as a cloud of the same --size,
   tilted by --tilt */
.sky-claw {
  width: calc(var(--size) * 0.6);
  aspect-ratio: 19 / 24;
  rotate: var(--tilt);
  mask: url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 19 24' shape-rendering='crispEdges'><path d='M10 0h2v1H10zM4 1h1v1H4zM10 1h4v1H10zM3 2h2v1H3zM11 2h4v1H11zM2 3h3v1H2zM11 3h5v1H11zM1 4h4v1H1zM12 4h4v1H12zM1 5h5v1H1zM11 5h6v1H11zM1 6h5v1H1zM12 6h6v1H12zM0 7h7v1H0zM12 7h6v1H12zM0 8h7v1H0zM12 8h6v1H12zM0 9h7v1H0zM12 9h6v1H12zM0 10h8v1H0zM12 10h7v1H12zM0 11h8v1H0zM12 11h7v1H12zM0 12h9v1H0zM12 12h6v1H12zM0 13h10v1H0zM12 13h6v1H12zM0 14h12v1H0zM15 14h3v1H15zM0 15h14v1H0zM0 16h19v1H0zM1 17h18v1H1zM1 18h18v1H1zM1 19h18v1H1zM2 20h17v1H2zM2 21h17v1H2zM3 22h16v1H3zM6 23h10v1H6z'/></svg>")
    center / contain no-repeat;
}

/* Footer beach: a three.js scene (BeachScene.vue) fills the footer and rises above it */
.site-footer {
  position: relative;
  /* Room for the 88px lobster above the footer content */
  padding-top: 6rem;
}

/* Fallback without WebGL: green ground with two pixel hills rising above it,
   soft greens mixed into the sky */
.site-footer-hills {
  --hill-back: color-mix(in srgb, var(--p-green-400) 45%, var(--landing-sky-fill));
  --hill-front: color-mix(in srgb, var(--p-green-300) 60%, var(--landing-sky-fill));
  padding-top: 0;
  background: var(--hill-front);
}

.p-dark .site-footer-hills {
  --hill-back: color-mix(in srgb, var(--p-green-800) 45%, var(--landing-sky-fill));
  --hill-front: color-mix(in srgb, var(--p-green-900) 60%, var(--landing-sky-fill));
}

/* Each hill is a 90×6 pixel grid scaled 8×, repeating sideways */
.site-footer-hills::before,
.site-footer-hills::after {
  content: "";
  position: absolute;
  inset-inline: 0;
  bottom: 100%;
  height: 48px;
  pointer-events: none;
  background: var(--hill-back);
  mask: url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 90 6'><path d='M0 6V5H3V4H6V3H9V2H13V1H18V0H32V1H37V2H41V3H44V4H47V5H50V6H90Z'/></svg>")
    0 0 / 720px 48px repeat-x;
}

.site-footer-hills::after {
  background: var(--hill-front);
  mask-image: url("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 90 6'><path d='M0 6H48V5H51V4H55V3H61V2H75V3H81V4H85V5H88V6Z'/></svg>");
}


/* The lobster's sandbox sits up on the sand */
.beach-claw {
  position: absolute;
  right: 10%;
  top: 0;
}

/* Scalloped top edge: a big and a small outlined cloud bump per 18.5-unit tile.
   Fill layers sit above stroke layers, so a bump hides the outline of the bump behind it.
   Each bump is centered in its own tile so tile boundaries fall outside the painted circles. */
.cloud-edge {
  --big: circle calc(var(--cloud-unit) * 6.5) at 50%
    calc(var(--cloud-unit) * 6.5);
  --small: circle calc(var(--cloud-unit) * 5) at 50% calc(var(--cloud-unit) * 7);
  --big-position: calc(50% - var(--cloud-unit) * 3.75) top;
  --small-position: calc(50% + var(--cloud-unit) * 6.2) top;
  position: absolute;
  left: 0;
  right: 0;
  bottom: calc(100% - 1px);
  height: calc(var(--cloud-unit) * 7);
  pointer-events: none;
  background:
    radial-gradient(
      var(--big),
      var(--landing-cloud-fill) calc(100% - 3.5px),
      transparent calc(100% - 3px)
    ),
    radial-gradient(
      var(--small),
      var(--landing-cloud-fill) calc(100% - 3.5px),
      transparent calc(100% - 3px)
    ),
    radial-gradient(var(--big), var(--landing-cloud-stroke) calc(100% - 1px), transparent),
    radial-gradient(
      var(--small),
      var(--landing-cloud-stroke) calc(100% - 1px),
      transparent
    );
  background-size: calc(var(--cloud-unit) * 18.5) 100%;
  background-repeat: repeat-x;
  background-position: var(--big-position), var(--small-position),
    var(--big-position), var(--small-position);
}

/* Lobsters standing on the top of the big bump of the center tile;
   their feet (56px down the 72px image) sit 16px below the bump top */
.cloud-lobster {
  position: absolute;
  top: -40px;
  left: calc(50% - var(--cloud-unit) * 3.75);
  height: 72px;
  width: auto;
  transform: translateX(-50%);
}

/* Pop-in: waits tilted and small below its place, then springs past it
   and settles at its resting tilt once the page adds .pop-in */
.pop {
  opacity: 0;
  transform: translateY(4rem) rotate(8deg) scale(0.8);
  transition:
    transform 0.7s cubic-bezier(0, 1.52, 0.59, 1.14),
    opacity 0.3s;
}

.pop:nth-child(odd) {
  --tilt: -1.5deg;
}

.pop:nth-child(even) {
  --tilt: 1.5deg;
}

.pop-in {
  opacity: 1;
  transform: rotate(var(--tilt));
}

.pop-in:hover {
  transform: rotate(0deg) scale(1.02);
}

@media (prefers-reduced-motion: reduce) {
  .hero-puff {
    animation: none;
    transform: none;
  }

  .pop {
    opacity: 1;
    transform: none;
    transition: none;
  }
}

/* Cloud edges: masks that cut wide round bumps into an element's edges.
   --bump is how far a bump sticks out; --bumps is one bump, wider than its tile
   so that neighboring bumps overlap */
.cloud-card,
.cloud-frame {
  --bump: 1.75rem;
  --bumps: radial-gradient(
    ellipse 58% 50% at 50% 50%,
    #000 98%,
    transparent
  );
}

/* Five bumps along the bottom edge */
.cloud-card {
  mask:
    linear-gradient(#000 0 0) top / 100% calc(100% - var(--bump)) no-repeat,
    var(--bumps) bottom / 20% calc(var(--bump) * 2) repeat-x;
}

/* Cloud card: a flat color text card with a cloud bottom edge */
.cloud-card {
  width: 100%;
  padding: 1.75rem 1.75rem calc(1.25rem + var(--bump));
  border-radius: 1.5rem 1.5rem 0 0;
  background: var(--card-fill);
  color: var(--p-surface-950);
  text-align: left;
}

/* Cloud frame: the media and bottom title sit on a flat color cloud
   with four bumps along the top edge and five along the bottom */
.cloud-frame {
  container-type: inline-size;
  min-width: 0;
  padding: calc(var(--bump) + 0.5rem) 1rem;
  background: var(--card-fill);
  color: var(--p-surface-950);
  mask:
    linear-gradient(#000 0 0) center / 100% calc(100% - var(--bump) * 2)
      no-repeat,
    var(--bumps) top / 25% calc(var(--bump) * 2) repeat-x,
    var(--bumps) bottom / 20% calc(var(--bump) * 2) repeat-x;
}

.cloud-frame > div {
  overflow: hidden;
  border-radius: 0.75rem;
}

.media-card-title {
  margin: 0;
  padding: 1.5rem 0.5rem 0.75rem;
  font-size: clamp(1.75rem, 8cqi, 3rem);
  font-weight: 500;
  line-height: 1.1;
  letter-spacing: -0.05em;
  text-align: center;
  text-wrap: balance;
  overflow-wrap: anywhere;
}

.cloud-card-title {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  margin: 0 0 1rem;
  font-size: 1.6rem;
  font-weight: 900;
  line-height: 1.1;
  letter-spacing: -0.03em;
}

.cloud-card-title .pi {
  font-size: 1.5rem;
}

.cloud-card-list {
  display: flex;
  flex-direction: column;
  gap: 0.6rem;
  margin: 0;
  padding-left: 1.25rem;
  list-style: disc;
  font-size: 1.05rem;
  line-height: 1.5;
}

/* Media card: sticks below the toolbar while the next card slides up over it,
   each a little lower than the one before, so the cards pile up like a deck */
.media-card {
  container-type: inline-size;
  min-width: 0;
  position: sticky;
  top: 6.5rem;
}

/* Fit each stuck card, title included, in the viewport */
.media-card :is(img, .media-chart) {
  max-height: max(12rem, 100svh - 20rem);
  object-fit: contain;
}

.media-card.pop-in:hover {
  transform: rotate(0deg);
}

.media-covered > .media-card-title {
  visibility: hidden;
}

.media-card:nth-child(2) {
  top: 7.5rem;
}

.media-card:nth-child(3) {
  top: 8.5rem;
}

.media-card:nth-child(4) {
  top: 9.5rem;
}

/* Local connection scene, in source order: tunnel line, cloud, monitor, badge.
   Later elements draw on top, so the cloud and monitor cover the line's ends.
   --ink: every outline; --bezel: the monitor body. Mobile stacks the cloud above the monitor. */
.local-scene {
  --ink: var(--p-surface-950);
  --bezel: var(--p-surface-200);
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 7rem;
}

.p-dark .local-scene {
  --ink: var(--p-sky-400);
  --bezel: var(--p-surface-700);
}

.local-monitor {
  position: relative;
  width: 100%;
  max-width: 30rem;
  display: flex;
  flex-direction: column;
  align-items: center;
}

/* Bezel padding 0.75rem plus 3px border; fixed height keeps GUI and CLI views the same size */
.local-monitor-screen {
  width: 100%;
  height: 21rem;
  padding: 0.75rem;
  border: 3px solid var(--ink);
  border-radius: 1.5rem;
  background: var(--bezel);
}

.local-monitor-screen > div {
  display: flex;
  flex-direction: column;
  height: 100%;
  overflow: auto;
  border-radius: 0.9rem;
}

.gui-downloads > div,
.gui-downloads ul {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0.25rem;
}

.gui-downloads ul {
  max-width: 100%;
  align-items: flex-start;
}

.gui-downloads a {
  display: inline-flex;
  align-items: baseline;
  gap: 0.25rem;
  text-align: left;
}

.gui-downloads .pi-download {
  font-size: 0.75rem;
}

.gui-screen a {
  color: var(--p-cyan-300);
  text-decoration: underline;
  text-underline-offset: 0.15em;
}

.local-monitor-neck {
  width: 3.5rem;
  height: 1.5rem;
  border-inline: 3px solid var(--ink);
  background: var(--bezel);
}

.local-monitor-base {
  width: 9rem;
  height: 0.9rem;
  border: 3px solid var(--ink);
  border-radius: 999px;
  background: var(--bezel);
}

/* Tunnel: covers the whole scene; its line endpoints are set in scene pixels by drawTunnel */
.local-tunnel-line {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  stroke: var(--ink);
  stroke-width: 3px;
  stroke-dasharray: 10 8;
}

/* Centered on the point drawTunnel gives in left and top */
.local-tunnel-badge {
  position: absolute;
  transform: translate(-50%, -50%);
  display: flex;
  gap: 0.4rem;
  padding: 0.4rem 0.7rem;
  border: 3px solid var(--ink);
  border-radius: 999px;
  background: var(--p-yellow-300);
  color: var(--p-surface-950);
  white-space: nowrap;
}

/* Floating cloud: sways like the hero mist (transform set by swayCloud) */
.local-cloud {
  position: relative;
  flex: none;
  width: 12rem;
  fill: var(--p-surface-0);
}

.local-cloud-outline {
  stroke: var(--ink);
  stroke-width: 3px;
}

/* Desktop: the row is reversed, so the cloud sits high on the right
   and the monitor, pushed down 8rem, low on the left, with the space between them stretched wide */
@media (min-width: 768px) {
  .local-scene {
    flex-direction: row-reverse;
    align-items: flex-start;
    justify-content: space-between;
  }

  .local-monitor {
    margin-top: 8rem;
  }

  .local-cloud {
    width: 16rem;
  }
}

.hero-description {
  margin: 0;
  color: var(--p-text-muted-color);
  font-size: clamp(1rem, 2vw, 1.25rem);
  line-height: 1.5;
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
  background: color-mix(
    in srgb,
    var(--p-surface-0) 60%,
    transparent
  ) !important;
  border: none !important;
  box-shadow:
    0 10px 15px -3px rgb(0 0 0 / 0.1),
    0 4px 6px -4px rgb(0 0 0 / 0.1) !important;
}

.p-dark .header-scrolled {
  background: color-mix(
    in srgb,
    var(--p-surface-900) 60%,
    transparent
  ) !important;
  border: none !important;
}

.header-transparent {
  background: transparent !important;
  border: none !important;
  backdrop-filter: blur(12px);
}

.reflected-section-title {
  color: var(--p-orange-600);
  letter-spacing: 0.01em;
  padding: 0 0.08em;
  background: linear-gradient(
    to top,
    rgb(234 88 12 / 0.16) 0 42%,
    transparent 42% 100%
  );
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}
</style>
