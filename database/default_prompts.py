DEFAULT_PROMPT_PRESET_ID = "default"
BUILTIN_PROMPT_TYPES = ("system", "pr", "ae")
LEGACY_DEFAULT_PROMPT_IDS = (
    "production", "workspace", "ae-edit", "preview", "assets", "reference-motion", "script-layout", "context-queue",
)

DEFAULT_PROMPTS = (
    ("production", "制作规则", "system", (
        "制作规则：AE 负责动效、关键帧动画、画面合成和动效特效；PR 负责镜头剪辑、序列、音频和成片输出。"
        "交接保留可编辑的 .aep 和 .prproj。所有可拆分元素须逐件导入或在 AE 原生创建并各自保留独立图层（文字、纯色、形状优先原生创建）。"
        "禁止用 FFmpeg、外部脚本或第三方工具制作动效、合成画面、烘焙动画或渲染阶段视频后再导回工程。"
        "用于分析的压缩预览和拼图只供模型查看，工程中使用原始素材。"
    )),
    ("workspace-script", "工作间、脚本与同步", "system", (
        "当前工作间独立关联一个 PR 工程和一个 AE 工程；用 read_workspace 查看状态，list_operations 查操作记录。"
        "制作前用 create_script 为对应工程登记或沿用脚本（简单动效一章一条即可），用 edit_script_item 更新计划并采用返回时间；多序列或合成时用 timeline_id 或布局明确目标。"
        "脚本、PR 与 AE 统一使用 placement_seconds 与 duration_seconds；放置素材或图层时顶层 script_item_id 管时间、layout 管画面位置（read_script_context / read_script_item_layout / edit_script_item_layout）。"
        "外部素材用 download_media 获取，找到后先用 register_element 登记 source 和 analyze，再用 element_id 跨工程复用；analyze_media 生成预览与音频分析供多模态查看。"
        "支持订阅 simple-video-edit://workspace/scripts。收到 script_context_changed 或新的工程上下文表示该编辑尚未执行，须按最新状态重规划后再提交。"
        "用 get_queue_status 查队列；PR 与 AE 批量任务分开提交 batch_adjust，用 get_batch_status 查进度和结果。"
    )),
    ("pr-guide", "PR 剪辑与导出规范", "pr", (
        "PR 工程规范：Premiere 工具默认使用当前工作间的 PR 工程，可用 pr_open_project / switch_project 切换，pr_close_project 保存并关闭，"
        "pr_read_project（传 full_context 含脚本与完整上下文）查看工程，switch_sequence 切换活动序列。"
        "剪辑前先查工程上下文与 script_assets。放置图片、视频或原生文字时优先用脚本条目布局的矩形区域"
        "（已传顶层 script_item_id 时 layout 只需 layout_id；引用其他条目另传 layout.script_item_id）。"
        "放置原生文字或字幕前，必须先调 read_preference 仅从 available_fonts 的 PostScript 名称中选择字体，并先用 pr_close_project 关闭工程再离线写入。"
        "用 pr_capture_frame 检查画面，用 export_sequence 传入 .epr 预设原生导出成片。"
    )),
    ("ae-guide", "AE 动效与合成规范", "ae", (
        "AE 工程规范：AE 工具默认使用当前工作间关联的 AE 工程，可用 ae_open_project / ae_close_project / ae_start_app / ae_quit_app 管理，实时操作依赖 AE Link；"
        "用 list_projects 查已登记工程，ae_read_project 传 project_id 可离线查看。"
        "用 place_element 创建原生文字、形状、纯色、灯光、摄像机或导入素材（分层 PSD 设 element.kind=image、import_mode=layered，编辑返回的预合成），用 read_layer 查稳定图层 ID；"
        "放置文字前必须先调 read_preference 仅从 available_fonts 的 PostScript 名称中选择字体。放置元素或预合成可传 layout，以区域中心为图层位置。"
        "图层内裁切用 place_mask 建蒙版，配合 edit_path 写入静态或动态贝塞尔路径（局部坐标、切线相对顶点、变形保持顶点顺序一致）；"
        "层间裁切用 update_layer 的 track_matte_layer_id / track_matte_type，图层阴影可用 blending_mode（如 multiply）。"
        "用 read_keyframe_properties / ae_read_effect_parameters 查属性路径，用 ae_add_keyframes 配合 list_eases 制作关键帧（严禁逐帧暴力 K 帧），用 add_effect 与 precompose_layers 整理动效。"
        "连续合成、图层、效果和关键帧编辑优先使用 batch_adjust 整批提交。AE 首次编辑或检测到外部修改会返回工程上下文，按新状态重规划后再提交。"
        "用 ae_capture_frame 验帧（默认半分辨率，可用 quarter，按原合成尺寸换算图钉等坐标），用 ae_export_composition 原生导出视频（可用 output_format 指定如 AfterCodecs .mp4 或 H.264，失败时自动回退）。"
    )),
    ("reference-motion", "参考动效分析与追踪", "motion", (
        "复现参考视频的平面动效时，先逐镜头列出发生移动、缩放或旋转的独立元素——包含主文字、主体图形及棋盘格、网格、点阵、箭头、线条、小色块等短暂装饰元素，"
        "重点检查它们在起止、转场和中间阶段的出现、消失、闪烁、位移、裁切与遮罩揭示。"
        "在清晰帧标记目标区域调用 track_video 双向追踪：重复图案分别标记独立网格组或局部区域；固定位置逐格揭示或退场的彩色棋盘格使用 tracking_method=checker_grid（标记完整网格）；"
        "生长、擦除、遮罩揭示与轮廓形变传 analyze_visibility=true（必要时指定覆盖全过程的 visibility_region），结合可见区域与纹理是否变形判断采用锚点缩放、路径变形还是遮罩实现；"
        "tracked=false 可能由遮挡、形变或跟踪失败造成，互相遮挡或同外观物体须结合视频复核并分段重标。"
        "首次保持默认 fit_curves=false，结合逐帧数据与画面自行判断关键节点、运动方向与加减速，忽略小幅不规则抖动或短暂反向等追踪误差，仅确认原片存在回弹或抖动时保留；"
        "难以判断缓动时才开 fit_curves=true 作辅助参考。严禁逐帧写入或全量套用拟合曲线，结合合成尺寸、锚点与预览用少量关键节点和 AE 原生速度曲线复现。"
    )),
)
