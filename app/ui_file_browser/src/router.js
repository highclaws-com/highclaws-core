import { createRouter, createWebHistory } from 'vue-router';
import FileBrowser from './views/FileBrowser.vue';

const routes = [
  {
    path: '/:path(.*)*',
    name: 'browser',
    component: FileBrowser
  }
];

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
});

export default router;
