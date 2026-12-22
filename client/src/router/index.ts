// src/router/index.ts
import { createRouter, createWebHistory } from 'vue-router'
import routes from './routes'

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  // 可选：配置路由激活时的类名
  linkActiveClass: 'router-link-active',
  linkExactActiveClass: 'router-link-exact-active',
  // 可选：滚动行为
  scrollBehavior(to, from, savedPosition) {
    if (savedPosition) {
      return savedPosition
    } else {
      return { top: 0 }
    }
  },
})

// 可选：全局前置守卫，用于设置页面标题
router.beforeEach((to, from, next) => {
  const title = to.meta.title as string | undefined
  if (title) {
    document.title = `${title} - 摄像头管理系统`
  }
  next()
})

export default router
