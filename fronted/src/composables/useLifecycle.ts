import { inject, onMounted, onUnmounted, provide, readonly, shallowRef, watch } from 'vue'
import type { InjectionKey, Ref } from 'vue'
import type { components } from './useApi/generated'
import { useApi } from './useApi/index'

type Workspace = components['schemas']['Workspace']
type ResourceChanged = (key: string) => boolean
type ResourceListener = (changed: ResourceChanged) => void

interface Lifecycle {
  workspace: Readonly<Ref<Workspace | null>>
  subscribe: (listener: ResourceListener) => () => void
  setWorkspace: (current?: Workspace | null) => void
  refreshWorkspace: () => Promise<Workspace | null>
  ready: () => Promise<Workspace | null>
}

const lifecycleKey: InjectionKey<Lifecycle> = Symbol('lifecycle')

export function provideLifecycle(route: Readonly<Ref<string>>, isWorkspacePage: Readonly<Ref<boolean>>) {
  const controller = new AbortController()
  const api = useApi({ signal: controller.signal })
  const workspace = shallowRef<Workspace | null>(null)
  const listeners = new Set<ResourceListener>()
  let disconnect: (() => void) | undefined
  let pending: Promise<Workspace | null> | undefined

  function subscribe(listener: ResourceListener) {
    listeners.add(listener)
    return () => listeners.delete(listener)
  }

  function dispatch(keys: string[]) {
    const changed = (key: string) => keys.includes('*') || keys.some((value) => value === key || value.startsWith(key + ':'))
    if (changed('workspace') && !isWorkspacePage.value) {
      pending = undefined
      syncWorkspace()
    }
    for (const listener of listeners) listener(changed)
  }

  function setWorkspace(current?: Workspace | null) {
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
  const lifecycle = inject(lifecycleKey)
  if (!lifecycle) throw new Error('Lifecycle provider is missing')
  return lifecycle
}
