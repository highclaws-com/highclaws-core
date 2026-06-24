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
          <span :class="['font-bold text-xl transition-all duration-300', isDark ? 'text-white' : 'text-surface-900']" v-html="currentSectionKey === 'hero_title' ? 'High Claws' : t(currentSectionKey)"></span>
        </div>
      </template>
      <template #center>
        <div class="hidden md:flex items-center gap-8 absolute left-1/2 -translate-x-1/2">
          <a href="#" @click.prevent :class="['transition-colors font-medium whitespace-nowrap hover:text-cyan-500', isDark ? 'text-white' : 'text-surface-900']">{{ t('login_register') }}</a>
          <a href="#features" @click.prevent="scrollToSection('features')" :class="['transition-colors font-medium whitespace-nowrap hover:text-cyan-500', isDark ? 'text-white' : 'text-surface-900']">{{ t('features') }}</a>
          <a href="#" @click.prevent="scrollToPricing" :class="['transition-colors font-medium whitespace-nowrap hover:text-cyan-500', isDark ? 'text-white' : 'text-surface-900']">{{ t('pricing') }}</a>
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
          {{ t('hero_title_prefix') }}<span class="text-cyan-500">{{ t('hero_title_highlight') }}</span>{{ t('hero_title_suffix') }}
        </h1>
        <p class="text-xl md:text-2xl text-surface-400 mb-10 max-w-2xl whitespace-pre-line">
          {{ t('hero_desc') }}
        </p>
        <Button :label="t('start_free')" size="large" class="text-lg px-8 py-4" @click="scrollToFreePlan" @mouseenter="isHoveringStart = true" @mouseleave="isHoveringStart = false" />
        <img :src="(isScrolled || isHoveringStart) ? landingImg2 : landingImg1" alt="Landing Graphic" class="h-64 md:h-80 w-auto object-contain mb-8 transition-all duration-300" />
      </section>

      <!-- Interleaving Scroll Sections -->
      <section id="features" class="w-full max-w-7xl mx-auto px-4 py-20 flex flex-col gap-32">
        
        <!-- Section 1: Storage Space -->
        <div class="flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
          <div class="relative z-20 w-full md:w-2/5">
            <div class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8">
              <Fieldset>
                <template #legend>
                  <div class="flex items-center gap-2 px-2">
                    <i class="pi pi-database text-cyan-500 text-2xl" />
                    <span class="font-bold text-xl">{{ t('storage_title') }}</span>
                  </div>
                </template>
                <p class="m-0 text-surface-400 text-lg text-center md:text-left">
                  {{ t('storage_desc') }}
                </p>
              </Fieldset>
            </div>
          </div>
          <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
            <Card class="bg-surface-800 border-surface-700">
              <template #title>High-Performance SSDs</template>
              <template #content>
                <img src="https://placehold.co/800x500/1e293b/38bdf8?text=Storage+Metrics" class="rounded-xl w-full aspect-[8/5]" alt="Storage" loading="lazy" />
              </template>
            </Card>
            <Card class="bg-surface-800 border-surface-700">
              <template #title>Automated Backups</template>
              <template #content>
                <img src="https://placehold.co/800x500/1e293b/38bdf8?text=Backup+Timeline" class="rounded-xl w-full aspect-[8/5]" alt="Backups" loading="lazy" />
              </template>
            </Card>
          </div>
        </div>

        <!-- Section 2: Browser -->
        <div class="flex flex-col md:flex-row gap-10 xl:gap-20">
          <div class="relative z-20 w-full md:w-2/5">
            <div class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8">
              <Fieldset>
                <template #legend>
                  <div class="flex items-center gap-2 px-2">
                    <i class="pi pi-globe text-cyan-500 text-2xl" />
                    <span class="font-bold text-xl">{{ t('browser_title') }}</span>
                  </div>
                </template>
                <p class="m-0 text-surface-400 text-lg text-center md:text-left">
                  {{ t('browser_desc') }}
                </p>
              </Fieldset>
            </div>
          </div>
          <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
            <Card class="bg-surface-800 border-surface-700">
              <template #title>Headless Execution</template>
              <template #content>
                <img src="https://placehold.co/800x500/1e293b/38bdf8?text=Browser+DOM+Tree" class="rounded-xl w-full aspect-[8/5]" alt="Browser execution" loading="lazy" />
              </template>
            </Card>
            <Card class="bg-surface-800 border-surface-700">
              <template #title>Agentic Web Scraping</template>
              <template #content>
                <img src="https://placehold.co/800x500/1e293b/38bdf8?text=Web+Scraping+Agent" class="rounded-xl w-full aspect-[8/5]" alt="Web Scraping" loading="lazy" />
              </template>
            </Card>
          </div>
        </div>

        <!-- Section 3: Low Pricing & Efficiency -->
        <div class="flex flex-col md:flex-row-reverse gap-10 xl:gap-20">
          <div class="relative z-20 w-full md:w-2/5">
            <div class="md:sticky md:top-32 flex flex-col w-full items-center md:items-start gap-6 py-8">
              <Fieldset>
                <template #legend>
                  <div class="flex items-center gap-2 px-2">
                    <i class="pi pi-bolt text-cyan-500 text-2xl" />
                    <span class="font-bold text-xl">{{ t('efficiency_title') }}</span>
                  </div>
                </template>
                <p class="m-0 text-surface-400 text-lg text-center md:text-left">
                  {{ t('efficiency_desc') }}
                </p>
              </Fieldset>
            </div>
          </div>
          <div class="relative z-10 flex flex-col w-full md:w-3/5 gap-8">
            <Card class="bg-surface-800 border-surface-700">
              <template #title>Cost Savings</template>
              <template #content>
                <img src="https://placehold.co/800x500/1e293b/38bdf8?text=Cost+Reduction+Chart" class="rounded-xl w-full aspect-[8/5]" alt="Cost Savings" loading="lazy" />
              </template>
            </Card>
            <Card class="bg-surface-800 border-surface-700">
              <template #title>Resource Scaling</template>
              <template #content>
                <img src="https://placehold.co/800x500/1e293b/38bdf8?text=Auto-Scaling+Graph" class="rounded-xl w-full aspect-[8/5]" alt="Scaling" loading="lazy" />
              </template>
            </Card>
          </div>
        </div>

      </section>

      <!-- Pricing Section -->
      <section id="pricing" class="w-full max-w-7xl mx-auto px-4 py-24 text-center">
        <h2 class="text-4xl font-bold mb-4">{{ t('pricing_title') }}</h2>
        <p class="text-surface-400 mb-2 text-lg" v-html="t('pricing_desc')"></p>
        <p class="text-surface-500 mb-16 text-sm">* {{ t('pricing_desc_footnote') }}</p>
        
        <div class="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 text-left">
          <!-- Plan 1 -->
          <Card @click="selectPlan('starter')" :class="[
            'bg-surface-800 flex flex-col h-full hover:-translate-y-2 transition-all duration-300 cursor-pointer border-2',
            highlightPlan === 'starter' ? (isDark ? '!border-cyan-500 !shadow-[0_0_30px_rgba(6,182,212,0.8)] scale-105 z-10' : '!border-cyan-600 !shadow-[0_0_30px_rgba(14,116,144,0.6)] scale-105 z-10') : 'border-surface-700'
          ]">
            <template #title>
              <div class="text-xl font-medium text-surface-400">Starter</div>
              <div class="text-4xl font-bold mt-2">$0<span class="text-lg text-surface-500 font-normal">/mo</span></div>
            </template>
            <template #content>
              <ul class="flex flex-col gap-3 mt-4 text-surface-300 mb-8 flex-grow">
                <li><i class="pi pi-check text-cyan-500 mr-2" /> 1 Sandbox</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> 5GB Storage</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> Community Support</li>
              </ul>
            </template>
            <template #footer>
              <Button label="Get Started" outlined class="w-full mt-auto" />
            </template>
          </Card>

          <!-- Plan 2 -->
          <Card @click="selectPlan('pro')" :class="[
            'bg-surface-800 flex flex-col h-full hover:-translate-y-2 transition-all duration-300 relative overflow-hidden cursor-pointer border-2',
            highlightPlan === 'pro' ? (isDark ? '!border-cyan-500 !shadow-[0_0_30px_rgba(6,182,212,0.8)] scale-105 z-10' : '!border-cyan-600 !shadow-[0_0_30px_rgba(14,116,144,0.6)] scale-105 z-10') : 'border-cyan-800'
          ]">
            <template #title>
              <div class="absolute top-0 right-0 bg-cyan-500 text-surface-900 text-xs font-bold px-3 py-1 rounded-bl-lg">POPULAR</div>
              <div class="text-xl font-medium text-cyan-500">Pro</div>
              <div class="text-4xl font-bold mt-2">$19<span class="text-lg text-surface-500 font-normal">/mo</span></div>
            </template>
            <template #content>
              <ul class="flex flex-col gap-3 mt-4 text-surface-300 mb-8 flex-grow">
                <li><i class="pi pi-check text-cyan-500 mr-2" /> 5 Sandboxes</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> 50GB Storage</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> Priority Support</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> AI Browser Access</li>
              </ul>
            </template>
            <template #footer>
              <Button label="Subscribe Now" class="w-full mt-auto" />
            </template>
          </Card>

          <!-- Plan 3 -->
          <Card @click="selectPlan('team')" :class="[
            'bg-surface-800 flex flex-col h-full hover:-translate-y-2 transition-all duration-300 cursor-pointer border-2',
            highlightPlan === 'team' ? (isDark ? '!border-cyan-500 !shadow-[0_0_30px_rgba(6,182,212,0.8)] scale-105 z-10' : '!border-cyan-600 !shadow-[0_0_30px_rgba(14,116,144,0.6)] scale-105 z-10') : 'border-surface-700'
          ]">
            <template #title>
              <div class="text-xl font-medium text-surface-400">Team</div>
              <div class="text-4xl font-bold mt-2">$49<span class="text-lg text-surface-500 font-normal">/mo</span></div>
            </template>
            <template #content>
              <ul class="flex flex-col gap-3 mt-4 text-surface-300 mb-8 flex-grow">
                <li><i class="pi pi-check text-cyan-500 mr-2" /> Unlimited Sandboxes</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> 500GB Storage</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> 24/7 Support</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> Advanced AI Agents</li>
              </ul>
            </template>
            <template #footer>
              <Button label="Subscribe Now" outlined class="w-full mt-auto" />
            </template>
          </Card>

          <!-- Plan 4 -->
          <Card @click="selectPlan('enterprise')" :class="[
            'bg-surface-800 flex flex-col h-full hover:-translate-y-2 transition-all duration-300 cursor-pointer border-2',
            highlightPlan === 'enterprise' ? (isDark ? '!border-cyan-500 !shadow-[0_0_30px_rgba(6,182,212,0.8)] scale-105 z-10' : '!border-cyan-600 !shadow-[0_0_30px_rgba(14,116,144,0.6)] scale-105 z-10') : 'border-surface-700'
          ]">
            <template #title>
              <div class="text-xl font-medium text-surface-400">Enterprise</div>
              <div class="text-4xl font-bold mt-2">Custom</div>
            </template>
            <template #content>
              <ul class="flex flex-col gap-3 mt-4 text-surface-300 mb-8 flex-grow">
                <li><i class="pi pi-check text-cyan-500 mr-2" /> Dedicated Instances</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> Custom Storage</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> SLA Guarantees</li>
                <li><i class="pi pi-check text-cyan-500 mr-2" /> SSO Integration</li>
              </ul>
            </template>
            <template #footer>
              <Button label="Contact Sales" outlined class="w-full mt-auto" />
            </template>
          </Card>
        </div>
      </section>

      <!-- Footer -->
      <footer class="w-full py-12 border-t border-surface-800 mt-20 text-center">
        <div class="flex items-center justify-center gap-3">
          <img :src="projectLogo" alt="Logo" class="w-6 h-6 object-contain" />
          <span class="font-bold">{{ t('app_title') }}</span>
        </div>
      </footer>
    </main>
  </div>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref, watchEffect } from 'vue'
import { useTranslation } from 'i18next-vue'
import i18next from 'i18next'
import Toolbar from 'primevue/toolbar'
import Button from 'primevue/button'
import Card from 'primevue/card'
import Menu from 'primevue/menu'
import Fieldset from 'primevue/fieldset'


import projectLogo from '@/assets/highclaws-icon.png'
import landingImg1 from '@/assets/landing-1.png'
import landingImg2 from '@/assets/landing-2.png'

const { t } = useTranslation()

watchEffect(() => {
  const prefix = t('hero_title_prefix') || ''
  const highlight = t('hero_title_highlight') || ''
  const suffix = t('hero_title_suffix') || ''
  if (prefix || highlight || suffix) {
    document.title = 'High Claws - ' + prefix + highlight + suffix
  }
})

const isScrolled = ref(false)
const isDark = ref(true)
const langMenu = ref()
const highlightPlan = ref(null)
const currentSectionKey = ref('hero_title')
const isHoveringStart = ref(false)
let observer = null

const langItems = [
  { label: 'English', command: () => i18next.changeLanguage('en') },
  { label: '中文', command: () => i18next.changeLanguage('zh') },
  { label: 'Français', command: () => i18next.changeLanguage('fr') },
  { label: '日本語', command: () => i18next.changeLanguage('ja') },
]

const scrollToSection = (id) => {
  const el = document.getElementById(id)
  if (el && el.scrollIntoView) {
    el.scrollIntoView({ behavior: 'smooth' })
  }
}

const scrollToPricing = () => {
  scrollToSection('pricing')
}

const scrollToFreePlan = () => {
  selectPlan('starter')
  scrollToPricing()
}

const selectPlan = (planId) => {
  highlightPlan.value = planId
  let search = window.location.search
  if (search.indexOf('plan=') > -1) {
    search = search.replace(/plan=[^&]*/, 'plan=' + planId)
  } else {
    search += (search.length > 0 ? '&' : '?') + 'plan=' + planId
  }
  if (window.history && window.history.pushState) {
    window.history.pushState({}, '', window.location.pathname + search)
  }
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

const handleScroll = () => {
  isScrolled.value = window.scrollY > 50
}

onMounted(() => {
  window.addEventListener('scroll', handleScroll)
  
  // Set up section observer
  observer = new IntersectionObserver((entries) => {
    entries.forEach(entry => {
      if (entry.isIntersecting) {
        if (entry.target.id === 'hero') currentSectionKey.value = 'hero_title'
        else if (entry.target.id === 'features') currentSectionKey.value = 'features'
        else if (entry.target.id === 'pricing') currentSectionKey.value = 'pricing'
      }
    })
  }, { rootMargin: '-40% 0px -40% 0px' })

  document.querySelectorAll('section[id]').forEach(sec => observer.observe(sec))
  
  // Check URI params for plan highlighting
  const search = window.location.search
  const match = search.match(/[?&]plan=([^&]+)/)
  if (match && match[1]) {
    highlightPlan.value = match[1]
    setTimeout(() => {
      scrollToPricing()
    }, 100)
  }
  
  // Initialize theme
  const savedTheme = localStorage.getItem('theme')
  isDark.value = savedTheme === 'dark' || (!savedTheme && window.matchMedia('(prefers-color-scheme: dark)').matches)
  applyTheme(isDark.value)
})

onUnmounted(() => {
  window.removeEventListener('scroll', handleScroll)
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
