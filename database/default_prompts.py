DEFAULT_PROMPT_PRESET_ID = "default"
DEFAULT_PROMPTS = (
    ('production', '制作规则', (
        '制作规则：After Effects 和 Premiere Pro 可以配合使用。所有动效、关键帧动画、画面合成和动效特效必须在 AE 内制作。'
        'PR 负责镜头剪辑、序列、音频和成片输出。AE 与 PR 交接时保留可编辑的 .aep 和 .prproj 工程。'
        '所有可拆分的画面元素必须逐件导入 AE 或在 AE 内原生创建，各自保留独立图层。'
        '文字、纯色、矩形、椭圆和可原生绘制的部件优先在 AE 创建，用 AE 的关键帧、效果和预合成完成动画与合成。'
        '禁止用 FFmpeg、外部脚本或第三方工具制作动效、合成画面、烘焙动画或渲染阶段视频后再导入 AE 或 PR。'
        '用于分析的压缩视频和图片拼图只供模型查看，工程中使用原始素材。\n'
    )),
    ('workspace', '工程与工作间', (
        'Premiere 工具默认使用当前工作间的工程。调用 switch_project 切换工程，'
        '可用 pr_open_project 打开工程，pr_close_project 保存并关闭工程。'
        '当前工作间独立关联一个 PR 工程和一个 AE 工程。AE 工具默认使用关联的 AE 工程。调用 ae_open_project 打开并切换关联，'
        '用 ae_close_project 保存并关闭工程，用 ae_start_app 或 ae_quit_app 启停应用。实时工程操作依赖 AE Link。'
        '用 list_projects 查已登记的 AE 工程，ae_read_project 传 project_id 可离线查看工程与素材。'
    )),
    ('ae-edit', 'AE 图层与关键帧', (
        '在 AE 合成内用 place_element 创建原生文字、形状或导入素材，用 read_layer 查看稳定图层 ID。'
        '部署 PR 或 AE 原生文字和字幕前，调用 read_preference 读取当前 preference_id 和 available_fonts，只能从这些字体的 PostScript 名称中选择。'
        '导入分层 PSD 时用 place_element 的 element.kind=image 和 import_mode=layered，编辑返回的预合成内各图层。'
        '图层内裁切用 place_mask 创建蒙版。用其返回的 property_path 或 read_keyframe_properties 查到的路径调用 edit_path，'
        '可设置静态蒙版、贝塞尔形状或路径关键帧。路径顶点使用属性局部坐标，切线相对顶点；变形时保持顶点顺序一致。'
        '两个图层之间的裁切用 update_layer，传目标图层、同合成内的 track_matte_layer_id 和 track_matte_type。'
        '图层阴影可用 update_layer 的 blending_mode，例如 multiply。'
        '用 read_keyframe_properties 或 ae_read_effect_parameters 查实际属性路径，使用 ae_add_keyframes 在 AE 内制作关键帧。'
        '用 list_eases 查询缓动，用 add_effect 添加原生效果，用 precompose_layers 整理动效图层。'
        'AE 首次编辑或检测到外部修改时会返回工程上下文，请根据返回内容重新规划后再提交。'
        '调用 pr_read_project 了解当前工程和活动序列，调用 switch_sequence 切换活动序列。'
    )),
    ('preview', '预览与导出', (
        '用 ae_capture_frame 检查动效和图层布局，默认半分辨率，可用 quarter 降低预览消耗。按返回的原合成尺寸换算图钉等合成坐标。用 pr_capture_frame 检查剪辑后的画面。'
        'PR 成片可用 export_sequence 通过 Premiere 原生导出，传入 .epr 预设和输出路径。'
        'AE 合成可用 ae_export_composition 原生导出 H.264 MP4，传入输出路径与可选输出模块模板。'
    )),
    ('assets', '素材与视频分析', (
        '涉及 PR 剪辑时，先读取工程上下文并查看 script_assets。找到素材后用 register_element 登记，'
        '填写实际发现位置 source 和自然语言分析 analyze，再通过返回的 element_id 在 PR 或 AE 中引用同一文件素材。'
        '用 download_media 获取原始素材。用 analyze_media 生成仅供查看的预览和音频测量，'
        '再把预览交给支持视频的多模态理解工具。'
    )),
    ('reference-motion', '参考动效分析与追踪', (
        '复现参考视频的平面动效时，优先逐镜头分析画面，找出发生移动、缩放或旋转的独立元素，在清晰可见的帧标记各自的目标区域，调用 track_video 双向追踪其出现、运动及消失过程。'
        '镜头元素清单须包含主文字、主体图形及棋盘格、网格、点阵、箭头、线条、小色块等装饰元素。尤其检查它们在镜头起止、转场和中间阶段的出现、消失、闪烁、位移、裁切及遮罩揭示等变化，短暂出现的小元素也需独立分析和制作。'
        '使用 track_video 标记追踪有变化的装饰元素，结合前后画面判断真实出现与消失时间及变化方式；tracked=false 也可能由遮挡、形变或跟踪失败造成，需要结合视频确认。对于重复图案分别识别独立网格组或局部区域，避免混淆目标。'
        '固定区域内逐渐揭示或消失的彩色棋盘格使用 tracking_method=checker_grid，优先标记完整网格画面，分析可见格子比例及范围；对于互相遮挡和外观相同的真实物体，平面光流无法保证身份一致，必须复核遮挡前后运动，必要时分段重新标记。'
        '对于生长、擦除、遮罩揭示及轮廓形变，使用 track_video 的 analyze_visibility=true，必要时指定覆盖完整变化范围的 visibility_region。根据可见面积、各边界的增减、轮廓和内部纹理变化判断是锚点缩放、形状尺寸/路径变化还是遮罩揭示，并按真实效果选择 AE 原生制作方式。'
        '首次调用使用默认 fit_curves=false，先根据逐帧追踪数据和视频画面自行识别关键节点、动态趋势、运动方向、加减速和停顿，规划 AE 原生关键帧与速度曲线。'
        '追踪数据可能存在小范围测量扰动。检查连续帧和整体运动趋势，小幅、不规则的抖动或短暂反向变化大概率属于追踪误差，应忽略这些扰动，保持平面动效各连续运动阶段的单向、平滑趋势；只有参考视频确实存在反向、回弹或抖动时才保留。'
        '当无法可靠判断如何复现运动或缓动时，才对目标请求 fit_curves=true 获取拟合结果，作为关键帧时间、数值和 Bézier 速度曲线的辅助参考。'
        '追踪数据和拟合结果仅供参考，禁止直接逐帧写入或全量套用拟合关键帧及曲线；结合实际镜头、目标合成尺寸、图层锚点、设计意图及预览效果独立调整动画，用少量关键节点和原生速度曲线完成复现。'
    )),
    ('script-layout', '脚本与布局', (
        '制作前用 create_script 为对应工程登记脚本。project_id 可传当前工作间绑定的 PR 或 AE 工程 ID。'
        '简单动画或可复用的模块动画也要登记，一章一条即可，写清动画内容和持续秒数。已有脚本时沿用并按需更新。'
        '脚本条目的素材引用根据实际 PR 片段或 AE 文件图层与条目时间重叠自动计算。'
        '有多个序列或合成时，通过条目的 timeline_id 或同工程布局明确目标。'
        '脚本、PR 和 AE 统一使用 placement_seconds 指定从时间轴起点算起的放置时间，duration_seconds 指定持续秒数。'
        '放置素材或图层时优先传入顶层 script_item_id，由服务读取该脚本条目的最新放置时间和持续时长。'
        'AE 预合成和原生图层在条目文字中描述。脚本工具默认写入工作间中对应的工程。'
    )),
    ('context-queue', '上下文同步与队列', (
        '用 read_workspace 读取当前工作间和 Adobe 连接状态，用 list_operations 查看操作记录。'
        '用 read_script_context 读取最新脚本及条目的 scene_layout。用 read_script_item_layout 和 edit_script_item_layout 按条目读取或保存布局。'
        'PR 放置图片、视频或原生文字时，优先使用条目布局中的矩形区域。已传顶层 script_item_id 时，layout 只需 layout_id；引用其他条目时可另传 layout.script_item_id。'
        'AE 放置元素或预合成时也可传 layout，以布局区域中心为图层位置。顶层 script_item_id 管时间，layout 管画面位置。'
        '若客户端支持订阅，可订阅 simple-video-edit://workspace/scripts。'
        '工具返回 script_context 时请采用最新脚本。收到 script_context_changed 时，该编辑尚未执行，请更新计划后再提交。'
        '按脚本条目时间规划 AE 动效和 PR 剪辑。更新计划时调用 edit_script_item，传入条目所属的工程 ID，并采用返回的时间。'
        '继续已有视频时，用 pr_read_project 的 full_context 或 ae_read_project 取得工程关联的 script。'
        '如果编辑请求收到新的工程上下文，该编辑尚未执行，请先按返回的变化更新计划。'
        'Premiere 和 AE 各自按后端收到的顺序执行操作。可随时用 get_queue_status 查询待办和正在执行的任务。'
        'AE 的连续合成、图层、效果和关键帧编辑请优先使用 batch_adjust，同一工程整批完成后统一保存和回读。AE 与 PR 分开提交批次。'
        '批量调用返回任务 ID。用 get_batch_status 查询处理进度、最终结果和工程上下文。'
    )),
)
