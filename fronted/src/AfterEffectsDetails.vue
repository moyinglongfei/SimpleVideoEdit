<script setup>
import { computed } from 'vue'
import { aeProjectUrl, date, kinds, number, projectUrl } from './catalogFormat.js'

const props = defineProps({ project: { type: Object, required: true } })
const compositions = computed(() => props.project.compositions ?? [])
const compNames = computed(() => new Map(compositions.value.map((comp) => [comp.comp_id, comp.name])))
const compName = (id) => id == null ? '—' : (compNames.value.get(id) ?? `合成 ${id}`)
const folders = computed(() => props.project.folders ?? [])
const folderPaths = computed(() => {
  const byId = new Map(folders.value.map((folder) => [folder.folder_id, folder]))
  return new Map(folders.value.map((folder) => {
    const names = [], seen = new Set()
    let current = folder
    while (current && !seen.has(current.folder_id)) {
      names.unshift(current.name)
      seen.add(current.folder_id)
      current = byId.get(current.parent_folder_id)
    }
    return [folder.folder_id, names.join(' / ')]
  }))
})
const folderPath = (id) => folderPaths.value.get(id) ?? `文件夹 ${id}`
const layerName = (layers, id) => layers.find((layer) => layer.layer_id === id)?.name ?? `图层 ${id}`
const seconds = (value) => number(value, ' 秒')
const display = (value) => value == null ? '—' : typeof value === 'object' ? JSON.stringify(value) : String(value)
const pathLabel = (path) => path?.join(' / ') || '—'
const easeLabel = (handles) => handles?.map(({ speed, influence }) =>
  `${number(speed)} / ${number(influence, '%')}`).join(' · ') || '—'
const interpolationNames = { bezier: '贝塞尔', linear: '线性', hold: '定格' }
const transformNames = {
  anchor_point: '锚点', position: '位置', position_x: '位置 X', position_y: '位置 Y', position_z: '位置 Z',
  scale_percent: '缩放', rotation_degrees: '旋转', rotation_x_degrees: '旋转 X', rotation_y_degrees: '旋转 Y',
  orientation_degrees: '方向', opacity_percent: '不透明度',
}
</script>

<template>
  <section class="panel" aria-labelledby="ae-project-info">
    <h2 id="ae-project-info">AE 工程信息</h2>
    <dl>
      <div><dt>工程路径</dt><dd class="wrap">{{ project.project_path }}</dd></div>
      <div><dt>工程 ID</dt><dd><code>{{ project.project_id }}</code></dd></div>
      <div><dt>编辑版本</dt><dd>{{ project.edit_version ?? '—' }}</dd></div>
      <div><dt>AE 原生修订</dt><dd>{{ project.revision ?? '—' }}</dd></div>
      <div><dt>活动合成</dt><dd>{{ compName(project.active_comp_id) }}</dd></div>
      <div><dt>色深</dt><dd>{{ number(project.bits_per_channel, ' bit/通道') }}</dd></div>
      <div><dt>最近编辑</dt><dd>{{ date(project.edited_at) }}</dd></div>
      <div><dt>最近保存</dt><dd>{{ date(project.saved_at) }}</dd></div>
    </dl>
    <p v-if="project.dirty">上次快照包含尚未保存的改动。</p>
  </section>

  <section aria-labelledby="ae-compositions">
    <h2 id="ae-compositions">合成（{{ compositions.length }}）</h2>
    <p v-if="!compositions.length">暂无已同步的合成。</p>
    <details v-for="comp in compositions" :key="comp.comp_id" class="panel composition"
      :open="comp.comp_id === project.active_comp_id">
      <summary><strong>{{ comp.name }}</strong><span>#{{ comp.comp_id }} · {{ comp.layer_count }} 个图层</span></summary>
      <dl>
        <div><dt>画面</dt><dd>{{ comp.width }} × {{ comp.height }} px · {{ number(comp.frame_rate, ' fps') }}</dd></div>
        <div><dt>合成时长</dt><dd>{{ seconds(comp.duration_seconds) }}</dd></div>
        <div><dt>时间码起点</dt><dd>{{ seconds(comp.display_start_seconds) }}<template v-if="comp.drop_frame"> · 丢帧时间码</template></dd></div>
        <div><dt>像素宽高比</dt><dd>{{ number(comp.pixel_aspect) }}</dd></div>
        <div><dt>上级合成</dt><dd>{{ comp.parent_comp_ids?.map(compName).join('、') || '—' }}</dd></div>
      </dl>
      <p v-if="!comp.layers?.length">暂无已同步的图层。</p>
      <details v-for="layer in comp.layers" :key="layer.layer_id ?? layer.index" class="layer">
        <summary>
          <strong>{{ layer.index }} · {{ layer.name }}</strong>
          <span>{{ kinds[layer.kind] ?? layer.kind }} · {{ seconds(layer.in_point_seconds) }}–{{ seconds(layer.out_point_seconds) }}</span>
          <span v-if="layer.locked">锁定</span>
          <span v-if="layer.enabled === false">已关闭</span>
        </summary>
        <dl>
          <div><dt>图层 ID</dt><dd><code>{{ layer.layer_id ?? '—' }}</code></dd></div>
          <div v-if="layer.element_id"><dt>素材 ID</dt><dd><code>{{ layer.element_id }}</code></dd></div>
          <div v-if="layer.source"><dt>来源</dt><dd class="wrap">{{ layer.source.path ?? layer.source.name }}<template v-if="layer.source.missing"> · 缺失</template></dd></div>
          <div v-if="layer.parent_layer_id != null"><dt>父图层</dt><dd>{{ layerName(comp.layers, layer.parent_layer_id) }} · #{{ layer.parent_layer_id }}</dd></div>
          <div v-if="layer.track_matte_layer_id != null"><dt>轨道遮罩</dt><dd>{{ layerName(comp.layers, layer.track_matte_layer_id) }} · #{{ layer.track_matte_layer_id }} · {{ layer.track_matte_type }}</dd></div>
          <div v-if="layer.blending_mode"><dt>混合模式</dt><dd>{{ layer.blending_mode }}</dd></div>
          <div><dt>起点 / 伸缩</dt><dd>{{ seconds(layer.start_time_seconds) }} / {{ number(layer.stretch_percent, '%') }}</dd></div>
          <div v-if="layer.edit_version != null"><dt>图层版本</dt><dd>{{ layer.edit_version }} · {{ date(layer.edited_at) }}</dd></div>
          <div v-if="layer.has_audio"><dt>音频</dt><dd>{{ layer.audio_enabled ? '启用' : '静音' }}</dd></div>
          <div v-if="layer.three_d_layer || layer.time_remap_enabled"><dt>图层状态</dt><dd>{{ [layer.three_d_layer && '3D', layer.time_remap_enabled && '时间重映射'].filter(Boolean).join(' · ') }}</dd></div>
          <div v-if="layer.text != null"><dt>文字</dt><dd class="wrap">{{ layer.text }}<small v-if="layer.text_style">{{ layer.text_style.font }} · {{ number(layer.text_style.font_size, ' px') }}</small></dd></div>
        </dl>
        <details v-if="Object.keys(layer.transform ?? {}).length" class="property">
          <summary>变换属性</summary>
          <dl>
            <div v-for="(entry, key) in layer.transform" :key="key">
              <dt>{{ transformNames[key] ?? key }}</dt>
              <dd>{{ display(entry.value) }}<template v-if="entry.keyframe_count"> · {{ entry.keyframe_count }} 帧</template><template v-if="entry.expression_enabled"> · 表达式</template></dd>
            </div>
          </dl>
        </details>
        <details v-if="layer.animation?.length" class="property">
          <summary>动画属性（{{ layer.animation.length }}）</summary>
          <details v-for="item in layer.animation" :key="JSON.stringify(item.property_path)" class="property">
            <summary>{{ item.name }} · {{ item.keyframe_count }} 帧</summary>
            <code>{{ pathLabel(item.property_path) }}</code>
            <p v-if="item.expression_enabled" class="wrap">{{ item.expression }}</p>
            <div v-if="item.keyframes?.length" class="table-scroll">
              <table>
                <thead><tr><th>时间</th><th>值</th><th>入 / 出插值</th><th>入速度 / 影响</th><th>出速度 / 影响</th></tr></thead>
                <tbody><tr v-for="key in item.keyframes" :key="key.time_seconds">
                  <td>{{ seconds(key.time_seconds) }}</td><td class="wrap">{{ display(key.value) }}</td>
                  <td>{{ interpolationNames[key.in_interpolation] ?? '—' }} / {{ interpolationNames[key.out_interpolation] ?? '—' }}</td>
                  <td>{{ easeLabel(key.in_ease) }}</td><td>{{ easeLabel(key.out_ease) }}</td>
                </tr></tbody>
              </table>
            </div>
          </details>
        </details>
        <details v-if="layer.effects?.length" class="property">
          <summary>效果（{{ layer.effects.length }}）</summary>
          <details v-for="effect in layer.effects" :key="effect.index" class="property">
            <summary>{{ effect.index }} · {{ effect.name }}<span v-if="effect.enabled === false">已关闭</span></summary>
            <code>{{ effect.match_name }}</code>
            <div v-if="effect.parameters?.length" class="table-scroll">
              <table>
                <thead><tr><th>参数路径</th><th>值</th></tr></thead>
                <tbody><tr v-for="parameter in effect.parameters" :key="JSON.stringify(parameter.property_path)">
                  <td><code>{{ pathLabel(parameter.property_path) }}</code></td><td class="wrap">{{ display(parameter.value) }}</td>
                </tr></tbody>
              </table>
            </div>
          </details>
        </details>
      </details>
    </details>
  </section>

  <section class="panel" aria-labelledby="ae-materials">
    <h2 id="ae-materials">AE 素材（{{ project.elements?.length ?? 0 }}）</h2>
    <p v-if="!project.elements?.length">暂无已登记的素材。</p>
    <div v-else class="table-scroll">
      <table>
        <thead><tr><th>素材 / 类型</th><th>AE 文件夹</th><th>其他关联工程</th><th>来源 / 分析</th></tr></thead>
        <tbody><tr v-for="element in project.elements" :key="element.element_id">
          <td class="wrap">{{ element.path ?? kinds[element.kind] ?? element.kind }}<small>{{ kinds[element.kind] ?? element.kind }} · <code>{{ element.element_id }}</code></small></td>
          <td>{{ element.ae_projects?.[project.project_id]?.map(folderPath).join('、') || '项目根目录' }}</td>
          <td class="wrap">
            <small v-for="id in element.pr_project_ids" :key="`pr-${id}`"><a :href="projectUrl(id)">PR · {{ id }}</a></small>
            <small v-for="id in (element.ae_project_ids ?? []).filter((id) => id !== project.project_id)" :key="`ae-${id}`"><a :href="aeProjectUrl(id)">AE · {{ id }}</a></small>
          </td>
          <td class="wrap">{{ element.analyze ?? '—' }}<small v-if="element.source">{{ element.source }}</small></td>
        </tr></tbody>
      </table>
    </div>
    <details v-if="folders.length" class="property">
      <summary>项目面板文件夹（{{ folders.length }}）</summary>
      <ul><li v-for="folder in folders" :key="folder.folder_id">{{ folderPath(folder.folder_id) }} · #{{ folder.folder_id }}</li></ul>
    </details>
  </section>
</template>

<style scoped>
.panel { padding: 1rem; border: 1px solid #e1e5ea; border-radius: 0.6rem; background: #fff; }
.composition + .composition { margin-top: 0.8rem; }
.layer { border-top: 1px solid #e1e5ea; padding: 0.65rem 0; }
summary { line-height: 1.7; overflow-wrap: anywhere; }
summary span { display: inline-block; margin-inline-start: 0.75rem; }
dt, small, summary span { color: #586578; font-size: 0.875rem; }
dl { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); gap: 0.8rem; }
dd { margin: 0.25rem 0 0; }
small { display: block; }
.wrap, code { overflow-wrap: anywhere; }
.property { margin-top: 0.65rem; }
.table-scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { text-align: left; vertical-align: top; padding: 0.45rem; border-bottom: 1px solid #e1e5ea; }
</style>
