<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useApi } from '../composables/useApi/index'
import type { components } from '../composables/useApi/generated'

type Schemas = components['schemas']
const controller = new AbortController()
const api = useApi({ signal: controller.signal })
const promptEntries = ref<Schemas['PromptEntry'][] | null>(null)
const promptPresets = ref<Schemas['PromptPreset'][] | null>(null)
const promptReadError = ref(false)
const promptEditorId = ref('')
const promptName = ref('')
const promptType = ref('system')
const promptContent = ref('')
const presetEditorId = ref<string | null>(null)
const presetName = ref('')
const presetPromptIds = ref<string[]>([])
const addPromptId = ref('')
const promptBusy = ref(false)
const promptError = ref('')

const availablePresetPrompts = computed(() => (promptEntries.value ?? []).filter(item => !presetPromptIds.value.includes(item.prompt_id)))

function choosePrompt(id: string) {
  promptEditorId.value = id
  const entry = promptEntries.value?.find(item => item.prompt_id === id)
  promptName.value = entry?.name ?? ''
  promptType.value = entry?.type ?? 'system'
  promptContent.value = entry?.content ?? ''
  promptError.value = ''
}

function choosePreset(id: string) {
  presetEditorId.value = id
  const preset = promptPresets.value?.find(item => item.prompt_preset_id === id)
  presetName.value = preset?.name ?? ''
  presetPromptIds.value = [...(preset?.prompt_ids ?? [])]
  addPromptId.value = ''
  promptError.value = ''
}

function movePrompt(index: number, direction: number) {
  const target = index + direction
  if (target < 0 || target >= presetPromptIds.value.length) return
  const ids = [...presetPromptIds.value]
  const moved = ids.splice(index, 1)[0]!
  ids.splice(target, 0, moved)
  presetPromptIds.value = ids
}

async function savePromptConfiguration(kind: 'prompt' | 'preset') {
  if (promptBusy.value) return
  promptBusy.value = true
  promptError.value = ''
  try {
    if (kind === 'prompt') {
      const saved = await api.savePrompt(promptEditorId.value, { name: promptName.value, type: promptType.value, content: promptContent.value })
      promptEntries.value = [...(promptEntries.value ?? []).filter(item => item.prompt_id !== saved.prompt_id), saved]
      choosePrompt(saved.prompt_id)
    } else {
      const saved = await api.savePromptPreset(presetEditorId.value ?? '', { name: presetName.value, prompt_ids: presetPromptIds.value })
      promptPresets.value = [...(promptPresets.value ?? []).filter(item => item.prompt_preset_id !== saved.prompt_preset_id), saved]
      choosePreset(saved.prompt_preset_id)
    }
  } catch (error) {
    promptError.value = error instanceof Error ? error.message : String(error)
  } finally {
    promptBusy.value = false
  }
}

onMounted(async () => {
  try {
    const [entries, presets] = await Promise.all([api.listPrompts(), api.listPromptPresets()])
    promptEntries.value = entries
    promptPresets.value = presets
    choosePrompt(entries[0]?.prompt_id ?? '')
    choosePreset(presets.find(preset => preset.prompt_preset_id === 'default')?.prompt_preset_id ?? presets[0]?.prompt_preset_id ?? '')
  } catch {
    if (!controller.signal.aborted) promptReadError.value = true
  }
})
onUnmounted(() => controller.abort())
</script>

<template>
  <h1>{{ $t('preference.managePrompts') }}</h1>
  <p v-if="promptReadError" role="alert">{{ $t('preference.promptLoadError') }}</p>
  <div v-else-if="promptEntries && promptPresets" class="prompt-config-grid">
    <form class="preference-form" @submit.prevent="savePromptConfiguration('prompt')">
      <label>{{ $t('preference.promptEntry') }}
        <select :value="promptEditorId" :disabled="promptBusy" @change="choosePrompt(($event.target as HTMLSelectElement).value)">
          <option value="">{{ $t('preference.newPrompt') }}</option>
          <option v-for="item in promptEntries ?? []" :key="item.prompt_id" :value="item.prompt_id">{{ item.name }} ({{ item.type }})</option>
        </select>
      </label>
      <small v-if="promptEditorId"><code>{{ promptEditorId }}</code></small>
      <label>{{ $t('preference.promptName') }}<input v-model.trim="promptName" required :disabled="promptBusy" /></label>
      <label>{{ $t('preference.promptType') }}
        <input v-model.trim="promptType" list="prompt-type-suggestions" required :disabled="promptBusy" />
        <datalist id="prompt-type-suggestions">
          <option value="system" />
          <option value="pr" />
          <option value="ae" />
        </datalist>
        <small>{{ $t('preference.promptTypeHint') }}</small>
      </label>
      <label>{{ $t('preference.promptContent') }}<textarea v-model="promptContent" rows="9" required :disabled="promptBusy" /></label>
      <button type="submit" :disabled="promptBusy || !promptName || !promptType || !promptContent.trim()">{{ $t('preference.savePrompt') }}</button>
    </form>
    <form class="preference-form" @submit.prevent="savePromptConfiguration('preset')">
      <label>{{ $t('preference.promptPreset') }}
        <select :value="presetEditorId ?? ''" :disabled="promptBusy" @change="choosePreset(($event.target as HTMLSelectElement).value)">
          <option value="">{{ $t('preference.newPromptPreset') }}</option>
          <option v-for="preset in promptPresets ?? []" :key="preset.prompt_preset_id" :value="preset.prompt_preset_id">{{ preset.name }}</option>
        </select>
      </label>
      <small v-if="presetEditorId"><code>{{ presetEditorId }}</code></small>
      <label>{{ $t('preference.promptName') }}<input v-model.trim="presetName" required :disabled="promptBusy" /></label>
      <ol class="prompt-order">
        <li v-for="(id, index) in presetPromptIds" :key="id">
          <span>{{ promptEntries?.find(item => item.prompt_id === id)?.name ?? id }} <code>{{ promptEntries?.find(item => item.prompt_id === id)?.type ?? '' }}</code></span>
          <button type="button" :disabled="promptBusy || index === 0" :aria-label="$t('preference.moveUp')" @click="movePrompt(index, -1)">↑</button>
          <button type="button" :disabled="promptBusy || index === presetPromptIds.length - 1" :aria-label="$t('preference.moveDown')" @click="movePrompt(index, 1)">↓</button>
          <button type="button" :disabled="promptBusy" :aria-label="$t('preference.removePrompt')" @click="presetPromptIds.splice(index, 1)">×</button>
        </li>
      </ol>
      <div class="preference-actions">
        <select v-model="addPromptId" :disabled="promptBusy" :aria-label="$t('preference.addPrompt')">
          <option value="">{{ $t('preference.addPrompt') }}</option>
          <option v-for="entry in availablePresetPrompts" :key="entry.prompt_id" :value="entry.prompt_id">{{ entry.name }} ({{ entry.type }})</option>
        </select>
        <button type="button" :disabled="promptBusy || !addPromptId" @click="presetPromptIds.push(addPromptId); addPromptId = ''">{{ $t('preference.addPrompt') }}</button>
      </div>
      <button type="submit" :disabled="promptBusy || !presetName">{{ $t('preference.savePreset') }}</button>
    </form>
  </div>
  <p v-if="promptError" role="alert">{{ promptError }}</p>
  <p v-if="!promptReadError && (!promptEntries || !promptPresets)">{{ $t('ui.loading') }}</p>
</template>

<style scoped>
.preference-form { display: grid; gap: 0.75rem; padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.5rem; background: #fff; align-content: start; }
.preference-form > label { display: grid; gap: 0.3rem; min-width: 0; }
.preference-form select, button { font: inherit; padding: 0.35rem; min-width: 0; }
.preference-actions { display: flex; flex-wrap: wrap; gap: 0.5rem; }
.prompt-config-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 24rem), 1fr)); gap: 1.25rem; }
.prompt-config-grid textarea, .prompt-config-grid input { font: inherit; padding: 0.4rem; min-width: 0; }
.prompt-config-grid textarea { resize: vertical; }
.prompt-order { display: grid; gap: 0.35rem; margin: 0; padding-left: 1.5rem; }
.prompt-order li { display: flex; gap: 0.35rem; align-items: center; }
.prompt-order li span { flex: 1; }
.prompt-order button { min-width: 2rem; }
</style>
