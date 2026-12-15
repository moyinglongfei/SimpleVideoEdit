<script>
export const actionLabels = {
  ae_start_app: '启动 After Effects',
  ae_quit_app: '退出 After Effects',
  ae_open_project: '打开 AE 工程',
  ae_close_project: '保存并关闭 AE 工程',
  ae_create_project: '新建 AE 工程',
  ae_create_script: '新建 AE 脚本',
  ae_edit_script_item: '编辑 AE 脚本条目',
  ae_read_project: '读取 AE 工程',
  list_projects: '列出 AE 工程',
  update_project: '更新 AE 工程',
  ae_save_project: '手动保存 AE 工程',
  ae_change: 'AE 内编辑',
  delete_project: '删除 AE 工程',
  create_composition: '新建 AE 合成',
  switch_composition: '切换 AE 合成',
  ae_capture_frame: '抓取 AE 预览帧',
  place_precomposition: '放置 AE 预合成',
  precompose_layers: '将 AE 图层组合为预合成',
  place_element: '放置 AE 素材或原生元素',
  place_mask: '创建 AE 蒙版',
  edit_path: '编辑 AE 路径',
  read_layer: '读取 AE 图层',
  update_layer: '更新 AE 图层',
  copy_layer: '复制 AE 图层',
  move_layer: '移动 AE 图层到另一合成',
  ae_read_effects: '同步 AE 效果目录',
  ae_read_effect_parameters: '读取 AE 效果参数',
  add_effect: '添加 AE 效果',
  update_effect: '更新 AE 效果',
  delete_effect: '删除 AE 效果',
  read_animation_presets: '读取 AE 动画预设',
  apply_animation_preset: '应用 AE 动画预设',
  list_eases: '读取 AE 缓动合集',
  read_keyframe_properties: '读取 AE 可动画属性',
  ae_add_keyframes: '编辑 AE 关键帧',
  delete_layer: '删除 AE 图层',
  pr_create_project: '新建工程',
  pr_create_script: '新建脚本',
  pr_edit_script_item: '编辑脚本条目',
  switch_project: '切换工程',
  pr_open_project: '打开工程',
  pr_close_project: '关闭工程',
  pr_start_app: '启动 Premiere',
  pr_quit_app: '退出 Premiere',
  restart_app: '重启 Premiere',
  pr_read_project: '读取工程',
  pr_read_effects: '同步效果目录',
  pr_read_effect_parameters: '读取效果参数',
  organize_assets: '整理素材箱',
  create_sequence: '创建序列',
  switch_sequence: '切换序列',
  pr_capture_frame: '抓取预览帧',
  export_sequence: '导出 Premiere 序列',
  place_image: '放置图片',
  place_video: '放置视频',
  place_audio: '放置音频',
  place_text: '放置原生文字',
  place_subtitle: '放置原生字幕',
  place_adjustment_layer: '放置调整图层',
  analyze_audio: '音频分析',
  analyze_media: '分析素材',
  download_media: '下载素材',
  register_element: '登记素材',
  pr_add_keyframes: '添加关键帧',
  add_clip_effect: '添加片段效果',
  move_clip_to_track: '移动片段轨道',
  read_clip: '查询片段',
  move_clip: '移动片段位置',
  cut_clip: '裁剪片段',
  set_clip_speed: '调整片段速度',
  edit_clip_properties: '编辑片段画面',
  copy_clip: '复制片段',
  delete_clip: '删除片段',
  add_transition: '添加转场',
  batch_adjust: '批量调整',
  pr_save_project: '手动保存工程',
  premiere_sync: '同步 Premiere 工程',
}
</script>

<script setup>
defineProps({
  operations: { type: Array, required: true },
  showProject: { type: Boolean, default: true },
})

const statuses = { succeeded: '成功', failed: '失败', save_failed: '保存失败' }
const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'medium' })
</script>

<template>
  <p v-if="!operations.length">暂无操作记录。</p>
  <div v-else class="table-scroll">
    <table>
      <thead>
        <tr>
          <th scope="col">完成时间</th>
          <th scope="col">操作</th>
          <th v-if="showProject" scope="col">工程</th>
          <th scope="col">结果</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="operation in operations" :key="operation.id">
          <td><time :datetime="operation.finished_at">{{ dateFormat.format(new Date(operation.finished_at)) }}</time></td>
          <td>
            {{ actionLabels[operation.action] ?? operation.action }}
            <details>
              <summary>明细</summary>
              <small>{{ operation.action }} · #{{ operation.id }}</small>
              <small>开始于 {{ dateFormat.format(new Date(operation.started_at)) }}</small>
              <pre v-if="Object.keys(operation.arguments).length">{{ JSON.stringify(operation.arguments, null, 2) }}</pre>
            </details>
          </td>
          <td v-if="showProject">{{ operation.project_path ?? '—' }}</td>
          <td>
            {{ statuses[operation.status] ?? operation.status }}
            <small v-if="operation.error_code">{{ operation.error_code }}</small>
            <small v-if="operation.arguments.transition_changes?.length">{{ operation.arguments.transition_changes.length }} 个转场受影响</small>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.table-scroll { overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td {
  border-bottom: 1px solid #e1e5ea;
  padding: 0.65rem 0.75rem;
  text-align: left;
  vertical-align: top;
  overflow-wrap: anywhere;
}
time { white-space: nowrap; }
small { display: block; color: #586578; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
