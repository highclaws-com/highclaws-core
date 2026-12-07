<script setup>
import { computed } from 'vue';
import Chart from 'primevue/chart';
import { toFont } from 'chart.js/helpers';
import { useTranslation } from 'i18next-vue';
import anthropicLogo from '@/assets/logos/anthropic.svg';
import deepseekLogo from '@/assets/logos/deepseek.svg';
import metaLogo from '@/assets/logos/meta.svg';
import minimaxLogo from '@/assets/logos/minimax.svg';
import openaiLogo from '@/assets/logos/openai.svg';
import xLogo from '@/assets/logos/x.svg';
import zdotaiLogo from '@/assets/logos/zdotai.svg';

const props = defineProps({ name: String, isDark: Boolean });
const { t, i18next } = useTranslation();
const manyModels = [deepseekLogo, minimaxLogo, zdotaiLogo];
const ours = { price: 11.99, tokens: 1052, logos: manyModels, more: true };
const plans = [
  { product: 'Grok Bot', name: 'Premium', price: 30, tokens: 722, logos: [xLogo] },
  { product: 'OpenAI Dots', name: 'Plus', price: 20, tokens: 100, logos: [openaiLogo] },
  { product: 'Hermes Cloud', name: 'Plus', price: 20, tokens: 1332, logos: manyModels, more: true },
  { product: 'Meta Muse', name: 'Power', price: 20, tokens: 2165, logos: [metaLogo] },
  { product: 'Claude Duet', name: 'Pro', price: 20, tokens: 321, logos: [anthropicLogo] },
].sort((a, b) => a.tokens / a.price - b.tokens / b.price);

function formatTokens(value) {
  return (value * 1e6).toLocaleString(i18next.resolvedLanguage, {
    notation: 'compact', maximumFractionDigits: 2,
  });
}

function oursAtPrice(plan) {
  return ours.tokens * plan.price / ours.price;
}

const data = computed(() => ({
  labels: plans.map(plan => `${plan.product} ${plan.name} ($${plan.price})`),
  datasets: [
    {
      label: t('comparison_plan'),
      data: plans.map(plan => plan.tokens),
      logos: plans.map(plan => plan.logos),
      more: plans.map(plan => plan.more),
      backgroundColor: '#0ea5e9',
    },
    {
      label: t('comparison_same_price', { name: props.name }),
      data: plans.map(oursAtPrice),
      logos: plans.map(() => ours.logos),
      more: plans.map(() => ours.more),
      backgroundColor: '#ea580c',
    },
  ],
}));

const axisTitle = {
  id: 'axisTitle',
  afterDraw(chart) {
    const scale = chart.scales.y;
    const { padding, text, font } = scale.options.title;
    const regular = toFont(font);
    const { ctx } = chart;
    ctx.save();
    ctx.translate(scale.left + padding.top + regular.lineHeight / 2, (scale.top + scale.bottom) / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.fillStyle = chart.options.plugins.title.color;
    ctx.font = toFont({ ...font, weight: 'bold' }).string;
    ctx.fillText(text[0], 0, 0);
    ctx.font = regular.string;
    ctx.fillText(text[1], 0, regular.lineHeight);
    ctx.restore();
  },
};

const images = new Map();

function logoImage(src) {
  if (!images.has(src)) {
    const image = new Image();
    image.src = src;
    images.set(src, image);
  }
  return images.get(src);
}

const logoCards = {
  id: 'logoCards',
  afterDatasetsDraw(chart) {
    const { ctx } = chart;
    ctx.save();
    chart.data.datasets.forEach((dataset, index) => {
      if (!chart.isDatasetVisible(index)) return;
      chart.getDatasetMeta(index).data.forEach((bar, barIndex) => {
        const logos = dataset.logos[barIndex];
        const more = dataset.more[barIndex];
        const size = Math.min(26, bar.width * 0.7);
        const step = size * 0.86;
        const height = size + step * (logos.length - 1);
        const inside = bar.base - bar.y > height + (more ? size * 0.9 : 0) + 12;
        const first = inside ? bar.y + 6 : bar.y - 6 - height - (more ? size * 0.9 : 0);
        for (let card = 0; card < logos.length; card++) {
          const image = logoImage(logos[card]);
          if (!image.complete) {
            image.addEventListener('load', () => chart.draw(), { once: true });
          }
          ctx.save();
          ctx.translate(bar.x, first + card * step + size / 2);
          ctx.rotate([-0.1, 0.08, -0.05][card % 3]);
          ctx.shadowColor = 'rgba(0, 0, 0, 0.45)';
          ctx.shadowBlur = 6;
          ctx.shadowOffsetY = 2;
          ctx.fillStyle = props.isDark ? '#1e293b' : '#ffffff';
          ctx.beginPath();
          ctx.roundRect(-size / 2, -size / 2, size, size, size * 0.2);
          ctx.fill();
          ctx.shadowColor = 'transparent';
          ctx.strokeStyle = props.isDark ? 'rgba(255, 255, 255, 0.2)' : 'rgba(0, 0, 0, 0.15)';
          ctx.stroke();
          if (image.complete) {
            const inner = size * 0.64;
            ctx.filter = props.isDark ? 'invert(1)' : 'none';
            ctx.drawImage(image, -inner / 2, -inner / 2, inner, inner);
          }
          ctx.restore();
        }
        if (more) {
          ctx.fillStyle = inside ? '#ffffff' : chart.options.plugins.title.color;
          ctx.font = `bold ${size * 0.8}px sans-serif`;
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.fillText('⋮', bar.x, first + height + size * 0.45);
        }
      });
    });
    ctx.restore();
  },
};

const planLabels = {
  id: 'planLabels',
  afterDraw(chart) {
    const { ctx } = chart;
    ctx.save();
    ctx.fillStyle = chart.options.plugins.title.color;
    chart.scales.x.getLabelItems().forEach(({ label, font, options }) => {
      const split = label.lastIndexOf(' (');
      const parts = [
        [label.slice(0, split), font.string],
        [label.slice(split), toFont({ ...font, weight: 'normal' }).string],
      ];
      const widths = parts.map(([text, partFont]) => {
        ctx.font = partFont;
        return ctx.measureText(text).width;
      });
      const total = widths[0] + widths[1];
      let x = { left: 0, center: -total / 2, right: -total }[options.textAlign];
      ctx.save();
      ctx.translate(...options.translation);
      ctx.rotate(options.rotation);
      ctx.textAlign = 'left';
      ctx.textBaseline = options.textBaseline;
      parts.forEach(([text, partFont], index) => {
        ctx.font = partFont;
        ctx.fillText(text, x, 0);
        x += widths[index];
      });
      ctx.restore();
    });
    ctx.restore();
  },
};

const options = computed(() => {
  const color = props.isDark ? '#ffffff' : '#000000';
  return {
    responsive: true, maintainAspectRatio: false,
    interaction: { mode: 'index', axis: 'x', intersect: false },
    datasets: { bar: { borderWidth: 0, borderRadius: 4 } },
    plugins: {
      title: { display: true, text: t('cost_comparison_chart_title'), color },
      legend: { display: true, labels: { color, boxWidth: 12 } },
      tooltip: { callbacks: {
        label: item => `${item.dataset.label}: ${formatTokens(item.parsed.y)}`,
      } },
    },
    scales: {
      x: { grid: { display: false }, ticks: { color: 'transparent', autoSkip: false, font: { weight: 'bold' } } },
      y: {
        beginAtZero: true,
        grace: '10%',
        title: {
          display: true,
          text: [t('comparison_tokens'), t('comparison_models')],
          color: 'transparent',
        },
        ticks: { color, maxTicksLimit: 5, callback: formatTokens },
        grid: { color: props.isDark ? '#334155' : '#e2e8f0' },
      },
    },
  };
});
</script>

<template>
  <div class="media-chart w-full aspect-[8/5] min-h-[32rem] p-4 pt-8 bg-surface-0 dark:bg-surface-800 border border-surface-200 dark:border-surface-700 rounded-xl">
    <Chart type="bar" :data="data" :options="options" :plugins="[axisTitle, planLabels, logoCards]" class="h-full w-full"
      :canvas-props="{ role: 'img', 'aria-label': t('cost_comparison_title'), 'aria-describedby': 'plan-comparison-values' }" />
    <ul id="plan-comparison-values" class="sr-only">
      <li v-for="plan in plans" :key="`${plan.product} ${plan.name}`">
        {{ plan.product }} {{ plan.name }} ${{ plan.price }} · {{ formatTokens(plan.tokens) }} · {{ name }} {{ formatTokens(oursAtPrice(plan)) }}
      </li>
    </ul>
  </div>
</template>
