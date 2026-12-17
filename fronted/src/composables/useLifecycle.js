import { inject, onMounted, onUnmounted, provide, readonly, shallowRef, watch } from 'vue'
import { useApi } from './useApi/index.js'

const lifecycleKey = Symbol('lifecycle')

export function provideLifecycle(route, isWorkspacePage) {
  const controller = new AbortController()
  const api = useApi({ signal: controller.signal })
  const workspace = shallowRef(null)
  const listeners = new Set()
  let disconnect
  let pending

  function subscribe(listener) {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }

  function dispatch(keys) {
    const changed = (key) => keys.includes('*') || keys.some((value) => value === key || value.startsWith(key + ':'))
    if (changed('workspace') && !isWorkspacePage.value) {
      pending = undefined
      syncWorkspace()
    }
    for (const listener of listeners) listener(changed)
  }


  function setWorkspace(current) {
    pending = undefined
    const previous = workspace.value
    if (previous && current && previous.workspace_id === current.workspace_id
      && previous.pr_project_id === current.pr_project_id && previous.ae_project_id === current.ae_project_id
      && previous.pr_sequence_id === current.pr_sequence_id && previous.ae_comp_id === current.ae_comp_id
      && previous.updated_at === current.updated_at) return
    workspace.value = current ?? null
  }

  function refreshWorkspace() {
    if (pending) return pending
    const request = api.getWorkspace().then((current) => {
      if (pending === request) setWorkspace(current)
      return workspace.value
    }).finally(() => {
      if (pending === request) pending = undefined
    })
    pending = request
    return request
  }

  function syncWorkspace() {
    if (!isWorkspacePage.value) refreshWorkspace().catch(() => {})
  }

  watch(route, () => {
    pending = undefined
    syncWorkspace()
  }, { immediate: true })
  onMounted(() => {
    disconnect = api.watchResources(dispatch)
    window.addEventListener('focus', syncWorkspace)
  })
  onUnmounted(() => {
    window.removeEventListener('focus', syncWorkspace)
    disconnect?.()
    controller.abort()
  })
  provide(lifecycleKey, {
    subscribe, workspace: readonly(workspace), setWorkspace, refreshWorkspace,
    ready: () => pending ?? Promise.resolve(workspace.value),
  })
}

export function useLifecycle() {
  return inject(lifecycleKey)
}
