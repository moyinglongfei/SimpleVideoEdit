<script setup>
import { computed, ref, watch } from 'vue'
import AfterEffectsDetails from './AfterEffectsDetails.vue'
import OperationTable, { actionLabels } from './OperationTable.vue'
import { aeProjectUrl, date, kinds, number, projectUrl } from './catalogFormat.js'

const props = defineProps({ projectId: { type: String, default: null }, host: { type: String, default: 'pr' } })
const isAE = computed(() => props.host === 'ae')
const data = ref(null)
const error = ref('')
const revisions = ref([])
const scriptEditor = ref(null)
let scriptSaveGeneration = 0

watch([() => props.projectId, () => props.host], ([id, host], _, onCleanup) => {
  data.value = null
  error.value = ''
  revisions.value = []
  scriptEditor.value = null
  const controller = new AbortController()
  const catalog = host === 'ae' ? '/api/ae/projects' : '/api/projects'
  const path = id ? `${catalog}/${encodeURIComponent(id)}` : catalog
  let timer
  let refreshing = false
  let refreshAgain = false

  async function refresh() {
    clearTimeout(timer)
    if (refreshing) {
      refreshAgain = true
      return
    }
    refreshing = true
    const generation = scriptSaveGeneration
    try {
      const response = await fetch(path, { signal: controller.signal, cache: 'no-store' })
      if (response.status === 404) {
        data.value = null
        error.value = '找不到该项目。'
        return
      }
      if (!response.ok) throw new Error('Project request failed')
      const result = await response.json()
      if (controller.signal.aborted) return
      if (generation !== scriptSaveGeneration && data.value?.scripts) result.scripts = data.value.scripts
      data.value = result
      const after = revisions.value.at(-1)?.edit_version ?? 0
      const version = host === 'ae' ? result.edit_version : result.project?.edit_version
      if (id && version > after) {
        const history = await fetch(`${path}/changes?after_version=${after}`, { signal: controller.signal, cache: 'no-store' })
        if (!history.ok) throw new Error('Revision request failed')
        const { changes } = await history.json()
        if (controller.signal.aborted) return
        revisions.value.push(...changes.filter((revision) => revision.edit_version <= version))
      }
      error.value = ''
    } catch {
      if (!controller.signal.aborted) error.value = '暂时无法读取项目数据。'
    } finally {
      refreshing = false
      if (!controller.signal.aborted) {
        if (refreshAgain) {
          refreshAgain = false
          refresh()
        } else {
          timer = setTimeout(refresh, 2000)
        }
      }
    }
  }

  const events = id ? new EventSource('/api/script-events') : null
  events?.addEventListener('scripts', refresh)
  refresh()
  onCleanup(() => {
    controller.abort()
    events?.close()
    clearTimeout(timer)
  })
}, { immediate: true })

const sequences = computed(() => {
  const groups = new Map((data.value?.sequences ?? []).map((sequence) => [
    sequence.sequence_id, { ...sequence, elements: new Map() },
  ]))
  const materials = new Map((data.value?.elements ?? []).map((element) => [element.element_id, element]))
  for (const clip of data.value?.clips ?? []) {
    const material = materials.get(clip.element_id)
    if (!material) continue
    if (!groups.has(clip.sequence_id)) {
      groups.set(clip.sequence_id, { sequence_id: clip.sequence_id, elements: new Map() })
    }
    const elements = groups.get(clip.sequence_id).elements
    if (!elements.has(clip.element_id)) {
      elements.set(clip.element_id, { ...material, clips: [] })
    }
    elements.get(clip.element_id).clips.push(clip)
  }
  return [...groups.values()].map(({ elements, ...sequence }) => ({
    ...sequence,
    elements: [...elements.values()].sort((a, b) => a.clips[0].start_seconds - b.clips[0].start_seconds),
  }))
})

const bins = computed(() => {
  const rows = data.value?.bins ?? []
  const byId = new Map(rows.map((bin) => [bin.bin_id, bin]))
  return rows.map((bin) => {
    const names = [], seen = new Set()
    let current = bin
    while (current && !seen.has(current.bin_id)) {
      seen.add(current.bin_id)
      names.unshift(current.name)
      current = byId.get(current.parent_bin_id)
    }
    return { ...bin, path: names.join(' / ') }
  }).sort((a, b) => a.path.localeCompare(b.path, 'zh-CN'))
})
const binPaths = computed(() => new Map(bins.value.map((bin) => [bin.bin_id, bin.path])))
const binPath = (id) => id == null ? '项目根目录' : (binPaths.value.get(id) ?? id)
const materialPaths = computed(() => new Map((data.value?.elements ?? []).map((element) => [element.element_id, element.path])))
const materialName = (id) => materialPaths.value.get(id)?.split(/[\\/]/).at(-1) || id
const activeScriptId = computed(() => isAE.value ? data.value?.script_id : data.value?.project?.script_id)
const range = (start, end) => start == null || end == null ? '—' : `${number(start)}–${number(end)} 秒`
const ticksPerSecond = 254016000000
const audioAssets = computed(() => (data.value?.elements ?? []).filter((element) => element.kind === 'audio'))
const otherAssets = computed(() => (data.value?.elements ?? []).filter((element) => element.kind !== 'audio'))

function editScriptItem(item) {
  const original = {
    text: item.text,
    type: item.type,
    duration_seconds: Number(BigInt(item.end_ticks) - BigInt(item.start_ticks)) / ticksPerSecond,
    audio_element_ids: [...item.audio_element_ids],
    other_element_ids: [...item.other_element_ids],
  }
  scriptEditor.value = { id: item.script_item_id, original, draft: { ...original }, saving: false, error: '' }
}

async function saveScriptItem() {
  const editor = scriptEditor.value
  if (!editor || editor.saving) return
  editor.error = ''
  const changes = Object.fromEntries(Object.entries(editor.draft).filter(([key, value]) =>
    JSON.stringify(value) !== JSON.stringify(editor.original[key])))
  if (!Object.keys(changes).length) {
    scriptEditor.value = null
    return
  }
  editor.saving = true
  const path = `/api/scripts/${props.host}/${encodeURIComponent(props.projectId)}/items/${encodeURIComponent(editor.id)}`
  try {
    const response = await fetch(path, {
      method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(changes),
    })
    const result = await response.json()
    if (scriptEditor.value !== editor) return
    if (!response.ok) throw new Error(result.detail?.message ?? '请检查脚本内容、素材和持续时间。')
    const { script_item_id: _itemId, ...script } = result
    scriptSaveGeneration++
    data.value.scripts = data.value.scripts.map((item) => item.script_id === script.script_id ? script : item)
    scriptEditor.value = null
  } catch (error) {
    editor.error = error.message || '暂时无法保存脚本。'
  } finally {
    editor.saving = false
  }
}

const tickRange = (start, end) => start != null && end != null && Number(start) >= 0 && Number(end) > Number(start)
  ? range(Number(start) / ticksPerSecond, Number(end) / ticksPerSecond)
  : null
const track = (type, index) => `${{ video: 'V', audio: 'A', caption: 'C' }[type] ?? type}${index}`
</script>

<template>
  <a v-if="projectId" :href="isAE ? '#/ae/projects' : '#/projects'">← 所有项目</a>
  <h1>{{ projectId ? ((isAE ? data?.project_name : data?.project?.name) ?? '项目详情') : '项目' }}</h1>
  <p v-if="error" role="status">{{ error }}</p>
  <p v-if="!data && !error" role="status">正在读取项目数据…</p>

  <template v-if="data && !projectId">
    <p v-if="!data.length">暂无已登记的项目。</p>
    <ul v-else class="project-list">
      <li v-for="project in data" :key="project.project_id">
        <a class="panel project-link" :href="isAE ? aeProjectUrl(project.project_id) : projectUrl(project.project_id)">
          <strong>{{ isAE ? project.project_name : project.name }}</strong>
          <span>{{ project.element_count }} 个元素 · {{ isAE ? `${project.composition_count} 个合成` : `${project.sequence_count} 条序列` }}</span>
          <span class="path">{{ isAE ? project.project_path : project.path }}</span>
          <span>最近编辑 {{ date(project.edited_at) }}</span>
          <span>版本 {{ project.edit_version ?? '—' }}</span>
        </a>
      </li>
    </ul>
  </template>

  <template v-else-if="data && projectId && !isAE">
    <section class="panel" aria-labelledby="project-info">
      <h2 id="project-info">工程信息</h2>
      <dl>
        <div><dt>工程路径</dt><dd class="path">{{ data.project.path }}</dd></div>
        <div><dt>工程 ID</dt><dd><code>{{ data.project.project_id }}</code></dd></div>
        <div><dt>编辑版本</dt><dd>{{ data.project.edit_version ?? '—' }}</dd></div>
        <div><dt>创建时间</dt><dd>{{ date(data.project.created_at) }}</dd></div>
        <div><dt>最近编辑</dt><dd>{{ date(data.project.edited_at) }}</dd></div>
        <div><dt>最近保存</dt><dd>{{ date(data.project.saved_at) }}</dd></div>
      </dl>
    </section>
  </template>

  <template v-if="data && projectId">
    <section class="panel" aria-labelledby="scripts-heading">
      <h2 id="scripts-heading">脚本</h2>
      <p v-if="!data.scripts?.length">暂无已登记的脚本。</p>
      <details v-for="script in data.scripts" :key="script.script_id" class="element"
        :open="script.script_id === activeScriptId">
        <summary><strong>{{ script.name }}</strong><span v-if="script.script_id === activeScriptId">当前脚本</span></summary>
        <section v-for="chapter in script.chapters" :key="chapter.chapter_id" class="script-chapter">
          <h3>{{ chapter.name }}</h3>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">时间</th><th scope="col">类型</th><th scope="col">内容</th><th scope="col">引用素材</th><th scope="col">操作</th></tr></thead>
              <tbody>
                <template v-for="item in chapter.items" :key="item.script_item_id">
                <tr>
                  <td class="script-time">
                    {{ range(item.start_seconds, item.end_seconds) }}
                    <small>持续 {{ number(item.end_seconds - item.start_seconds, ' 秒') }}</small>
                  </td>
                  <td>{{ item.type }}</td>
                  <td class="script-text">{{ item.text }}<small><code>{{ item.script_item_id }}</code></small></td>
                  <td>
                    <template v-if="item.audio_element_ids.length">
                      <small>音频</small>
                      <ul class="asset-items">
                        <li v-for="id in item.audio_element_ids" :key="id" :title="materialPaths.get(id) ?? id">{{ materialName(id) }}</li>
                      </ul>
                    </template>
                    <template v-if="item.other_element_ids.length">
                      <small>其他</small>
                      <ul class="asset-items">
                        <li v-for="id in item.other_element_ids" :key="id" :title="materialPaths.get(id) ?? id">{{ materialName(id) }}</li>
                      </ul>
                    </template>
                    <span v-if="!item.audio_element_ids.length && !item.other_element_ids.length">—</span>
                  </td>
                  <td><button type="button" :disabled="!!scriptEditor" @click="editScriptItem(item)">编辑</button></td>
                </tr>
                <tr v-if="scriptEditor?.id === item.script_item_id">
                  <td colspan="5">
                    <form class="script-editor" @submit.prevent="saveScriptItem">
                      <fieldset :disabled="scriptEditor.saving">
                        <label>内容<textarea v-model="scriptEditor.draft.text" rows="3" required /></label>
                        <label>类型<input v-model="scriptEditor.draft.type" required /></label>
                        <label>持续秒数<input v-model.number="scriptEditor.draft.duration_seconds" type="number" min="0" step="any" required /></label>
                        <label>音频素材<select v-model="scriptEditor.draft.audio_element_ids" multiple>
                          <option v-for="asset in audioAssets" :key="asset.element_id" :value="asset.element_id">{{ materialName(asset.element_id) }}</option>
                        </select></label>
                        <label>其他素材<select v-model="scriptEditor.draft.other_element_ids" multiple>
                          <option v-for="asset in otherAssets" :key="asset.element_id" :value="asset.element_id">{{ materialName(asset.element_id) }}</option>
                        </select></label>
                        <div class="script-editor-actions">
                          <button type="submit">{{ scriptEditor.saving ? '保存中…' : '保存' }}</button>
                          <button type="button" @click="scriptEditor = null">取消</button>
                        </div>
                      </fieldset>
                      <p v-if="scriptEditor.error" role="alert">{{ scriptEditor.error }}</p>
                    </form>
                  </td>
                </tr>
                </template>
              </tbody>
            </table>
          </div>
        </section>
      </details>
    </section>
  </template>

  <AfterEffectsDetails v-if="data && projectId && isAE" :project="data" />

  <template v-else-if="data && projectId">
    <section class="panel" aria-labelledby="assets-heading">
      <h2 id="assets-heading">工程素材（{{ data.elements.length }}）</h2>
      <p v-if="!data.elements.length">暂无已记录的素材。</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">元素 ID</th><th scope="col">文件路径</th><th scope="col">类型</th><th scope="col">大小</th><th scope="col">所属素材箱</th><th scope="col">关联工程</th><th scope="col">素材分析</th><th scope="col">来源</th></tr></thead>
          <tbody>
            <tr v-for="element in data.elements" :key="element.element_id">
              <td><code>{{ element.element_id }}</code></td>
              <td class="path">{{ element.path ?? '—' }}</td>
              <td>{{ kinds[element.kind] ?? element.kind }}</td>
              <td>{{ number(element.source_size_bytes, ' 字节') }}</td>
              <td>
                <ul v-if="element.bin_ids_by_project[projectId]?.length" class="asset-items">
                  <li v-for="binId in element.bin_ids_by_project[projectId]" :key="binId" class="path">{{ binPath(binId) }}</li>
                </ul>
                <span v-else>未分配</span>
              </td>
              <td>
                <ul class="asset-items">
                  <li v-for="id in element.project_ids" :key="id">
                    <span v-if="id === projectId">{{ data.project.name }}</span>
                    <a v-else :href="projectUrl(id)">{{ id }}</a>
                  </li>
                  <li v-for="id in element.ae_project_ids" :key="`ae-${id}`">
                    <a :href="aeProjectUrl(id)">AE · {{ id }}</a>
                  </li>
                </ul>
              </td>
              <td v-if="element.analyze" class="material-analysis">
                <div>{{ element.analyze }}</div>
                <details v-if="element.analysis_data?.beat_times_seconds?.length">
                  <summary>节拍时间点</summary>
                  <p>{{ element.analysis_data.beat_times_seconds.map((time) => number(time, ' 秒')).join('、') }}</p>
                </details>
                <details v-if="element.analysis_data?.onset_times_seconds?.length">
                  <summary>Onset 起音时间点</summary>
                  <p>{{ element.analysis_data.onset_times_seconds.map((time) => number(time, ' 秒')).join('、') }}</p>
                </details>
              </td>
              <td v-else>—</td>
              <td class="path">{{ element.source ?? '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section class="panel" aria-labelledby="bin-heading">
      <h2 id="bin-heading">素材箱（{{ bins.length }}）</h2>
      <p v-if="!bins.length">暂无已记录的素材箱。</p>
      <div v-else class="table-scroll">
        <table>
          <thead><tr><th scope="col">素材箱 ID</th><th scope="col">层级位置</th><th scope="col">父箱 ID</th></tr></thead>
          <tbody>
            <tr v-for="bin in bins" :key="bin.bin_id">
              <td><code>{{ bin.bin_id }}</code></td><td class="path">{{ bin.path }}</td><td><code>{{ bin.parent_bin_id ?? '—' }}</code></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section aria-labelledby="element-heading">
      <h2 id="element-heading">序列与时间轴（{{ sequences.length }} 条序列 · {{ data.elements.length }} 个素材元素 · {{ data.clips.length }} 个片段）</h2>
      <p v-if="!sequences.length">暂无已记录的序列。</p>
      <article v-for="sequence in sequences" :key="sequence.sequence_id" class="panel sequence">
        <h3>{{ sequence.name || '序列' }}</h3>
        <dl>
          <div><dt>序列 ID</dt><dd><code>{{ sequence.sequence_id }}</code></dd></div>
          <div v-if="sequence.width && sequence.height"><dt>画面尺寸</dt><dd>{{ sequence.width }} × {{ sequence.height }} px</dd></div>
          <div v-if="Number(sequence.timebase) > 0"><dt>帧率</dt><dd>{{ number(ticksPerSecond / Number(sequence.timebase), ' fps') }} · {{ sequence.timebase }} ticks/帧</dd></div>
          <div v-if="sequence.settings?.audio_sample_rate"><dt>采样率</dt><dd>{{ number(sequence.settings.audio_sample_rate, ' Hz') }}</dd></div>
          <div v-if="sequence.settings?.audio_channel_count != null"><dt>音频声道</dt><dd>{{ sequence.settings.audio_channel_count }}</dd></div>
          <div v-if="tickRange(sequence.settings?.in_ticks, sequence.settings?.out_ticks)">
            <dt>入点 / 出点</dt><dd>{{ tickRange(sequence.settings.in_ticks, sequence.settings.out_ticks) }}</dd>
          </div>
          <div v-if="sequence.settings?.work_area_enabled && tickRange(sequence.settings.work_area_in_ticks, sequence.settings.work_area_out_ticks)">
            <dt>工作区域</dt><dd>{{ tickRange(sequence.settings.work_area_in_ticks, sequence.settings.work_area_out_ticks) }}</dd>
          </div>
        </dl>
        <details v-if="Object.keys(sequence.tracks ?? {}).length" class="properties">
          <summary>轨道（{{ Object.keys(sequence.tracks).length }}）</summary>
          <div class="table-scroll">
            <table>
              <thead><tr><th scope="col">轨道</th><th scope="col">名称</th><th scope="col">锁定</th><th scope="col">静音</th></tr></thead>
              <tbody>
                <tr v-for="(entry, key) in sequence.tracks" :key="key">
                  <td>{{ track(...key.split(':')) }}</td><td>{{ entry.name }}</td><td>{{ entry.locked ? '是' : '否' }}</td><td>{{ entry.muted ? '是' : '否' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <details v-if="Object.keys(sequence.transitions ?? {}).length" class="properties">
          <summary>转场（{{ Object.keys(sequence.transitions).length }}）</summary>
          <div class="table-scroll">
            <table>
              <thead><tr><th>名称</th><th>轨道</th><th>时间范围</th><th>切点帧</th><th>两侧片段</th></tr></thead>
              <tbody>
                <tr v-for="(entry, key) in sequence.transitions" :key="key">
                  <td>{{ entry.name }}<small v-if="entry.effect_ref"><code>{{ entry.effect_ref }}</code></small></td>
                  <td>{{ track(entry.track_type, entry.track_number) }}</td>
                  <td>{{ range(entry.start_seconds, entry.end_seconds) }}</td>
                  <td>{{ entry.cut_frame ?? '—' }} / {{ entry.duration_frames ?? '—' }}</td>
                  <td><code>{{ entry.left_clip_id ?? '—' }}</code> → <code>{{ entry.right_clip_id ?? '—' }}</code></td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
        <p v-if="!sequence.elements.length">该序列暂无已登记的素材元素。</p>
        <details v-for="element in sequence.elements" :key="element.element_id" class="element">
          <summary>
            <strong>{{ element.clips[0]?.name ?? element.path ?? element.element_id }}</strong>
            <span>{{ kinds[element.kind] ?? element.kind }} · {{ element.clips.length }} 个片段</span>
          </summary>
          <dl>
            <div><dt>元素 ID</dt><dd><code>{{ element.element_id }}</code></dd></div>
            <div><dt>来源素材</dt><dd class="path">{{ element.path ?? '—' }}</dd></div>
            <div><dt>素材尺寸</dt><dd>{{ element.source_width && element.source_height ? `${element.source_width} × ${element.source_height} px` : '—' }}</dd></div>
            <div><dt>文件大小</dt><dd>{{ number(element.source_size_bytes, ' 字节') }}</dd></div>
            <div><dt>登记时间</dt><dd>{{ date(element.created_at) }}</dd></div>
          </dl>

          <div v-if="element.clips.length" class="table-scroll">
            <table>
              <thead>
                <tr><th scope="col">轨道片段</th><th scope="col">时间轴起止</th><th scope="col">源素材入出点</th><th scope="col">版本</th></tr>
              </thead>
              <tbody>
                <tr v-for="part in element.clips" :key="part.clip_id">
                  <td>
                    {{ track(part.track_type, part.track_number) }} · <code>{{ part.clip_id }}</code>
                    <small>{{ part.name }}<template v-if="part.opacity_percent != null"> · 不透明度 {{ number(part.opacity_percent, '%') }}</template></small>
                    <details v-if="part.effect_ids?.length || part.transition_effect_ids?.length">
                      <summary>效果（{{ part.effect_ids?.length ?? 0 }}） · 转场（{{ part.transition_effect_ids?.length ?? 0 }}）</summary>
                      <ul>
                        <li v-for="(effect, componentIndex) in part.effect_ids" :key="'effect-' + componentIndex">
                          组件 {{ componentIndex }} · <code>{{ effect ?? '—' }}</code>
                        </li>
                        <li v-for="transition in part.transition_effect_ids" :key="'transition-' + transition">
                          转场 · <code>{{ transition }}</code>
                        </li>
                      </ul>
                    </details>
                    <details v-if="part.properties && Object.keys(part.properties).length">
                      <summary>片段属性</summary><pre>{{ JSON.stringify(part.properties, null, 2) }}</pre>
                    </details>
                  </td>
                  <td>
                    {{ range(part.start_seconds, part.end_seconds) }}
                    <small v-if="part.start_ticks != null">{{ part.start_ticks }}–{{ part.end_ticks }} ticks</small>
                  </td>
                  <td>
                    {{ range(part.source_in_seconds, part.source_out_seconds) }}
                    <small v-if="part.source_in_ticks != null">{{ part.source_in_ticks }}–{{ part.source_out_ticks }} ticks</small>
                  </td>
                  <td>{{ part.edit_version }}<small>{{ date(part.edited_at) }}</small></td>
                </tr>
              </tbody>
            </table>
          </div>
        </details>
      </article>
    </section>

  </template>

  <template v-if="data && projectId">
    <section class="panel" aria-labelledby="revision-heading">
      <h2 id="revision-heading">版本变化</h2>
      <p v-if="!revisions.length">暂无已记录的版本变化。</p>
      <details v-for="revision in [...revisions].reverse()" :key="revision.edit_version" class="element">
        <summary>
          <strong>版本 {{ revision.base_version }} → {{ revision.edit_version }}</strong>
          <span>{{ actionLabels[revision.action] ?? revision.action }}</span>
          <span>{{ revision.source === 'agent' ? '工具' : (isAE ? 'AE 内变更' : 'Premiere 内变更') }} · {{ date(revision.created_at) }}</span>
        </summary>
        <p v-if="!revision.changes.length">本次操作未改变已跟踪的属性。</p>
        <details v-for="change in revision.changes" :key="JSON.stringify(change.path)" class="properties">
          <summary>{{ change.path.join(' / ') }}</summary>
          <dl>
            <div><dt>修改前</dt><dd><pre>{{ JSON.stringify(change.before, null, 2) }}</pre></dd></div>
            <div><dt>修改后</dt><dd><pre>{{ JSON.stringify(change.after, null, 2) }}</pre></dd></div>
          </dl>
        </details>
      </details>
    </section>

    <section v-if="!isAE" class="panel" aria-labelledby="project-operations">
      <h2 id="project-operations">操作记录</h2>
      <OperationTable :operations="data.operations" :show-project="false" />
    </section>
  </template>
</template>

<style scoped>
.project-list { list-style: none; display: grid; gap: 0.85rem; margin: 0; padding: 0; }
.panel { padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.6rem; background: #fff; }
.project-link { display: grid; gap: 0.35rem; color: inherit; text-decoration: none; }
.project-link:hover, .project-link:focus-visible { border-color: #174e9d; }
.project-link strong { color: #174e9d; font-size: 1.12rem; }
.project-link span, dt, small, summary span { color: #586578; }
.path, code, pre { overflow-wrap: anywhere; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 16rem), 1fr)); gap: 0.8rem; }
dd { margin: 0.25rem 0 0; }
dt { font-size: 0.9rem; }
.sequence + .sequence { margin-top: 0.8rem; }
.sequence h3 { margin: 0 0 0.6rem; font-size: 1rem; }
.element { border-top: 1px solid #e1e5ea; padding: 0.65rem 0.25rem; }
.element > summary { line-height: 1.8; overflow-wrap: anywhere; }
.element > summary > span { display: inline-block; margin-inline-start: 0.75rem; }
.table-scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: 0.45rem; border-bottom: 1px solid #e1e5ea; }
small { display: block; }
.properties { margin-top: 0.8rem; }
.asset-items { margin: 0; padding-inline-start: 1.1rem; }
.asset-items li + li { margin-top: 0.4rem; }
.material-analysis { min-width: 12rem; max-width: 22rem; }
.material-analysis details p { max-height: 8rem; overflow-y: auto; margin: 0.25rem 0 0; }
.script-chapter { margin-top: 0.9rem; }
.script-chapter h3 { margin: 0 0 0.25rem; font-size: 1rem; }
.script-time { white-space: nowrap; }
.script-text { min-width: 12rem; white-space: pre-wrap; overflow-wrap: anywhere; }
.script-editor fieldset { display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: 0.75rem; border: 0; padding: 0; }
.script-editor label { display: grid; align-content: start; gap: 0.25rem; }
.script-editor label:first-child, .script-editor-actions { grid-column: 1 / -1; }
.script-editor-actions { display: flex; gap: 0.5rem; }
pre { background: #f6f7fa; border-radius: 0.35rem; padding: 0.75rem; white-space: pre-wrap; }
</style>
