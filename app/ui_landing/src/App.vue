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

    <main
      :class="['main-content w-full', isPricingRoute ? 'pt-20' : 'pt-32']"
    >
      <PricingSection v-if="isPricingRoute" :is-dark="isDark" standalone />
      <template v-else>
        <!-- Hero Section -->
        <!-- min height: fills the first screen below the main pt-32 (8rem), so features start after scrolling -->
        <section
          id="hero"
          class="flex flex-col items-center text-center px-4 pt-20 min-h-[calc(100svh-8rem)]"
        >
          <h1 class="hero-title font-extrabold max-w-4xl">
            {{ t("hero_title_prefix")
            }}<span class="hero-title-accent">{{
              t("hero_title_highlight")
            }}</span
            >{{ t("hero_title_suffix") }}
          </h1>
          <div class="hero-planet">
          <div class="hero-sunrise" aria-hidden="true"></div>
          <p class="hero-description">
            {{ t("hero_desc") }}
          </p>
          <div class="flex flex-col items-center gap-4 z-20 my-auto">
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
                outlined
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
          <!-- Lobsters standing on the planet horizon at 75% width:
               horizon there is 2.25rem + 1.25vw from the top (circle 250vw: 250vw - sqrt(250vw^2 - 25vw^2));
               their feet (56px down the 72px image) sit 12px below that line -->
          <img
            v-show="!isScrolledOrHoveringStart"
            :src="landingImg1"
            alt="Landing Graphic"
            class="absolute left-[75%] top-[calc(2.25rem+1.25vw-44px)] h-[72px] w-auto -translate-x-1/2 transition-all duration-300"
          />
          <img
            v-show="isScrolledOrHoveringStart"
            :src="landingImg2"
            alt="Landing Graphic"
            class="absolute left-[75%] top-[calc(2.25rem+1.25vw-44px)] h-[72px] w-auto -translate-x-1/2 transition-all duration-300"
          />
          </div>
        </section>

        <!-- Planet ground: continues the hero planet surface down to the page end -->
        <div class="planet-ground">
        <!-- Interleaving Scroll Sections -->
        <section
          id="features"
          class="w-full max-w-7xl mx-auto px-4 py-20 flex flex-col gap-32"
        >
          <!-- Section 1: Ultimate Cost-Effectiveness -->
          <div class="flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
            <div class="relative z-20 w-full md:w-2/5">
              <div
                class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8"
              >
                <Fieldset>
                  <template #legend>
                    <div class="flex items-center gap-2 px-2">
                      <i
                        class="pi pi-crown text-[var(--p-primary-color)] text-2xl"
                      />
                      <span class="font-bold text-xl">{{
                        t("value_title")
                      }}</span>
                    </div>
                  </template>
                  <ul
                    class="m-0 pl-6 text-surface-400 text-lg text-left list-disc flex flex-col gap-3"
                  >
                    <li
                      v-for="(item, index) in t('value_desc', {
                        returnObjects: true,
                      })"
                      :key="index"
                    >
                      {{ item }}
                    </li>
                  </ul>
                </Fieldset>
              </div>
            </div>
            <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("cost_comparison_title") }}
                </div>
                <div
                  :class="[
                    'w-full aspect-[8/5] pt-8 pb-4 px-4',
                    'bg-surface-0 dark:bg-surface-800 rounded-xl',
                    'border border-surface-200 dark:border-surface-700 shadow-sm',
                  ]"
                >
                  <Chart
                    type="bar"
                    :data="chartData"
                    :options="chartOptions"
                    class="h-full w-full"
                  />
                </div>
              </div>

              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("sandbox_features_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] p-4 md:p-6">
                    <img
                      :src="sandboxConsoleImg"
                      class="w-full object-cover rounded-sm"
                      alt="Sandbox Console"
                      loading="lazy"
                    />
                  </div>
                </div>
              </div>

              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("free_models_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] p-4 md:p-6">
                    <img
                      :src="freeModelsImg"
                      class="w-[82%] aspect-[8/5] object-contain rounded-sm"
                      alt="Free Models"
                      loading="lazy"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Section 2: Browser -->
          <div class="flex flex-col md:flex-row gap-10 xl:gap-20">
            <div class="relative z-20 w-full md:w-2/5">
              <div
                class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8"
              >
                <Fieldset>
                  <template #legend>
                    <div class="flex items-center gap-2 px-2">
                      <i
                        class="pi pi-globe text-[var(--p-primary-color)] text-2xl"
                      />
                      <span class="font-bold text-xl">{{
                        t("browser_title")
                      }}</span>
                    </div>
                  </template>
                  <ul
                    class="m-0 pl-6 text-surface-400 text-lg text-left list-disc flex flex-col gap-3"
                  >
                    <li
                      v-for="(item, index) in t('browser_desc', {
                        returnObjects: true,
                      })"
                      :key="index"
                      v-html="item"
                    ></li>
                  </ul>
                </Fieldset>
              </div>
            </div>
            <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("browser_img_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] p-4 md:p-6">
                    <img
                      :src="webBrowserImg"
                      class="w-full object-cover rounded-sm"
                      alt="Web Browser"
                      loading="lazy"
                    />
                  </div>
                </div>
              </div>

              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("file_browser_img_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] p-4 md:p-6">
                    <img
                      :src="fileBrowserImg"
                      class="w-full object-cover rounded-sm"
                      alt="File Browser"
                      loading="lazy"
                    />
                  </div>
                </div>
              </div>

              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("file_viewer_img_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] p-4 md:p-6">
                    <img
                      :src="fileViewerImg"
                      class="w-full object-cover rounded-sm"
                      alt="File Viewer"
                      loading="lazy"
                    />
                  </div>
                </div>
              </div>

              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("cronjob_list_img_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] w-full">
                    <Carousel
                      :value="cronjobImages"
                      :numVisible="1"
                      :numScroll="1"
                      circular
                      :autoplayInterval="3000"
                      class="w-full"
                    >
                      <template #item="slotProps">
                        <div class="flex justify-center w-full">
                          <img
                            :src="slotProps.data"
                            class="w-full aspect-[8/5] object-contain rounded-sm"
                            alt="Cronjob Screenshot"
                            loading="lazy"
                          />
                        </div>
                      </template>
                    </Carousel>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Section 3: Sandbox Home Page -->
          <div class="flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
            <div class="relative z-20 w-full md:w-2/5">
              <div
                class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8"
              >
                <Fieldset>
                  <template #legend>
                    <div class="flex items-center gap-2 px-2">
                      <i
                        class="pi pi-home text-[var(--p-primary-color)] text-2xl"
                      />
                      <span class="font-bold text-xl">{{
                        t("homepage_title")
                      }}</span>
                    </div>
                  </template>
                  <ul
                    class="m-0 pl-6 text-surface-400 text-lg text-left list-disc flex flex-col gap-3"
                  >
                    <li
                      v-for="(item, index) in t('homepage_desc', {
                        returnObjects: true,
                      })"
                      :key="index"
                    >
                      {{ item }}
                    </li>
                  </ul>
                </Fieldset>
              </div>
            </div>
            <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
              <div class="relative w-full mt-6 group">
                <div :class="stickerClass">
                  {{ t("homepage_img_title") }}
                </div>
                <!-- Mac-style Window Frame -->
                <div
                  class="rounded-xl overflow-hidden border shadow-2xl"
                  :class="
                    isDark
                      ? 'border-surface-700 bg-surface-900'
                      : 'border-surface-300 bg-surface-100'
                  "
                >
                  <!-- Title Bar -->
                  <div
                    class="flex items-center gap-2 px-4 py-3 border-b"
                    :class="
                      isDark
                        ? 'bg-surface-800/80 border-surface-700'
                        : 'bg-surface-200/80 border-surface-300'
                    "
                  >
                    <div
                      class="w-3 h-3 rounded-full bg-red-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"
                    ></div>
                    <div
                      class="w-3 h-3 rounded-full bg-green-400 shadow-sm"
                    ></div>
                  </div>
                  <!-- Screen Content -->
                  <div class="flex justify-center bg-[var(--p-zinc-900)] w-full">
                    <Carousel
                      :value="homepageImages"
                      :numVisible="1"
                      :numScroll="1"
                      circular
                      :autoplayInterval="3000"
                      class="w-full"
                    >
                      <template #item="slotProps">
                        <div class="flex justify-center w-full">
                          <img
                            :src="slotProps.data"
                            class="w-full aspect-[8/5] object-contain rounded-sm"
                            alt="Sandbox Home Page"
                            loading="lazy"
                          />
                        </div>
                      </template>
                    </Carousel>
                  </div>
                </div>
              </div>
            </div>
          </div>

          <!-- Section 4: Efficiency -->
          <div
            class="flex flex-col md:flex-row items-center gap-8 md:gap-12 pt-16"
          >
            <div class="w-full md:w-1/3 flex flex-col gap-6">
              <div class="prose dark:prose-invert max-w-none">
                <Fieldset>
                  <template #legend>
                    <div class="flex items-center gap-2 px-2">
                      <i
                        class="pi pi-face-smile text-[var(--p-primary-color)] text-2xl"
                      />
                      <span class="font-bold text-xl">{{
                        t("efficiency_title")
                      }}</span>
                    </div>
                  </template>
                  <ul
                    class="m-0 p-0 pl-4 list-disc text-surface-600 dark:text-surface-300 leading-relaxed space-y-2"
                  >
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
                </Fieldset>
              </div>
            </div>

            <div class="relative w-full md:w-1/3 mt-6 md:mt-0 group z-10">
                <div :class="stickerClass">
                {{ t("scheduled_backup_img_title") }}
              </div>
              <div class="w-full">
                  <img
                    :src="scheduledBackupImg"
                    :class="imageCardClass"
                    alt="Scheduled Backup"
                    loading="lazy"
                  />
              </div>
            </div>

            <div class="relative w-full md:w-1/3 mt-6 md:mt-0 group z-10">
                <div :class="stickerClass">
                {{ t("supporting_im_img_title") }}
              </div>
              <div class="w-full">
                  <img
                    :src="supportingImImg"
                    :class="imageCardClass"
                    alt="Supported IMs"
                    loading="lazy"
                  />
              </div>
            </div>
          </div>
        </section>

        <!-- Local Connection Section -->
        <section
          id="local-connection"
          class="w-full max-w-3xl mx-auto px-4 pt-20 pb-40"
        >
          <h2
            class="text-3xl md:text-4xl font-black text-center tracking-tight text-surface-900 dark:text-surface-0 mb-12"
          >
            {{ t("local_connection_title") }}
          </h2>
          <div
            class="rounded-xl overflow-hidden border shadow-2xl"
            :class="
              isDark
                ? 'border-surface-700 bg-surface-900'
                : 'border-surface-300 bg-surface-100'
            "
          >
            <!-- Title Bar -->
            <div
              class="flex items-center gap-2 px-4 py-3 border-b"
              :class="
                isDark
                  ? 'bg-surface-800/80 border-surface-700'
                  : 'bg-surface-200/80 border-surface-300'
              "
            >
              <div class="w-3 h-3 rounded-full bg-red-400 shadow-sm"></div>
              <div class="w-3 h-3 rounded-full bg-yellow-400 shadow-sm"></div>
              <div class="w-3 h-3 rounded-full bg-green-400 shadow-sm"></div>
            </div>
            <!-- Terminal Content -->
            <div class="bg-[var(--p-zinc-900)] p-4 md:p-6 font-mono text-sm md:text-base">
              <p class="m-0 mb-3 text-slate-300">
                {{ t("agent_prompt_instruction") }}
              </p>
              <div
                class="flex flex-col sm:flex-row sm:items-center gap-3 sm:gap-4"
              >
                <code
                  class="flex-1 flex items-center gap-2 text-green-400 break-all"
                >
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
                  class="shrink-0"
                  @click="copyAgentPrompt"
                />
              </div>
            </div>
          </div>
        </section>

        <!-- Pricing Section -->
        <PricingSection ref="pricingSection" :is-dark="isDark" />

        <!-- Q&A Section -->
        <section id="qa" class="py-20 max-w-5xl mx-auto px-4">
          <h2
          :class="[
            'text-3xl md:text-4xl font-black text-center tracking-tight',
            'text-surface-900 dark:text-surface-0 mb-12',
          ]"
          >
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
          class="site-footer mt-20 w-full border-t"
        >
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
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { useTranslation } from "i18next-vue";
import i18next from "i18next";
import Toolbar from "primevue/toolbar";
import Button from "primevue/button";
import Menu from "primevue/menu";
import Fieldset from "primevue/fieldset";
import Chart from "primevue/chart";
import Carousel from "primevue/carousel";
import Accordion from "primevue/accordion";
import AccordionPanel from "primevue/accordionpanel";
import AccordionHeader from "primevue/accordionheader";
import AccordionContent from "primevue/accordioncontent";
import { usePrimeVue } from "primevue/config";
import PricingSection from "./components/PricingSection.vue";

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

const { t } = useTranslation();
const primevue = usePrimeVue();
const currentYear = new Date().getFullYear();
const LANDING_NAME = String(import.meta.env.VITE_LANDING_NAME || "").trim();
const landingNameWords = computed(() =>
  LANDING_NAME.split(/(?=[A-Z])/).filter(Boolean),
);

const CONSOLE_URL = "/console";
const LOGIN_URL = `/u/login?next=${encodeURIComponent(CONSOLE_URL)}`;
const CLI_REPO_URL = import.meta.env.VITE_CLI_REPO_URL;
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

const stickerClass = [
  "absolute -top-3 -right-4 md:-right-8 z-20",
  "bg-yellow-200 text-yellow-900",
  "dark:bg-yellow-600 dark:text-yellow-50",
  "px-3 py-1 shadow-md transform rotate-[8deg]",
  "font-bold text-sm opacity-90 group-hover:opacity-100",
  "transition-opacity pointer-events-none",
];

const imageCardClass = [
  "w-full h-auto border border-surface-200 dark:border-surface-700",
  "shadow-[0_8px_30px_rgb(0,0,0,0.12)]",
  "dark:shadow-[0_8px_30px_rgb(0,0,0,0.4)] rounded-sm",
];

/* --------------------------------------------------------------------------
 * Navigation / theme
 * -------------------------------------------------------------------------- */

const isScrolled = ref(false);
const isDark = ref(true);
const langMenu = ref();
const pricingSection = ref(null);
const currentSectionKey = ref("hero_title");
const isHoveringStart = ref(false);
const isAgentPromptCopied = ref(false);
let observer = null;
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

const setIsScrolled = () => {
  isScrolled.value = window.scrollY > 50;
};

onMounted(() => {
  window.addEventListener("scroll", setIsScrolled);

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

  // Initialize theme
  const savedTheme = localStorage.getItem("theme");
  isDark.value =
    savedTheme === "dark" ||
    (!savedTheme && window.matchMedia("(prefers-color-scheme: dark)").matches);
  applyTheme(isDark.value);
});

onUnmounted(() => {
  window.removeEventListener("scroll", setIsScrolled);
  if (observer) observer.disconnect();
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
  color: var(--p-primary-color);
  padding: 0 0.06em;
  background: linear-gradient(
    to top,
    color-mix(in srgb, var(--p-primary-color) 16%, transparent) 0 24%,
    transparent 24% 100%
  );
  box-decoration-break: clone;
  -webkit-box-decoration-break: clone;
}

/* Planet surface colors: top at the horizon, bottom below the hero down to the page end */
.main-content {
  --planet-top: var(--p-sky-200);
  --planet-bottom: var(--p-sky-300);
}

.p-dark .main-content {
  --planet-top: var(--p-sky-800);
  --planet-bottom: var(--p-sky-950);
}

.hero-planet {
  --p-text-muted-color: var(--p-cyan-900);
  --p-primary-color: var(--p-cyan-800);
  --planet-circle: circle 250vw at 50% calc(250vw + 2.25rem);
  margin-top: 1.5rem;
  position: relative;
  display: flex;
  flex-direction: column;
  align-items: center;
  flex-grow: 1;
  width: calc(100% + 2rem);
  padding: 0 1rem 2.5rem;
  isolation: isolate;
}

.p-dark .hero-planet {
  --p-text-muted-color: var(--p-sky-100);
  --p-primary-color: var(--p-cyan-300);
}

.hero-planet::before {
  content: "";
  position: absolute;
  z-index: -1;
  inset: 0;
  mask-image: radial-gradient(
    var(--planet-circle),
    black calc(100% - 1px),
    transparent 100%
  );
  background:
    radial-gradient(
      var(--planet-circle),
      transparent calc(100% - 3px),
      var(--p-primary-color) calc(100% - 1px)
    ),
    radial-gradient(
      ellipse at 50% 0%,
      color-mix(in srgb, var(--p-orange-500) 20%, transparent),
      transparent 55%
    ),
    linear-gradient(var(--planet-top), var(--planet-bottom));
}

.planet-ground {
  background: var(--planet-bottom);
}

.hero-sunrise {
  height: 3rem;
  margin: 0.75rem 0;
}

.hero-sunrise::before {
  content: "";
  position: absolute;
  z-index: -2;
  top: -2rem;
  left: 50%;
  width: min(28rem, 85%);
  height: 7rem;
  transform: translateX(-50%);
  pointer-events: none;
  background: radial-gradient(
    ellipse 50% 60% at 50% 4.25rem,
    var(--p-orange-200) 0%,
    var(--p-orange-400) 12%,
    color-mix(in srgb, var(--p-orange-500) 65%, transparent) 35%,
    color-mix(in srgb, var(--p-orange-500) 18%, transparent) 65%,
    transparent 100%
  );
}

.hero-planet::after {
  content: "";
  position: absolute;
  inset: 0;
  z-index: -1;
  pointer-events: none;
  background: radial-gradient(
    var(--planet-circle),
    transparent calc(100% - 2px),
    var(--p-orange-500) 100%,
    color-mix(in srgb, var(--p-primary-color) 45%, transparent) calc(100% + 5px),
    transparent calc(100% + 18px)
  );
  opacity: 0.35;
}

.hero-description {
  width: 100%;
  max-width: 38rem;
  margin: 0 0 2.5rem;
  color: var(--p-text-muted-color);
  font-size: clamp(1.0625rem, 2vw, 1.25rem);
  line-height: 1.85;
  text-wrap: balance;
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
