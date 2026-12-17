CAPTURE_FRAME_FAILURES = {
    "project_mismatch": (409, "当前激活的工程与请求不一致。"),
    "no_sequence": (409, "请先在 Premiere Pro 中打开目标序列。"),
    "sequence_mismatch": (409, "当前激活的序列与请求不一致。"),
    "frame_out_of_range": (422, "时间点须位于序列范围内，结束点不包含在内。"),
    "frame_seek_failed": (502, "Premiere Pro 未能定位到指定帧。"),
    "frame_export_unavailable": (501, "当前 Premiere Pro 没有提供可用的 QE 单帧导出接口。"),
    "frame_export_failed": (502, "Premiere Pro 未能导出完整的 PNG 预览。"),
    "frame_playhead_restore_failed": (502, "导出后未能恢复播放头的位置。"),
}


ELEMENT_FAILURES = {
    "no_project": (409, "请先在 Premiere Pro 中打开并保存工程。"),
    "no_sequence": (409, "请先在 Premiere Pro 中打开目标序列。"),
    "project_mismatch": (409, "当前激活的工程与请求不一致。"),
    "sequence_mismatch": (409, "当前激活的序列与请求不一致。"),
    "clip_mismatch": (409, "目标片段所用的素材已变化，请重试。"),
    "clip_not_found": (404, "当前序列的指定轨道类型中找不到此片段 ID。"),
    "clip_snapshot_failed": (502, "未能取得该片段对应的工程版本。"),
    "track_not_found": (422, "目标视频轨或音频轨不存在，请检查轨道编号。"),
    "track_locked": (409, "目标轨道已锁定。"),
    "track_occupied": (409, "放置会覆盖已有片段，请选择空闲的时间范围。"),
    "invalid_time": (422, "起点或时长超出当前序列支持的范围。"),
    "invalid_source_start": (422, "截取入点须位于素材的可用出点之前。"),
    "invalid_duration": (422, "从截取入点开始，素材的可用时长不足。"),
    "media_import_failed": (422, "Premiere Pro 无法导入此素材，请检查文件格式。"),
    "unsupported_media": (422, "无法识别可用的媒体素材。请检查是否离线或附带代理文件。"),
    "unsupported_property": (422, "目标片段不支持所选属性。"),
    "layout_source_size_unavailable": (422, "无法从 Premiere 读取素材宽高，不能自动适配此布局区域。"),
    "layout_canvas_size_changed": (409, "序列画布尺寸已变化，请同步工程并重新读取布局。"),
    "animated_property": (409, "目标属性带有关键帧，请在 Premiere Pro 中编辑关键帧。"),
    "keyframe_not_supported": (422, "该片段属性不支持关键帧。"),
    "keyframe_value_type": (422, "关键帧的值与实际参数类型或数组长度不一致。"),
    "effect_component_not_found": (404, "片段上找不到指定的效果组件。"),
    "effect_parameter_not_found": (404, "该效果组件上找不到指定的参数。"),
    "effect_parameter_mismatch": (409, "效果或参数已变化，请重新读取效果参数。"),
    "effect_parameter_snapshot_failed": (502, "未能取得该效果参数对应的工程版本。"),
    "keyframe_nonuniform_scale": (422, "片段使用非等比缩放，请先在 Premiere 启用等比缩放。"),
    "keyframe_speed_unsupported": (422, "当前关键帧工具支持正向 1 倍速的片段。"),
    "keyframe_outside_clip": (422, "关键帧须对齐到片段可见范围内的一帧，片段结束点不在范围内。"),
    "keyframe_duplicate_time": (422, "请求有多个关键帧对齐到同一帧。"),
    "keyframe_write_failed": (422, "Premiere 未确认关键帧已写入，本次改动已撤回。"),
    "qe_clip_unavailable": (501, "当前 Premiere 无法访问指定片段的 QE 编辑接口。"),
    "clip_effect_not_found": (404, "Premiere 中没有找到该轨道类型的效果。"),
    "clip_move_linked_group": (409, "目标片段关联了同类型的其他片段，无法单独换轨。"),
    "clip_edit_has_transition": (409, "该操作会影响原有转场，请先处理转场。"),
    "invalid_clip_cut": (422, "切点对齐到序列帧后必须位于目标片段内部。"),
    "invalid_clip_speed": (422, "请求的速度超出可用范围，或该片段不支持这种变速。"),
    "clip_timecode_unavailable": (422, "当前序列的时间显示方式不支持该片段操作。"),
    "clip_copy_failed": (422, "Premiere 未能在指定时间和轨道复制该片段。"),
    "transition_clips_not_adjacent": (422, "转场需要两个按时间顺序排列、同轨且首尾相接的片段。"),
    "transition_outside_clips": (422, "转场覆盖范围超出了两个片段的可见区间。"),
    "transition_insufficient_handles": (422, "片段的素材余量不足，无法覆盖请求的转场。"),
    "transition_not_found": (404, "Premiere 中没有找到该轨道类型的过渡效果。"),
    "transition_placement_failed": (422, "Premiere 未能按请求的时长和切点放置转场。"),
    "property_write_failed": (422, "Premiere Pro 无法应用请求的画面属性。"),
    "placement_failed": (502, "Premiere Pro 未能按请求放置或裁切片段。"),
    "adjustment_layer_not_found": (404, "找不到指定的原生调整图层素材。"),
    "adjustment_layer_creation_unavailable": (501, "此 Premiere 版本未提供调整图层创建接口。可先在项目面板新建一个调整图层，再由工具放置。"),
    "adjustment_layer_creation_unconfirmed": (502, "Premiere 未确认创建了唯一的新调整图层，请检查项目面板。"),
    "rollback_failed": (502, "Premiere Pro 无法确认已撤回本次操作，请检查当前序列。"),
    "invalid_media": (422, "请提供该工具支持的本地素材文件。"),
}

ORGANIZE_ASSETS_FAILURES = {
    "project_mismatch": (409, "当前激活的工程与请求不一致。"),
    "asset_item_changed": (409, "工程里的素材项已变化，请重新读取工程后再整理。"),
    "ambiguous_bin": (409, "同一位置存在同名素材箱，无法确定目标。"),
    "ambiguous_asset_placement": (422, "同一素材只能指定一个目标素材箱。"),
    "invalid_media": (422, "请输入可导入的本地素材文件。"),
}

CREATE_SEQUENCE_FAILURES = {
    "no_project": (409, "请先在 Premiere Pro 中打开或新建工程。"),
    "project_mismatch": (409, "当前激活工程的 ID 与请求不一致，请切换到目标工程。"),
    "sequence_api_unavailable": (503, "当前 Premiere Pro 版本未提供按预设创建序列的接口。"),
    "sequence_create_failed": (502, "Premiere Pro 无法创建或打开序列。请检查当前工程。"),
    "sequence_settings_mismatch": (422, "Premiere Pro 应用的序列设置与请求不一致，已移除本次创建的序列。"),
    "sequence_rollback_failed": (502, "创建序列时发生错误，无法确认已移除本次创建的序列。请检查当前工程。"),
}

SWITCH_SEQUENCE_FAILURES = {
    "project_mismatch": (409, "当前激活的工程与请求不一致。"),
    "sequence_not_found": (404, "当前工程中找不到指定序列。"),
    "sequence_activation_failed": (409, "Premiere 未激活目标序列，请检查目标时间轴。"),
}

SAVE_PROJECT_FAILURES = {
    "no_project": (409, "请先在 Premiere Pro 中打开已保存的工程。"),
    "project_mismatch": (409, "保存时当前激活的工程已变化。"),
    "project_save_failed": (502, "Premiere Pro 未确认工程已保存。"),
    "invalid_project_path": (422, "请打开本机 .prproj 工程。"),
}

PREMIERE_LIFECYCLE_FAILURES = {
    **SAVE_PROJECT_FAILURES,
    "project_close_failed": (409, "工程已保存，但 Premiere 未关闭目标工程。"),
    "premiere_recovery_save_failed": (502, "Premiere 未能将尚无路径的工程保存到 projects 目录。"),
    "premiere_projects_changed": (409, "保存后打开的工程发生变化，请重新提交退出或重启。"),
    "premiere_quit_failed": (502, "Premiere 未接受退出请求。"),
}

READ_PROJECT_FAILURES = {
    "project_mismatch": (409, "当前激活的工程与请求不一致。"),
    "invalid_project_path": (422, "请指定 Premiere Pro 的 .prproj 工程文件。"),
}
READ_PROJECT_PATH_MISMATCH = (409, "当前激活的工程与请求路径不一致。")

EXPORT_SEQUENCE_FAILURES = {
    "project_mismatch": READ_PROJECT_PATH_MISMATCH,
    "no_sequence": (409, "当前 Premiere 工程没有活动序列。"),
    "sequence_mismatch": (404, "在当前 Premiere 工程中找不到指定序列。"),
    "export_output_invalid": (422, "请提供带扩展名的输出文件绝对路径，且上级目录已存在。"),
    "export_output_exists": (409, "目标输出文件已存在，请使用新路径。"),
    "export_output_failed": (500, "无法将 Premiere 导出文件写入目标位置。"),
    "export_preset_invalid": (422, "请提供 Premiere 可读取的 .epr 预设绝对路径。"),
    "export_preset_multifile": (422, "此预设生成多个文件，请使用单文件导出预设。"),
    "export_extension_mismatch": (422, "输出文件扩展名与 .epr 预设不匹配。"),
    "export_work_area_disabled": (422, "该序列尚未启用工作区域。"),
    "export_in_out_invalid": (422, "请在序列中设置有效的入点和出点。"),
    "sequence_export_failed": (502, "Premiere 未生成完整的序列导出文件。"),
}

EFFECT_CATALOG_FAILURES = {
    "effect_catalog_unavailable": (503, "当前 Premiere 的 QE 接口无法读取完整的效果目录。"),
    "effect_catalog_invalid": (502, "Premiere 返回的效果目录格式不完整。"),
    "effect_catalog_storage_failed": (503, "暂时无法写入效果目录。"),
}

SWITCH_PROJECT_FAILURES = {
    "project_not_found": (404, "找不到指定的 Premiere 工程。"),
    "invalid_project_path": (422, "请指定 Premiere Pro 的 .prproj 工程文件。"),
    "project_mismatch": (409, "该文件现在的工程 ID 与登记记录不一致，请按文件路径重新切换。"),
    "project_activation_failed": (409, "Premiere 未激活目标工程。可在 Premiere 中打开或切换后重试。"),
    "project_open_failed": (422, "Premiere 无法打开该工程，请检查文件及 Premiere 版本。"),
}
