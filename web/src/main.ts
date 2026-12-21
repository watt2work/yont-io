import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import './style.css'
import './ui/theme.css'
import './ui/controls.css'
import App from './App.vue'
import Dashboard from './components/Dashboard.vue'
import AtlasMount from './atlas/AtlasMount.vue'
import { adminTabs, modules } from './navigation'
import { deepConsoleGuard } from './deepconsole/guard'

const screens = {
  dashboard: Dashboard,
  map: () => import('./components/FleetMap.vue'),
  atlas: AtlasMount,
  plants: () => import('./components/Plants.vue'),
  explorer: () => import('./components/Explorer.vue'),
  dataport: () => import('./dataport/DataportPage.vue'),
  reports: () => import('./reports/ReportsPage.vue'),
  trend: () => import('./trend/Entry.vue'),
  events: () => import('./explorer/EventsEntry.vue'),
  vision: () => import('./components/Vision.vue'),
  artifacts: () => import('./components/Artifacts.vue'),
  feedback: () => import('./components/Feedback.vue'),
}
const router = createRouter({
  history: createWebHistory(),
  routes: [
    ...modules.map(module => ({
      name: module.id,
      path: module.id === 'dashboard' ? '/' : '/' + module.id,
      component: screens[module.id],
    })),
    { name: 'decision-case', path: '/santralpilot/:scenario(well|basin|route)', meta: { publicDemo:true }, component: () => import('./santralpilot/DecisionCase.vue') },
    { name: 'c01-story', path: '/santralpilot/c01', meta: { publicDemo:true }, component: () => import('./santralpilot/PublicCase.vue') },
    { name: 'battery-showcase', path: '/twins/battery', meta: { publicDemo:true }, component: () => import('./santralpilot/BatteryShowcase.vue') },
    { name: 'santralpilot', path: '/santralpilot', component: () => import('./santralpilot/TrialPage.vue') },
    { name: 'facilities', path: '/facilities', component: () => import('./components/Portfolio.vue') },
    { name: 'extension', path: '/modules/:id', component: () => import('./components/Extension.vue') },
    { name: 'admin', path: `/admin/:tab(${adminTabs.map(tab => tab.id).join('|')})?`, component: () => import('./components/AdminWorkspace.vue') },
    {
      path: '/deep-console',
      component: () => import('./deepconsole/ConsoleLayout.vue'),
      meta: { deepConsole: true },
      children: [
        { path: '', redirect: { name: 'deep-console-users' } },
        { name: 'deep-console-users', path: 'users', component: () => import('./deepconsole/UsersPage.vue') },
        { name: 'deep-console-user', path: 'users/:subject', component: () => import('./deepconsole/UserDetailPage.vue') },
        { name: 'deep-console-events', path: 'login-events', component: () => import('./deepconsole/LoginEventsPage.vue') },
        { path: ':pathMatch(.*)*', redirect: { name: 'deep-console-users' } },
      ],
    },
    { path: '/admin/:tab', redirect: to => ({ name: 'admin', params: { tab: '' }, query: to.query }) },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
  scrollBehavior(to, from) {
    if (to.name === 'plants' && from.name === 'plants' && to.query.site === from.query.site) return false
    if (to.name === 'trend' && to.hash === '#trend-records') return { el: '#trend-records', top: 12 }
    if (to.name === 'admin' && to.params.tab === 'topology' && to.path === from.path && to.query.site === from.query.site) return false
    return { top: 0 }
  },
})
router.beforeEach(deepConsoleGuard)
createApp(App).use(router).mount('#app')
