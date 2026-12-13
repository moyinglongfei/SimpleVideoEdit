export const kinds = {
  image: '图片', video: '视频', audio: '音频', subtitle: '字幕', text: '文字',
  graphic: '图形', adjustment_layer: '调整图层', animation: '动画', effect: '特效', sequence: '序列',
  project: '工程文件', folder: '文件夹', other: '其他',
  shape: '形状', null: '空对象', solid: '纯色', precomposition: '预合成', camera: '摄像机', light: '灯光', footage: '素材',
}

const dateFormat = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'medium', timeStyle: 'medium' })
const numberFormat = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 3 })

export const date = (value) => value ? dateFormat.format(new Date(value)) : '—'
export const number = (value, unit = '') => value == null ? '—' : `${numberFormat.format(value)}${unit}`
export const projectUrl = (id) => `#/projects/${encodeURIComponent(id)}`
export const aeProjectUrl = (id) => `#/ae/projects/${encodeURIComponent(id)}`
